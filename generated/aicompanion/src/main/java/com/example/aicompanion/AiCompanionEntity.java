package com.example.aicompanion;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.Containers;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.PathfinderMob;
import net.minecraft.world.entity.ai.attributes.AttributeSupplier;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.ai.goal.FloatGoal;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.phys.Vec3;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;

/**
 * The AI companion: a humanoid PathfinderMob with a 27-slot inventory, an
 * owner, a follow/stay mode and a tick-driven task queue. It has no built-in
 * AI goals besides floating, so its movement is fully controlled by the task
 * engine and the AI's tool calls.
 */
public class AiCompanionEntity extends PathfinderMob {
    public static final int INVENTORY_SIZE = 27;
    private static final double OWNER_FOLLOW_START_SQR = 4.0D * 4.0D;
    private static final double OWNER_TELEPORT_SQR = 40.0D * 40.0D;

    private final SimpleContainer inventory = new SimpleContainer(INVENTORY_SIZE);
    private final Deque<AiCompanionTask> taskQueue = new ArrayDeque<>();
    private AiCompanionTask activeTask;
    private UUID ownerUuid;
    private boolean staying;
    // Persistent memory system
    private String rememberedTarget = ""; // Player requests like "find diamonds"
    private int memoryTimeout = 0; // Timeout counter
    private boolean hasMemory = false; // Memory active flag
    private String personality = "neutral"; // friendly, sarcastic, cautious, adventurous, quiet, professional
    // Job profession
    // Home base management
    private int homeX = 0;
    private int homeY = 0;
    private int homeZ = 0; // Home coordinates
    private String profession = "wanderer"; // miner, lumberjack, farmer, guard, scout, quartermaster, wanderer
    private int followRepath;
    // Extra memory/dialogue
    private String lastRequest = "";
    private String lastReply = "";
    private String ownerName = "";
    private int interactionCount = 0;

    public AiCompanionEntity(EntityType<? extends PathfinderMob> entityType, Level level) {
        super(entityType, level);
    }

    public static AttributeSupplier.Builder createAttributes() {
        return PathfinderMob.createMobAttributes()
                .add(Attributes.MAX_HEALTH, 20.0D)
                .add(Attributes.MOVEMENT_SPEED, 0.3D)
                .add(Attributes.ATTACK_DAMAGE, 2.0D)
                .add(Attributes.FOLLOW_RANGE, 48.0D);
    }

    @Override
    protected void registerGoals() {
        this.goalSelector.addGoal(0, new FloatGoal(this));
    }

    @Override
    public boolean removeWhenFarAway(double distanceToClosestPlayer) {
        return false;
    }

    // ------------------------------------------------------------- ownership

    public void setOwner(ServerPlayer player) {
        this.ownerUuid = player.getUUID();
        this.ownerName = player.getName().getString();
        this.staying = false;
        this.followRepath = 0;
        this.setCustomName(Component.literal(AiCompanionConfig.companion_name));
        this.setCustomNameVisible(true);
        this.setPersistenceRequired();
    }

    public UUID getOwnerUuid() {
        return this.ownerUuid;
    }

    public ServerPlayer ownerPlayer() {
        if (this.ownerUuid == null) {
            return null;
        }
        MinecraftServer server = this.level().getServer();
        return server == null ? null : server.getPlayerList().getPlayer(this.ownerUuid);
    }

    public String displayName() {
        Component custom = this.getCustomName();
        return custom != null ? custom.getString() : AiCompanionConfig.companion_name;
    }

    public void notifyOwner(String message) {
        if (message == null || message.isBlank()) {
            return;
        }
        ServerPlayer owner = this.ownerPlayer();
        if (owner != null) {
            owner.sendSystemMessage(Component.literal(this.displayName() + ": " + message));
        }
    }

    // ------------------------------------------------------------- memory/dialogue

    public void rememberInteraction(String request, String reply) {
        if (request != null && !request.isBlank()) {
            this.lastRequest = request.trim();
            this.rememberedTarget = this.lastRequest;
            this.hasMemory = true;
            this.memoryTimeout = 20 * 60 * 5; // 5 minutes
        }
        if (reply != null && !reply.isBlank()) {
            this.lastReply = reply.trim();
        }
        this.interactionCount++;
    }

