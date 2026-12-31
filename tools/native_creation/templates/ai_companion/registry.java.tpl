package @@PKG@@;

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
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntitySpawnReason;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobCategory;

/** Registers the companion entity type, its attributes and spawn helpers. */
public final class @@P@@Registry {
    public static final ResourceKey<EntityType<?>> ENTITY_KEY = ResourceKey.create(
            Registries.ENTITY_TYPE,
            Identifier.fromNamespaceAndPath(@@INIT@@.MOD_ID, "companion"));

    public static final EntityType<@@P@@Entity> ENTITY = Registry.register(
            BuiltInRegistries.ENTITY_TYPE,
            ENTITY_KEY,
            EntityType.Builder.of(@@P@@Entity::new, MobCategory.CREATURE)
                    .sized(0.6F, 1.8F)
                    .build(ENTITY_KEY));

    private @@P@@Registry() {
    }

    public static void register() {
        FabricDefaultAttributeRegistry.register(ENTITY, @@P@@Entity.createAttributes());
    }

    /** Finds the living companion owned by the given player in any dimension. */
    public static @@P@@Entity findCompanion(MinecraftServer server, UUID ownerUuid) {
        if (server == null || ownerUuid == null) {
            return null;
        }
        for (ServerLevel level : server.getAllLevels()) {
            for (Entity entity : level.getAllEntities()) {
                if (entity instanceof @@P@@Entity companion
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
    public static @@P@@Entity spawnFor(ServerPlayer player) {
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
        @@P@@Entity companion = ENTITY.spawn(level, target, EntitySpawnReason.COMMAND);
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
}
