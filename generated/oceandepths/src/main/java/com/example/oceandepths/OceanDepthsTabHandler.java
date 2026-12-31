package com.example.oceandepths;

import net.fabricmc.fabric.api.creativetab.v1.FabricCreativeModeTab;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.CreativeModeTab;
import net.minecraft.world.item.ItemStack;

public class OceanDepthsTabHandler {
    public static final ResourceKey<CreativeModeTab> TAB_KEY = ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.fromNamespaceAndPath(OceandepthsInitializer.MOD_ID, "oceandepths"));
    public static final CreativeModeTab TAB = FabricCreativeModeTab.builder()
        .title(Component.translatable("itemGroup.oceandepths.oceandepths"))
        .icon(() -> new ItemStack(MarineShardHandler.ITEM))
        .displayItems((params, output) -> {
            output.accept(MarineShardHandler.ITEM);
            output.accept(OxygenMaskHandler.ITEM);
            output.accept(CoralReefBlockHandler.BLOCK_ITEM);
        })
        .build();

    public static void register() {
        Registry.register(BuiltInRegistries.CREATIVE_MODE_TAB, TAB_KEY, TAB);
    }
}
