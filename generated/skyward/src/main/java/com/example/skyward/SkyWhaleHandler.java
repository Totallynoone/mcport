package com.example.skyward;

import net.fabricmc.fabric.api.biome.v1.BiomeModifications;
import net.fabricmc.fabric.api.biome.v1.BiomeSelectors;
import net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents;
import net.fabricmc.fabric.api.object.builder.v1.entity.FabricDefaultAttributeRegistry;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.SpawnEggItem;

public class SkyWhaleHandler {
    public static final ResourceKey<EntityType<?>> ENTITY_KEY = ResourceKey.create(Registries.ENTITY_TYPE, Identifier.fromNamespaceAndPath(SkywardInitializer.MOD_ID, "sky_whale"));
    public static final EntityType<SkyWhaleHandlerEntity> ENTITY = Registry.register(
        BuiltInRegistries.ENTITY_TYPE,
        ENTITY_KEY,
        EntityType.Builder.of(SkyWhaleHandlerEntity::new, MobCategory.CREATURE)
            .sized(8.0F, 6.0F)
            .build(ENTITY_KEY)
    );
    public static final ResourceKey<Item> SPAWN_EGG_KEY = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath(SkywardInitializer.MOD_ID, "sky_whale_spawn_egg"));
    public static final Item SPAWN_EGG = Registry.register(BuiltInRegistries.ITEM, SPAWN_EGG_KEY, new SpawnEggItem(new Item.Properties().setId(SPAWN_EGG_KEY).spawnEgg(ENTITY)));

    public static void register() {
        FabricDefaultAttributeRegistry.register(ENTITY, SkyWhaleHandlerEntity.createAttributes());
        CreativeModeTabEvents.modifyOutputEvent(ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.withDefaultNamespace("spawn_eggs")))
            .register(output -> output.accept(SPAWN_EGG));
    }
}