    public String getLastRequest() { return this.lastRequest; }
    public String getLastReply() { return this.lastReply; }
    public String getOwnerName() { return this.ownerName == null ? "" : this.ownerName; }
    public void setOwnerName(String name) { if (name != null && !name.isBlank()) this.ownerName = name.trim(); }

    public void setHome(BlockPos pos) {
        if (pos == null) return;
        this.homeX = pos.getX();
        this.homeY = pos.getY();
        this.homeZ = pos.getZ();
    }
    public BlockPos getHomePos() { return new BlockPos(this.homeX, this.homeY, this.homeZ); }
    public boolean hasHome() { return !(this.homeX == 0 && this.homeY == 0 && this.homeZ == 0); }
    public int getInteractionCount() { return this.interactionCount; }
    public String getPersonality() { return this.personality; }
    public String getProfession() { return this.profession; }

    // ------------------------------------------------------------- inventory

    public SimpleContainer getCompanionInventory() {
        return this.inventory;
    }

    /**
     * Moves the best tool for the given block from the inventory into the main
     * hand so it is visible and takes durability damage like a player's tool.
     */
    public void equipBestToolFor(BlockState state) {
        this.returnMainHandToInventory();
        int bestSlot = -1;
        double bestScore = 1.0D;
        for (int slot = 0; slot < this.inventory.getContainerSize(); slot++) {
            ItemStack stack = this.inventory.getItem(slot);
            if (stack.isEmpty()) {
                continue;
            }
            float speed = stack.getDestroySpeed(state);
            double score = speed;
            if (speed > 1.0F && stack.isCorrectToolForDrops(state)) {
                score += 1000.0D;
            }
            if (score > bestScore) {
                bestScore = score;
                bestSlot = slot;
            }
        }
        if (bestSlot >= 0) {
            ItemStack chosen = this.inventory.getItem(bestSlot);
            this.inventory.setItem(bestSlot, ItemStack.EMPTY);
            this.setItemSlot(EquipmentSlot.MAINHAND, chosen);
        }
    }

    public void returnMainHandToInventory() {
        ItemStack hand = this.getItemBySlot(EquipmentSlot.MAINHAND);
        if (hand.isEmpty()) {
            return;
        }
        this.setItemSlot(EquipmentSlot.MAINHAND, ItemStack.EMPTY);
        ItemStack remainder = this.inventory.addItem(hand);
        if (!remainder.isEmpty() && this.level() instanceof ServerLevel serverLevel) {
            this.spawnAtLocation(serverLevel, remainder);
        }
    }

    public void clearBreakProgress(BlockPos pos) {
        if (this.level() instanceof ServerLevel serverLevel) {
            serverLevel.destroyBlockProgress(this.getId(), pos, -1);
        }
    }

    /** Absorbs one dropped item stack into the inventory; returns how many items were taken. */
    public int absorbItem(ItemEntity itemEntity) {
        if (itemEntity == null || itemEntity.isRemoved()) {
            return 0;
        }
        ItemStack stack = itemEntity.getItem();
        if (stack.isEmpty()) {
            itemEntity.discard();
            return 0;
        }
        int before = stack.getCount();
        ItemStack remainder = this.inventory.addItem(stack);
        int added = before - remainder.getCount();
        if (added <= 0) {
            return 0;
        }
        if (remainder.isEmpty()) {
            itemEntity.discard();
        } else {
            itemEntity.setItem(remainder);
        }
        if (this.level() instanceof ServerLevel serverLevel) {
            serverLevel.playSound(null, this.getX(), this.getY(), this.getZ(), SoundEvents.ITEM_PICKUP, SoundSource.PLAYERS, 0.2F, 1.0F);
        }
        return added;
    }

    public ItemEntity findNearestItem(double radius) {
        List<ItemEntity> items = this.level().getEntitiesOfClass(
                ItemEntity.class,
                this.getBoundingBox().inflate(radius),
                item -> item.isAlive() && !item.isRemoved() && !item.getItem().isEmpty());
        ItemEntity best = null;
        double bestDist = Double.MAX_VALUE;
        double radiusSqr = radius * radius;
        for (ItemEntity item : items) {
            double dist = this.distanceToSqr(item);
            if (dist <= radiusSqr && dist < bestDist) {
                bestDist = dist;
                best = item;
            }
        }
        return best;
    }

    // ----------------------------------------------------------------- tasks

