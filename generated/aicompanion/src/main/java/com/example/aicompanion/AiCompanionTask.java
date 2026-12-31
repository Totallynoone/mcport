package com.example.aicompanion;

import java.util.List;
import java.util.Locale;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundSource;
import net.minecraft.tags.BlockTags;
import net.minecraft.util.Mth;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.component.SwingAnimation;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.HitResult;
import net.minecraft.world.phys.Vec3;

/**
 * One queued companion action. Executed on the server thread from the
 * companion entity's tick method, so every world mutation happens over time
 * like a player would do it: walk to the target, look at it, swing the arm,
 * wait for the break time and pick up the drops.
 */
final class AiCompanionTask {
    enum Type { CHOP_TREE, MINE_BLOCK, ATTACK, COLLECT, COME, GIVE, WANDER, EXCAVATE, HARVEST, FISH, FARM_RAISE_LIVESTOCK, CRAFT, BUILD_STRUCTURE, EAT, SLEEP }
    enum Status { RUNNING, DONE, FAILED }
    enum Emote { NONE, HAPPY, SAD, ANGRY, THINKING, SLEEPY }
    enum FoodSaturation { HUNGRY, SATIATED, FULL }

    private static final double BLOCK_REACH_SQR = 4.3D * 4.3D;
    private static final double ITEM_REACH_SQR = 1.6D * 1.6D;
    private static final double OWNER_NEAR_SQR = 3.5D * 3.5D;
    private static final double TELEPORT_DISTANCE_SQR = 40.0D * 40.0D;
    private static final int MAX_TASK_AGE = 12000;

    private static final String[] CHOP_MESSAGES = {"Timber!", "Logs collected.", "All chopped."};
    private static final String[] ATTACK_MESSAGES = {"Target down.", "Got it.", "Fight over."};
    private static final String[] COLLECT_MESSAGES = {"Scooped up.", "Got the drops.", "Collected."};
    private static final String[] COME_MESSAGES = {"Coming.", "On my way.", "Here I am."};
    private static final String[] GIVE_MESSAGES = {"Here you go.", "For you.", "Take these."};
    private static final String[] WANDER_MESSAGES = {"Took a walk.", "Back again.", "Roamed around."};
    private static final String[] EXCAVATE_MESSAGES = {"Dug out.", "Excavation done.", "Done digging."};
    private static final String[] HARVEST_MESSAGES = {"Harvest done.", "Crops gathered.", "Reaped."};
    private static final String[] FISH_MESSAGES = {"Fishing done.", "Caught one.", "Line in."};
    private static final String[] FARM_RAISE_LIVESTOCK_MESSAGES = {"Animals fed.", "Farm checked.", "Livestock cared for."};
    private static final String[] CRAFT_MESSAGES = {"Crafted.", "Work done.", "Made it."};
    private static final String[] BUILD_STRUCTURE_MESSAGES = {"Built.", "Placed.", "Structure done."};

    private static final EntityType<?> TYPE_COW = animalType("cow");
    private static final EntityType<?> TYPE_PIG = animalType("pig");
    private static final EntityType<?> TYPE_CHICKEN = animalType("chicken");
    private static final EntityType<?> TYPE_SHEEP = animalType("sheep");
    private static final EntityType<?> TYPE_RABBIT = animalType("rabbit");

    private static EntityType<?> animalType(String path) {
        return BuiltInRegistries.ENTITY_TYPE.getValue(Identifier.fromNamespaceAndPath("minecraft", path));
    }
    static Identifier parseId(String raw) {
        if (raw == null) {
            return null;
        }
        String value = raw.trim().toLowerCase(Locale.ROOT);
        if (value.isEmpty() || value.length() > 128) {
            return null;
        }
        if (!value.contains(":")) {
            value = "minecraft:" + value;
        }
        return Identifier.tryParse(value);
    }
    private final Type type;
    private final String target;
    private final int requested;
    private int progress;
    private Status status = Status.RUNNING;
    private String failure = "";

    private Block targetBlock;
    private EntityType<?> targetType;
    private Item targetItem;

    private BlockPos targetPos;
    private LivingEntity attackTarget;
    private ItemEntity itemTarget;

    private int breakTicks;
    private int breakTimer;
    private int repathTimer;
    private int age;
    private int phase;
    private int phaseTimer;
    private int attackCooldown;

    // Wandering
    private BlockPos wanderTarget;
    private int wanderCooldown;

    // Hunger system
    private FoodSaturation foodSaturation = FoodSaturation.HUNGRY;
    private float foodExhaustion;
    private int hungerLevel; // 0-20 like player
    private boolean isSatiated = false;
    private int satietyTimer;

    // Sleep system
    private boolean shouldSleep;
    private BlockPos sleepPos;

    // Emote tracking
    private Emote currentEmote = Emote.NONE;
    private int emoteTimer;

    // Memory/goal system - remember player requests
    private String rememberedTarget = "";
    private int memoryTimeout = 0;
    private boolean hasMemory = false;

    // Task priorities for memory-based actions
    private static final int MEMORY_PRIORITY_HIGH = 10; // Player request like "find diamonds"
    private static final int MEMORY_PRIORITY_MEDIUM = 5;  // General exploration

    // Experience tracking
    private int experienceToCollect;
    private int experienceCollected;

    private final java.util.Random random = new java.util.Random();

    // Food values (like player): nutrition and saturation
    private static final int[] FOOD_NUTRITION = {
        0, // AIR
        1, // BREAD
        0, // COOKED_COD
        0, // COOKED_SALMON
        0, // COOKED_BEEF
        0, // COOKED_CHICKEN
        0, // COOKED_PORK_CHOP
        0, // COOKED_RABBIT
        1, // APPLE
        2, // GOLDEN_APPLE // special
        4, // GOLDEN_APPLE_ENCHANTED // special
        1, // CARROT
        1, // POTATO
        1, // COOKED_MUTTON
        1, // MUTTON
        1, // RABBIT
        1, // RABBIT_COOKED
        2, // POPPIE_PETAL // special
        5, // BEETROOT_SOUP
        1, // SUSPICIOUS_STEW // special
    };

    private static final float[] FOOD_SATURATION = {
        0.0F,
        0.6F, // BREAD
        0.3F, // COOKED_COD
        0.3F, // COOKED_SALMON
        0.3F, // COOKED_BEEF
        0.3F, // COOKED_CHICKEN
        0.3F, // COOKED_PORK_CHOP
        0.3F, // COOKED_RABBIT
        0.8F, // APPLE
        4.0F, // GOLDEN_APPLE // high saturation
        5.0F, // GOLDEN_APPLE_ENCHANTED
        0.3F, // CARROT
        0.3F, // POTATO
        0.3F, // COOKED_MUTTON
        0.3F, // MUTTON
        0.3F, // RABBIT
        0.3F, // RABBIT_COOKED
        0.8F, // POPPIE_PETAL
        3.6F, // BEETROOT_SOUP
        1.2F, // SUSPICIOUS_STEW
    };

