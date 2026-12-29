package com.example.crystal_kit;

import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.Item;

public class CrystalShardHandler {
    public static final ResourceKey<Item> ITEM_KEY = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath("crystal_kit", "crystal_shard"));
    public static final Item ITEM = new Item(new Item.Properties().setId(ITEM_KEY));

    public static void register() {
        Registry.register(BuiltInRegistries.ITEM, ITEM_KEY, ITEM);
    }
}
