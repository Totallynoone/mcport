package com.example.aicompanion;

import com.mojang.serialization.Codec;
import com.mojang.serialization.codecs.RecordCodecBuilder;
import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import net.fabricmc.fabric.api.object.builder.v1.entity.FabricDefaultAttributeRegistry;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.util.datafix.DataFixTypes;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.level.saveddata.SavedData;
import net.minecraft.world.level.saveddata.SavedDataType;

/** Registers the companion entity type, its attributes and spawn helpers. */
public final class AiCompanionRegistry {
    public static final ResourceKey<EntityType<?>> ENTITY_KEY = ResourceKey.create(
            Registries.ENTITY_TYPE,
            Identifier.fromNamespaceAndPath(AicompanionInitializer.MOD_ID, "companion"));

    public static final EntityType<AiCompanionEntity> ENTITY = Registry.register(
            BuiltInRegistries.ENTITY_TYPE,
            ENTITY_KEY,
            EntityType.Builder.of(AiCompanionEntity::new, MobCategory.CREATURE)
                    .sized(0.6F, 1.8F)
                    .build(ENTITY_KEY));

    private AiCompanionRegistry() {
    }

    public static void register() {
        FabricDefaultAttributeRegistry.register(ENTITY, AiCompanionEntity.createAttributes());
    }

    /** Finds the living companion owned by the given player in any dimension. */
    public static AiCompanionEntity findCompanion(MinecraftServer server, UUID ownerUuid) {
        if (server == null || ownerUuid == null) {
            return null;
        }
        for (ServerLevel level : server.getAllLevels()) {
            for (Entity entity : level.getAllEntities()) {
                if (entity instanceof AiCompanionEntity companion
                        && companion.isAlive()
                        && !companion.isRemoved()
                        && ownerUuid.equals(companion.getOwnerUuid())) {
                    return companion;
                }
            }
        }
        return null;
    }

    /** Spawns a new companion next to the player. Returns null if no spot was found. */
    public static AiCompanionEntity spawnFor(ServerPlayer player) {
        ServerLevel level = player.level();
        BlockPos base = player.blockPosition();
        BlockPos target = null;
        for (int radius = 1; radius <= 3 && target == null; radius++) {
            for (int dx = -radius; dx <= radius && target == null; dx++) {
                for (int dz = -radius; dz <= radius && target == null; dz++) {
                    if (Math.abs(dx) != radius && Math.abs(dz) != radius) {
                        continue;
                    }
                    BlockPos candidate = base.offset(dx, 0, dz);
                    if (isSpawnable(level, candidate)) {
                        target = candidate;
                    }
                }
            }
        }
        if (target == null) {
            target = base;
        }
        AiCompanionEntity companion = ENTITY.spawn(level, target, EntitySpawnReason.COMMAND);
        if (companion == null) {
            companion = ENTITY.create(level, EntitySpawnReason.COMMAND);
            if (companion == null) {
                return null;
            }
            companion.snapTo(target.getX() + 0.5D, target.getY(), target.getZ() + 0.5D, player.getYRot(), 0.0F);
            if (!level.addFreshEntity(companion)) {
                return null;
            }
        }
        companion.setOwner(player);
        return companion;
    }

    private static boolean isSpawnable(ServerLevel level, BlockPos pos) {
        return level.getBlockState(pos).isAir()
                && level.getBlockState(pos.above()).isAir()
                && level.getBlockState(pos.below()).isSolidRender();
    }

    // ------------------------------------------------------------- auto respawn

    /** Delay between dying and respawning near the owner (3 seconds). */
    private static final long RESPAWN_DELAY_TICKS = 60L;

    /** What the companion remembers across a death, stored in world data. */
    public record RespawnEntry(long due, String mode, String modeItem, List<String> notes,
                               List<String> waypoints, boolean hasHome, int homeX, int homeY, int homeZ) {
        static final Codec<RespawnEntry> CODEC = RecordCodecBuilder.create(instance -> instance.group(
                Codec.LONG.fieldOf("due").forGetter(RespawnEntry::due),
                Codec.STRING.optionalFieldOf("mode", "wanderer").forGetter(RespawnEntry::mode),
                Codec.STRING.optionalFieldOf("mode_item", "minecraft:oak_log").forGetter(RespawnEntry::modeItem),
                Codec.STRING.listOf().optionalFieldOf("notes", List.of()).forGetter(RespawnEntry::notes),
                Codec.STRING.listOf().optionalFieldOf("waypoints", List.of()).forGetter(RespawnEntry::waypoints),
                Codec.BOOL.optionalFieldOf("has_home", false).forGetter(RespawnEntry::hasHome),
                Codec.INT.optionalFieldOf("home_x", 0).forGetter(RespawnEntry::homeX),
                Codec.INT.optionalFieldOf("home_y", 0).forGetter(RespawnEntry::homeY),
                Codec.INT.optionalFieldOf("home_z", 0).forGetter(RespawnEntry::homeZ)
        ).apply(instance, RespawnEntry::new));
    }

