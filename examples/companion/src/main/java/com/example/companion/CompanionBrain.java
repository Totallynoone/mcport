package com.example.companion;

import com.example.companion.CompanionRequest.Type;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.BlockTags;
import net.minecraft.util.Mth;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.monster.Monster;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.component.SwingAnimation;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.phys.Vec3;
import org.jetbrains.annotations.Nullable;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.function.Predicate;

/**
 * Task state machine for {@link CompanionEntity}. All methods run on the
 * server thread. Keep it simple: one task at a time, one target block at a time.
 */
public class CompanionBrain {
    public enum Task {
        WANDER, FOLLOW, STAY, COME, GATHER, DELIVER, EXPLORE, GUARD, DANCE
    }

    private static final int[][] AROUND = {
            {1, 0}, {-1, 0}, {0, 1}, {0, -1},
            {1, 1}, {1, -1}, {-1, 1}, {-1, -1}
    };

    private final CompanionEntity mob;
    private Task task = Task.WANDER;

    // Gather state
    private String category = "";
    private String display = "";
    private int targetCount;
    private int collected;
    private boolean giveAll;
    @Nullable private Predicate<BlockState> predicate;
    @Nullable private BlockPos target;
    private int breakTicks;
    private int scanCooldown;
    private int scanRadius = 16;

    // Movement state
    private int approachTicks;
    private int wanderDelay;
    private int comeTicks;
    private int deliverTicks;
    private int exploreTicks = 0;
    private int danceTicks;
    private int guardCooldown;
    @Nullable private LivingEntity guardTarget;
    private int guardTicks;

    // Stuck detection
    private double lastX;
    private double lastY;
    private double lastZ;
    private int stuckChecks;

    public CompanionBrain(CompanionEntity mob) {
        this.mob = mob;
    }

    public Task getTask() {
        return this.task;
    }

    public String taskName() {
        return this.task.name().toLowerCase(Locale.ROOT);
    }

    public String getDisplay() {
        return this.display;
    }

    public int getCollected() {
        return this.collected;
    }

    // ---- Entry points ----

    public void tick(ServerLevel level) {
        if (this.mob.isPassenger()) {
            return;
        }
        switch (this.task) {
            case WANDER -> tickWander(level);
            case FOLLOW -> tickFollow(level);
            case STAY -> tickStay(level);
            case COME -> tickCome(level);
            case GATHER -> tickGather(level);
            case DELIVER -> tickDeliver(level);
            case EXPLORE -> tickExplore(level);
            case GUARD -> tickGuard(level);
            case DANCE -> tickDance(level);
        }
        checkStuck(level);
    }