    /** Tries to eat one food item from inventory when hurt. Returns true if ate. */
    public boolean tryEatFood() {
        if (this.getHealth() >= this.getMaxHealth() - 0.5F) return false;
        for (int slot = 0; slot < this.inventory.getContainerSize(); slot++) {
            ItemStack stack = this.inventory.getItem(slot);
            if (stack.isEmpty()) continue;
            float heal = foodHealAmount(stack);
            if (heal <= 0.0F) continue;
            stack.shrink(1);
            if (stack.isEmpty()) this.inventory.setItem(slot, ItemStack.EMPTY);
            this.heal(heal);
            this.level().playSound(null, this.blockPosition(), SoundEvents.GENERIC_EAT.value(), SoundSource.NEUTRAL, 0.7F, 1.0F);
            return true;
        }
        return false;
    }

    private static float foodHealAmount(ItemStack stack) {
        net.minecraft.resources.Identifier key = net.minecraft.core.registries.BuiltInRegistries.ITEM.getKey(stack.getItem());
        if (key == null) return 0.0F;
        String name = key.getPath();
        if (name.contains("golden_apple") || name.contains("enchanted_golden_apple")) return 8.0F;
        if (name.contains("cooked_beef") || name.contains("steak") || name.contains("cooked_porkchop") || name.contains("pumpkin_pie")) return 8.0F;
        if (name.contains("cooked_mutton") || name.contains("cooked_salmon") || name.contains("cooked_chicken")) return 6.0F;
        if (name.contains("bread") || name.contains("baked_potato") || name.contains("cooked_cod") || name.contains("cooked_rabbit")) return 5.0F;
        if (name.contains("apple") || name.contains("carrot") || name.contains("beetroot")) return 3.0F;
        if (name.contains("cookie") || name.contains("melon") || name.contains("sweet_berries") || name.contains("glow_berries")) return 2.0F;
        if (name.contains("dried_kelp") || name.contains("potato")) return 1.0F;
        if (name.contains("rotten_flesh")) return 2.0F; // desperate
        return 0.0F;
    }

    /** Equips the strongest melee weapon from inventory (sword/axe/trident/etc) if better than current. */
    public void equipBestWeapon() {
        int bestSlot = -1;
        double bestDamage = 1.0D; // bare hands baseline
        ItemStack current = this.getMainHandItem();
        if (!current.isEmpty()) {
            bestDamage = getAttackDamage(current);
        }
        for (int slot = 0; slot < this.inventory.getContainerSize(); slot++) {
            ItemStack stack = this.inventory.getItem(slot);
            if (stack.isEmpty()) continue;
            double dmg = getAttackDamage(stack);
            if (dmg > bestDamage + 0.01D) {
                bestDamage = dmg;
                bestSlot = slot;
            }
        }
        if (bestSlot < 0) return;
        ItemStack selected = this.inventory.removeItem(bestSlot, 1);
        if (selected.isEmpty()) return;
        if (!current.isEmpty()) {
            ItemStack leftover = this.inventory.addItem(current);
            if (!leftover.isEmpty() && this.level() instanceof ServerLevel serverLevel) {
                this.spawnAtLocation(serverLevel, leftover);
            }
        }
        this.setItemSlot(EquipmentSlot.MAINHAND, selected);
    }

    private static double getAttackDamage(ItemStack stack) {
        net.minecraft.resources.Identifier key = net.minecraft.core.registries.BuiltInRegistries.ITEM.getKey(stack.getItem());
        if (key == null) return 1.0D;
        String name = key.getPath();
        double base = 1.0D;
        if (name.contains("netherite_sword")) base = 8.0D;
        else if (name.contains("diamond_sword")) base = 7.0D;
        else if (name.contains("iron_sword")) base = 6.0D;
        else if (name.contains("stone_sword")) base = 5.0D;
        else if (name.contains("golden_sword") || name.contains("wooden_sword")) base = 4.0D;
        else if (name.contains("netherite_axe")) base = 10.0D;
        else if (name.contains("diamond_axe")) base = 9.0D;
        else if (name.contains("iron_axe")) base = 9.0D;
        else if (name.contains("stone_axe")) base = 9.0D;
        else if (name.contains("trident")) base = 9.0D;
        else if (name.contains("mace")) base = 6.0D;
        else if (name.endsWith("_axe")) base = 7.0D;
        else if (name.endsWith("_sword")) base = 4.0D;
        return base;
    }