    /** Pending respawns keyed by owner UUID, persisted in the overworld data storage. */
    public static final class RespawnData extends SavedData {
        static final Codec<RespawnData> CODEC = Codec.unboundedMap(Codec.STRING, RespawnEntry.CODEC).xmap(
                map -> {
                    RespawnData data = new RespawnData();
                    for (Map.Entry<String, RespawnEntry> entry : map.entrySet()) {
                        try {
                            data.pending.put(UUID.fromString(entry.getKey()), entry.getValue());
                        } catch (IllegalArgumentException ignored) {
                            // Skip malformed entries.
                        }
                    }
                    return data;
                },
                data -> {
                    Map<String, RespawnEntry> map = new LinkedHashMap<>();
                    data.pending.forEach((uuid, entry) -> map.put(uuid.toString(), entry));
                    return map;
                });
        static final SavedDataType<RespawnData> TYPE = new SavedDataType<>(
                Identifier.fromNamespaceAndPath(AicompanionInitializer.MOD_ID, "companion_respawns"),
                RespawnData::new,
                CODEC,
                DataFixTypes.LEVEL);

        final Map<UUID, RespawnEntry> pending = new HashMap<>();
    }

    private static RespawnData respawnData(MinecraftServer server) {
        return server.overworld().getDataStorage().computeIfAbsent(RespawnData.TYPE);
    }

    /** Called from the companion's die() to schedule an automatic respawn near its owner. */
    public static void queueRespawn(AiCompanionEntity companion) {
        if (companion == null || !AiCompanionConfig.auto_respawn) {
            return;
        }
        UUID ownerUuid = companion.getOwnerUuid();
        if (ownerUuid == null || companion.level().getServer() == null) {
            return;
        }
        MinecraftServer server = companion.level().getServer();
        long due = server.overworld().getGameTime() + RESPAWN_DELAY_TICKS;
        BlockPos home = companion.getHomePos();
        RespawnEntry entry = new RespawnEntry(
                due,
                companion.getMode().id(),
                companion.getModeItem(),
                companion.getNotes(),
                companion.getEncodedWaypoints(),
                companion.hasHome(),
                home.getX(), home.getY(), home.getZ());
        RespawnData data = respawnData(server);
        data.pending.put(ownerUuid, entry);
        data.setDirty();
        ServerPlayer owner = server.getPlayerList().getPlayer(ownerUuid);
        if (owner != null) {
            owner.sendSystemMessage(Component.literal(companion.displayName() + " died! Respawning near you in 3 seconds."));
        }
    }

    /** Server tick hook: brings back dead companions once the delay has passed and the owner is online. */
    public static void tickRespawns(MinecraftServer server) {
        if (server == null || server.getTickCount() % 10 != 0) {
            return;
        }
        RespawnData data = respawnData(server);
        if (data.pending.isEmpty()) {
            return;
        }
        long now = server.overworld().getGameTime();
        boolean changed = false;
        Iterator<Map.Entry<UUID, RespawnEntry>> iterator = data.pending.entrySet().iterator();
        while (iterator.hasNext()) {
            Map.Entry<UUID, RespawnEntry> pending = iterator.next();
            RespawnEntry entry = pending.getValue();
            if (entry.due() > now) {
                continue;
            }
            ServerPlayer owner = server.getPlayerList().getPlayer(pending.getKey());
            if (owner == null) {
                continue; // Respawn as soon as the owner logs back in.
            }
            if (findCompanion(server, owner.getUUID()) != null) {
                iterator.remove();
                changed = true;
                continue;
            }
            AiCompanionEntity spawned = spawnFor(owner);
            if (spawned == null) {
                continue; // No space right now; try again shortly.
            }
            AiCompanionMode mode = AiCompanionMode.parse(entry.mode());
            if (mode != null) {
                spawned.setMode(mode);
            }
            spawned.setModeItem(entry.modeItem());
            for (String note : entry.notes()) {
                spawned.addNote(note);
            }
            for (String waypoint : entry.waypoints()) {
                spawned.applyEncodedWaypoint(waypoint);
            }
            if (entry.hasHome()) {
                spawned.setHome(new BlockPos(entry.homeX(), entry.homeY(), entry.homeZ()));
            }
            spawned.notifyOwner("I'm back! That hurt, but I respawned near you.");
            iterator.remove();
            changed = true;
        }
        if (changed) {
            data.setDirty();
        }
    }
}
