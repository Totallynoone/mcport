package com.example.chronowarp;

import net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.Rarity;

public class TemporalShardHandler {
    public static final ResourceKey<Item> ITEM_KEY = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "temporal_shard"));
    public static final Item ITEM = Registry.register(BuiltInRegistries.ITEM, ITEM_KEY, new Item(new Item.Properties().setId(ITEM_KEY).stacksTo(64).rarity(Rarity.COMMON)));

    public static void register() {
    }
}
