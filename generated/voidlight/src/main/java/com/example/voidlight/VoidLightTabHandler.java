package com.example.voidlight;

import net.fabricmc.fabric.api.creativetab.v1.FabricCreativeModeTab;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.CreativeModeTab;
import net.minecraft.world.item.ItemStack;

public class VoidLightTabHandler {
    public static final ResourceKey<CreativeModeTab> TAB_KEY = ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "voidlight"));
    public static final CreativeModeTab TAB = FabricCreativeModeTab.builder()
        .title(Component.translatable("itemGroup.voidlight.voidlight"))
        .icon(() -> new ItemStack(LumineShardHandler.ITEM))
        .displayItems((params, output) -> {
            output.accept(LumineShardHandler.ITEM);
            output.accept(ResonantGearHandler.ITEM);
            output.accept(GlowingMossBlockHandler.BLOCK_ITEM);
            output.accept(ResonantCrystalHandler.BLOCK_ITEM);
        })
        .build();

    public static void register() {
        Registry.register(BuiltInRegistries.CREATIVE_MODE_TAB, TAB_KEY, TAB);
    }
}
