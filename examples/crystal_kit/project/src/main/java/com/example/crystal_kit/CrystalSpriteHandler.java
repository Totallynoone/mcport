package com.example.crystal_kit;

import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobCategory;

public class CrystalSpriteHandler {
    public static final ResourceKey<EntityType<?>> ENTITY_KEY = ResourceKey.create(Registries.ENTITY_TYPE, Identifier.fromNamespaceAndPath("crystal_kit", "crystal_sprite"));
    public static final EntityType<CrystalSpriteHandlerEntity> ENTITY = EntityType.Builder.of(CrystalSpriteHandlerEntity::new, MobCategory.MISC).sized(0.6F, 1.8F).build(ENTITY_KEY);

    public static void register() {
        Registry.register(BuiltInRegistries.ENTITY_TYPE, ENTITY_KEY, ENTITY);
    }
}
