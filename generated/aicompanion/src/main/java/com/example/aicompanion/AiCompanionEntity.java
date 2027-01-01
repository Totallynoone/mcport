package com.example.aicompanion;

import com.mojang.serialization.Codec;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import net.minecraft.core.BlockPos;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.level.TicketType;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.sounds.SoundSource;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.FluidTags;
import net.minecraft.tags.ItemTags;
import net.minecraft.world.Containers;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.entity.LivingEntity;
import net.minecraft.world.entity.PathfinderMob;
import net.minecraft.world.entity.ai.attributes.AttributeSupplier;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.ai.goal.FloatGoal;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.monster.Creeper;
import net.minecraft.world.entity.monster.Enemy;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.entity.projectile.ProjectileUtil;
import net.minecraft.world.entity.projectile.arrow.AbstractArrow;
import net.minecraft.world.item.BowItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.ProjectileWeaponItem;
import net.minecraft.world.item.component.ItemAttributeModifiers;
import net.minecraft.world.item.equipment.Equippable;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.DoorBlock;
import net.minecraft.world.level.block.FenceGateBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.pathfinder.PathType;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import net.minecraft.world.phys.Vec3;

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
    private boolean homeSet = false;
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
    // Equipment / combat helpers
    private static final EquipmentSlot[] ARMOR_SLOTS = {
            EquipmentSlot.HEAD, EquipmentSlot.CHEST, EquipmentSlot.LEGS, EquipmentSlot.FEET
    };
    private static final EquipmentSlot[] EQUIPMENT_SLOTS = {
            EquipmentSlot.MAINHAND, EquipmentSlot.OFFHAND, EquipmentSlot.FEET,
            EquipmentSlot.LEGS, EquipmentSlot.CHEST, EquipmentSlot.HEAD
    };
    private int bowCooldown = 0;
    private int defenseAttackCooldown = 0;
    // Waypoints persisted with the companion and across respawns
    private final Map<String, BlockPos> waypoints = new LinkedHashMap<>();
    // Pathfinding progress / stuck detection
    private double pathAnchorX;
    private double pathAnchorY;
    private double pathAnchorZ;
    private int stuckTicks;
    private int jumpCooldown;
    private int hazardMoveCooldown;

    public AiCompanionEntity(EntityType<? extends PathfinderMob> entityType, Level level) {
        super(entityType, level);
        // Avoid walking into obvious dangers whenever a safer route exists.
        this.setPathfindingMalus(PathType.LAVA, -1.0F);
        this.setPathfindingMalus(PathType.FIRE, 16.0F);
        this.setPathfindingMalus(PathType.FIRE_IN_NEIGHBOR, 8.0F);
        this.setPathfindingMalus(PathType.DAMAGING, -1.0F);
        this.setPathfindingMalus(PathType.DAMAGING_IN_NEIGHBOR, 12.0F);
        this.setPathfindingMalus(PathType.DAMAGE_CAUTIOUS, 8.0F);
        this.setPathfindingMalus(PathType.WATER, 4.0F);
        this.setPathfindingMalus(PathType.WATER_BORDER, 4.0F);
        this.getNavigation().setCanOpenDoors(true);
        this.getNavigation().setCanFloat(true);
        this.getNavigation().setMaxVisitedNodesMultiplier(1.5F);
        this.getNavigation().updatePathfinderMaxVisitedNodes();
    }

    /** Keeps the pathfinder from choosing routes with 3+ block drops (cliffs). */
    @Override
    public int getMaxFallDistance() {
        return 2;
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
        this.homeSet = true;
    }
    public BlockPos getHomePos() { return new BlockPos(this.homeX, this.homeY, this.homeZ); }
    public boolean hasHome() { return this.homeSet; }

    // ------------------------------------------------------------- waypoints

    /** Normalizes a waypoint name to a short lowercase key; empty when unusable. */
    public static String cleanWaypointName(String name) {
        if (name == null) {
            return "";
        }
        String clean = name.trim().toLowerCase(Locale.ROOT).replace('|', '_');
        if (clean.length() > 32) {
            clean = clean.substring(0, 32);
        }
        return clean;
    }

    public boolean addWaypoint(String name, BlockPos pos) {
        String key = cleanWaypointName(name);
        if (key.isEmpty() || pos == null) {
            return false;
        }
        this.waypoints.put(key, pos.immutable());
        return true;
    }

    public boolean removeWaypoint(String name) {
        String key = cleanWaypointName(name);
        return !key.isEmpty() && this.waypoints.remove(key) != null;
    }

    public BlockPos getWaypoint(String name) {
        String key = cleanWaypointName(name);
        return key.isEmpty() ? null : this.waypoints.get(key);
    }

    public Map<String, BlockPos> getWaypoints() {
        return java.util.Collections.unmodifiableMap(new LinkedHashMap<>(this.waypoints));
    }

    public static String encodeWaypoint(String name, BlockPos pos) {
        return name + "|" + pos.getX() + "|" + pos.getY() + "|" + pos.getZ();
    }

    /** Parses "name|x|y|z" into a name+position; returns null when malformed. */
    public static WaypointData parseWaypoint(String raw) {
        if (raw == null) {
            return null;
        }
        String[] parts = raw.split("\\|");
        if (parts.length != 4) {
            return null;
        }
        String key = cleanWaypointName(parts[0]);
        if (key.isEmpty()) {
            return null;
        }
        try {
            return new WaypointData(key, new BlockPos(
                    Integer.parseInt(parts[1]), Integer.parseInt(parts[2]), Integer.parseInt(parts[3])));
        } catch (NumberFormatException ignored) {
            return null;
        }
    }

    public record WaypointData(String name, BlockPos pos) {
    }

    /** Saves the waypoint map as a list of "name|x|y|z" strings. */
    public List<String> getEncodedWaypoints() {
        List<String> out = new ArrayList<>();
        this.waypoints.forEach((name, pos) -> out.add(encodeWaypoint(name, pos)));
        return out;
    }

    /** Restores a waypoint from its encoded string (used on load/respawn). */
    public void applyEncodedWaypoint(String raw) {
        WaypointData data = parseWaypoint(raw);
        if (data != null) {
            this.waypoints.put(data.name(), data.pos().immutable());
        }
    }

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
        if (this.isUsingItem() && this.getUsedItemHand() == InteractionHand.MAIN_HAND) {
            this.stopUsingItem();
        }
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

    /** Puts all worn/wielded gear back into the inventory (used on death/despawn). */
    public void returnEquipmentToInventory() {
        if (this.isUsingItem()) {
            this.stopUsingItem();
        }
        for (EquipmentSlot slot : EQUIPMENT_SLOTS) {
            ItemStack stack = this.getItemBySlot(slot);
            if (stack.isEmpty()) {
                continue;
            }
            this.setItemSlot(slot, ItemStack.EMPTY);
            ItemStack remainder = this.inventory.addItem(stack);
            if (!remainder.isEmpty() && this.level() instanceof ServerLevel serverLevel) {
                this.spawnAtLocation(serverLevel, remainder);
            }
        }
    }

    // ------------------------------------------------------------- armour

    /**
     * Defence score of a wearable item in the given slot (armour + half toughness).
     * Returns 0 for items that are not wearables for that slot, or that give no defence.
     */
    public static double armorScore(ItemStack stack, EquipmentSlot slot) {
        if (stack == null || stack.isEmpty() || slot == null) {
            return 0.0D;
        }
        Equippable equippable = stack.get(DataComponents.EQUIPPABLE);
        if (equippable == null || equippable.slot() != slot) {
            return 0.0D;
        }
        ItemAttributeModifiers modifiers = stack.get(DataComponents.ATTRIBUTE_MODIFIERS);
        double armor = modifiers == null ? 0.0D : modifiers.compute(Attributes.ARMOR, 0.0D, slot);
        double toughness = modifiers == null ? 0.0D : modifiers.compute(Attributes.ARMOR_TOUGHNESS, 0.0D, slot);
        if (armor <= 0.0D && toughness <= 0.0D) {
            return 0.0D;
        }
        return armor + toughness * 0.5D;
    }

    /** Wears the best helmet/chestplate/leggings/boots available in the inventory. */
    public boolean equipBestArmor() {
        boolean changed = false;
        for (EquipmentSlot slot : ARMOR_SLOTS) {
            ItemStack current = this.getItemBySlot(slot);
            double bestScore = armorScore(current, slot);
            int bestSlot = -1;
            for (int i = 0; i < this.inventory.getContainerSize(); i++) {
                ItemStack stack = this.inventory.getItem(i);
                double score = armorScore(stack, slot);
                if (score > bestScore + 0.01D) {
                    bestScore = score;
                    bestSlot = i;
                }
            }
            if (bestSlot < 0) {
                continue;
            }
            ItemStack chosen = this.inventory.removeItem(bestSlot, 1);
            if (chosen.isEmpty()) {
                continue;
            }
            this.setItemSlot(slot, chosen);
            if (!current.isEmpty()) {
                ItemStack leftover = this.inventory.addItem(current);
                if (!leftover.isEmpty() && this.level() instanceof ServerLevel serverLevel) {
                    this.spawnAtLocation(serverLevel, leftover);
                }
            }
            changed = true;
        }
        return changed;
    }

    @Override
    public void hurtArmor(DamageSource source, float damage) {
        // Non-player living entities do not damage armour by default; behave like a player.
        this.doHurtEquipment(source, damage,
                EquipmentSlot.FEET, EquipmentSlot.LEGS, EquipmentSlot.CHEST, EquipmentSlot.HEAD);
    }

    // ------------------------------------------------------------- shield / bow

    public static boolean isShield(ItemStack stack) {
        return stack != null && !stack.isEmpty() && stack.get(DataComponents.BLOCKS_ATTACKS) != null;
    }

    public boolean hasShield() {
        if (isShield(this.getOffhandItem())) {
            return true;
        }
        for (int i = 0; i < this.inventory.getContainerSize(); i++) {
            if (isShield(this.inventory.getItem(i))) {
                return true;
            }
        }
        return false;
    }

    /** Moves a shield (any item with BLOCKS_ATTACKS) into the off hand. */
    public boolean equipShield() {
        if (isShield(this.getOffhandItem())) {
            return true;
        }
        for (int i = 0; i < this.inventory.getContainerSize(); i++) {
            ItemStack stack = this.inventory.getItem(i);
            if (!isShield(stack)) {
                continue;
            }
            ItemStack chosen = this.inventory.removeItem(i, 1);
            if (chosen.isEmpty()) {
                continue;
            }
            ItemStack current = this.getOffhandItem();
            this.setItemSlot(EquipmentSlot.OFFHAND, chosen);
            if (!current.isEmpty()) {
                ItemStack leftover = this.inventory.addItem(current);
                if (!leftover.isEmpty() && this.level() instanceof ServerLevel serverLevel) {
                    this.spawnAtLocation(serverLevel, leftover);
                }
            }
            return true;
        }
        return false;
    }

    public boolean isBlockingWithShield() {
        return this.isUsingItem()
                && this.getUsedItemHand() == InteractionHand.OFF_HAND
                && isShield(this.getOffhandItem());
    }

    public boolean isDrawingBow() {
        return this.isUsingItem()
                && this.getUsedItemHand() == InteractionHand.MAIN_HAND
                && this.getUseItem().getItem() instanceof BowItem;
    }

    public void cancelBowDraw() {
        if (this.isDrawingBow()) {
            this.stopUsingItem();
        }
    }

    public boolean hasBow() {
        if (this.getMainHandItem().getItem() instanceof BowItem) {
            return true;
        }
        for (int i = 0; i < this.inventory.getContainerSize(); i++) {
            if (this.inventory.getItem(i).getItem() instanceof BowItem) {
                return true;
            }
        }
        return false;
    }

    public static boolean isArrow(ItemStack stack) {
        return stack != null && !stack.isEmpty()
                && (ProjectileWeaponItem.ARROW_ONLY.test(stack) || stack.is(ItemTags.ARROWS));
    }

    public int countArrows() {
        int total = 0;
        for (int i = 0; i < this.inventory.getContainerSize(); i++) {
            ItemStack stack = this.inventory.getItem(i);
            if (isArrow(stack)) {
                total += stack.getCount();
            }
        }
        return total;
    }

    public boolean canUseBow() {
        return this.hasBow() && this.countArrows() > 0;
    }

    /** Takes a bow from the inventory and holds it in the main hand. */
    public boolean equipBow() {
        if (this.getMainHandItem().getItem() instanceof BowItem) {
            return true;
        }
        int bestSlot = -1;
        for (int i = 0; i < this.inventory.getContainerSize(); i++) {
            if (this.inventory.getItem(i).getItem() instanceof BowItem) {
                bestSlot = i;
                break;
            }
        }
        if (bestSlot < 0) {
            return false;
        }
        ItemStack bow = this.inventory.removeItem(bestSlot, 1);
        if (bow.isEmpty()) {
            return false;
        }
        ItemStack current = this.getMainHandItem();
        this.setItemSlot(EquipmentSlot.MAINHAND, bow);
        if (!current.isEmpty()) {
            ItemStack leftover = this.inventory.addItem(current);
            if (!leftover.isEmpty() && this.level() instanceof ServerLevel serverLevel) {
                this.spawnAtLocation(serverLevel, leftover);
            }
        }
        return true;
    }

    /** Calculates a ballistic aim vector (with arrow drop compensation) toward the target. */
    private Vec3 computeArrowAim(LivingEntity target, double velocity) {
        Vec3 start = new Vec3(this.getX(), this.getEyeY() - 0.1D, this.getZ());
        double dx = target.getX() - start.x;
        double dz = target.getZ() - start.z;
        double dy = target.getY() + target.getBbHeight() * 0.5D - start.y;
        double horizontal = Math.sqrt(dx * dx + dz * dz);
        if (horizontal < 1.0E-4D) {
            double aimY = dy >= 0.0D ? 1.0D : -1.0D;
            return new Vec3(0.0D, aimY, 0.0D);
        }
        double gravity = 0.05D;
        double v2 = velocity * velocity;
        double discriminant = v2 * v2 - gravity * (gravity * horizontal * horizontal + 2.0D * dy * v2);
        double angle;
        if (discriminant >= 0.0D) {
            angle = Math.atan2(v2 - Math.sqrt(discriminant), gravity * horizontal);
        } else {
            angle = Math.atan2(dy, horizontal);
        }
        double cos = Math.cos(angle);
        double sin = Math.sin(angle);
        return new Vec3(dx / horizontal * cos, sin, dz / horizontal * cos);
    }

    /** Releases a fully/partially drawn bow, consuming one arrow and damaging the bow. */
    public boolean releaseBow(LivingEntity target) {
        if (!this.isDrawingBow()) {
            return false;
        }
        int ticks = this.getTicksUsingItem();
        float power = BowItem.getPowerForTime(ticks);
        ItemStack bow = this.getMainHandItem();
        this.stopUsingItem();
        if (power < 0.1F || !(bow.getItem() instanceof BowItem)) {
            return false;
        }
        int arrowSlot = -1;
        for (int i = 0; i < this.inventory.getContainerSize(); i++) {
            if (isArrow(this.inventory.getItem(i))) {
                arrowSlot = i;
                break;
            }
        }
        if (arrowSlot < 0) {
            return false;
        }
        ItemStack arrowStack = this.inventory.getItem(arrowSlot);
        ItemStack ammo = arrowStack.copyWithCount(1);
        arrowStack.shrink(1);
        if (arrowStack.isEmpty()) {
            this.inventory.setItem(arrowSlot, ItemStack.EMPTY);
        }
        if (!(this.level() instanceof ServerLevel serverLevel)) {
            return false;
        }
        AbstractArrow arrow = ProjectileUtil.getMobArrow(this, ammo, power, bow);
        arrow.pickup = AbstractArrow.Pickup.ALLOWED;
        arrow.setCritArrow(power >= 0.99F);
        double velocity = power * 3.0D;
        Vec3 aim = target != null && target.isAlive()
                ? this.computeArrowAim(target, velocity)
                : this.getLookAngle();
        arrow.shoot(aim.x, aim.y, aim.z, (float) velocity, 0.6F);
        serverLevel.addFreshEntity(arrow);
        if (bow.isDamageableItem()) {
            bow.hurtAndBreak(1, this, EquipmentSlot.MAINHAND);
        }
        float pitch = 1.0F / (this.random.nextFloat() * 0.4F + 1.2F) + power * 0.5F;
        serverLevel.playSound(null, this.getX(), this.getY(), this.getZ(),
                SoundEvents.ARROW_SHOOT, SoundSource.PLAYERS, 1.0F, pitch);
        return true;
    }

    /**
     * Uses a bow against the target when it is at a sensible range with line of
     * sight. Returns true when the target is being handled at range this tick.
     */
    public boolean tickRangedAttack(ServerLevel level, LivingEntity target) {
        if (this.bowCooldown > 0) {
            this.bowCooldown--;
        }
        if (target == null || !target.isAlive() || target.isRemoved() || target.level() != level) {
            this.cancelBowDraw();
            return false;
        }
        if (!this.canUseBow()) {
            this.cancelBowDraw();
            return false;
        }
        double distSqr = this.distanceToSqr(target);
        boolean inRange = distSqr >= 3.2D * 3.2D && distSqr <= 18.0D * 18.0D;
        if (!inRange || !this.hasLineOfSight(target)) {
            if (this.isDrawingBow() && this.getTicksUsingItem() > 30) {
                this.cancelBowDraw();
            }
            return false;
        }
        this.getNavigation().stop();
        this.getLookControl().setLookAt(target, 30.0F, 30.0F);
        if (!this.equipBow()) {
            this.cancelBowDraw();
            return false;
        }
        if (this.bowCooldown > 0) {
            if (this.isDrawingBow()) {
                this.cancelBowDraw();
            }
            return true;
        }
        if (!this.isDrawingBow()) {
            if (this.isUsingItem()) {
                this.stopUsingItem();
            }
            this.startUsingItem(InteractionHand.MAIN_HAND);
        }
        if (this.isDrawingBow()) {
            if (this.getTicksUsingItem() >= 20) {
                if (this.releaseBow(target)) {
                    this.bowCooldown = 22 + this.random.nextInt(8);
                }
            } else if (this.getTicksUsingItem() > 100) {
                this.cancelBowDraw();
            }
        }
        return true;
    }

    /** Raises the shield when threatened (hostile, recent attacker or incoming arrow). */
    private void tickShield(ServerLevel level) {
        if (this.isDrawingBow()) {
            return;
        }
        boolean threatened = false;
        Entity threat = null;
        LivingEntity attacker = this.getLastHurtByMob();
        if (attacker != null && attacker.isAlive() && !(attacker instanceof Player) && attacker.level() == level
                && this.distanceToSqr(attacker) <= 12.0D * 12.0D
                && this.tickCount - this.getLastHurtByMobTimestamp() < 80) {
            threatened = true;
            threat = attacker;
        }
        if (threat == null) {
            LivingEntity nearby = this.findNearestHostile(6.0D);
            if (nearby != null) {
                threatened = true;
                threat = nearby;
            }
        }
        if (!threatened) {
            List<AbstractArrow> arrows = level.getEntitiesOfClass(AbstractArrow.class,
                    this.getBoundingBox().inflate(8.0D),
                    arrow -> arrow.isAlive() && !arrow.isRemoved()
                            && arrow.getOwner() != this
                            && arrow.getDeltaMovement().lengthSqr() > 0.05D);
            // Face the closest incoming arrow so the shield actually blocks it.
            AbstractArrow closestArrow = null;
            double closestDist = Double.MAX_VALUE;
            for (AbstractArrow arrow : arrows) {
                double dist = this.distanceToSqr(arrow);
                if (dist < closestDist) {
                    closestDist = dist;
                    closestArrow = arrow;
                }
            }
            if (closestArrow != null) {
                threatened = true;
                threat = closestArrow;
            }
        }
        if (threatened) {
            // Shield blocking is directional: keep facing the threat.
            if (threat != null) {
                this.getLookControl().setLookAt(threat, 30.0F, 30.0F);
            }
            if (this.hasShield()) {
                if (!this.isBlockingWithShield()) {
                    if (this.isUsingItem()) {
                        this.stopUsingItem();
                    }
                    if (this.equipShield()) {
                        this.startUsingItem(InteractionHand.OFF_HAND);
                    }
                }
            }
        } else if (this.isBlockingWithShield()) {
            this.stopUsingItem();
        }
    }

    /** Display summary of currently equipped gear (for status and right-click). */
    public String equipmentSummary() {
        StringBuilder sb = new StringBuilder();
        appendEquipment(sb, "head", EquipmentSlot.HEAD);
        appendEquipment(sb, "chest", EquipmentSlot.CHEST);
        appendEquipment(sb, "legs", EquipmentSlot.LEGS);
        appendEquipment(sb, "feet", EquipmentSlot.FEET);
        appendEquipment(sb, "offhand", EquipmentSlot.OFFHAND);
        appendEquipment(sb, "hand", EquipmentSlot.MAINHAND);
        return sb.length() == 0 ? "none" : sb.toString();
    }

    private void appendEquipment(StringBuilder sb, String label, EquipmentSlot slot) {
        ItemStack stack = this.getItemBySlot(slot);
        if (stack.isEmpty()) {
            return;
        }
        if (sb.length() > 0) {
            sb.append(", ");
        }
        Identifier key = BuiltInRegistries.ITEM.getKey(stack.getItem());
        sb.append(label).append('=').append(key == null ? "unknown" : key.getPath());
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
        if (name.contains("poisonous_potato")) return 0.0F;
        if (name.contains("golden_apple") || name.contains("enchanted_golden_apple")) return 8.0F;
        if (name.contains("golden_carrot")) return 6.0F;
        if (name.contains("cooked_beef") || name.contains("steak") || name.contains("cooked_porkchop") || name.contains("pumpkin_pie")) return 8.0F;
        if (name.contains("cooked_mutton") || name.contains("cooked_salmon") || name.contains("cooked_chicken")) return 6.0F;
        if (name.contains("bread") || name.contains("baked_potato") || name.contains("cooked_cod") || name.contains("cooked_rabbit")) return 5.0F;
        if (name.contains("apple") || name.contains("carrot") || name.contains("beetroot")) return 3.0F;
        if (name.contains("cookie") || name.contains("melon_slice") || name.contains("sweet_berries") || name.contains("glow_berries")) return 2.0F;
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
        this.walkTowardPosition(target.getX(), target.getY(), target.getZ(), speed);
    }

    /** Walks toward any position, stepping through intermediate points when far away (never teleports). */
    public void walkTowardPosition(double x, double y, double z, double speed) {
        double dx = x - this.getX();
        double dz = z - this.getZ();
        double dist = Math.sqrt(dx * dx + dz * dz);
        if (dist > 24.0D) {
            double step = Math.min(12.0D, dist - 8.0D);
            this.getNavigation().moveTo(this.getX() + dx / dist * step, y, this.getZ() + dz / dist * step, speed);
        } else {
            this.getNavigation().moveTo(x, y, z, speed);
        }
    }

    // ------------------------------------------------------------- pathing helpers

    /**
     * Robustness improvements over the vanilla mob pathfinder: opens wooden
     * doors and fence gates in its way, jumps when blocked, escapes fire/lava,
     * avoids creepers when not fighting, and detects being stuck so it can
     * jump/repath instead of standing still.
     */
    private void tickPathing(ServerLevel level) {
        if (this.jumpCooldown > 0) {
            this.jumpCooldown--;
        }
        boolean navigating = this.getNavigation().isInProgress();
        if (navigating || this.horizontalCollision) {
            if (this.tickCount % 10 == 0) {
                this.openNearbyDoors(level);
            }
        }
        if (this.horizontalCollision && this.onGround() && this.jumpCooldown <= 0) {
            this.jumpFromGround();
            this.jumpCooldown = 8;
        }
        if (this.tickCount % 5 == 0) {
            this.tickHazardEscape(level);
        }
        if (!navigating) {
            this.stuckTicks = 0;
            this.pathAnchorX = this.getX();
            this.pathAnchorY = this.getY();
            this.pathAnchorZ = this.getZ();
            return;
        }
        double dx = this.getX() - this.pathAnchorX;
        double dz = this.getZ() - this.pathAnchorZ;
        if (dx * dx + dz * dz > 0.36D) {
            this.pathAnchorX = this.getX();
            this.pathAnchorY = this.getY();
            this.pathAnchorZ = this.getZ();
            this.stuckTicks = 0;
            return;
        }
        this.stuckTicks++;
        if (this.stuckTicks == 20) {
            this.openNearbyDoors(level);
            if (this.onGround()) {
                this.jumpFromGround();
            }
        } else if (this.stuckTicks > 50 && this.stuckTicks % 20 == 0) {
            this.getNavigation().recomputePath();
            this.openNearbyDoors(level);
            if (this.onGround()) {
                this.jumpFromGround();
            }
        } else if (this.stuckTicks > 140) {
            // Still stuck: take a short sidestep so the next path can route around the obstacle.
            this.stuckTicks = 0;
            double angle = this.random.nextDouble() * Math.PI * 2.0D;
            this.getNavigation().moveTo(
                    this.getX() + Math.cos(angle) * 2.5D,
                    this.getY(),
                    this.getZ() + Math.sin(angle) * 2.5D,
                    1.1D);
        }
    }

    /** Opens wooden doors and fence gates in the cells the companion is walking through. */
    private void openNearbyDoors(ServerLevel level) {
        BlockPos base = this.blockPosition();
        for (BlockPos pos : BlockPos.betweenClosed(base.offset(-1, 0, -1), base.offset(1, 2, 1))) {
            BlockState state = level.getBlockState(pos);
            if (state.getBlock() instanceof DoorBlock door) {
                if (!state.getValue(DoorBlock.OPEN) && DoorBlock.isWoodenDoor(state)) {
                    door.setOpen(this, level, state, pos.immutable(), true);
                }
            } else if (state.getBlock() instanceof FenceGateBlock) {
                if (!state.getValue(FenceGateBlock.OPEN)) {
                    BlockPos gatePos = pos.immutable();
                    level.setBlock(gatePos, state.setValue(FenceGateBlock.OPEN, Boolean.TRUE), 10);
                    level.playSound(null, gatePos, SoundEvents.FENCE_GATE_OPEN, SoundSource.BLOCKS, 0.8F, 1.0F);
                }
            }
        }
    }

    private boolean isHazardBlock(ServerLevel level, BlockPos pos, BlockState state) {
        return state.is(BlockTags.FIRE) || state.is(BlockTags.CAMPFIRES) || level.getFluidState(pos).is(FluidTags.LAVA);
    }

    /** Escapes fire/lava and backs away from creepers when not actively fighting. */
    private void tickHazardEscape(ServerLevel level) {
        BlockPos feet = this.blockPosition();
        boolean inDanger = this.isInLava()
                || this.isHazardBlock(level, feet, level.getBlockState(feet))
                || this.isHazardBlock(level, feet.above(), level.getBlockState(feet.above()));
        if (inDanger) {
            if (this.onGround()) {
                this.jumpFromGround();
            }
            if (this.hazardMoveCooldown <= 0) {
                this.hazardMoveCooldown = 10;
                BlockPos safe = this.findSafeNearby(level, feet);
                if (safe != null) {
                    this.getNavigation().moveTo(safe.getX() + 0.5D, safe.getY(), safe.getZ() + 0.5D, 1.3D);
                }
            } else {
                this.hazardMoveCooldown--;
            }
            return;
        }
        boolean fighting = this.activeTask != null && this.activeTask.handlesCombat();
        if (!fighting && this.getMode() != AiCompanionMode.GUARD && this.tickCount % 10 == 0) {
            List<Creeper> creepers = level.getEntitiesOfClass(Creeper.class,
                    this.getBoundingBox().inflate(7.0D),
                    creeper -> creeper.isAlive() && !creeper.isRemoved());
            if (!creepers.isEmpty()) {
                Creeper creeper = creepers.get(0);
                double dx = this.getX() - creeper.getX();
                double dz = this.getZ() - creeper.getZ();
                double dist = Math.sqrt(dx * dx + dz * dz);
                if (dist < 0.1D) {
                    dx = 1.0D;
                    dz = 0.0D;
                    dist = 1.0D;
                }
                this.getNavigation().moveTo(
                        this.getX() + dx / dist * 5.0D,
                        this.getY(),
                        this.getZ() + dz / dist * 5.0D,
                        1.25D);
            }
        }
    }

    private BlockPos findSafeNearby(ServerLevel level, BlockPos origin) {
        for (int radius = 1; radius <= 4; radius++) {
            for (int dx = -radius; dx <= radius; dx++) {
                for (int dz = -radius; dz <= radius; dz++) {
                    if (Math.abs(dx) != radius && Math.abs(dz) != radius) {
                        continue;
                    }
                    for (int dy = -1; dy <= 1; dy++) {
                        BlockPos pos = origin.offset(dx, dy, dz);
                        BlockState feetState = level.getBlockState(pos);
                        BlockState headState = level.getBlockState(pos.above());
                        if (!feetState.isAir() || !headState.isAir()) {
                            continue;
                        }
                        if (this.isHazardBlock(level, pos, feetState) || this.isHazardBlock(level, pos.below(), level.getBlockState(pos.below()))) {
                            continue;
                        }
                        if (level.getBlockState(pos.below()).isSolidRender()) {
                            return pos.immutable();
                        }
                    }
                }
            }
        }
        return null;
    }

    /** Recovers arrows this companion shot that are stuck in the ground nearby. */
    private void absorbStuckArrows(ServerLevel level) {
        List<AbstractArrow> arrows = level.getEntitiesOfClass(AbstractArrow.class,
                this.getBoundingBox().inflate(2.5D),
                arrow -> arrow.isAlive() && !arrow.isRemoved()
                        && arrow.pickup == AbstractArrow.Pickup.ALLOWED
                        && arrow.onGround()
                        && arrow.getOwner() == this);
        for (AbstractArrow arrow : arrows) {
            ItemStack pickup = arrow.getPickupItemStackOrigin();
            if (pickup == null || pickup.isEmpty()) {
                continue;
            }
            ItemStack stack = pickup.copyWithCount(1);
            ItemStack remainder = this.inventory.addItem(stack);
            if (stack.getCount() > remainder.getCount()) {
                level.playSound(null, this.getX(), this.getY(), this.getZ(),
                        SoundEvents.ITEM_PICKUP, SoundSource.PLAYERS, 0.2F, 1.0F);
                arrow.discard();
            }
            return;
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
        // Drop everything the companion carried (including worn armour/offhand) so nothing is lost.
        this.cancelBowDraw();
        this.clearTasks();
        this.returnEquipmentToInventory();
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
                    + " | armor: " + this.getArmorValue()
                    + " | " + (this.staying ? "staying" : "following")
                    + " | mode: " + this.getMode().id()
                    + " | task: " + (this.activeTask != null ? this.activeTask.describe() : "none")
                    + " | gear: " + this.equipmentSummary()
                    + " | arrows: " + this.countArrows()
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
        if (this.tickCount == 1) {
            // Better pathfinding: open doors, allow more path search effort for long walks.
            this.getNavigation().setCanOpenDoors(true);
            this.getNavigation().setCanFloat(true);
            this.getNavigation().setMaxVisitedNodesMultiplier(1.5F);
            this.getNavigation().updatePathfinderMaxVisitedNodes();
        }
        if (this.autonomyCooldown > 0) this.autonomyCooldown--;
        if (this.scanCooldown > 0) this.scanCooldown--;
        if (this.wanderCooldown > 0) this.wanderCooldown--;
        if (this.lookCooldown > 0) this.lookCooldown--;
        if (this.chatterTimer > 0) this.chatterTimer--;
        if (this.defenseAttackCooldown > 0) this.defenseAttackCooldown--;
        // Wear the best armour available and keep it up to date (also after pickups).
        if (this.tickCount % 20 == 0) {
            this.equipBestArmor();
        }
        // Passive pickup: absorb nearby dropped items and recover our own stuck arrows
        if (this.tickCount % 10 == 0) {
            ItemEntity nearby = this.findNearestItem(3.5D);
            if (nearby != null) {
                this.absorbItem(nearby);
            }
            this.absorbStuckArrows(serverLevel);
        }
        // Auto-eat when hurt (player-like)
        if (this.tickCount % 40 == 0 && this.getHealth() < this.getMaxHealth() - 2.0F) {
            this.tryEatFood();
        }
        this.tickPathing(serverLevel);
        // Self-defense: if hurt recently by a mob, fight back (player-like reaction)
        boolean defending = false;
        LivingEntity attacker = this.getLastHurtByMob();
        if (attacker != null && attacker.isAlive() && !(attacker instanceof Player) && attacker.level() == this.level()) {
            boolean taskHandlesCombat = this.activeTask != null && this.activeTask.handlesCombat();
            if (!taskHandlesCombat) {
                defending = true;
                this.getLookControl().setLookAt(attacker, 30.0F, 30.0F);
                if (!this.tickRangedAttack(serverLevel, attacker)) {
                    if (this.isDrawingBow()) {
                        this.cancelBowDraw();
                    }
                    // Move toward attacker gradually, not instant teleport
                    double d = this.distanceToSqr(attacker);
                    if (d > 4.0D) {
                        this.equipBestWeapon();
                        this.getNavigation().moveTo(attacker, 1.0D);
                    } else {
                        this.equipBestWeapon();
                        if (this.defenseAttackCooldown <= 0) {
                            this.defenseAttackCooldown = 20;
                            this.swing(InteractionHand.MAIN_HAND, net.minecraft.world.item.component.SwingAnimation.DEFAULT, true);
                            this.doHurtTarget(serverLevel, attacker);
                        }
                    }
                }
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
        // Shield stance: raise a shield against nearby threats or incoming arrows.
        this.tickShield(serverLevel);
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
        if (this.staying) {
            // /ai stay pauses automatic mode work until /ai follow or /ai come.
            return false;
        }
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
    output.putBoolean("HasHome", this.homeSet);
    ValueOutput.TypedOutputList<String> waypointsOut = output.list("Waypoints", Codec.STRING);
    for (String waypoint : this.getEncodedWaypoints()) {
        waypointsOut.add(waypoint);
    }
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
        // Old saves had no HasHome flag; fall back to the non-zero coordinate check.
        this.homeSet = input.getBooleanOr("HasHome", !(this.homeX == 0 && this.homeY == 0 && this.homeZ == 0));
        this.staying = input.getBooleanOr("Staying", false);
        this.waypoints.clear();
        for (String rawWaypoint : input.listOrEmpty("Waypoints", Codec.STRING)) {
            this.applyEncodedWaypoint(rawWaypoint);
        }
        this.inventory.fromItemList(input.listOrEmpty("Inventory", ItemStack.CODEC));
        // A task cannot resume after a reload, so put any equipped tool back into the inventory.
        if (this.level() instanceof ServerLevel) {
            this.returnMainHandToInventory();
        }
    }
}