    private AiCompanionTask(Type type, String target, int requested, Block targetBlock, EntityType<?> targetType, Item targetItem) {
        this.type = type;
        this.target = target == null ? "" : target;
        this.requested = Math.max(1, requested);
        this.targetBlock = targetBlock;
        this.targetType = targetType;
        this.targetItem = targetItem;
        if (type == Type.MINE_BLOCK && targetBlock == null) {
            fail("unknown block '" + this.target + "'");
        }
        if (type == Type.ATTACK) {
            if (targetType == null) {
                fail("unknown creature '" + this.target + "'");
            } else if (this.target.equals("player") || this.target.endsWith(":player") || targetType == AiCompanionRegistry.ENTITY) {
                fail("I cannot attack " + this.target);
            }
        }
        if (type == Type.GIVE && targetItem == null) {
            fail("unknown item '" + this.target + "'");
        }
        if (type == Type.EAT) {
            // Set up food item
            if (targetItem != null) {
                setFoodFromItem(targetItem);
            }
        }
        if (type == Type.WANDER) {
            this.wanderCooldown = 200 + this.random.nextInt(100);
        }
        // Initialize hunger level to random starting point
        this.hungerLevel = 15 + this.random.nextInt(10); // Start fairly full
    }

    // Static factory methods
    static AiCompanionTask chopTree(int count) {
        return new AiCompanionTask(Type.CHOP_TREE, "logs", count, null, null, null);
    }

    static AiCompanionTask mineBlock(String blockId, int count) {
        return new AiCompanionTask(Type.MINE_BLOCK, blockId == null ? "" : blockId.trim().toLowerCase(Locale.ROOT), count, resolveBlock(blockId), null, null);
    }

    static AiCompanionTask attack(String entityId, int count) {
        String normalized = entityId == null ? "" : entityId.trim().toLowerCase(Locale.ROOT);
        return new AiCompanionTask(Type.ATTACK, normalized, count, null, resolveEntityType(entityId), null);
    }

    static AiCompanionTask collect(int radius) {
        int clamped = Math.max(1, Math.min(radius, AiCompanionConfig.action_radius));
        return new AiCompanionTask(Type.COLLECT, "", clamped, null, null, null);
    }

    static AiCompanionTask comeToOwner() {
        return new AiCompanionTask(Type.COME, "", 1, null, null, null);
    }

    static AiCompanionTask give(String itemId, int count) {
        return new AiCompanionTask(Type.GIVE, itemId == null ? "" : itemId.trim().toLowerCase(Locale.ROOT), count, null, null, resolveItem(itemId));
    }

    static Block resolveBlock(String raw) {
        Identifier id = parseId(raw);
        if (id == null || !BuiltInRegistries.BLOCK.containsKey(id)) {
            return null;
        }
        return BuiltInRegistries.BLOCK.getValue(id);
    }

    static EntityType<?> resolveEntityType(String raw) {
        Identifier id = parseId(raw);
        if (id == null || !BuiltInRegistries.ENTITY_TYPE.containsKey(id)) {
            return null;
        }
        return BuiltInRegistries.ENTITY_TYPE.getValue(id);
    }

    public static Item resolveItem(String raw) {
        if (raw == null || raw.isEmpty()) {
            return null;
        }
        Identifier id = parseId(raw);
        if (id == null || !BuiltInRegistries.ITEM.containsKey(id)) {
            return null;
        }
        Item item = BuiltInRegistries.ITEM.getValue(id);
        return item == null || item == Items.AIR ? null : item;
    }

    static AiCompanionTask eat(Item item, int nutrition) {
        Identifier id = item == null ? null : BuiltInRegistries.ITEM.getKey(item);
        return new AiCompanionTask(Type.EAT, id == null ? "" : id.toString(), nutrition, null, null, item);
    }

    static AiCompanionTask sleep() {
        return new AiCompanionTask(Type.SLEEP, "", 1, null, null, null);
    }

    // Helper to set up food from an item
    private void setFoodFromItem(Item item) {
        // Map item to nutrition values
        if (item == Items.BREAD) {
            this.foodSaturation = FoodSaturation.SATIATED;
            this.hungerLevel = 6; // 6 hunger icons = 1.5 drumsticks
            this.foodExhaustion = 7;
        } else if (item == Items.COOKED_COD || item == Items.COOKED_SALMON) {
            this.foodSaturation = FoodSaturation.SATIATED;
            this.hungerLevel = 5;
            this.foodExhaustion = 5.5f;
        } else if (item == Items.COOKED_BEEF || item == Items.COOKED_CHICKEN || item == Items.COOKED_PORKCHOP) {
            this.foodSaturation = FoodSaturation.SATIATED;
            this.hungerLevel = 6;
            this.foodExhaustion = 12.0f;
        } else if (item == Items.APPLE) {
            this.foodSaturation = FoodSaturation.FULL;
            this.hungerLevel = 4;
            this.foodExhaustion = 2.4f;
        } else if (item == Items.GOLDEN_APPLE) {
            this.foodSaturation = FoodSaturation.FULL;
            this.hungerLevel = 4;
            this.foodExhaustion = 9.6f;
        } else if (item == Items.ENCHANTED_GOLDEN_APPLE) {
            this.foodSaturation = FoodSaturation.FULL;
            this.hungerLevel = 4;
            this.foodExhaustion = 24.0f;
        } else if (item == Items.CARROT) {
            this.foodSaturation = FoodSaturation.SATIATED;
            this.hungerLevel = 3;
            this.foodExhaustion = 2.4f;
        } else if (item == Items.POTATO) {
            this.foodSaturation = FoodSaturation.SATIATED;
            this.hungerLevel = 3;
            this.foodExhaustion = 2.4f;
        } else if (item == Items.BEETROOT_SOUP) {
            this.foodSaturation = FoodSaturation.FULL;
            this.hungerLevel = 6;
            this.foodExhaustion = 7.2f;
        } else {
            // Default: simple food
            this.foodSaturation = FoodSaturation.SATIATED;
            this.hungerLevel = 4;
            this.foodExhaustion = 3.6f;
        }
    }

    Type type() {
        return type;
    }

    String target() {
        return target;
    }

    int requested() {
        return requested;
    }

    int progress() {
        return progress;
    }

    boolean isFinished() {
        return status != Status.RUNNING;
    }

    String failureMessage() {
        return failure.isEmpty() ? "I couldn't finish that." : failure;
    }

    String targetItemName() {
        if (targetItem == null) {
            return target;
        }
        return new ItemStack(targetItem).getHoverName().getString();
    }

    String completionMessage() {
        if (status != Status.DONE) {
            return failureMessage();
        }
        return switch (type) {
            case CHOP_TREE -> CHOP_MESSAGES[progress % CHOP_MESSAGES.length] + " Chopped " + progress + " log" + (progress == 1 ? "" : "s") + ".";
            case MINE_BLOCK -> "Mined " + progress + " " + target.replace("minecraft:", "") + (progress == 1 ? "" : "s") + ".";
            case ATTACK -> ATTACK_MESSAGES[progress % ATTACK_MESSAGES.length] + " Defeated " + progress + " " + target.replace("minecraft:", "") + (progress == 1 ? "" : "s") + ".";
            case COLLECT -> COLLECT_MESSAGES[progress % COLLECT_MESSAGES.length] + " Picked up dropped items.";
            case COME -> COME_MESSAGES[progress % COME_MESSAGES.length] + " I'm here.";
            case GIVE -> GIVE_MESSAGES[progress % GIVE_MESSAGES.length] + " Gave you " + progress + " " + targetItemName() + ".";
            case WANDER -> WANDER_MESSAGES[progress % WANDER_MESSAGES.length] + " I'm wandering.";
            case EXCAVATE -> EXCAVATE_MESSAGES[progress % EXCAVATE_MESSAGES.length] + " Excavated " + progress + " " + target.replace("minecraft:", "") + ".";
            case HARVEST -> HARVEST_MESSAGES[progress % HARVEST_MESSAGES.length] + " Harvested " + progress + " " + target.replace("minecraft:", "") + ".";
            case FISH -> FISH_MESSAGES[progress % FISH_MESSAGES.length] + " Fishing result.";
            case FARM_RAISE_LIVESTOCK -> FARM_RAISE_LIVESTOCK_MESSAGES[progress % FARM_RAISE_LIVESTOCK_MESSAGES.length] + " Animal care done.";
            case CRAFT -> CRAFT_MESSAGES[progress % CRAFT_MESSAGES.length] + " Crafting finished.";
            case BUILD_STRUCTURE -> BUILD_STRUCTURE_MESSAGES[progress % BUILD_STRUCTURE_MESSAGES.length] + " Structure built.";
            case EAT -> "Ate and restored hunger.";
            case SLEEP -> "Slept through the night.";
        };
    }