    public void enqueueTask(AiCompanionTask task) {
        if (task != null) {
            this.taskQueue.addLast(task);
        }
    }

    public AiCompanionTask getActiveTask() {
        return this.activeTask;
    }

    public int getQueuedTaskCount() {
        return this.taskQueue.size();
    }

    /** Cancels the active task and clears the queue; returns how many tasks were dropped. */
    public int clearTasks() {
        int count = this.taskQueue.size() + (this.activeTask == null ? 0 : 1);
        if (this.activeTask != null) {
            this.activeTask.cleanup(this);
            this.activeTask = null;
        }
        this.taskQueue.clear();
        this.getNavigation().stop();
        return count;
    }

    public boolean isStaying() {
        return this.staying;
    }

    public void setStaying(boolean staying) {
        this.staying = staying;
        this.followRepath = 0;
        if (staying) {
            this.getNavigation().stop();
        }
    }

    public ServerLevel serverLevel() {
        return (ServerLevel) this.level();
    }

    /** Teleports next to the player when the companion is very far away, like a pet. */
    public boolean teleportNear(ServerPlayer player) {
        if (!(this.level() instanceof ServerLevel serverLevel) || player.level() != serverLevel) {
            return false;
        }
        BlockPos base = player.blockPosition();
        int[][] offsets = {
                {1, 0}, {-1, 0}, {0, 1}, {0, -1},
                {1, 1}, {-1, 1}, {1, -1}, {-1, -1},
                {2, 0}, {-2, 0}, {0, 2}, {0, -2}
        };
        for (int[] offset : offsets) {
            BlockPos pos = base.offset(offset[0], 0, offset[1]);
            if (isFreeSpot(serverLevel, pos)
                    && this.teleportTo(serverLevel, pos.getX() + 0.5D, pos.getY(), pos.getZ() + 0.5D, Set.of(), player.getYRot(), 0.0F, true)) {
                this.getNavigation().stop();
                return true;
            }
        }
        boolean ok = this.teleportTo(serverLevel, player.getX(), player.getY(), player.getZ(), Set.of(), player.getYRot(), 0.0F, true);
        if (ok) {
            this.getNavigation().stop();
        }
        return ok;
    }

    private static boolean isFreeSpot(ServerLevel level, BlockPos pos) {
        return level.getBlockState(pos).isAir()
                && level.getBlockState(pos.above()).isAir()
                && level.getBlockState(pos.below()).isSolidRender();
    }

    @Override
    public void die(DamageSource source) {
        // Drop everything the companion carried so nothing is lost when it dies.
        this.clearTasks();
        this.returnMainHandToInventory();
        if (this.level() instanceof ServerLevel serverLevel) {
            Containers.dropContents(serverLevel, this.blockPosition(), this.inventory);
            this.inventory.clearContent();
        }
        super.die(source);
    }

    @Override
    public net.minecraft.world.InteractionResult mobInteract(net.minecraft.world.entity.player.Player player, net.minecraft.world.InteractionHand hand) {
        if (this.level().isClientSide()) {
            return net.minecraft.world.InteractionResult.SUCCESS;
        }
        if (player instanceof ServerPlayer serverPlayer && serverPlayer.getUUID().equals(this.ownerUuid)) {
            // Show inventory/status on right-click by owner
            StringBuilder items = new StringBuilder();
            int nonEmpty = 0;
            for (int slot = 0; slot < this.inventory.getContainerSize(); slot++) {
                ItemStack stack = this.inventory.getItem(slot);
                if (stack.isEmpty()) continue;
                nonEmpty++;
                if (items.length() > 0) items.append(", ");
                net.minecraft.resources.Identifier key = net.minecraft.core.registries.BuiltInRegistries.ITEM.getKey(stack.getItem());
                items.append(key == null ? "unknown" : key.toString()).append(" x").append(stack.getCount());
                if (items.length() > 300) { items.append(", ..."); break; }
            }
            serverPlayer.sendSystemMessage(Component.literal(this.displayName()
                    + " | HP " + Math.round(this.getHealth()) + "/" + Math.round(this.getMaxHealth())
                    + " | " + (this.staying ? "staying" : "following")
                    + " | task: " + (this.activeTask != null ? this.activeTask.describe() : "none")
                    + " | inventory: " + (nonEmpty == 0 ? "empty" : items.toString())));
            return net.minecraft.world.InteractionResult.CONSUME;
        }
        return super.mobInteract(player, hand);
    }

