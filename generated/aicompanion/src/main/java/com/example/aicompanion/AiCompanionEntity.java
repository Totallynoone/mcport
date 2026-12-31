package com.example.aicompanion;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.util.Mth;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.Containers;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.PathfinderMob;
import net.minecraft.world.entity.ai.attributes.AttributeSupplier;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.ai.sensing.Sensing;
import net.minecraft.world.entity.ai.goal.FloatGoal;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.ai.navigation.PathNavigation;
import net.minecraft.world.level.pathfinder.PathType;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.Items;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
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
    private int followRepath;
    private int idleWanderTicks;
    private int idleWanderCooldown;

    // Emote system
    private AiCompanionTask.Emote currentEmote = AiCompanionTask.Emote.NONE;
    private int emoteTimer;

    // Random chat system - 25+ variations
    private static final String[] RANDOM_CHAT_LINES = {
        "Did you know cats can make over 100 different sounds?",
        "The first toy ever was a simple stick.",
        "I love watching the sunrise over the mountains.",
        "Sometimes I just want to wander off and explore.",
        "That block looks funny when the light hits it just right.",
        "Have you ever tried fishing with a carrot on a stick?",
        "The best way to find diamonds is to branch mine at Y level -58.",
        "I'm still figuring out how to use my new axe properly.",
        "This food restoration is exactly what I needed.",
        "Do you think the villagers ever get tired of trading?",
        "I tried to climb that mountain yesterday. Never again.",
        "The sound of rain on the roof is surprisingly cozy.",
        "I'm trying to learn how to swim, but it's tricky.",
        "My favorite part of the day is when the sky turns orange.",
        "I wonder what's inside that deep dark cave.",
        "Having you around makes even mining feel fun.",
        "I tried to tame a wolf today, but it didn't work out.",
        "The northern lights are supposed to be visible tonight.",
        "I'm overencumbered. Do you want some of my items?",
        "This sword has seen some serious battles.",
        "I've been walking for hours without finding anything.",
        "Be careful around lava - it looks beautiful but is dangerous.",
        "I'm trying to set up a farm, but the rabbits keep escaping.",
        "Does anyone else talk to their companions, or is it just me?",
        "The best base I ever built was on a small island.",
        "I'm saving up to buy a shield with better protection."
    };
    private int randomChatCounter = 0;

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
    public void tick() {
        super.tick();
        if (this.level().isClientSide()) {
            return;
        }
        if (!(this.level() instanceof ServerLevel serverLevel)) {
            return;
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
                // Reset emote after task completion
                this.currentEmote = AiCompanionTask.Emote.NONE;
                this.emoteTimer = 0;
            }
        } else {
            this.tickIdle(serverLevel);
        }
        // Random chat - say something every ~400 ticks (20 seconds at 20 tps)
        this.randomChatCounter++;
        if (this.randomChatCounter >= 400) {
            this.randomChatCounter = 0;
            int index = this.getRandom().nextInt(RANDOM_CHAT_LINES.length);
            String line = RANDOM_CHAT_LINES[index];
            this.notifyOwner(line);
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
        // Follow when the owner is more than 12 blocks away.
        if (distSqr > OWNER_FOLLOW_START_SQR * 9.0D) {
            this.idleWanderTicks = 0;
            if (this.followRepath <= 0) {
                this.followRepath = 20 + this.random.nextInt(10);
                this.getNavigation().moveTo(owner, 1.05D + this.random.nextDouble() * 0.1D);
                if (this.random.nextFloat() < 0.3F) {
                    this.tickLookAtOwner(owner);
                }
            } else {
                this.followRepath--;
            }
            return;
        }
        // Near the owner: walk to a random spot instead of standing on top of the owner.
        if (this.idleWanderTicks > 0) {
            this.idleWanderTicks--;
            if (this.idleWanderTicks == 0) {
                this.getNavigation().stop();
                this.idleWanderCooldown = 100 + this.random.nextInt(160);
            }
            return;
        }
        if (this.idleWanderCooldown > 0) {
            this.idleWanderCooldown--;
            if (this.getNavigation().isInProgress()) {
                this.getNavigation().stop();
            }
            if (this.random.nextFloat() < 0.05F) {
                this.tickLookAtOwner(owner);
            }
            return;
        }
        this.pickIdleWanderSpot(owner);
    }

    /** Picks a free spot within 8 blocks of the owner and walks there. */
    private void pickIdleWanderSpot(ServerPlayer owner) {
        ServerLevel level = this.serverLevel();
        BlockPos center = owner.blockPosition();
        int radius = Math.min(8, Math.max(2, AiCompanionConfig.action_radius / 2));
        for (int attempt = 0; attempt < 10; attempt++) {
            int dx = this.random.nextInt(radius * 2 + 1) - radius;
            int dz = this.random.nextInt(radius * 2 + 1) - radius;
            if (dx * dx + dz * dz < 4 || dx * dx + dz * dz > radius * radius) {
                continue;
            }
            BlockPos ground = findGroundNear(level, center.offset(dx, 0, dz));
            if (ground != null) {
                this.idleWanderTicks = 80 + this.random.nextInt(80);
                if (this.getNavigation().moveTo(ground.getX() + 0.5D, ground.getY(), ground.getZ() + 0.5D, 1.0D)) {
                    this.tickLookAtOwner(owner);
                    return;
                }
            }
        }
        this.idleWanderCooldown = 60 + this.random.nextInt(80);
    }

    private static BlockPos findGroundNear(ServerLevel level, BlockPos pos) {
        for (int dy = 2; dy >= -3; dy--) {
            BlockPos feet = pos.offset(0, dy, 0);
            if (level.getBlockState(feet).isAir()
                    && level.getBlockState(feet.above()).isAir()
                    && level.getBlockState(feet.below()).isSolidRender()) {
                return feet.immutable();
            }
        }
        return null;
    }

    /** Make the companion glance at the owner periodically, like a real player. */
    private void tickLookAtOwner(ServerPlayer owner) {
        // Random chance to turn toward the owner when standing close
        if (this.random.nextFloat() < 0.2F) {
            this.getLookControl().setLookAt(owner, 30.0F, 30.0F);
        }
    }

    // Emote getter for the task system
    public AiCompanionTask.Emote getCurrentEmote() {
        return this.currentEmote;
    }

    public void setCurrentEmote(AiCompanionTask.Emote emote) {
        this.currentEmote = emote;
        this.emoteTimer = 0;
    }

    /** Keeps the hunger values of a running task without changing vanilla entity data. */
    public void setFoodStats(int hunger, float saturation) {
        // The optional hunger system is tracked inside AiCompanionTask. Nothing to store here.
    }

    // ------------------------------------------------------------- save

    @Override
    public void addAdditionalSaveData(ValueOutput output) {
        super.addAdditionalSaveData(output);
        if (this.ownerUuid != null) {
            output.putString("Owner", this.ownerUuid.toString());
        }
        output.putBoolean("Staying", this.staying);
        this.inventory.storeAsItemList(output.list("Inventory", ItemStack.CODEC));
        // Save emote state
        output.putString("Emote", this.currentEmote.name());
        output.putInt("EmoteTimer", this.emoteTimer);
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
        this.staying = input.getBooleanOr("Staying", false);
        this.inventory.fromItemList(input.listOrEmpty("Inventory", ItemStack.CODEC));
        // Restore emote state
        Optional<String> emote = input.getString("Emote");
        if (emote.isPresent()) {
            try {
                this.currentEmote = AiCompanionTask.Emote.valueOf(emote.get());
            } catch (IllegalArgumentException ignored) {
                this.currentEmote = AiCompanionTask.Emote.NONE;
            }
        }
        int emoteTimer = input.getIntOr("EmoteTimer", 0);
        this.emoteTimer = emoteTimer;
        // A task cannot resume after a reload, so put any equipped tool back into the inventory.
        if (this.level() instanceof ServerLevel) {
            this.returnMainHandToInventory();
        }
    }
}