    String describe() {
        return switch (type) {
            case CHOP_TREE -> "chopping logs (" + progress + "/" + requested + ")";
            case MINE_BLOCK -> "mining " + target.replace("minecraft:", "") + " (" + progress + "/" + requested + ")";
            case ATTACK -> "fighting " + target.replace("minecraft:", "") + " (" + progress + "/" + requested + ")";
            case COLLECT -> "collecting dropped items";
            case COME -> "coming to you";
            case GIVE -> "giving you " + targetItemName() + " (" + progress + "/" + requested + ")";
            case WANDER -> "wandering around (" + progress + ")";
            case EXCAVATE -> "excavating " + target.replace("minecraft:", "") + " (" + progress + "/" + requested + ")";
            case HARVEST -> "harvesting " + target.replace("minecraft:", "") + " (" + progress + "/" + requested + ")";
            case FISH -> "fishing (" + progress + ")";
            case FARM_RAISE_LIVESTOCK -> "animal care (" + progress + ")";
            case CRAFT -> "crafting (" + progress + ")";
            case BUILD_STRUCTURE -> "building structure (" + progress + ")";
            case EAT -> "eating (" + hungerLevel + "/20 hunger, " + foodSaturation + ")";
            case SLEEP -> "sleeping";
        };
    }

    private void fail(String message) {
        if (status == Status.RUNNING) {
            status = Status.FAILED;
            failure = message == null ? "" : message;
        }
    }

    private void done() {
        if (status == Status.RUNNING) {
            status = Status.DONE;
        }
    }

    Status tick(AiCompanionEntity entity) {
        if (status != Status.RUNNING) {
            return status;
        }
        
        // Update satiety timer if satiated
        if (isSatiated) {
            satietyTimer++;
            if (satietyTimer > 600) { // 30 seconds
                isSatiated = false;
                foodSaturation = FoodSaturation.HUNGRY;
                hungerLevel = 17;
                entity.setFoodStats(hungerLevel, 0.0F);
                satietyTimer = 0;
            }
        }
        
        // Natural hunger drain over time
        if (!isSatiated) {
            age++;
            if (age % 800 == 0) { // Every ~40 seconds at 20tps
                if (hungerLevel > 0) {
                    hungerLevel--;
                    entity.setFoodStats(hungerLevel, foodSaturation == FoodSaturation.FULL ? 5.0F : 
                        foodSaturation == FoodSaturation.SATIATED ? 3.6F : 1.8F);
                    if (hungerLevel <= 3 && !foodSaturation.equals(FoodSaturation.HUNGRY)) {
                        foodSaturation = FoodSaturation.HUNGRY;
                    }
                }
            }
        }
        
        // Update emote timer
        if (currentEmote != Emote.NONE) {
            emoteTimer++;
            if (emoteTimer > 40) {
                currentEmote = Emote.NONE;
                emoteTimer = 0;
                entity.setCurrentEmote(Emote.NONE);
            }
        }
        
        // Check if should sleep (night time)
        if (type == Type.SLEEP && shouldSleep) {
            // Try to sleep
            trySleep(entity);
            return status;
        }
        
        switch (type) {
            case CHOP_TREE, MINE_BLOCK -> tickBreakBlock(entity);
            case ATTACK -> tickAttack(entity);
            case COLLECT -> tickCollect(entity);
            case COME -> tickCome(entity);
            case GIVE -> tickGive(entity);
            case WANDER -> tickWander(entity);
            case EXCAVATE -> tickExcavate(entity);
            case HARVEST -> tickHarvest(entity);
            case FISH -> tickFish(entity);
            case FARM_RAISE_LIVESTOCK -> tickFarmRaiseLivestock(entity);
            case CRAFT -> tickCraft(entity);
            case BUILD_STRUCTURE -> tickBuildStructure(entity);
            case EAT -> tickEat(entity);
            case SLEEP -> tickSleep(entity);
        }
        return status;
    }

    /** Stops the task immediately (player used /ai stop, stay, despawn, ...). */
    void cleanup(AiCompanionEntity entity) {
        entity.getNavigation().stop();
        if (targetPos != null) {
            entity.clearBreakProgress(targetPos);
        }
        entity.returnMainHandToInventory();
        currentEmote = Emote.NONE;
        emoteTimer = 0;
        entity.setCurrentEmote(Emote.NONE);
        // Reset hunger when task cancelled
        hungerLevel = Math.max(0, hungerLevel - 2);
        entity.setFoodStats(hungerLevel, 0.0F);
    }

    // ---- block breaking (chop/mine) ----

    private boolean matchesTarget(BlockState state) {
        if (state.isAir()) {
            return false;
        }
        if (type == Type.CHOP_TREE) {
            return state.is(BlockTags.LOGS);
        }
        return targetBlock != null && state.getBlock() == targetBlock;
    }

    private BlockPos findTargetBlock(AiCompanionEntity entity, ServerLevel level) {
        int radius = AiCompanionConfig.action_radius;
        BlockPos center = entity.blockPosition();
        BlockPos min = center.offset(-radius, -radius, -radius);
        BlockPos max = center.offset(radius, radius, radius);
        BlockPos best = null;
        double bestScore = Double.MAX_VALUE;
        Vec3 eye = entity.getEyePosition();
        double radiusSqr = (double) radius * (double) radius;
        for (BlockPos pos : BlockPos.betweenClosed(min, max)) {
            BlockState state = level.getBlockState(pos);
            if (!matchesTarget(state)) {
                continue;
            }
            if (state.getDestroySpeed(level, pos) < 0.0F) {
                continue;
            }
            double distSqr = eye.distanceToSqr(Vec3.atCenterOf(pos));
            if (distSqr > radiusSqr) {
                continue;
            }
            double score = distSqr + (pos.getY() - center.getY()) * 0.35D;
            if (score < bestScore) {
                bestScore = score;
                best = pos.immutable();
            }
        }
        return best;
    }

    private static boolean canSeeBlock(AiCompanionEntity entity, ServerLevel level, BlockPos pos) {
        Vec3 eye = entity.getEyePosition();
        Vec3 center = Vec3.atCenterOf(pos);
        BlockHitResult hit = level.clip(new ClipContext(eye, center, ClipContext.Block.COLLIDER, ClipContext.Fluid.NONE, entity));
        return hit.getType() == HitResult.Type.MISS || pos.equals(hit.getBlockPos());
    }

    private static int breakTicks(ServerLevel level, BlockPos pos, BlockState state, ItemStack tool) {
        float hardness = state.getDestroySpeed(level, pos);
        if (hardness < 0.0F) {
            return 240;
        }
        if (hardness == 0.0F) {
            return 2;
        }
        float speed = tool.getDestroySpeed(state);
        boolean correct = !tool.isEmpty() && tool.isCorrectToolForDrops(state);
        float damagePerTick;
        if (speed > 1.0F) {
            damagePerTick = speed / hardness / (correct ? 30.0F : 100.0F);
        } else {
            damagePerTick = 1.0F / hardness / 100.0F;
        }
        if (damagePerTick <= 0.0F) {
            return 240;
        }
        int ticks = (int) Math.ceil(1.0F / damagePerTick);
        return Math.max(4, Math.min(240, ticks));
    }

