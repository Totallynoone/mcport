package com.example.voidlight;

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

public class GlowingMossBlockHandler {
    public static final ResourceKey<Block> BLOCK_KEY = ResourceKey.create(Registries.BLOCK, Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "glowing_moss"));
    public static final Block BLOCK = Registry.register(BuiltInRegistries.BLOCK, BLOCK_KEY, new Block(BlockBehaviour.Properties.of().setId(BLOCK_KEY).strength(0.5F, 1.0F).sound(SoundType.GRASS).lightLevel(state -> 15)));
    public static final ResourceKey<Item> BLOCK_ITEM_KEY = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "glowing_moss"));
    public static final Item BLOCK_ITEM = Registry.register(BuiltInRegistries.ITEM, BLOCK_ITEM_KEY, new BlockItem(BLOCK, new Item.Properties().setId(BLOCK_ITEM_KEY).useBlockDescriptionPrefix()));

    public static void register() {
    }
}