    public void handleRequest(ServerLevel level, CompanionRequest request) {
        switch (request.type()) {
            case WOOD -> {
                startGather("wood", "wood", state -> state.is(BlockTags.LOGS), 6, 18);
                this.mob.speak(level, "ack_wood");
            }
            case STONE -> {
                startGather("stone", "stone", state -> state.is(BlockTags.BASE_STONE_OVERWORLD), 8, 16);
                this.mob.speak(level, "ack_stone");
            }
            case ORE -> {
                startGather("ore", "ore", state -> state.is(BlockTags.ORES), 4, 20);
                this.mob.speak(level, "ack_ore");
            }
            case FOOD -> {
                startGather("food", "food", state -> state.is(BlockTags.CROPS), 6, 18);
                this.mob.speak(level, "ack_food");
            }
            case MINE -> {
                Block block = resolveBlock(request.word());
                if (block == null) {
                    this.mob.speak(level, "dont_understand");
                    return;
                }
                String name = block.getName().getString();
                startGather("mine", name, state -> state.is(block), 6, 16);
                this.mob.speak(level, "ack_mine", name.toLowerCase(Locale.ROOT));
            }
            case GIVE -> {
                if (this.mob.backpackIsEmpty()) {
                    this.mob.speak(level, "empty_hands");
                    return;
                }
                this.giveAll = true;
                this.task = Task.DELIVER;
                this.deliverTicks = 0;
                stopNav();
                this.mob.speak(level, "ack_give");
            }
            case COME -> {
                this.task = Task.COME;
                this.comeTicks = 0;
                this.mob.speak(level, "ack_come");
            }
            case FOLLOW -> {
                this.task = Task.FOLLOW;
                this.wanderDelay = 40;
                this.mob.speak(level, "follow_yes");
            }
            case STAY -> {
                this.task = Task.STAY;
                stopNav();
                this.mob.speak(level, "stay_here");
            }
            case WAIT -> {
                this.task = Task.STAY;
                stopNav();
                this.mob.speak(level, "wait_here");
            }
            case WANDER -> {
                clearGather();
                this.task = Task.WANDER;
                this.wanderDelay = 10;
                this.mob.speak(level, "wander_yes");
            }
            case EXPLORE -> {
                clearGather();
                this.task = Task.EXPLORE;
                this.exploreTicks = 0;
                this.wanderDelay = 0;
                this.mob.speak(level, "explore_start");
            }
            case GUARD -> {
                clearGather();
                this.task = Task.GUARD;
                this.guardCooldown = 0;
                this.guardTarget = null;
                this.guardTicks = 0;
                this.wanderDelay = 30;
                this.mob.speak(level, "ack_guard");
            }
            case STOP -> {
                clearGather();
                this.giveAll = false;
                this.task = Task.WANDER;
                this.wanderDelay = 20;
                stopNav();
                this.mob.speak(level, "ack_stop");
            }
            case DANCE -> {
                clearGather();
                this.task = Task.DANCE;
                this.danceTicks = 45;
                stopNav();
                this.mob.speak(level, "ack_dance");
            }
            case STATUS -> speakStatus(level);
            case HELP -> this.mob.speak(level, "help");
            case GREETING -> this.mob.speak(level, this.mob.getSpeechCount() > 0 ? "greeting_again" : "greeting");
            case THANKS -> this.mob.speak(level, "thanks");
            case BYE -> this.mob.speak(level, "bye");
            case UNKNOWN -> {
                this.mob.speak(level, "dont_understand");
                this.mob.speak(level, "dont_understand_hint");
            }
        }
    }

    // ---- Gather ----

    private void startGather(String category, String display, Predicate<BlockState> predicate, int count, int radius) {
        this.category = category;
        this.display = display;
        this.predicate = predicate;
        this.targetCount = count;
        this.collected = 0;
        this.target = null;
        this.breakTicks = 0;
        this.approachTicks = 0;
        this.scanCooldown = 0;
        this.scanRadius = radius;
        this.giveAll = false;
        this.task = Task.GATHER;
        stopNav();
    }

    private void clearGather() {
        this.category = "";
        this.display = "";
        this.predicate = null;
        this.target = null;
        this.targetCount = 0;
        this.collected = 0;
        this.breakTicks = 0;
        this.approachTicks = 0;
        this.scanCooldown = 0;
    }