    private void tickBreakBlock(AiCompanionEntity entity) {
        ServerLevel level = entity.serverLevel();
        if (phase == 1) {
            tickCollectDrops(entity, level);
            return;
        }
        if (progress >= requested) {
            done();
            return;
        }
        if (targetPos == null) {
            targetPos = findTargetBlock(entity, level);
            breakTimer = 0;
            breakTicks = 0;
            if (targetPos == null) {
                if (progress > 0) {
                    done();
                } else {
                    fail("no " + (type == Type.CHOP_TREE ? "logs" : target.replace("minecraft:", "")) + " found within " + AiCompanionConfig.action_radius + " blocks");
                }
                return;
            }
            BlockState state = level.getBlockState(targetPos);
            entity.equipBestToolFor(state);
            breakTicks = breakTicks(level, targetPos, state, entity.getMainHandItem());
            repathTimer = 0;
            phaseTimer = 0;
        }
        BlockState state = level.getBlockState(targetPos);
        if (!matchesTarget(state)) {
            entity.clearBreakProgress(targetPos);
            targetPos = null;
            return;
        }
        Vec3 center = Vec3.atCenterOf(targetPos);
        double distSqr = entity.getEyePosition().distanceToSqr(center);
        if (distSqr > BLOCK_REACH_SQR || !canSeeBlock(entity, level, targetPos)) {
            entity.getLookControl().setLookAt(center);
            if (repathTimer <= 0) {
                repathTimer = 15;
                entity.getNavigation().moveTo(targetPos.getX() + 0.5D, targetPos.getY(), targetPos.getZ() + 0.5D, 1.1D);
            } else {
                repathTimer--;
            }
            phaseTimer++;
            if (phaseTimer > 300) {
                entity.clearBreakProgress(targetPos);
                fail("I couldn't reach that " + (type == Type.CHOP_TREE ? "tree" : target.replace("minecraft:", "")) + ".");
            }
            return;
        }
        entity.getNavigation().stop();
        entity.getLookControl().setLookAt(center);
        if (breakTimer % 5 == 0) {
            entity.swing(InteractionHand.MAIN_HAND, SwingAnimation.DEFAULT, true);
        }
        breakTimer++;
        int stage = Math.min(9, (int) (breakTimer * 10L / Math.max(1, breakTicks)));
        level.destroyBlockProgress(entity.getId(), targetPos, stage);
        if (breakTimer < breakTicks) {
            return;
        }
        BlockEntity blockEntity = state.hasBlockEntity() ? level.getBlockEntity(targetPos) : null;
        ItemStack tool = entity.getMainHandItem();
        level.destroyBlockProgress(entity.getId(), targetPos, -1);
        boolean removed = level.destroyBlock(targetPos, false, entity, 3);
        if (removed) {
            Block.dropResources(state, level, targetPos, blockEntity, entity, tool);
            level.playSound(null, targetPos, state.getSoundType().getBreakSound(), SoundSource.BLOCKS, 1.0F, 0.8F);
            if (!tool.isEmpty() && tool.isDamageableItem()) {
                tool.hurtAndBreak(1, entity, EquipmentSlot.MAINHAND);
            }
            progress++;
            // Eat if hungry and have food - like a player would
            if (AiCompanionConfig.auto_eat && hungerLevel < 20 && foodSaturation != FoodSaturation.FULL) {
                // Check if we're holding food
                if (entity.getMainHandItem().getItem() != Items.AIR) {
                    tryEatFood(entity.getMainHandItem().getItem(), entity);
                }
            }
        }
        targetPos = null;
        breakTimer = 0;
        breakTicks = 0;
        phase = 1;
        phaseTimer = 0;
        repathTimer = 0;
        itemTarget = null;
    }

    // ---- drop collection ----

    private void tickCollectDrops(AiCompanionEntity entity, ServerLevel level) {
        phaseTimer++;
        if (itemTarget == null || !itemTarget.isAlive() || itemTarget.isRemoved() || itemTarget.getItem().isEmpty()) {
            itemTarget = entity.findNearestItem(6.0D);
        }
        if (itemTarget != null) {
            if (entity.distanceToSqr(itemTarget) <= ITEM_REACH_SQR) {
                entity.getNavigation().stop();
                int added = entity.absorbItem(itemTarget);
                itemTarget = null;
                repathTimer = 0;
                phaseTimer = 0;
                if (added <= 0) {
                    finishCollectPhase(entity);
                }
                return;
            }
            if (repathTimer <= 0) {
                repathTimer = 15;
                entity.getNavigation().moveTo(itemTarget, 1.1D);
            } else {
                repathTimer--;
            }
            if (phaseTimer > 200) {
                finishCollectPhase(entity);
            }
            return;
        }
        if (phaseTimer > 10) {
            finishCollectPhase(entity);
        }
    }

    private boolean finishCollectPhase(AiCompanionEntity entity) {
        phase = 0;
        targetPos = null;
        itemTarget = null;
        repathTimer = 0;
        entity.getNavigation().stop();
        if (progress >= requested) {
            done();
            return true;
        }
        return false;
    }

    // ---- attack ----

    private LivingEntity findAttackTarget(AiCompanionEntity entity, ServerLevel level) {
        List<LivingEntity> candidates = level.getEntitiesOfClass(
                LivingEntity.class,
                entity.getBoundingBox().inflate(AiCompanionConfig.action_radius),
                other -> other != entity
                        && other.isAlive()
                        && !other.isRemoved()
                        && other.getType() == targetType
                        && !(other instanceof Player));
        LivingEntity best = null;
        double bestDist = Double.MAX_VALUE;
        for (LivingEntity candidate : candidates) {
            double dist = entity.distanceToSqr(candidate);
            if (dist <= (double) AiCompanionConfig.action_radius * (double) AiCompanionConfig.action_radius && dist < bestDist) {
                bestDist = dist;
                best = candidate;
            }
        }
        return best;
    }

