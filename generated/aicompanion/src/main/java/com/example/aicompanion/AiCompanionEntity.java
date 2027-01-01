package com.example.aicompanion;

import com.mojang.serialization.Codec;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.UUID;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.level.TicketType;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.world.Containers;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.PathfinderMob;
import net.minecraft.world.entity.monster.Enemy;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.entity.ai.attributes.AttributeSupplier;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.ai.goal.FloatGoal;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.ChunkPos;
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
    /** Non-persistent chunk ticket that keeps the companion's area loaded without teleporting it. */
    public static final TicketType COMPANION_CHUNK_TICKET =
            new TicketType(TicketType.NO_TIMEOUT, TicketType.FLAG_LOADING | TicketType.FLAG_SIMULATION);
    private static final int COMPANION_CHUNK_RADIUS = 2;
    private ServerLevel ticketLevel;
    private ChunkPos ticketChunk;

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
    private String profession = "wanderer"; // see AiCompanionMode
    private String professionItem = "oak_log"; // target resource for quartermaster mode
    private int followRepath;
    // Extra memory/dialogue
    private String lastRequest = "";
    private String lastReply = "";
    private String ownerName = "";
    private int interactionCount = 0;
    private final List<String> notes = new ArrayList<>();
    // Autonomy / player-like idle timers
    private int autonomyCooldown = 0;
    private int scanCooldown = 0;
    private int wanderCooldown = 60;
    private int wanderTicks = 0;
    private int lookCooldown = 40;
    // Idle chatter / observations
    private int chatterTimer = 240;
    private String lastChatter = "";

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
    public void resetMemory() {
        this.lastRequest = "";
        this.lastReply = "";
        this.rememberedTarget = "";
        this.hasMemory = false;
        this.memoryTimeout = 0;
        this.notes.clear();
    }
    public String getLastReply() { return this.lastReply; }
    public void addNote(String note) {
        if (note == null) return;
        String clean = note.trim();
        if (clean.isEmpty()) return;
        if (clean.length() > 200) clean = clean.substring(0, 200);
        this.notes.add(clean);
        while (this.notes.size() > 20) {
            this.notes.remove(0);
        }
        this.hasMemory = true;
    }
    public List<String> getNotes() { return List.copyOf(this.notes); }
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
    public String getProfession() { return this.getMode().id(); }

    // ------------------------------------------------------------- modes

    public AiCompanionMode getMode() {
        AiCompanionMode parsed = AiCompanionMode.parse(this.profession);
        return parsed == null ? AiCompanionMode.WANDERER : parsed;
    }

    public void setMode(AiCompanionMode mode) {
        AiCompanionMode effective = mode == null ? AiCompanionMode.WANDERER : mode;
        this.profession = effective.id();
        this.autonomyCooldown = 0;
        this.scanCooldown = 0;
        this.wanderTicks = 0;
        this.getNavigation().stop();
    }

    public String getModeItem() {
        return this.professionItem == null || this.professionItem.isBlank() ? "oak_log" : this.professionItem;
    }

    public void setModeItem(String item) {
        if (item != null && !item.isBlank()) {
            this.professionItem = item.trim().toLowerCase(Locale.ROOT);
        }
    }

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

    /** Finds the nearest dropped stack of a specific item within radius (second item optional). */
    public ItemEntity findNearestItem(double radius, Item wanted, Item alternative) {
        if (wanted == null) {
            return null;
        }
        List<ItemEntity> items = this.level().getEntitiesOfClass(
                ItemEntity.class,
                this.getBoundingBox().inflate(radius),
                item -> item.isAlive() && !item.isRemoved()
                        && (item.getItem().is(wanted) || (alternative != null && item.getItem().is(alternative))));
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

    public LivingEntity findNearestHostile(double radius) {
        List<LivingEntity> mobs = this.level().getEntitiesOfClass(
                LivingEntity.class,
                this.getBoundingBox().inflate(radius),
                entity -> entity != this
                        && entity.isAlive()
                        && !entity.isRemoved()
                        && entity instanceof Enemy
                        && !(entity instanceof Player)
                        && entity.level() == this.level());
        LivingEntity best = null;
        double bestDist = Double.MAX_VALUE;
        double radiusSqr = radius * radius;
        for (LivingEntity mob : mobs) {
            double dist = this.distanceToSqr(mob);
            if (dist <= radiusSqr && dist < bestDist) {
                bestDist = dist;
                best = mob;
            }
        }
        return best;
    }

    public void enqueueAutonomousTask(AiCompanionTask task) {
        if (task != null) {
            task.setAutonomous(true);
            this.taskQueue.addLast(task);
        }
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

    /**
     * Walks toward a player using normal pathfinding. When the target is far
     * away the companion aims for an intermediate point in the right direction
     * (with chunks kept loaded by its chunk ticket) instead of teleporting.
     */
    public void walkToward(ServerPlayer target, double speed) {
        double dx = target.getX() - this.getX();
        double dz = target.getZ() - this.getZ();
        double dist = Math.sqrt(dx * dx + dz * dz);
        if (dist > 24.0D) {
            double step = Math.min(12.0D, dist - 8.0D);
            this.getNavigation().moveTo(this.getX() + dx / dist * step, target.getY(), this.getZ() + dz / dist * step, speed);
        } else {
            this.getNavigation().moveTo(target, speed);
        }
    }

    /** Keeps a non-persistent chunk ticket centred on the companion so it stays loaded while walking/staying. */
    private void updateChunkTicket(ServerLevel level) {
        ChunkPos current = this.chunkPosition();
        if (this.ticketLevel == level && current.equals(this.ticketChunk)) {
            return;
        }
        releaseChunkTicket();
        level.getChunkSource().addTicketWithRadius(COMPANION_CHUNK_TICKET, current, COMPANION_CHUNK_RADIUS);
        this.ticketLevel = level;
        this.ticketChunk = current;
    }

    private void releaseChunkTicket() {
        if (this.ticketLevel != null && this.ticketChunk != null) {
            this.ticketLevel.getChunkSource().removeTicketWithRadius(COMPANION_CHUNK_TICKET, this.ticketChunk, COMPANION_CHUNK_RADIUS);
        }
        this.ticketLevel = null;
        this.ticketChunk = null;
    }

    @Override
    public void remove(RemovalReason reason) {
        releaseChunkTicket();
        super.remove(reason);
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
        AiCompanionRegistry.queueRespawn(this);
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
                    + " | mode: " + this.getMode().id()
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
        this.updateChunkTicket(serverLevel);
        if (this.autonomyCooldown > 0) this.autonomyCooldown--;
        if (this.scanCooldown > 0) this.scanCooldown--;
        if (this.wanderCooldown > 0) this.wanderCooldown--;
        if (this.lookCooldown > 0) this.lookCooldown--;
        if (this.chatterTimer > 0) this.chatterTimer--;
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
        boolean defending = false;
        LivingEntity attacker = this.getLastHurtByMob();
        if (attacker != null && attacker.isAlive() && !(attacker instanceof Player) && attacker.level() == this.level()) {
            defending = true;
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
                boolean notify = !this.activeTask.isAutonomous()
                        || (status == AiCompanionTask.Status.DONE && this.activeTask.type() == AiCompanionTask.Type.GIVE);
                this.activeTask.cleanup(this);
                this.activeTask = null;
                this.followRepath = 10;
                this.autonomyCooldown = Math.max(this.autonomyCooldown, status == AiCompanionTask.Status.DONE ? 20 : 160);
                if (notify) {
                    this.notifyOwner(message);
                }
            }
        } else if (!defending) {
            if (!this.tickAutonomy(serverLevel)) {
                this.tickIdle(serverLevel);
            }
        }
        if (this.activeTask == null && !defending && this.chatterTimer <= 0) {
            this.chatterTimer = 600 + this.random.nextInt(1200);
            if (AiCompanionConfig.enabled && AiCompanionConfig.chatter) {
                this.tickChatter(serverLevel);
            }
        }
    }

    private static final String[] CHATTER_QUIPS = {
            "Nice day for an adventure.",
            "I wonder what's over that hill.",
            "These mobs never learn.",
            "I could really go for some bread right now.",
            "Don't mind me, just keeping watch.",
            "If you need anything, just ask.",
            "We should explore further out sometime.",
            "That cloud looks like a creeper.",
            "My feet hurt from all this walking.",
            "I saw a cave back there. Might be worth a look.",
            "You know, I think I'm getting better at this survival thing.",
            "I'm not staring at you, I'm just... standing here.",
            "A good day to chop some wood, if you ask me.",
            "I keep hearing skeletons in the distance.",
            "Do you ever wonder who built all these ruins?",
            "I'll keep an eye out for trouble.",
            "Maybe we should build a proper base someday.",
            "I think that's the longest we've gone without something trying to eat us.",
            "Hm. I forgot what I was going to say.",
            "You can always ask me to fetch something, you know."
    };

    private static String prettifyId(String path) {
        return path == null ? "something" : path.replace('_', ' ');
    }

    /** Idle chatter: random small talk plus observations about the surroundings. */
    private void tickChatter(ServerLevel level) {
        ServerPlayer owner = this.ownerPlayer();
        if (owner == null || owner.level() != level) {
            return;
        }
        if (this.distanceToSqr(owner) > 48.0D * 48.0D) {
            return;
        }
        List<String> lines = new ArrayList<>();
        String ownerName = owner.getName().getString();

        LivingEntity hostile = this.findNearestHostile(12.0D);
        if (hostile != null) {
            Identifier key = BuiltInRegistries.ENTITY_TYPE.getKey(hostile.getType());
            String mob = key == null ? "mob" : prettifyId(key.getPath());
            lines.add(this.getMode() == AiCompanionMode.GUARD
                    ? "There's a " + mob + " over there. I'm on it."
                    : "I spot a " + mob + " nearby - stay sharp, " + ownerName + ".");
        }
        ItemEntity drop = this.findNearestItem(8.0D);
        if (drop != null) {
            lines.add("Hey, there's some " + drop.getItem().getHoverName().getString() + " on the ground.");
        }
        String ore = this.findNearbyOre(level, 5);
        if (ore != null) {
            lines.add("I think there's " + ore + " nearby.");
        }
        long dayTime = level.getOverworldClockTime() % 24000L;
        if (dayTime >= 13000L && dayTime < 23000L) {
            lines.add(this.random.nextBoolean() ? "It's getting dark. Keep your torch close." : "Nighttime already? Keep an eye out for monsters.");
        } else if (dayTime < 4000L) {
            lines.add("Morning! Fresh start.");
        }
        if (level.isThundering()) {
            lines.add("Thunder... we should find shelter.");
        } else if (level.isRaining()) {
            lines.add("It's raining. At least the crops are happy.");
        }
        if (owner.getHealth() < owner.getMaxHealth() * 0.5F) {
            lines.add("You're hurt, " + ownerName + ". Be careful!");
        }
        switch (this.getMode()) {
            case MINER -> lines.add(this.random.nextBoolean() ? "These rocks won't mine themselves." : "I've got my eye on some ore.");
            case LUMBERJACK -> lines.add("Plenty of trees around here.");
            case GUARD -> lines.add("All quiet... for now.");
            case QUARTERMASTER -> lines.add("Still keeping an eye out for " + this.getModeItem().replace("minecraft:", "").replace('_', ' ') + ".");
            case SCOUT -> lines.add("I'll scout around a bit.");
            case FARMER -> lines.add("I'll tidy up anything lying around.");
            default -> {
            }
        }
        List<String> notes = this.getNotes();
        if (!notes.isEmpty() && this.random.nextFloat() < 0.35F) {
            lines.add("I still remember: " + notes.get(this.random.nextInt(notes.size())));
        }
        for (String quip : CHATTER_QUIPS) {
            lines.add(quip);
        }
        if (lines.isEmpty()) {
            return;
        }
        String choice = lines.get(this.random.nextInt(lines.size()));
        if (choice.equals(this.lastChatter) && lines.size() > 1) {
            choice = lines.get((lines.indexOf(choice) + 1) % lines.size());
        }
        this.lastChatter = choice;
        this.notifyOwner(choice);
    }

    /** Scans a small cube for ore blocks; returns a readable ore name or null. */
    private String findNearbyOre(ServerLevel level, int radius) {
        BlockPos center = this.blockPosition();
        for (BlockPos pos : BlockPos.betweenClosed(
                center.offset(-radius, -radius, -radius),
                center.offset(radius, radius, radius))) {
            BlockState state = level.getBlockState(pos);
            if (state.is(net.minecraft.tags.BlockTags.ORES)) {
                Identifier key = BuiltInRegistries.BLOCK.getKey(state.getBlock());
                if (key != null) {
                    return prettifyId(key.getPath());
                }
            }
        }
        return null;
    }

    /** Runs the current occupation automatically while no manual/queued task exists. */
    private boolean tickAutonomy(ServerLevel level) {
        if (this.autonomyCooldown > 0) {
            return false;
        }
        AiCompanionMode mode = this.getMode();
        switch (mode) {
            case MINER -> {
                this.enqueueAutonomousTask(AiCompanionTask.autoMine(4));
                return true;
            }
            case LUMBERJACK -> {
                this.enqueueAutonomousTask(AiCompanionTask.chopTree(4));
                return true;
            }
            case GUARD -> {
                if (this.scanCooldown > 0) {
                    return false;
                }
                this.scanCooldown = 10;
                LivingEntity hostile = this.findNearestHostile(AiCompanionConfig.action_radius);
                if (hostile == null) {
                    return false;
                }
                Identifier id = BuiltInRegistries.ENTITY_TYPE.getKey(hostile.getType());
                if (id == null) {
                    return false;
                }
                this.enqueueAutonomousTask(AiCompanionTask.attack(id.toString(), 1));
                return true;
            }
            case FARMER -> {
                if (this.findNearestItem(AiCompanionConfig.action_radius) != null) {
                    this.enqueueAutonomousTask(AiCompanionTask.collect(AiCompanionConfig.action_radius));
                    return true;
                }
                return false;
            }
            case SCOUT -> {
                if (this.findNearestItem(AiCompanionConfig.action_radius) != null) {
                    this.enqueueAutonomousTask(AiCompanionTask.collect(AiCompanionConfig.action_radius));
                    return true;
                }
                return false;
            }
            case QUARTERMASTER -> {
                String item = this.getModeItem();
                if (AiCompanionTask.resolveItem(item) == null) {
                    return false;
                }
                // give() now gathers the resource itself (drops or source block) before handing it over.
                this.enqueueAutonomousTask(AiCompanionTask.give(item, 1));
                return true;
            }
            default -> {
                return false;
            }
        }
    }

    /**
     * Player-like idle behavior: follow at a comfortable distance, take short
     * independent strolls, and look around at random instead of staring at the
     * owner. Chunks stay loaded via the companion's chunk ticket.
     */
    private void tickIdle(ServerLevel level) {
        ServerPlayer owner = this.ownerPlayer();
        boolean ownerHere = owner != null && owner.level() == level;
        if (this.staying || !ownerHere) {
            this.wanderTicks = 0;
            if (this.getNavigation().isInProgress()) {
                this.getNavigation().stop();
            }
            this.tickLookAround();
            return;
        }
        double distSqr = this.distanceToSqr(owner);
        if (this.wanderTicks > 0) {
            this.wanderTicks--;
            if (distSqr > 144.0D) {
                this.wanderTicks = 0;
                this.getNavigation().stop();
            } else if (this.wanderTicks == 0 || !this.getNavigation().isInProgress()) {
                this.wanderTicks = 0;
                this.getNavigation().stop();
                this.followRepath = 10;
            }
            this.tickLookAround();
            return;
        }
        if (distSqr <= OWNER_FOLLOW_START_SQR) {
            if (this.getNavigation().isInProgress()) {
                this.getNavigation().stop();
            }
            AiCompanionMode mode = this.getMode();
            if (this.wanderCooldown <= 0) {
                float chance = mode == AiCompanionMode.SCOUT ? 0.85F : 0.4F;
                if (this.random.nextFloat() < chance) {
                    double angle = this.random.nextDouble() * Math.PI * 2.0D;
                    double radius = mode == AiCompanionMode.SCOUT
                            ? 6.0D + this.random.nextDouble() * 8.0D
                            : 2.0D + this.random.nextDouble() * 4.0D;
                    double tx = this.getX() + Math.cos(angle) * radius;
                    double tz = this.getZ() + Math.sin(angle) * radius;
                    if (this.getNavigation().moveTo(tx, this.getY(), tz, 0.95D)) {
                        this.wanderTicks = 50 + this.random.nextInt(50);
                    }
                }
                this.wanderCooldown = mode == AiCompanionMode.SCOUT
                        ? 50 + this.random.nextInt(60)
                        : 120 + this.random.nextInt(120);
            }
            this.tickLookAround();
            return;
        }
        if (this.followRepath <= 0) {
            this.followRepath = 20 + this.random.nextInt(10);
            this.walkToward(owner, 1.05D + this.random.nextDouble() * 0.1D);
        } else {
            this.followRepath--;
        }
        this.tickLookAround();
    }

    /** Natural random glance in a nearby direction; never targets the owner. */
    private void tickLookAround() {
        if (this.lookCooldown > 0) {
            return;
        }
        this.lookCooldown = 60 + this.random.nextInt(90);
        double dx = (this.random.nextDouble() - 0.5D) * 14.0D;
        double dz = (this.random.nextDouble() - 0.5D) * 14.0D;
        double dy = (this.random.nextDouble() - 0.4D) * 5.0D;
        this.getLookControl().setLookAt(this.getX() + dx, this.getEyeY() + dy, this.getZ() + dz, 20.0F, 20.0F);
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
    // Job profession / mode
    output.putString("Profession", this.getMode().id());
    output.putString("ProfessionItem", this.getModeItem());
    ValueOutput.TypedOutputList<String> notesOut = output.list("Notes", Codec.STRING);
    for (String note : this.notes) {
        notesOut.add(note);
    }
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
        // Load persistent memory independently of owner UUID validity.
        // HasMemory is stored as a boolean; getBooleanOr reads the real NBT type.
        this.hasMemory = input.getBooleanOr("HasMemory", false);
        this.rememberedTarget = input.getStringOr("RememberedTarget", "");
        if (!this.rememberedTarget.isEmpty()) {
            this.hasMemory = true;
        } else {
            this.hasMemory = false;
        }
        this.memoryTimeout = input.getIntOr("MemoryTimeout", 0);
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
        // Load profession / mode (validate old saves)
        AiCompanionMode loadedMode = AiCompanionMode.parse(input.getStringOr("Profession", "wanderer"));
        this.profession = (loadedMode == null ? AiCompanionMode.WANDERER : loadedMode).id();
        this.professionItem = input.getStringOr("ProfessionItem", "oak_log");
        this.notes.clear();
        for (String note : input.listOrEmpty("Notes", Codec.STRING)) {
            if (note != null && !note.isBlank()) {
                this.addNote(note);
            }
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