    private void tickGather(ServerLevel level) {
        if (this.collected >= this.targetCount || !this.mob.hasBackpackRoom()) {
            beginDelivery(level);
            return;
        }
        if (this.predicate == null) {
            clearGather();
            this.task = Task.WANDER;
            return;
        }
        if (this.target != null && !this.predicate.test(level.getBlockState(this.target))) {
            this.target = null;
            this.breakTicks = 0;
        }
        if (this.target == null) {
            if (this.scanCooldown > 0) {
                this.scanCooldown--;
                return;
            }
            this.scanCooldown = 10;
            this.target = findNearestBlock(level);
            this.approachTicks = 0;
            this.breakTicks = 0;
            if (this.target == null) {
                if (this.collected > 0) {
                    beginDelivery(level);
                } else {
                    speakNothingFound(level);
                    resetToWander();
                }
                return;
            }
            if (this.mob.getRandom().nextInt(2) == 0) {
                if (this.category.equals("wood")) {
                    this.mob.speak(level, "found_tree");
                } else if (this.category.equals("ore")) {
                    this.mob.speak(level, "found_ore");
                } else if (this.category.equals("food")) {
                    this.mob.speak(level, "found_crop");
                } else {
                    this.mob.speak(level, "found_target");
                }
            }
        }

        BlockPos pos = this.target;
        if (inReach(pos)) {
            stopNav();
            this.mob.getLookControl().setLookAt(pos.getX() + 0.5, pos.getY() + 0.5, pos.getZ() + 0.5);
            if (this.breakTicks <= 0) {
                float speed = level.getBlockState(pos).getDestroySpeed(level, pos);
                this.breakTicks = Math.max(10, Math.min(80, (int) (speed * 8.0F)));
            }
            this.breakTicks--;
            if (this.breakTicks % 6 == 0) {
                this.mob.swing(InteractionHand.MAIN_HAND, SwingAnimation.DEFAULT);
            }
            if (this.breakTicks <= 0) {
                harvest(level, pos);
            }
            return;
        }

        BlockPos stand = findStandPos(level, pos);
        if (stand == null) {
            this.target = null;
            this.approachTicks = 0;
            return;
        }
        this.approachTicks++;
        if (this.approachTicks == 1 || (this.approachTicks % 20 == 0 && this.mob.getNavigation().isDone())) {
            boolean ok = this.mob.getNavigation().moveTo(
                    stand.getX() + 0.5, stand.getY(), stand.getZ() + 0.5, 1.15);
            if (!ok) {
                this.target = null;
                this.approachTicks = 0;
                return;
            }
        }
        if (this.approachTicks > 240) {
            this.mob.speak(level, "cant_reach");
            this.target = null;
            this.approachTicks = 0;
            return;
        }
        boolean arrived = this.mob.distanceToSqr(
                stand.getX() + 0.5, stand.getY(), stand.getZ() + 0.5) < 1.3;
        if (arrived && !inReach(pos)) {
            // Stuck at the stand spot but the block is still out of reach (too tall).
            if (this.approachTicks > 40) {
                this.target = null;
                this.approachTicks = 0;
            }
        } else if (this.mob.getNavigation().isDone() && this.approachTicks > 20
                && this.mob.distanceToSqr(stand.getX() + 0.5, stand.getY(), stand.getZ() + 0.5) > 4.0) {
            this.target = null;
            this.approachTicks = 0;
        }
    }

    private void speakNothingFound(ServerLevel level) {
        if (this.category.equals("mine")) {
            this.mob.speak(level, "no_block", this.display);
        } else {
            this.mob.speak(level, "no_" + this.category);
        }
    }

    @Nullable
    private BlockPos findNearestBlock(ServerLevel level) {
        BlockPos center = this.mob.blockPosition();
        int radius = this.scanRadius;
        int vertical = 6;
        Vec3 eye = this.mob.getEyePosition();
        BlockPos best = null;
        double bestDist = Double.MAX_VALUE;
        BlockPos min = center.offset(-radius, -vertical, -radius);
        BlockPos max = center.offset(radius, vertical, radius);
        for (BlockPos pos : BlockPos.betweenClosed(min, max)) {
            BlockState state = level.getBlockState(pos);
            if (this.predicate == null || !this.predicate.test(state)) {
                continue;
            }
            if (state.isAir() || state.getDestroySpeed(level, pos) < 0.0F) {
                continue;
            }
            if (!state.getFluidState().isEmpty()) {
                continue;
            }
            double dist = eye.distanceToSqr(pos.getX() + 0.5, pos.getY() + 0.5, pos.getZ() + 0.5);
            if (dist >= bestDist) {
                continue;
            }
            if (findStandPos(level, pos) == null) {
                continue;
            }
            best = pos.immutable();
            bestDist = dist;
        }
        return best;
    }