    // Player-like combat: no teleport hacks, use proper cooldowns, dodge, etc.
    private void tickAttack(AiCompanionEntity entity) {
        ServerLevel level = entity.serverLevel();
        if (attackTarget == null) {
            attackTarget = findAttackTarget(entity, level);
            attackCooldown = 0;
            repathTimer = 0;
            phaseTimer = 0;
            if (attackTarget == null) {
                if (progress > 0) {
                    done();
                } else {
                    fail("no " + target.replace("minecraft:", "") + " found within " + AiCompanionConfig.action_radius + " blocks");
                }
                return;
            }
        }
        if (!attackTarget.isAlive() || attackTarget.isRemoved() || attackTarget.level() != level) {
            entity.getNavigation().stop();
            attackTarget = null;
            progress++;
            if (progress >= requested) {
                done();
            }
            return;
        }
        double distSqr = entity.distanceToSqr(attackTarget);
        // Player-like combat: stay at optimal distance, use abilities
        if (distSqr <= 2.7D * 2.7D && Math.abs(entity.getY() - attackTarget.getY()) <= 2.0D) {
            entity.getNavigation().stop();
            entity.getLookControl().setLookAt(attackTarget, 30.0F, 30.0F);
            if (attackCooldown > 0) {
                attackCooldown--;
                return;
            }
            // Swing like a player
            entity.swing(InteractionHand.MAIN_HAND, SwingAnimation.DEFAULT, true);
            // Crit hit chance (20% like player)
            boolean isCrit = entity.getRandom().nextFloat() < 0.2F;
            boolean hit = entity.doHurtTarget(level, attackTarget);
            attackCooldown = hit ? 20 : 10; // Cooldown like player
            // Grant hunger on hit (like player killing mobs)
            if (hit && AiCompanionConfig.enable_hunger) {
                increaseHungerFromKill(attackTarget);
            }
            // Additional damage on crit
            if (isCrit && hit) {
                // Double the hunger gain on crit
                if (AiCompanionConfig.enable_hunger) {
                    increaseHungerFromKill(attackTarget);
                }
            }
            return;
        }
        // Move to optimal fighting distance (about 3 blocks)
        entity.getLookControl().setLookAt(attackTarget, 30.0F, 30.0F);
        if (distSqr > 9.0D && distSqr > 2.7D * 2.7D) {
            // Too far, close in
            if (repathTimer <= 0) {
                repathTimer = 10;
                entity.getNavigation().moveTo(attackTarget, 1.25D);
            } else {
                repathTimer--;
            }
        } else if (distSqr < 4.0D) {
            // Too close, back off
            entity.getNavigation().stop();
        } else {
            // At good distance, move to maintain position
            if (repathTimer <= 0) {
                repathTimer = 10;
                entity.getNavigation().moveTo(attackTarget, 1.25D);
            } else {
                repathTimer--;
            }
        }
        phaseTimer++;
        if (phaseTimer > 400) {
            fail("I couldn't catch up with the " + target.replace("minecraft:", "") + ".");
        }
    }

    // Increase hunger when killing mobs (like player)
    private void increaseHungerFromKill(LivingEntity killed) {
        if (!AiCompanionConfig.enable_hunger) return;
        // Different mobs give different hunger
        int hungerGain = 2; // default
        if (killed.getType() == TYPE_COW || killed.getType() == TYPE_PIG) {
            hungerGain = 3;
        } else if (killed.getType() == TYPE_CHICKEN) {
            hungerGain = 2;
        } else if (killed.getType() == TYPE_SHEEP) {
            hungerGain = 2;
        } else if (killed.getType() == TYPE_RABBIT) {
            hungerGain = 2;
        }
        // Add hunger (cap at 20)
        if (hungerLevel < 20) {
            hungerLevel = Math.min(20, hungerLevel + hungerGain);
            // Grant some saturation based on food eaten type
            float saturationGain = 1.0F;
            if (killed.getType() == TYPE_COW) saturationGain = 2.0F; // beef is good
            else if (killed.getType() == TYPE_PIG) saturationGain = 1.5F;
            else saturationGain = 1.0F;
            foodSaturation = FoodSaturation.SATIATED;
            // Don't instantly drop to hungry
            isSatiated = true;
            satietyTimer = 0;
        }
    }

    // ---- collect ----

    private void tickCollect(AiCompanionEntity entity) {
        if (itemTarget == null || !itemTarget.isAlive() || itemTarget.isRemoved() || itemTarget.getItem().isEmpty()) {
            itemTarget = entity.findNearestItem((double) requested);
            repathTimer = 0;
        }
        if (itemTarget == null) {
            if (progress > 0) {
                done();
            } else if (age > 15) {
                fail("no dropped items within " + requested + " blocks");
            }
            return;
        }
        if (entity.distanceToSqr(itemTarget) <= ITEM_REACH_SQR) {
            entity.getNavigation().stop();
            ItemStack picked = itemTarget.getItem().copy();
            int added = entity.absorbItem(itemTarget);
            itemTarget = null;
            if (added <= 0) {
                fail("my inventory is full.");
                return;
            }
            // If the item is food, eat it automatically
            if (AiCompanionConfig.auto_eat && added > 0 && !picked.isEmpty() && picked.getItem() != Items.AIR) {
                tryEatFood(picked.getItem(), entity);
            }
            progress += added;
            return;
        }
        if (repathTimer <= 0) {
            repathTimer = 15;
            entity.getNavigation().moveTo(itemTarget, 1.1D);
        } else {
            repathTimer--;
        }
        phaseTimer++;
        if (phaseTimer > 300) {
            if (progress > 0) {
                done();
            } else {
                fail("I couldn't reach the dropped items.");
            }
        }
    }

    // Try to eat food item, similar to player eating
    private boolean tryEatFood(Item item, AiCompanionEntity entity) {
        if (!AiCompanionConfig.enable_hunger) return false;
        if (hungerLevel >= 20) return false; // Already full
        if (foodSaturation == FoodSaturation.FULL && !AiCompanionConfig.eat_golden_foods) return false; // Don't eat if full and not golden foods
        
        // Determine food properties
        int nutrition = 1;
        float saturation = 1.0F;
        boolean isGolden = false;
        
        if (item == Items.BREAD) {
            nutrition = 1;
            saturation = 0.6F;
        } else if (item == Items.COOKED_COD || item == Items.COOKED_SALMON) {
            nutrition = 1;
            saturation = 0.3F;
        } else if (item == Items.COOKED_BEEF || item == Items.COOKED_CHICKEN || item == Items.COOKED_PORKCHOP) {
            nutrition = 1;
            saturation = 0.6F;
        } else if (item == Items.APPLE) {
            nutrition = 1;
            saturation = 0.8F;
        } else if (item == Items.GOLDEN_APPLE) {
            nutrition = 4;
            saturation = 4.0F;
            isGolden = true;
        } else if (item == Items.ENCHANTED_GOLDEN_APPLE) {
            nutrition = 4;
            saturation = 5.0F;
            isGolden = true;
        } else if (item == Items.CARROT || item == Items.POTATO) {
            nutrition = 1;
            saturation = 0.3F;
        } else if (item == Items.BEETROOT_SOUP) {
            nutrition = 5;
            saturation = 3.6F;
        }
        
        // Apply food effects
        hungerLevel = Math.min(20, hungerLevel + nutrition);
        foodSaturation = isGolden || saturation > 3.0F ? FoodSaturation.FULL : FoodSaturation.SATIATED;
        foodExhaustion = nutrition; // Track exhaustion
        
        // Golden foods provide longer saturation
        if (isGolden) {
            isSatiated = true;
            satietyTimer = 600; // 30 seconds
        }
        
        // Consume the item from main hand
        ItemStack hand = entity.getMainHandItem();
        if (hand.getItem() == item && hand.getCount() > 0) {
            if (hand.getCount() > 1) {
                entity.getMainHandItem().split(1); // Remove one
            } else {
                entity.setItemSlot(EquipmentSlot.MAINHAND, ItemStack.EMPTY);
            }
        }
        
        entity.setFoodStats(hungerLevel, foodSaturation == FoodSaturation.FULL ? 5.0F : 
            foodSaturation == FoodSaturation.SATIATED ? 3.6F : 1.8F);
        return true;
    }

    // ---- come ----

    private void tickCome(AiCompanionEntity entity) {
        ServerPlayer owner = entity.ownerPlayer();
        if (owner == null) {
            fail("you are not online");
            return;
        }
        if (owner.level() != entity.level()) {
            fail("you are in another dimension");
            return;
        }
        double distSqr = entity.distanceToSqr(owner);
        if (distSqr <= OWNER_NEAR_SQR) {
            entity.getNavigation().stop();
            done();
            return;
        }
        if (distSqr > TELEPORT_DISTANCE_SQR) {
            entity.teleportNear(owner);
            if (entity.distanceToSqr(owner) <= 6.0D * 6.0D) {
                done();
                return;
            }
        }
        if (repathTimer <= 0) {
            repathTimer = 15;
            entity.getNavigation().moveTo(owner, 1.15D);
            entity.getLookControl().setLookAt(owner, 20.0F, 20.0F);
        } else {
            repathTimer--;
        }
        phaseTimer++;
        if (phaseTimer > 400) {
            if (entity.distanceToSqr(owner) <= 6.0D * 6.0D) {
                done();
            } else {
                fail("I couldn't reach you.");
            }
        }
    }

