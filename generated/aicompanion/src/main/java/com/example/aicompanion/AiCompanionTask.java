package com.example.aicompanion;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundSource;
import net.minecraft.tags.BlockTags;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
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
    enum Type { CHOP_TREE, MINE_BLOCK, AUTO_MINE, ATTACK, COLLECT, COME, GIVE, GO_HOME, GO_WAYPOINT }
    enum Status { RUNNING, DONE, FAILED }

    private static final double BLOCK_REACH_SQR = 4.3D * 4.3D;
    private static final double ITEM_REACH_SQR = 1.6D * 1.6D;
    private static final double OWNER_NEAR_SQR = 3.5D * 3.5D;
    private static final int MAX_TASK_AGE = 12000;

    private final Type type;
    private final String target;
    private final int requested;
    private int progress;
    private Status status = Status.RUNNING;
    private String failure = "";

    private final Block targetBlock;
    private final EntityType<?> targetType;
    private final Item targetItem;

    private BlockPos targetPos;
    private BlockPos homePos;
    private BlockPos waypointPos;
    private String waypointName = "";
    private LivingEntity attackTarget;
    private ItemEntity itemTarget;

    private int breakTicks;
    private int breakTimer;
    private int repathTimer;
    private int age;
    private int phase;
    private int phaseTimer;
    private int attackCooldown;
    private int retreatTimer;
    private boolean autonomous;
    // GIVE workflow: find a drop or gather from source blocks before handing over.
    private boolean acquireInitialized;
    private boolean dropsDone;
    private List<String> acquireBlocks;
    private int acquireIndex;
    private AiCompanionTask gatherTask;
    private String lastGatherFailure = "";
    private Item deliveredItem;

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

    static Block resolveBlock(String raw) {
        Identifier key = parseId(raw);
        if (key == null || !BuiltInRegistries.BLOCK.containsKey(key)) {
            return null;
        }
        Block block = BuiltInRegistries.BLOCK.getValue(key);
        return block == null || block == Blocks.AIR ? null : block;
    }

    static Item resolveItem(String raw) {
        Identifier key = parseId(raw);
        if (key == null || !BuiltInRegistries.ITEM.containsKey(key)) {
            return null;
        }
        Item item = BuiltInRegistries.ITEM.getValue(key);
        return item == null || item == Items.AIR ? null : item;
    }

    static EntityType<?> resolveEntityType(String raw) {
        Identifier key = parseId(raw);
        if (key == null || !BuiltInRegistries.ENTITY_TYPE.containsKey(key)) {
            return null;
        }
        return BuiltInRegistries.ENTITY_TYPE.getValue(key);
    }

    static AiCompanionTask chopTree(int count) {
        return new AiCompanionTask(Type.CHOP_TREE, "logs", count, null, null, null);
    }

    static AiCompanionTask mineBlock(String blockId, int count) {
        return new AiCompanionTask(Type.MINE_BLOCK, blockId == null ? "" : blockId.trim().toLowerCase(Locale.ROOT), count, resolveBlock(blockId), null, null);
    }

    /** Mines any natural block/ore nearby without needing a block id. */
    static AiCompanionTask autoMine(int count) {
        return new AiCompanionTask(Type.AUTO_MINE, "blocks", count, null, null, null);
    }

    /**
     * Returns the block ids (or "__chop__" for generic logs) that yield the
     * given item when mined/chopped. Empty when the item cannot be gathered
     * automatically from the world.
     */
    static List<String> sourceBlocksForItem(String raw) {
        Identifier id = parseId(raw);
        if (id == null) {
            return List.of();
        }
        String path = id.getPath();
        // Most resources (logs, wood, stone, dirt, crops, ...) drop themselves as a block.
        if (BuiltInRegistries.BLOCK.containsKey(id)) {
            Block block = BuiltInRegistries.BLOCK.getValue(id);
            if (block != null && block != Blocks.AIR) {
                List<String> results = new ArrayList<>();
                results.add(id.toString());
                // Bark blocks like oak_wood rarely generate naturally; chopping the matching log is an acceptable fallback.
                if (path.endsWith("_wood")) {
                    String logId = "minecraft:" + path.substring(0, path.length() - 5) + "_log";
                    if (BuiltInRegistries.BLOCK.containsKey(Identifier.tryParse(logId))) {
                        results.add(logId);
                    }
                }
                return results;
            }
        }
        List<String> out = new ArrayList<>();
        switch (path) {
            case "coal" -> {
                out.add("coal_ore");
                out.add("deepslate_coal_ore");
            }
            case "diamond" -> {
                out.add("diamond_ore");
                out.add("deepslate_diamond_ore");
            }
            case "emerald" -> {
                out.add("emerald_ore");
                out.add("deepslate_emerald_ore");
            }
            case "lapis_lazuli" -> {
                out.add("lapis_ore");
                out.add("deepslate_lapis_ore");
            }
            case "redstone" -> {
                out.add("redstone_ore");
                out.add("deepslate_redstone_ore");
            }
            case "raw_iron" -> {
                out.add("iron_ore");
                out.add("deepslate_iron_ore");
            }
            case "raw_gold" -> {
                out.add("gold_ore");
                out.add("deepslate_gold_ore");
            }
            case "raw_copper" -> {
                out.add("copper_ore");
                out.add("deepslate_copper_ore");
            }
            case "quartz" -> out.add("nether_quartz_ore");
            case "clay_ball" -> out.add("clay");
            case "flint" -> out.add("gravel");
            case "cobblestone" -> out.add("stone");
            case "glowstone_dust" -> out.add("glowstone");
            default -> {
                if (path.endsWith("_log") || path.endsWith("_wood") || path.endsWith("_stem") || path.endsWith("_hyphae")) {
                    out.add("__chop__");
                }
            }
        }
        return out;
    }

    /** Convenience: first known source block for the item, or null. */
    static String sourceBlockForItem(String raw) {
        List<String> blocks = sourceBlocksForItem(raw);
        return blocks.isEmpty() ? null : blocks.get(0);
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

    static AiCompanionTask goHome(BlockPos home) {
        AiCompanionTask task = new AiCompanionTask(Type.GO_HOME, "home", 1, null, null, null);
        task.homePos = home == null ? null : home.immutable();
        return task;
    }

    static AiCompanionTask goWaypoint(String name, BlockPos pos) {
        String clean = AiCompanionEntity.cleanWaypointName(name);
        AiCompanionTask task = new AiCompanionTask(Type.GO_WAYPOINT, clean.isEmpty() ? "waypoint" : clean, 1, null, null, null);
        task.waypointName = clean;
        task.waypointPos = pos == null ? null : pos.immutable();
        return task;
    }

    /** True when this task already handles fighting (so self-defence should not double-act). */
    boolean handlesCombat() {
        return this.type == Type.ATTACK;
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

    void setAutonomous(boolean autonomous) {
        this.autonomous = autonomous;
    }

    boolean isAutonomous() {
        return this.autonomous;
    }

    String failureMessage() {
        return failure.isEmpty() ? "I couldn't finish that." : failure;
    }

    String targetItemName() {
        Item shown = deliveredItem != null ? deliveredItem : targetItem;
        if (shown == null) {
            return target;
        }
        return new ItemStack(shown).getHoverName().getString();
    }

    String completionMessage() {
        if (status != Status.DONE) {
            return failureMessage();
        }
        return switch (type) {
            case CHOP_TREE -> "Chopped " + progress + " log" + (progress == 1 ? "" : "s") + ".";
            case MINE_BLOCK -> "Mined " + progress + " " + target.replace("minecraft:", "") + (progress == 1 ? "" : "s") + ".";
            case AUTO_MINE -> "Mined " + progress + " block" + (progress == 1 ? "" : "s") + ".";
            case ATTACK -> "Defeated " + progress + " " + target.replace("minecraft:", "") + (progress == 1 ? "" : "s") + ".";
            case COLLECT -> "Picked up dropped items.";
            case COME -> "I'm here.";
            case GIVE -> "Gave you " + progress + " " + targetItemName() + ".";
            case GO_HOME -> "I'm home.";
            case GO_WAYPOINT -> "I reached waypoint '" + waypointName + "'.";
        };
    }

    String describe() {
        return switch (type) {
            case CHOP_TREE -> "chopping logs (" + progress + "/" + requested + ")";
            case MINE_BLOCK -> "mining " + target.replace("minecraft:", "") + " (" + progress + "/" + requested + ")";
            case AUTO_MINE -> "auto-mining (" + progress + "/" + requested + ")";
            case ATTACK -> "fighting " + target.replace("minecraft:", "") + " (" + progress + "/" + requested + ")";
            case COLLECT -> "collecting dropped items";
            case COME -> "coming to you";
            case GIVE -> "getting " + targetItemName() + " for you (" + progress + "/" + requested + ")";
            case GO_HOME -> "walking home";
            case GO_WAYPOINT -> "walking to waypoint '" + waypointName + "'";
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
        age++;
        if (age > MAX_TASK_AGE) {
            fail("that task took too long, so I stopped.");
            return status;
        }
        switch (type) {
            case CHOP_TREE, MINE_BLOCK, AUTO_MINE -> tickBreakBlock(entity);
            case ATTACK -> tickAttack(entity);
            case COLLECT -> tickCollect(entity);
            case COME -> tickCome(entity);
            case GIVE -> tickGive(entity);
            case GO_HOME -> tickGoHome(entity);
            case GO_WAYPOINT -> tickGoWaypoint(entity);
        }
        return status;
    }

    /** Stops the task immediately (player used /ai stop, stay, despawn, ...). */
    void cleanup(AiCompanionEntity entity) {
        if (gatherTask != null) {
            gatherTask.cleanup(entity);
            gatherTask = null;
        }
        entity.getNavigation().stop();
        if (targetPos != null) {
            entity.clearBreakProgress(targetPos);
        }
        entity.cancelBowDraw();
        entity.returnMainHandToInventory();
    }

    // ------------------------------------------------------------------ blocks

    private boolean matchesTarget(BlockState state) {
        if (state.isAir()) {
            return false;
        }
        if (type == Type.CHOP_TREE) {
            return state.is(BlockTags.LOGS);
        }
        if (type == Type.AUTO_MINE) {
            return isAutoMineTarget(state);
        }
        return targetBlock != null && state.getBlock() == targetBlock;
    }

    private static boolean isAutoMineTarget(BlockState state) {
        if (state.isAir()) {
            return false;
        }
        if (state.is(BlockTags.ORES) || state.is(BlockTags.BASE_STONE_OVERWORLD) || state.is(BlockTags.BASE_STONE_NETHER)) {
            return true;
        }
        Identifier id = BuiltInRegistries.BLOCK.getKey(state.getBlock());
        if (id == null || !"minecraft".equals(id.getNamespace())) {
            return false;
        }
        String path = id.getPath();
        return path.equals("dirt") || path.equals("sand") || path.equals("red_sand")
                || path.equals("gravel") || path.equals("clay") || path.equals("deepslate")
                || path.equals("tuff") || path.equals("calcite") || path.equals("dripstone_block")
                || path.equals("netherrack") || path.equals("soul_sand") || path.equals("soul_soil")
                || path.equals("basalt") || path.equals("blackstone") || path.endsWith("_ore");
    }

    private String targetLabel() {
        if (type == Type.CHOP_TREE) {
            return "logs";
        }
        if (type == Type.AUTO_MINE) {
            return "mineable blocks";
        }
        return target.replace("minecraft:", "");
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
            // Do not dig the block directly under our own feet while auto-mining.
            if (type == Type.AUTO_MINE && pos.getX() == center.getX() && pos.getY() == center.getY() - 1 && pos.getZ() == center.getZ()) {
                continue;
            }
            double distSqr = eye.distanceToSqr(Vec3.atCenterOf(pos));
            if (distSqr > radiusSqr) {
                continue;
            }
            // Prefer close blocks and lower logs, so trees do not stay floating.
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
                    fail("no " + targetLabel() + " found within " + AiCompanionConfig.action_radius + " blocks");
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
        // Like a player, the companion must be close enough and able to see the block it mines.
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
                fail("I couldn't reach the " + targetLabel() + ".");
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
        // Walk over the dropped items before moving on, including after the last block.
        phase = 1;
        phaseTimer = 0;
        repathTimer = 0;
        itemTarget = null;
    }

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
                    // Inventory full (or nothing could be taken): do not spin on this drop.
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
        // No drop nearby: give fresh drops a few ticks to appear, then continue.
        if (phaseTimer > 10) {
            finishCollectPhase(entity);
        }
    }

    /** Ends the drop-collection phase; returns true when the whole task finished. */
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

    // ------------------------------------------------------------------ attack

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
            entity.equipBestWeapon();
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
        // Low health: back away for a few seconds (auto-eat may heal), then resume or give up.
        if (entity.getHealth() <= entity.getMaxHealth() * 0.3F) {
            if (repathTimer <= 0) {
                repathTimer = 15;
                double rx = entity.getX() - attackTarget.getX();
                double rz = entity.getZ() - attackTarget.getZ();
                double dist = Math.sqrt(rx * rx + rz * rz);
                if (dist < 0.1D) {
                    rx = 1.0D;
                    rz = 0.0D;
                    dist = 1.0D;
                }
                entity.getNavigation().moveTo(entity.getX() + rx / dist * 6.0D, entity.getY(), entity.getZ() + rz / dist * 6.0D, 1.15D);
            } else {
                repathTimer--;
            }
            retreatTimer++;
            if (retreatTimer > 100) {
                fail("I got too hurt to keep fighting the " + target.replace("minecraft:", "") + ".");
            }
            return;
        }
        retreatTimer = 0;
        if (distSqr <= 2.7D * 2.7D && Math.abs(entity.getY() - attackTarget.getY()) <= 2.0D) {
            entity.cancelBowDraw();
            entity.getNavigation().stop();
            entity.equipBestWeapon();
            entity.getLookControl().setLookAt(attackTarget, 30.0F, 30.0F);
            if (attackCooldown > 0) {
                attackCooldown--;
                return;
            }
            entity.swing(InteractionHand.MAIN_HAND, SwingAnimation.DEFAULT, true);
            boolean hit = entity.doHurtTarget(level, attackTarget);
            attackCooldown = hit ? 20 : 10;
            return;
        }
        // Ranged combat: use a bow from a safe distance when arrows are available.
        if (entity.canUseBow() && entity.tickRangedAttack(level, attackTarget)) {
            repathTimer = 0;
            return;
        }
        entity.cancelBowDraw();
        entity.getLookControl().setLookAt(attackTarget, 30.0F, 30.0F);
        if (repathTimer <= 0) {
            repathTimer = 10;
            entity.getNavigation().moveTo(attackTarget, 1.25D);
        } else {
            repathTimer--;
        }
        phaseTimer++;
        if (phaseTimer > 400) {
            fail("I couldn't catch up with the " + target.replace("minecraft:", "") + ".");
        }
    }

    // ----------------------------------------------------------------- collect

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
            int added = entity.absorbItem(itemTarget);
            itemTarget = null;
            if (added <= 0) {
                fail("my inventory is full.");
                return;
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

    // -------------------------------------------------------------------- come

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
        if (repathTimer <= 0) {
            repathTimer = 15;
            entity.walkToward(owner, 1.15D);
            entity.getLookControl().setLookAt(owner, 20.0F, 20.0F);
        } else {
            repathTimer--;
        }
        phaseTimer++;
        if (phaseTimer > 2400) {
            if (entity.distanceToSqr(owner) <= 6.0D * 6.0D) {
                done();
            } else {
                fail("I couldn't reach you.");
            }
        }
    }

    // ----------------------------------------------------------------- go home

    private void tickGoHome(AiCompanionEntity entity) {
        if (homePos == null) {
            fail("I don't have a home set.");
            return;
        }
        double dx = homePos.getX() + 0.5D - entity.getX();
        double dz = homePos.getZ() + 0.5D - entity.getZ();
        double dy = homePos.getY() - entity.getY();
        if (dx * dx + dz * dz <= 9.0D && Math.abs(dy) <= 3.0D) {
            entity.getNavigation().stop();
            done();
            return;
        }
        if (repathTimer <= 0) {
            repathTimer = 20;
            entity.walkTowardPosition(homePos.getX() + 0.5D, homePos.getY(), homePos.getZ() + 0.5D, 1.1D);
        } else {
            repathTimer--;
        }
        phaseTimer++;
        if (phaseTimer > 6000) {
            fail("I couldn't find a path home.");
        }
    }

    // -------------------------------------------------------------- waypoint

    private void tickGoWaypoint(AiCompanionEntity entity) {
        if (waypointPos == null) {
            fail("I don't know that waypoint.");
            return;
        }
        double dx = waypointPos.getX() + 0.5D - entity.getX();
        double dz = waypointPos.getZ() + 0.5D - entity.getZ();
        double dy = waypointPos.getY() - entity.getY();
        if (dx * dx + dz * dz <= 2.5D * 2.5D && Math.abs(dy) <= 3.0D) {
            entity.getNavigation().stop();
            done();
            return;
        }
        if (repathTimer <= 0) {
            repathTimer = 20;
            entity.walkTowardPosition(waypointPos.getX() + 0.5D, waypointPos.getY(), waypointPos.getZ() + 0.5D, 1.15D);
        } else {
            repathTimer--;
        }
        phaseTimer++;
        if (phaseTimer > 8000) {
            fail("I couldn't find a path to waypoint '" + waypointName + "'.");
        }
    }

    // -------------------------------------------------------------------- give

    /**
     * Give workflow: first make sure the companion actually has the requested
     * resource (pick up a matching dropped stack, or mine/chop its source
     * block), then walk to the owner and hand it over. Accepts full Minecraft
     * ids such as "minecraft:oak_wood" as well as short names like "oak_log".
     */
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
        if (phase == 0) {
            if (!tickGiveAcquire(entity)) {
                return;
            }
            phase = 1;
            phaseTimer = 0;
            repathTimer = 0;
            itemTarget = null;
        }
        double distSqr = entity.distanceToSqr(owner);
        if (distSqr > OWNER_NEAR_SQR) {
            if (repathTimer <= 0) {
                repathTimer = 15;
                entity.walkToward(owner, 1.15D);
            } else {
                repathTimer--;
            }
            phaseTimer++;
            if (phaseTimer > 2400) {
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
            if (!isWantedItem(stack)) {
                continue;
            }
            int take = Math.min(remaining, stack.getCount());
            ItemStack handStack = stack.split(take);
            entity.getCompanionInventory().setItem(i, stack);
            if (deliveredItem == null) {
                deliveredItem = handStack.getItem();
            }
            // Inventory.add() consumes what fits and leaves any remainder in handStack,
            // even when it returns true for a partial insert, so always check the stack.
            int before = handStack.getCount();
            owner.addItem(handStack);
            int moved = before - handStack.getCount();
            if (!handStack.isEmpty()) {
                ItemStack leftover = entity.getCompanionInventory().addItem(handStack);
                if (!leftover.isEmpty()) {
                    entity.spawnAtLocation(entity.serverLevel(), leftover);
                }
            }
            given += moved;
            remaining -= moved;
            if (moved <= 0) {
                break; // owner's inventory is full
            }
        }
        progress = given;
        if (given <= 0) {
            if (countWantedItems(entity) > 0) {
                fail("your inventory is full, so I couldn't hand over the " + targetItemName() + ".");
            } else {
                fail("I don't have any " + targetItemName() + ".");
            }
        } else {
            done();
        }
    }

    /**
     * Phase 0 of GIVE: gather up to {@code requested} of the target item.
     * Returns true once the companion is ready to walk over and hand it over.
     */
    /**
     * For bark blocks like oak_wood the matching log (oak_log) is accepted as a
     * fallback, because plain wood blocks do not generate as trees.
     */
    private Item fallbackLogItem() {
        if (targetItem == null) {
            return null;
        }
        Identifier id = BuiltInRegistries.ITEM.getKey(targetItem);
        if (id == null || !"minecraft".equals(id.getNamespace()) || !id.getPath().endsWith("_wood")) {
            return null;
        }
        String logId = "minecraft:" + id.getPath().substring(0, id.getPath().length() - 5) + "_log";
        return resolveItem(logId);
    }

    private boolean isWantedItem(ItemStack stack) {
        if (stack == null || stack.isEmpty() || targetItem == null) {
            return false;
        }
        if (stack.getItem() == targetItem) {
            return true;
        }
        Item fallback = fallbackLogItem();
        return fallback != null && stack.getItem() == fallback;
    }

    private int countWantedItems(AiCompanionEntity entity) {
        int total = 0;
        for (int i = 0; i < entity.getCompanionInventory().getContainerSize(); i++) {
            ItemStack stack = entity.getCompanionInventory().getItem(i);
            if (isWantedItem(stack)) {
                total += stack.getCount();
            }
        }
        return total;
    }

    private boolean tickGiveAcquire(AiCompanionEntity entity) {
        int have = countWantedItems(entity);
        if (have >= requested) {
            return true;
        }
        // 1. Grab matching dropped items lying around nearby.
        if (!dropsDone) {
            if (itemTarget != null && (!itemTarget.isAlive() || itemTarget.isRemoved() || itemTarget.getItem().isEmpty()
                    || !isWantedItem(itemTarget.getItem()))) {
                itemTarget = null;
            }
            if (itemTarget == null) {
                itemTarget = entity.findNearestItem(AiCompanionConfig.action_radius, targetItem, fallbackLogItem());
                repathTimer = 0;
                phaseTimer = 0;
            }
            if (itemTarget != null) {
                if (entity.distanceToSqr(itemTarget) <= ITEM_REACH_SQR) {
                    entity.getNavigation().stop();
                    int added = entity.absorbItem(itemTarget);
                    itemTarget = null;
                    repathTimer = 0;
                    phaseTimer = 0;
                    if (added <= 0) {
                        dropsDone = true;
                    }
                    return false; // re-evaluate next tick
                }
                if (repathTimer <= 0) {
                    repathTimer = 12;
                    entity.getNavigation().moveTo(itemTarget, 1.1D);
                } else {
                    repathTimer--;
                }
                phaseTimer++;
                if (phaseTimer > 240) {
                    itemTarget = null;
                    dropsDone = true;
                }
                return false;
            }
            dropsDone = true;
        }
        // 2. Mine/chop the block that drops the requested item.
        if (!acquireInitialized) {
            acquireInitialized = true;
            acquireBlocks = sourceBlocksForItem(target);
            acquireIndex = 0;
        }
        if (acquireBlocks == null) {
            acquireBlocks = List.of();
        }
        if (acquireIndex >= acquireBlocks.size() && gatherTask == null) {
            if (have > 0) {
                return true;
            }
            if (!lastGatherFailure.isEmpty()) {
                fail(lastGatherFailure);
            } else {
                fail("I couldn't find any " + target.replace("minecraft:", "") + " nearby to give you.");
            }
            return false;
        }
        if (gatherTask == null) {
            String source = acquireBlocks.get(acquireIndex++);
            int needed = Math.max(1, requested - have);
            gatherTask = "__chop__".equals(source)
                    ? AiCompanionTask.chopTree(needed)
                    : AiCompanionTask.mineBlock(source, needed);
            if (gatherTask.isFinished()) {
                lastGatherFailure = gatherTask.failureMessage();
                gatherTask = null;
                return false;
            }
        }
        AiCompanionTask.Status subStatus = gatherTask.tick(entity);
        if (subStatus == AiCompanionTask.Status.RUNNING) {
            return false;
        }
        if (subStatus == AiCompanionTask.Status.FAILED) {
            lastGatherFailure = gatherTask.failureMessage();
        }
        gatherTask.cleanup(entity);
        gatherTask = null;
        // Loop around next tick: it will re-check inventory, drops and remaining sources.
        return false;
    }
}