    @Nullable
    private BlockPos findStandPos(ServerLevel level, BlockPos targetPos) {
        BlockPos best = null;
        double bestDist = Double.MAX_VALUE;
        for (int[] d : AROUND) {
            BlockPos p = targetPos.offset(d[0], 0, d[1]);
            if (!isStandable(level, p)) {
                continue;
            }
            double dist = this.mob.distanceToSqr(p.getX() + 0.5, p.getY(), p.getZ() + 0.5);
            if (dist < bestDist) {
                bestDist = dist;
                best = p;
            }
        }
        return best;
    }

    private boolean inReach(BlockPos pos) {
        return this.mob.getEyePosition().distanceToSqr(pos.getX() + 0.5, pos.getY() + 0.5, pos.getZ() + 0.5) <= 30.0;
    }

    private void harvest(ServerLevel level, BlockPos pos) {
        BlockState state = level.getBlockState(pos);
        ItemStack tool = this.mob.getMainHandItem();
        List<ItemStack> drops = Block.getDrops(state, level, pos, null, this.mob, tool);
        int gained = 0;
        for (ItemStack drop : drops) {
            if (drop == null || drop.isEmpty()) {
                continue;
            }
            gained += drop.getCount();
            this.collected += drop.getCount();
            this.mob.addToBackpack(drop);
        }
        this.mob.swing(InteractionHand.MAIN_HAND, SwingAnimation.DEFAULT);
        level.destroyBlock(pos, false, this.mob, 512);
        this.target = null;
        this.breakTicks = 0;
        this.scanCooldown = 0;
        if (state.is(BlockTags.LOGS)) {
            BlockPos above = pos.above();
            if (level.getBlockState(above).is(BlockTags.LOGS) && inReach(above)) {
                this.target = above;
            }
        }
        if (gained > 0 && this.mob.getRandom().nextInt(4) == 0) {
            String itemName = drops.isEmpty() ? this.display : drops.get(0).getHoverName().getString();
            this.mob.speak(level, "got_item", itemName, gained);
        }
    }

    private static boolean isStandable(ServerLevel level, BlockPos pos) {
        BlockState here = level.getBlockState(pos);
        BlockPos abovePos = pos.above();
        BlockState above = level.getBlockState(abovePos);
        BlockPos belowPos = pos.below();
        BlockState below = level.getBlockState(belowPos);
        if (!here.getCollisionShape(level, pos).isEmpty()) {
            return false;
        }
        if (!above.getCollisionShape(level, abovePos).isEmpty()) {
            return false;
        }
        if (below.getCollisionShape(level, belowPos).isEmpty()) {
            return false;
        }
        if (!level.getFluidState(pos).isEmpty() || !level.getFluidState(abovePos).isEmpty()) {
            return false;
        }
        return true;
    }

    // ---- Delivery ----

    private void beginDelivery(ServerLevel level) {
        Entity owner = this.mob.getOwnerEntity(level);
        if (owner == null) {
            this.mob.speak(level, "no_owner");
            resetToWander();
            return;
        }
        if (this.mob.backpackIsEmpty()) {
            this.mob.speak(level, "empty_hands");
            resetToWander();
            return;
        }
        this.giveAll = false;
        this.task = Task.DELIVER;
        this.deliverTicks = 0;
        this.target = null;
        stopNav();
    }