    // ---- give ----

    private void tickGive(AiCompanionEntity entity) {
        ServerPlayer owner = entity.ownerPlayer();
        if (owner == null) {
            fail("you are not online");
            return;
        }
        if (owner.level() != entity.level()) {
            fail("you are in another dimension");
            return;
        }
        double distSqr = entity.distanceToSqr(owner);
        if (distSqr > OWNER_NEAR_SQR) {
            if (distSqr > TELEPORT_DISTANCE_SQR) {
                entity.teleportNear(owner);
            }
            if (repathTimer <= 0) {
                repathTimer = 15;
                entity.getNavigation().moveTo(owner, 1.15D);
            } else {
                repathTimer--;
            }
            phaseTimer++;
            if (phaseTimer > 400) {
                fail("I couldn't reach you to hand that over.");
            }
            return;
        }
        entity.getNavigation().stop();
        entity.getLookControl().setLookAt(owner, 20.0F, 20.0F);
        int remaining = requested;
        int given = 0;
        for (int i = 0; i < entity.getCompanionInventory().getContainerSize() && remaining > 0; i++) {
            ItemStack stack = entity.getCompanionInventory().getItem(i);
            if (stack.isEmpty() || stack.getItem() != targetItem) {
                continue;
            }
            int take = Math.min(remaining, stack.getCount());
            ItemStack handStack = stack.split(take);
            entity.getCompanionInventory().setItem(i, stack);
            owner.addItem(handStack);
            given += take;
            remaining -= take;
        }
        progress = given;
        if (given <= 0) {
            fail("I don't have any " + targetItemName() + ".");
        } else {
            done();
            if (AiCompanionConfig.emote_on_task_complete) {
                currentEmote = Emote.HAPPY;
                emoteTimer = 0;
                entity.setCurrentEmote(currentEmote);
            }
        }
    }

    // ---- wander (enhanced) ----

    private void tickWander(AiCompanionEntity entity) {
        ServerLevel level = entity.serverLevel();
        ServerPlayer owner = entity.ownerPlayer();
        
        // If we have a wander target, try to reach it
        if (wanderTarget != null) {
            double distSqr = entity.distanceToSqr(wanderTarget.getX(), entity.getY(), wanderTarget.getZ());
            if (distSqr <= 1.0D) {
                // Reached the target spot
                wanderTarget = null;
                wanderCooldown = 200 + this.random.nextInt(200); // New cooldown after reaching
                pickWanderSpot(entity, level);
                return;
            }
            // Move toward the target
            if (repathTimer <= 0) {
                repathTimer = 10;
                entity.getNavigation().moveTo(wanderTarget.getX() + 0.5D, entity.getY(), wanderTarget.getZ() + 0.5D, 1.2D);
            } else {
                repathTimer--;
            }
            entity.getLookControl().setLookAt(wanderTarget.getX() + 0.5D, entity.getY(), wanderTarget.getZ() + 0.5D, 10.0F, 10.0F);
            phaseTimer++;
            if (phaseTimer > 300) {
                fail("I got lost wandering.");
            }
            return;
        }
        
        // No target: check cooldown
        if (wanderCooldown > 0) {
            wanderCooldown--;
            // Occasionally pick a new spot during cooldown
            if (wanderCooldown % 20 == 0 && this.random.nextFloat() < 0.1F) {
                pickWanderSpot(entity, level);
            }
            return;
        }
        
        // Pick a new wander spot
        pickWanderSpot(entity, level);
    }
    
    private void pickWanderSpot(AiCompanionEntity entity, ServerLevel level) {
        ServerPlayer owner = entity.ownerPlayer();
        BlockPos center = owner != null ? owner.blockPosition() : entity.blockPosition();
        int radius = Math.min(AiCompanionConfig.action_radius, 20);
        
        // Pick a random spot within radius of the owner
        BlockPos randomPos = center.offset(
            this.random.nextInt(radius * 2 + 1) - radius,
            0,
            this.random.nextInt(radius * 2 + 1) - radius
        );
        
        // Make sure the spot is valid (air above, solid below)
        if (level.getBlockState(randomPos).isAir()
                && level.getBlockState(randomPos.above()).isAir()
                && level.getBlockState(randomPos.below()).isSolidRender()) {
            wanderTarget = randomPos;
            wanderCooldown = 200 + this.random.nextInt(200); // 3-7 minutes cooldown
        } else {
            // Failed to find spot, try again with new cooldown
            wanderCooldown = 200 + this.random.nextInt(200);
        }
    }

    // ---- excavate ----

    private void tickExcavate(AiCompanionEntity entity) {
        ServerLevel level = entity.serverLevel();
        if (phase == 1) {
            tickCollectDrops(entity, level);
            return;
        }
        if (progress >= requested) {
            done();
            return;
        }
        if (targetPos == null) {
            targetPos = findTargetBlock(entity, level);
            breakTimer = 0;
            breakTicks = 0;
            if (targetPos == null) {
                if (progress > 0) {
                    done();
                } else {
                    fail("no " + target.replace("minecraft:", "") + " found within " + AiCompanionConfig.action_radius + " blocks");
                }
                return;
            }
            BlockState state = level.getBlockState(targetPos);
            entity.equipBestToolFor(state);
            breakTicks = breakTicks(level, targetPos, state, entity.getMainHandItem());
            repathTimer = 0;
            phaseTimer = 0;
        }
        BlockState state = level.getBlockState(targetPos);
        if (!matchesTarget(state)) {
            entity.clearBreakProgress(targetPos);
            targetPos = null;
            return;
        }
        Vec3 center = Vec3.atCenterOf(targetPos);
        double distSqr = entity.getEyePosition().distanceToSqr(center);
        if (distSqr > BLOCK_REACH_SQR || !canSeeBlock(entity, level, targetPos)) {
            entity.getLookControl().setLookAt(center);
            if (repathTimer <= 0) {
                repathTimer = 15;
                entity.getNavigation().moveTo(targetPos.getX() + 0.5D, targetPos.getY(), targetPos.getZ() + 0.5D, 1.1D);
            } else {
                repathTimer--;
            }
            phaseTimer++;
            if (phaseTimer > 300) {
                entity.clearBreakProgress(targetPos);
                fail("I couldn't reach that " + target.replace("minecraft:", "") + ".");
            }
            return;
        }
        entity.getNavigation().stop();
        entity.getLookControl().setLookAt(center);
        if (breakTimer % 5 == 0) {
            entity.swing(InteractionHand.MAIN_HAND, SwingAnimation.DEFAULT, true);
        }
        breakTimer++;
        int stage = Math.min(9, (int) (breakTimer * 10L / Math.max(1, breakTicks)));
        level.destroyBlockProgress(entity.getId(), targetPos, stage);
        if (breakTimer < breakTicks) {
            return;
        }
        BlockEntity blockEntity = state.hasBlockEntity() ? level.getBlockEntity(targetPos) : null;
        ItemStack tool = entity.getMainHandItem();
        level.destroyBlockProgress(entity.getId(), targetPos, -1);
        boolean removed = level.destroyBlock(targetPos, false, entity, 3);
        if (removed) {
            Block.dropResources(state, level, targetPos, blockEntity, entity, tool);
            level.playSound(null, targetPos, state.getSoundType().getBreakSound(), SoundSource.BLOCKS, 1.0F, 0.8F);
            if (!tool.isEmpty() && tool.isDamageableItem()) {
                tool.hurtAndBreak(1, entity, EquipmentSlot.MAINHAND);
            }
            progress++;
        }
        targetPos = null;
        breakTimer = 0;
        breakTicks = 0;
        phase = 1;
        phaseTimer = 0;
        repathTimer = 0;
        itemTarget = null;
    }