    @Override
    public void tick() {
        super.tick();
        if (this.level().isClientSide()) {
            return;
        }
        if (!(this.level() instanceof ServerLevel serverLevel)) {
            return;
        }
        // Passive pickup: absorb nearby dropped items so inventory actually collects loot
        if (this.tickCount % 10 == 0) {
            ItemEntity nearby = this.findNearestItem(3.5D);
            if (nearby != null) {
                this.absorbItem(nearby);
            }
        }
        // Auto-eat when hurt (player-like)
        if (this.tickCount % 40 == 0 && this.getHealth() < this.getMaxHealth() - 2.0F) {
            this.tryEatFood();
        }
        // Self-defense: if hurt recently by a mob, fight back (player-like reaction)
        net.minecraft.world.entity.LivingEntity attacker = this.getLastHurtByMob();
        if (attacker != null && attacker.isAlive() && !(attacker instanceof net.minecraft.world.entity.player.Player) && attacker.level() == this.level()) {
            this.getLookControl().setLookAt(attacker, 30.0F, 30.0F);
            // Move toward attacker gradually, not instant teleport
            double d = this.distanceToSqr(attacker);
            if (d > 4.0D) {
                this.getNavigation().moveTo(attacker, 1.0D);
            } else {
                this.swing(net.minecraft.world.InteractionHand.MAIN_HAND, net.minecraft.world.item.component.SwingAnimation.DEFAULT, true);
                this.doHurtTarget(serverLevel, attacker);
            }
        }
        if (this.activeTask == null && !this.taskQueue.isEmpty()) {
            this.activeTask = this.taskQueue.pollFirst();
            this.followRepath = 0;
        }
        if (this.activeTask != null) {
            AiCompanionTask.Status status = this.activeTask.tick(this);
            if (status != AiCompanionTask.Status.RUNNING) {
                String message = status == AiCompanionTask.Status.DONE ? this.activeTask.completionMessage() : this.activeTask.failureMessage();
                this.activeTask.cleanup(this);
                this.activeTask = null;
                this.followRepath = 10;
                this.notifyOwner(message);
            }
        } else {
            // Smooth idle: gentle look-around, no instant teleport
            this.tickIdle(serverLevel);
        }
    }

    private void tickIdle(ServerLevel level) {
        ServerPlayer owner = this.ownerPlayer();
        if (owner == null || owner.level() != level || this.staying) {
            if (this.getNavigation().isInProgress()) {
                this.getNavigation().stop();
            }
            return;
        }
        double distSqr = this.distanceToSqr(owner);
        if (distSqr > OWNER_TELEPORT_SQR) {
            this.teleportNear(owner);
            return;
        }
        if (distSqr <= OWNER_FOLLOW_START_SQR) {
            if (this.getNavigation().isInProgress()) {
                this.getNavigation().stop();
            }
            // Occasionally look at the owner when close by, like a attentive player
            this.tickLookAtOwner(owner);
            return;
        }
        if (this.followRepath <= 0) {
            this.followRepath = 20 + this.random.nextInt(10);
            this.getNavigation().moveTo(owner, 1.05D + this.random.nextDouble() * 0.1D);
            // Occasionally look at the owner while following, like a player keeping an eye
            if (this.random.nextFloat() < 0.3F) {
                this.getLookControl().setLookAt(owner, 20.0F, 20.0F);
            }
        } else {
            this.followRepath--;
        }
    }

    /** Make the companion glance at the owner periodically, like a real player. */
    private void tickLookAtOwner(ServerPlayer owner) {
        // Random chance to turn toward the owner when standing close
        if (this.random.nextFloat() < 0.2F) {
            this.getLookControl().setLookAt(owner, 30.0F, 30.0F);
        }
    }

    // ------------------------------------------------------------------- save