    private void tickDeliver(ServerLevel level) {
        Entity owner = this.mob.getOwnerEntity(level);
        if (owner == null) {
            this.mob.speak(level, "no_owner");
            resetToWander();
            return;
        }
        this.deliverTicks++;
        double dist = this.mob.distanceTo(owner);
        if (dist > 3.5) {
            if (this.deliverTicks == 1 || (this.deliverTicks % 20 == 0 && this.mob.getNavigation().isDone())) {
                this.mob.getNavigation().moveTo(owner.getX(), owner.getY(), owner.getZ(), 1.25);
            }
            if (this.deliverTicks > 400) {
                this.mob.speak(level, "owner_far");
                resetToWander();
            }
            return;
        }
        stopNav();
        this.mob.getLookControl().setLookAt(owner, 30.0F, 30.0F);
        if (this.mob.backpackIsEmpty()) {
            this.mob.speak(level, "empty_hands");
            resetToWander();
            return;
        }
        int total = 0;
        String mainItem = "";
        for (ItemStack stack : new ArrayList<>(this.mob.getBackpack())) {
            if (stack.isEmpty()) {
                continue;
            }
            total += stack.getCount();
            if (mainItem.isEmpty()) {
                mainItem = stack.getHoverName().getString();
            }
            ItemEntity item = new ItemEntity(level, owner.getX(), owner.getY() + 0.6, owner.getZ(), stack.copy());
            item.setPickUpDelay(0);
            item.setThrower(this.mob);
            double dx = owner.getX() - this.mob.getX();
            double dy = owner.getY() + 0.6 - (this.mob.getY() + 1.4);
            double dz = owner.getZ() - this.mob.getZ();
            double len = Math.max(0.001, Math.sqrt(dx * dx + dy * dy + dz * dz));
            item.setDeltaMovement(dx / len * 0.2, Math.max(0.05, dy / len * 0.2), dz / len * 0.2);
            level.addFreshEntity(item);
        }
        String key;
        if (this.giveAll) {
            key = "delivery";
        } else {
            key = this.collected >= this.targetCount ? "delivery" : "delivery_partial";
        }
        this.mob.speak(level, key, mainItem, total);
        this.mob.clearBackpack();
        resetToWander();
    }

    // ---- Passive and movement tasks ----

    private void tickWander(ServerLevel level) {
        Entity owner = this.mob.getOwnerEntity(level);
        if (owner == null) {
            return;
        }
        double dist = this.mob.distanceTo(owner);
        if (dist > 18.0) {
            if (this.mob.getNavigation().isDone() || this.mob.getAgeTicks() % 20 == 0) {
                this.mob.getNavigation().moveTo(owner.getX(), owner.getY(), owner.getZ(), 1.2);
            }
            return;
        }
        if (this.wanderDelay > 0) {
            this.wanderDelay--;
            return;
        }
        if (!this.mob.getNavigation().isDone()) {
            return;
        }
        this.wanderDelay = 60 + this.mob.getRandom().nextInt(120);
        if (dist > 7.0) {
            this.mob.getNavigation().moveTo(owner.getX(), owner.getY(), owner.getZ(), 1.0);
        } else {
            BlockPos spot = pickWanderSpot(level, owner, 2.5, 8.0);
            if (spot != null) {
                this.mob.getNavigation().moveTo(spot.getX() + 0.5, spot.getY(), spot.getZ() + 0.5, 0.85);
            }
        }
        if (this.mob.getRandom().nextInt(6) == 0) {
            this.mob.speak(level, "wander_comment");
        } else if (this.mob.getRandom().nextInt(12) == 0) {
            this.mob.speak(level, "idle_hum");
        }
    }

    private void tickFollow(ServerLevel level) {
        Entity owner = this.mob.getOwnerEntity(level);
        if (owner == null) {
            return;
        }
        double dist = this.mob.distanceTo(owner);
        if (dist > 4.5) {
            if (this.mob.getNavigation().isDone() || this.mob.getAgeTicks() % 20 == 0) {
                this.mob.getNavigation().moveTo(owner.getX(), owner.getY(), owner.getZ(), 1.2);
            }
            return;
        }
        if (!this.mob.getNavigation().isDone()) {
            return;
        }
        if (this.wanderDelay > 0) {
            this.wanderDelay--;
            return;
        }
        this.wanderDelay = 80 + this.mob.getRandom().nextInt(100);
        BlockPos spot = pickWanderSpot(level, owner, 2.0, 5.0);
        if (spot != null) {
            this.mob.getNavigation().moveTo(spot.getX() + 0.5, spot.getY(), spot.getZ() + 0.5, 0.8);
        }
    }

