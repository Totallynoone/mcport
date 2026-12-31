package com.example.astraltools;

import net.fabricmc.fabric.api.creativetab.v1.FabricCreativeModeTab;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.CreativeModeTab;
import net.minecraft.world.item.ItemStack;

public class AstralToolsTabHandler {
    public static final ResourceKey<CreativeModeTab> TAB_KEY = ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "astraltools"));
    public static final CreativeModeTab TAB = FabricCreativeModeTab.builder()
        .title(Component.translatable("itemGroup.astraltools.astraltools"))
        .icon(() -> new ItemStack(StarlightIngotHandler.ITEM))
        .displayItems((params, output) -> {
            output.accept(StarlightIngotHandler.ITEM);
            output.accept(NovaSwordHandler.ITEM);
            output.accept(PulsePickaxeHandler.ITEM);
            output.accept(StarforgedAnvilHandler.BLOCK_ITEM);
        })
        .build();

    public static void register() {
        Registry.register(BuiltInRegistries.CREATIVE_MODE_TAB, TAB_KEY, TAB);
    }
}