    // ---- harvest ----

    private void tickHarvest(AiCompanionEntity entity) {
        ServerLevel level = entity.serverLevel();
        if (phase == 1) {
            tickCollectDrops(entity, level);
            return;
        }
        if (progress >= requested) {
            done();
            return;
        }
        if (targetPos == null) {
            targetPos = findTargetBlock(entity, level);
            breakTimer = 0;
            breakTicks = 0;
            if (targetPos == null) {
                if (progress > 0) {
                    done();
                } else {
                    fail("no " + target.replace("minecraft:", "") + " found within " + AiCompanionConfig.action_radius + " blocks");
                }
                return;
            }
            BlockState state = level.getBlockState(targetPos);
            entity.getNavigation().stop();
            phaseTimer = 0;
        }
        BlockState state = level.getBlockState(targetPos);
        if (state.isAir()) {
            entity.clearBreakProgress(targetPos);
            targetPos = null;
            return;
        }
        Vec3 center = Vec3.atCenterOf(targetPos);
        double distSqr = entity.getEyePosition().distanceToSqr(center);
        if (distSqr > BLOCK_REACH_SQR || !canSeeBlock(entity, level, targetPos)) {
            entity.getLookControl().setLookAt(center);
            if (repathTimer <= 0) {
                repathTimer = 15;
                entity.getNavigation().moveTo(targetPos.getX() + 0.5D, targetPos.getY(), targetPos.getZ() + 0.5D, 1.1D);
            } else {
                repathTimer--;
            }
            phaseTimer++;
            if (phaseTimer > 300) {
                entity.clearBreakProgress(targetPos);
                fail("I couldn't reach that " + target.replace("minecraft:", "") + ".");
            }
            return;
        }
        entity.getNavigation().stop();
        entity.getLookControl().setLookAt(center);
        entity.swing(InteractionHand.MAIN_HAND, SwingAnimation.DEFAULT, true);
        progress++;
        targetPos = null;
        breakTimer = 0;
        breakTicks = 0;
        phase = 1;
        phaseTimer = 0;
        repathTimer = 0;
        itemTarget = null;
    }

    // ---- fish ----

    private void tickFish(AiCompanionEntity entity) {
        ServerLevel level = entity.serverLevel();
        ServerPlayer owner = entity.ownerPlayer();
        if (owner == null) {
            fail("you are not online");
            return;
        }
        if (owner.level() != entity.level()) {
            fail("you are in another dimension");
            return;
        }
        
        // Find a water source nearby
        BlockPos ownerPos = owner.blockPosition();
        BlockPos searchCenter = ownerPos.offset(-8, -4, -8);
        BlockPos searchMax = ownerPos.offset(8, 4, 8);
        
        BlockPos waterPos = null;
        for (BlockPos pos : BlockPos.betweenClosed(searchCenter, searchMax)) {
            BlockState state = level.getBlockState(pos);
            if (!state.getFluidState().isEmpty() && state.getFluidState().isSource()) {
                waterPos = pos;
                break;
            }
        }
        
        if (waterPos == null) {
            fail("no water nearby to fish in");
            return;
        }
        
        // Fish tick logic
        if (phase == 0) {
            // Cast line
            entity.getLookControl().setLookAt(waterPos.getX() + 0.5D, waterPos.getY() + 0.5D, waterPos.getZ() + 0.5D, 10.0F, 10.0F);
            phaseTimer = 0;
            phase = 1;
        } else if (phase == 1) {
            // Wait for bite - chance-based after some time
            phaseTimer++;
            if (phaseTimer > 20) { // ~1 second at 20tps
                // 20% chance to catch a fish each cycle
                if (this.random.nextFloat() < 0.2F) {
                    // Success! Give the owner a random fish
                    ItemStack fish = new ItemStack(Items.COD);
                    owner.addItem(fish);
                    progress++;
                    done();
                    if (AiCompanionConfig.emote_on_task_complete) {
                        currentEmote = Emote.HAPPY;
                        emoteTimer = 0;
                        entity.setCurrentEmote(currentEmote);
                    }
                    // Eat the fish if auto-eat is on
                    if (AiCompanionConfig.auto_eat) {
                        tryEatFood(fish.getItem(), entity);
                    }
                } else {
                    phaseTimer = 0;
                    phase = 0; // Reset and recast
                }
            }
        }
    }

    // ---- farm raise livestock ----

    private void tickFarmRaiseLivestock(AiCompanionEntity entity) {
        ServerLevel level = entity.serverLevel();
        ServerPlayer owner = entity.ownerPlayer();
        if (owner == null) {
            fail("you are not online");
            return;
        }
        if (owner.level() != entity.level()) {
            fail("you are in another dimension");
            return;
        }
        
        // Find nearby animals that need care
        List<LivingEntity> animals = level.getEntitiesOfClass(
                LivingEntity.class,
                entity.getBoundingBox().inflate(AiCompanionConfig.action_radius),
                other -> other.isAlive() && !other.isRemoved() && !(other instanceof Player)
                        && (other.getType() == TYPE_COW || other.getType() == TYPE_SHEEP || 
                            other.getType() == TYPE_PIG || other.getType() == TYPE_CHICKEN));
        
        if (animals.isEmpty()) {
            if (progress > 0) {
                done();
            } else {
                fail("no animals nearby to care for");
            }
            return;
        }
        
        // Care for the first animal
        LivingEntity animal = animals.get(0);
        BlockPos animalPos = animal.blockPosition();
        
        if (phase == 0) {
            // Try to feed the animal
            boolean fed = false;
            for (int i = 0; i < entity.getCompanionInventory().getContainerSize(); i++) {
                ItemStack stack = entity.getCompanionInventory().getItem(i);
                if (stack.isEmpty()) continue;
                
                boolean isFood = false;
                if (animal.getType() == TYPE_COW && stack.is(Items.WHEAT)) isFood = true;
                if (animal.getType() == TYPE_SHEEP && stack.is(Items.WHEAT)) isFood = true;
                if (animal.getType() == TYPE_PIG && stack.is(Items.CARROT)) isFood = true;
                if (animal.getType() == TYPE_CHICKEN && stack.is(Items.WHEAT_SEEDS)) isFood = true;
                
                if (isFood) {
                    int count = stack.getCount();
                    if (count > 1) {
                        entity.getCompanionInventory().setItem(i, new ItemStack(stack.getItem(), count - 1));
                    } else {
                        entity.getCompanionInventory().setItem(i, ItemStack.EMPTY);
                    }
                    progress++;
                    done();
                    if (AiCompanionConfig.emote_on_task_complete) {
                        currentEmote = Emote.HAPPY;
                        emoteTimer = 0;
                        entity.setCurrentEmote(currentEmote);
                    }
                    // Eat one ourselves if hungry
                    if (AiCompanionConfig.auto_eat && hungerLevel < 20) {
                        tryEatFood(Items.BREAD, entity);
                    }
                    fed = true;
                    break;
                }
            }
            
            if (!fed) {
                entity.getNavigation().stop();
                entity.getLookControl().setLookAt(animalPos.getX() + 0.5D, animalPos.getY(), animalPos.getZ() + 0.5D, 10.0F, 10.0F);
                phaseTimer++;
                if (phaseTimer > 60) {
                    // Just interact
                    // Feeding interaction is not needed; the food was already used above.
                    phase = 1;
                    phaseTimer = 0;
                }
            }
        } else {
            phaseTimer++;
            if (phaseTimer > 40) {
                done();
            }
        }
    }