    private void tickStay(ServerLevel level) {
        if (!this.mob.getNavigation().isDone()) {
            stopNav();
        }
        Entity owner = this.mob.getOwnerEntity(level);
        if (owner != null && this.mob.distanceTo(owner) < 8.0 && this.mob.getAgeTicks() % 40 == 0) {
            this.mob.getLookControl().setLookAt(owner, 30.0F, 30.0F);
        }
    }

    private void tickCome(ServerLevel level) {
        Entity owner = this.mob.getOwnerEntity(level);
        if (owner == null) {
            this.mob.speak(level, "no_owner");
            resetToWander();
            return;
        }
        this.comeTicks++;
        if (this.mob.distanceTo(owner) <= 2.6) {
            resetToWander();
            return;
        }
        if (this.comeTicks == 1 || (this.comeTicks % 20 == 0 && this.mob.getNavigation().isDone())) {
            this.mob.getNavigation().moveTo(owner.getX(), owner.getY(), owner.getZ(), 1.3);
        }
        if (this.comeTicks > 400) {
            this.mob.speak(level, "owner_far");
            resetToWander();
        }
    }

    private void tickExplore(ServerLevel level) {
        Entity owner = this.mob.getOwnerEntity(level);
        if (owner == null) {
            this.mob.speak(level, "no_owner");
            resetToWander();
            return;
        }
        this.exploreTicks++;
        if (this.mob.distanceTo(owner) > 34.0 || this.exploreTicks > 900) {
            this.mob.speak(level, "explore_return");
            resetToWander();
            return;
        }
        if (!this.mob.getNavigation().isDone()) {
            return;
        }
        if (this.wanderDelay > 0) {
            this.wanderDelay--;
            return;
        }
        this.wanderDelay = 40 + this.mob.getRandom().nextInt(60);
        BlockPos spot = pickWanderSpot(level, this.mob.position(), 8.0, 22.0);
        if (spot != null) {
            this.mob.getNavigation().moveTo(spot.getX() + 0.5, spot.getY(), spot.getZ() + 0.5, 1.1);
        }
    }