    @Override
    public void addAdditionalSaveData(ValueOutput output) {
        super.addAdditionalSaveData(output);
        if (this.ownerUuid != null) {
            output.putString("Owner", this.ownerUuid.toString());
        }
        output.putBoolean("Staying", this.staying);
    // Persistent memory save
    output.putString("RememberedTarget", this.rememberedTarget);
    output.putInt("MemoryTimeout", this.memoryTimeout);
    output.putBoolean("HasMemory", this.hasMemory);
    // Extra memory/dialogue
    output.putString("LastRequest", this.lastRequest);
    output.putString("LastReply", this.lastReply);
    output.putString("OwnerName", this.ownerName);
    output.putInt("InteractionCount", this.interactionCount);
    // Personality profile
    output.putString("Personality", this.personality);
    // Job profession
    output.putString("Profession", this.profession);
    // Home base coordinates
    output.putInt("HomeX", this.homeX);
    output.putInt("HomeY", this.homeY);
    output.putInt("HomeZ", this.homeZ);
    this.inventory.storeAsItemList(output.list("Inventory", ItemStack.CODEC));
    }

    @Override
    public void readAdditionalSaveData(ValueInput input) {
        super.readAdditionalSaveData(input);
        this.ownerUuid = null;
        Optional<String> owner = input.getString("Owner");
        if (owner.isPresent()) {
            try {
                this.ownerUuid = UUID.fromString(owner.get());
            } catch (IllegalArgumentException ignored) {
                this.ownerUuid = null;
            }
        }
        // Load persistent memory independently of owner UUID validity
        // Read HasMemory first to determine if memory was previously active
        Optional<String> hasMemoryOpt = input.getString("HasMemory");
        if (hasMemoryOpt.isPresent()) {
            this.hasMemory = Boolean.parseBoolean(hasMemoryOpt.get());
            // If HasMemory was saved as true, then load RememberedTarget and MemoryTimeout
            if (this.hasMemory) {
                Optional<String> rememberedTargetOpt = input.getString("RememberedTarget");
                if (rememberedTargetOpt.isPresent()) {
                    this.rememberedTarget = rememberedTargetOpt.get();
                    // Only keep memory active if RememberedTarget has non-empty content
                    if (this.rememberedTarget.isEmpty()) {
                        this.hasMemory = false;
                    }
                } else {
                    this.rememberedTarget = "";
                    this.hasMemory = false;
                }
                this.memoryTimeout = input.getIntOr("MemoryTimeout", 0);
            } else {
                // HasMemory was explicitly false - clear memory state
                this.rememberedTarget = "";
                this.memoryTimeout = 0;
            }
        } else {
            // No HasMemory field (old save format) - treat as inactive memory
            // But still try to load RememberedTarget for backward compatibility
            // Only activate memory if RememberedTarget has non-empty content
            Optional<String> rememberedTargetOpt = input.getString("RememberedTarget");
            if (rememberedTargetOpt.isPresent() && !rememberedTargetOpt.get().isEmpty()) {
                // Old save had RememberedTarget with content - treat as active memory
                this.hasMemory = true;
                this.rememberedTarget = rememberedTargetOpt.get();
            } else {
                this.hasMemory = false;
                this.rememberedTarget = "";
            }
            this.memoryTimeout = 0;
        }
        // Load extra memory/dialogue
        Optional<String> lastRequestOpt = input.getString("LastRequest");
        if (lastRequestOpt.isPresent()) this.lastRequest = lastRequestOpt.get();
        Optional<String> lastReplyOpt = input.getString("LastReply");
        if (lastReplyOpt.isPresent()) this.lastReply = lastReplyOpt.get();
        Optional<String> ownerNameOpt = input.getString("OwnerName");
        if (ownerNameOpt.isPresent()) this.ownerName = ownerNameOpt.get();
        this.interactionCount = input.getIntOr("InteractionCount", 0);
        // Load personality
        Optional<String> personalityOpt = input.getString("Personality");
        if (personalityOpt.isPresent()) {
            this.personality = personalityOpt.get();
        }
        // Load profession
        Optional<String> professionOpt = input.getString("Profession");
        if (professionOpt.isPresent()) {
            this.profession = professionOpt.get();
        }
        // Load home coordinates
        this.homeX = input.getIntOr("HomeX", 0);
        this.homeY = input.getIntOr("HomeY", 0);
        this.homeZ = input.getIntOr("HomeZ", 0);
        this.staying = input.getBooleanOr("Staying", false);
        this.inventory.fromItemList(input.listOrEmpty("Inventory", ItemStack.CODEC));
        // A task cannot resume after a reload, so put any equipped tool back into the inventory.
        if (this.level() instanceof ServerLevel) {
            this.returnMainHandToInventory();
        }
    }
}
