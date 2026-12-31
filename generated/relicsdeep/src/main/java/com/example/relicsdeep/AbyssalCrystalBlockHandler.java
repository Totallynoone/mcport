package com.example.relicsdeep;

import net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.BlockItem;
import net.minecraft.world.item.Item;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.state.BlockBehaviour;

public class AbyssalCrystalBlockHandler {
    public static final ResourceKey<Block> BLOCK_KEY = ResourceKey.create(Registries.BLOCK, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_crystal_block"));
    public static final Block BLOCK = Registry.register(BuiltInRegistries.BLOCK, BLOCK_KEY, new Block(BlockBehaviour.Properties.of().setId(BLOCK_KEY).strength(4.0F, 8.0F).sound(SoundType.GLASS).lightLevel(state -> 10)));
    public static final ResourceKey<Item> BLOCK_ITEM_KEY = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_crystal_block"));
    public static final Item BLOCK_ITEM = Registry.register(BuiltInRegistries.ITEM, BLOCK_ITEM_KEY, new BlockItem(BLOCK, new Item.Properties().setId(BLOCK_ITEM_KEY).useBlockDescriptionPrefix()));

    public static void register() {
    }
}