    private void tickGuard(ServerLevel level) {
        Entity owner = this.mob.getOwnerEntity(level);
        if (owner == null) {
            this.mob.speak(level, "no_owner");
            resetToWander();
            return;
        }
        if (this.guardCooldown > 0) {
            this.guardCooldown--;
        }
        if (this.guardTarget != null) {
            if (!this.guardTarget.isAlive() || this.mob.distanceTo(this.guardTarget) > 18.0) {
                boolean wasAlive = this.guardTarget.isAlive();
                this.guardTarget = null;
                stopNav();
                if (!wasAlive) {
                    this.mob.speak(level, "guard_done");
                }
            }
        }
        if (this.guardTarget == null) {
            double dist = this.mob.distanceTo(owner);
            if (dist > 5.0) {
                if (this.mob.getNavigation().isDone() || this.mob.getAgeTicks() % 20 == 0) {
                    this.mob.getNavigation().moveTo(owner.getX(), owner.getY(), owner.getZ(), 1.15);
                }
            } else if (this.mob.getNavigation().isDone()) {
                if (this.wanderDelay > 0) {
                    this.wanderDelay--;
                } else {
                    this.wanderDelay = 60 + this.mob.getRandom().nextInt(80);
                    BlockPos spot = pickWanderSpot(level, owner, 2.0, 5.0);
                    if (spot != null) {
                        this.mob.getNavigation().moveTo(spot.getX() + 0.5, spot.getY(), spot.getZ() + 0.5, 0.8);
                    }
                }
            }
            if (this.guardCooldown <= 0) {
                this.guardCooldown = 20;
                LivingEntity found = findMonster(level, owner);
                if (found != null) {
                    this.guardTarget = found;
                    this.guardTicks = 0;
                    this.mob.speak(level, "guard_engage");
                } else if ((this.guardTicks++ % 200) == 199) {
                    this.mob.speak(level, "guard_none");
                }
            }
            return;
        }

        LivingEntity foe = this.guardTarget;
        this.guardTicks++;
        if (this.mob.distanceTo(foe) > 2.8) {
            if (this.mob.getNavigation().isDone() || this.mob.getAgeTicks() % 20 == 0) {
                this.mob.getNavigation().moveTo(foe.getX(), foe.getY(), foe.getZ(), 1.25);
            }
        } else {
            stopNav();
            this.mob.getLookControl().setLookAt(foe, 30.0F, 30.0F);
            if (this.guardCooldown <= 0) {
                this.guardCooldown = 20;
                this.mob.swingForAttack(InteractionHand.MAIN_HAND);
                float damage = (float) this.mob.getAttributeValue(net.minecraft.world.entity.ai.attributes.Attributes.ATTACK_DAMAGE);
                foe.hurtServer(level, this.mob.damageSources().mobAttack(this.mob), Math.max(1.0F, damage));
            }
        }
        if (this.guardTicks > 400) {
            this.guardTarget = null;
            this.guardTicks = 0;
            stopNav();
        }
    }

    @Nullable
    private LivingEntity findMonster(ServerLevel level, Entity owner) {
        List<Monster> monsters = level.getEntitiesOfClass(Monster.class,
                owner.getBoundingBox().inflate(10.0), Monster::isAlive);
        Monster best = null;
        double bestDist = Double.MAX_VALUE;
        for (Monster monster : monsters) {
            double d = this.mob.distanceToSqr(monster);
            if (d < bestDist) {
                bestDist = d;
                best = monster;
            }
        }
        return best;
    }

    private void tickDance(ServerLevel level) {
        stopNav();
        this.danceTicks--;
        Entity owner = this.mob.getOwnerEntity(level);
        if (owner != null) {
            double dx = owner.getX() - this.mob.getX();
            double dz = owner.getZ() - this.mob.getZ();
            float base = (float) (Mth.atan2(dz, dx) * (180.0 / Math.PI)) - 90.0F;
            float yaw = base + (45 - this.danceTicks) * 12.0F;
            this.mob.setYRot(yaw);
            this.mob.setYHeadRot(yaw);
            this.mob.setYBodyRot(yaw);
        } else {
            this.mob.setYRot(this.mob.getYRot() + 20.0F);
            this.mob.setYHeadRot(this.mob.getYRot());
            this.mob.setYBodyRot(this.mob.getYRot());
        }
        if (this.danceTicks <= 0) {
            resetToWander();
        }
    }

    // ---- Helpers ----

    private void speakStatus(ServerLevel level) {
        switch (this.task) {
            case GATHER -> this.mob.speak(level, "status_gather", this.display, this.collected);
            case DELIVER -> this.mob.speak(level, "status_deliver");
            case FOLLOW -> this.mob.speak(level, "status_follow");
            case STAY -> this.mob.speak(level, "status_stay");
            case EXPLORE -> this.mob.speak(level, "status_explore");
            case GUARD -> this.mob.speak(level, "status_guard");
            case COME -> this.mob.speak(level, "status_idle");
            case DANCE -> this.mob.speak(level, "status_idle");
            default -> this.mob.speak(level, "status_idle");
        }
        if (this.mob.backpackIsEmpty()) {
            this.mob.speak(level, "status_empty");
        } else {
            ItemStack first = this.mob.getBackpack().get(0);
            this.mob.speak(level, "status_inventory", first.getHoverName().getString(), this.mob.backpackTotal());
        }
    }

