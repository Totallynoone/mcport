package com.example.crystal_kit;

import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockBehaviour;

public class CrystalBlockHandler {
    public static final ResourceKey<Block> BLOCK_KEY = ResourceKey.create(Registries.BLOCK, Identifier.fromNamespaceAndPath("crystal_kit", "crystal_block"));
    public static final Block BLOCK = new Block(BlockBehaviour.Properties.of().setId(BLOCK_KEY));
    public static final ResourceKey<Item> BLOCK_ITEM_KEY = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath("crystal_kit", "crystal_block"));
    public static final BlockItem BLOCK_ITEM = new BlockItem(BLOCK, new Item.Properties().setId(BLOCK_ITEM_KEY).useBlockDescriptionPrefix());

    public static void register() {
        Registry.register(BuiltInRegistries.BLOCK, BLOCK_KEY, BLOCK);
        Registry.register(BuiltInRegistries.ITEM, BLOCK_ITEM_KEY, BLOCK_ITEM);
    }
}