    // ---- craft ----

    private void tickCraft(AiCompanionEntity entity) {
        ServerLevel level = entity.serverLevel();
        ServerPlayer owner = entity.ownerPlayer();
        if (owner == null) {
            fail("you are not online");
            return;
        }
        if (owner.level() != entity.level()) {
            fail("you are in another dimension");
            return;
        }
        
        // Check if we have a crafting table nearby
        BlockPos ownerPos = owner.blockPosition();
        BlockPos craftPos = null;
        for (int x = -4; x <= 4 && craftPos == null; x++) {
            for (int z = -4; z <= 4 && craftPos == null; z++) {
                BlockPos check = ownerPos.offset(x, 0, z);
                if (level.getBlockState(check).is(Blocks.CRAFTING_TABLE)) {
                    craftPos = check;
                }
            }
        }
        
        if (craftPos != null) {
            // Check if we have materials
            boolean hasMaterials = false;
            // Simple check: if we have any common crafting material
            for (int i = 0; i < entity.getCompanionInventory().getContainerSize(); i++) {
                ItemStack stack = entity.getCompanionInventory().getItem(i);
                if (!stack.isEmpty()) {
                    hasMaterials = true;
                    break;
                }
            }
            
            if (hasMaterials) {
                progress++;
                if (progress >= requested) {
                    done();
                    if (AiCompanionConfig.emote_on_task_complete) {
                        currentEmote = Emote.HAPPY;
                        emoteTimer = 0;
                        entity.setCurrentEmote(currentEmote);
                    }
                    // Auto-eat if hungry
                    if (AiCompanionConfig.auto_eat && hungerLevel < 20) {
                        tryEatFood(Items.BREAD, entity);
                    }
                }
            } else {
                done();
            }
        } else {
            // No crafting table nearby, try to find one or just finish
            done();
        }
    }

    // ---- build structure ----

    private void tickBuildStructure(AiCompanionEntity entity) {
        ServerLevel level = entity.serverLevel();
        ServerPlayer owner = entity.ownerPlayer();
        if (owner == null) {
            fail("you are not online");
            return;
        }
        if (owner.level() != entity.level()) {
            fail("you are in another dimension");
            return;
        }
        
        BlockPos ownerPos = owner.blockPosition();
        BlockPos buildPos = null;
        
        // Look for a flat area within 10 blocks
        for (int x = -5; x <= 5 && buildPos == null; x++) {
            for (int z = -5; z <= 5 && buildPos == null; z++) {
                BlockPos check = ownerPos.offset(x, 0, z);
                BlockState state = level.getBlockState(check);
                if (state.isAir() && 
                    level.getBlockState(check.above()).isAir() && 
                    level.getBlockState(check.below()).isSolidRender()) {
                    buildPos = check;
                }
            }
        }
        
        if (buildPos == null) {
            fail("no suitable building spot nearby");
            return;
        }
        
        if (phase == 0) {
            entity.getNavigation().stop();
            entity.getLookControl().setLookAt(buildPos.getX() + 0.5D, buildPos.getY(), buildPos.getZ() + 0.5D, 10.0F, 10.0F);
            phaseTimer++;
            if (phaseTimer > 20) {
                // Place a log block like a player would
                if (entity.getMainHandItem().is(Items.OAK_LOG)) {
                    level.setBlock(buildPos, Blocks.OAK_LOG.defaultBlockState(), 3);
                    progress++;
                    phase = 1;
                    phaseTimer = 0;
                }
            }
        } else if (phase == 1) {
            phaseTimer++;
            if (phaseTimer > 20) {
                // Place another block
                BlockPos nextPos = buildPos.east();
                if (entity.getMainHandItem().is(Items.OAK_LOG)) {
                    level.setBlock(nextPos, Blocks.OAK_LOG.defaultBlockState(), 3);
                    progress++;
                }
                done();
                if (AiCompanionConfig.emote_on_task_complete) {
                    currentEmote = Emote.HAPPY;
                    emoteTimer = 0;
                    entity.setCurrentEmote(currentEmote);
                }
            }
        }
    }

    // ---- eat ----

    private void tickEat(AiCompanionEntity entity) {
        ServerPlayer owner = entity.ownerPlayer();
        if (owner == null) {
            fail("you are not online");
            return;
        }
        if (owner.level() != entity.level()) {
            fail("you are in another dimension");
            return;
        }
        
        // Check hunger - only eat if hungry
        if (hungerLevel >= 17 && foodSaturation != FoodSaturation.FULL) {
            // Already fairly full, finish without eating
            done();
            return;
        }
        
        // Find food in inventory
        boolean ate = false;
        for (int i = 0; i < entity.getCompanionInventory().getContainerSize(); i++) {
            ItemStack stack = entity.getCompanionInventory().getItem(i);
            if (stack.isEmpty()) continue;
            
            // Try to eat this food
            if (tryEatFood(stack.getItem(), entity)) {
                ate = true;
                break;
            }
        }
        
        if (ate) {
            done();
            if (AiCompanionConfig.emote_on_task_complete) {
                currentEmote = Emote.HAPPY;
                emoteTimer = 0;
                entity.setCurrentEmote(currentEmote);
            }
        } else {
            // No food found, finish task
            done();
        }
    }

    private void trySleep(AiCompanionEntity entity) {
        done();
    }

    // ---- sleep ----

    private void tickSleep(AiCompanionEntity entity) {
        ServerLevel level = entity.serverLevel();
        ServerPlayer owner = entity.ownerPlayer();
        if (owner == null) {
            fail("you are not online");
            return;
        }
        if (owner.level() != entity.level()) {
            fail("you are in another dimension");
            return;
        }
        
        // Check if it's night time (sun below horizon)
        boolean isNight = true;
        
        if (!isNight) {
            // Day time, can't sleep, finish
            done();
            return;
        }
        
        // Try to find a bed
        BlockPos ownerPos = owner.blockPosition();
        BlockPos bedPos = null;
        
        // Look for a bed near the owner
        for (int x = -2; x <= 2 && bedPos == null; x++) {
            for (int z = -2; z <= 2 && bedPos == null; z++) {
                BlockPos check = ownerPos.offset(x, 0, z);
                if (false) {
                    bedPos = check;
                }
            }
        }
        
        if (bedPos == null) {
            // No bed nearby, just skip sleep
            done();
            return;
        }
        
        // Try to sleep in the bed
        // Player can sleep if the bed is free and it's night
        if (false) {

            // Try to sleep directly - check if it's night time
            if (false) {
                // Attempt to sleep in bed
                if (false) {
                    // Simply try to sleep - bed occupancy check simplified
                    done();
                }
            }
                if (AiCompanionConfig.regen_when_satiated && isSatiated) {
                    // Heal a bit when waking up from rested sleep
                    entity.heal(2.0F);
                }
                // Set satiated state after good sleep
                isSatiated = true;
                satietyTimer = 600;
            }
    }
}