    private void resetToWander() {
        this.task = Task.WANDER;
        this.giveAll = false;
        clearGather();
        this.guardTarget = null;
        this.comeTicks = 0;
        this.deliverTicks = 0;
        this.wanderDelay = 20;
        stopNav();
    }

    private void stopNav() {
        this.mob.getNavigation().stop();
    }

    public void resetToWanderPublic() {
        resetToWander();
    }

    @Nullable
    private BlockPos pickWanderSpot(ServerLevel level, Entity center, double minRadius, double maxRadius) {
        return pickWanderSpot(level, center.position(), minRadius, maxRadius);
    }

    @Nullable
    private BlockPos pickWanderSpot(ServerLevel level, Vec3 center, double minRadius, double maxRadius) {
        for (int attempt = 0; attempt < 12; attempt++) {
            double angle = this.mob.getRandom().nextDouble() * Math.PI * 2.0;
            double radius = minRadius + this.mob.getRandom().nextDouble() * (maxRadius - minRadius);
            int x = Mth.floor(center.x + Math.cos(angle) * radius);
            int z = Mth.floor(center.z + Math.sin(angle) * radius);
            int baseY = Mth.floor(center.y);
            for (int dy = 2; dy >= -3; dy--) {
                BlockPos p = new BlockPos(x, baseY + dy, z);
                if (level.isLoaded(p) && isStandable(level, p)) {
                    return p;
                }
            }
        }
        return null;
    }

    private void checkStuck(ServerLevel level) {
        if (this.mob.getNavigation().isDone()) {
            this.stuckChecks = 0;
            this.lastX = this.mob.getX();
            this.lastY = this.mob.getY();
            this.lastZ = this.mob.getZ();
            return;
        }
        if (this.mob.getAgeTicks() % 40 != 0) {
            return;
        }
        if (this.mob.distanceToSqr(this.lastX, this.lastY, this.lastZ) < 0.04) {
            this.stuckChecks++;
            if (this.stuckChecks >= 2) {
                stopNav();
                if (this.task == Task.GATHER) {
                    this.target = null;
                    this.approachTicks = 0;
                }
                this.mob.speak(level, "stuck");
                this.stuckChecks = 0;
            }
        } else {
            this.stuckChecks = 0;
        }
        this.lastX = this.mob.getX();
        this.lastY = this.mob.getY();
        this.lastZ = this.mob.getZ();
    }

    @Nullable
    private Block resolveBlock(String word) {
        if (word == null || word.isEmpty()) {
            return null;
        }
        String w = word.toLowerCase(Locale.ROOT).trim();
        Identifier id = w.contains(":") ? Identifier.tryParse(w) : Identifier.tryParse("minecraft:" + w);
        Block block = id == null ? null : BuiltInRegistries.BLOCK.getValue(id);
        if (block == null) {
            String singular = w.endsWith("s") ? w.substring(0, w.length() - 1) : w;
            Identifier id2 = Identifier.tryParse("minecraft:" + singular);
            block = id2 == null ? null : BuiltInRegistries.BLOCK.getValue(id2);
        }
        if (block == null) {
            outer:
            for (Block candidate : BuiltInRegistries.BLOCK) {
                Identifier key = BuiltInRegistries.BLOCK.getKey(candidate);
                if (key == null) {
                    continue;
                }
                String path = key.getPath();
                if (path.equals(w) || path.endsWith("_" + w) || (w.endsWith("s") && path.endsWith("_" + w.substring(0, w.length() - 1)))) {
                    block = candidate;
                    break outer;
                }
            }
        }
        if (block == null || block == Blocks.AIR || block == Blocks.CAVE_AIR || block == Blocks.VOID_AIR
                || block == Blocks.BEDROCK || block == Blocks.END_PORTAL_FRAME || block == Blocks.BARRIER) {
            return null;
        }
        return block;
    }
}
