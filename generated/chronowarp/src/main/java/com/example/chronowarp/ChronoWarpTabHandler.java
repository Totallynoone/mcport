package com.example.chronowarp;

import net.fabricmc.fabric.api.creativetab.v1.FabricCreativeModeTab;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.CreativeModeTab;
import net.minecraft.world.item.ItemStack;

public class ChronoWarpTabHandler {
    public static final ResourceKey<CreativeModeTab> TAB_KEY = ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "chronowarp"));
    public static final CreativeModeTab TAB = FabricCreativeModeTab.builder()
        .title(Component.translatable("itemGroup.chronowarp.chronowarp"))
        .icon(() -> new ItemStack(TemporalShardHandler.ITEM))
        .displayItems((params, output) -> {
            output.accept(TemporalShardHandler.ITEM);
            output.accept(VelocityGlovesHandler.ITEM);
            output.accept(TimeDistortionBlockHandler.BLOCK_ITEM);
        })
        .build();

    public static void register() {
        Registry.register(BuiltInRegistries.CREATIVE_MODE_TAB, TAB_KEY, TAB);
    }
}
