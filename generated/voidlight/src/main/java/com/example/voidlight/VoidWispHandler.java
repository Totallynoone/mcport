package com.example.voidlight;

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

public class VoidWispHandler {
    public static final ResourceKey<EntityType<?>> ENTITY_KEY = ResourceKey.create(Registries.ENTITY_TYPE, Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "void_wisp"));
    public static final EntityType<VoidWispHandlerEntity> ENTITY = Registry.register(
        BuiltInRegistries.ENTITY_TYPE,
        ENTITY_KEY,
        EntityType.Builder.of(VoidWispHandlerEntity::new, MobCategory.CREATURE)
            .sized(0.5F, 0.5F)
            .build(ENTITY_KEY)
    );
    public static final ResourceKey<Item> SPAWN_EGG_KEY = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "void_wisp_spawn_egg"));
    public static final Item SPAWN_EGG = Registry.register(BuiltInRegistries.ITEM, SPAWN_EGG_KEY, new SpawnEggItem(new Item.Properties().setId(SPAWN_EGG_KEY).spawnEgg(ENTITY)));

    public static void register() {
        FabricDefaultAttributeRegistry.register(ENTITY, VoidWispHandlerEntity.createAttributes());
        BiomeModifications.addSpawn(BiomeSelectors.foundInOverworld(), MobCategory.CREATURE, ENTITY, 20, 1, 2);
        CreativeModeTabEvents.modifyOutputEvent(ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.withDefaultNamespace("spawn_eggs")))
            .register(output -> output.accept(SPAWN_EGG));
    }
}
