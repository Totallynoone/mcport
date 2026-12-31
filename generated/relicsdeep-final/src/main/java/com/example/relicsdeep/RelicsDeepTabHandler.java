package com.example.relicsdeep;

import net.fabricmc.fabric.api.creativetab.v1.FabricCreativeModeTab;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.CreativeModeTab;
import net.minecraft.world.item.ItemStack;

public class RelicsDeepTabHandler {
    public static final ResourceKey<CreativeModeTab> TAB_KEY = ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "relicsdeep"));
    public static final CreativeModeTab TAB = FabricCreativeModeTab.builder()
        .title(Component.translatable("itemGroup.relicsdeep.relicsdeep"))
        .icon(() -> new ItemStack(AncientShardHandler.ITEM))
        .displayItems((params, output) -> {
            output.accept(AncientShardHandler.ITEM);
            output.accept(AbyssalIngotHandler.ITEM);
            output.accept(RelicFragmentHandler.ITEM);
            output.accept(AbyssalCrystalHandler.ITEM);
            output.accept(AbyssalOreBlockHandler.BLOCK_ITEM);
            output.accept(AbyssalSwordHandler.ITEM);
            output.accept(AbyssalPickaxeHandler.ITEM);
            output.accept(AncientRelicBlockHandler.BLOCK_ITEM);
            output.accept(AbyssalCrystalBlockHandler.BLOCK_ITEM);
        })
        .build();

    public static void register() {
        Registry.register(BuiltInRegistries.CREATIVE_MODE_TAB, TAB_KEY, TAB);
    }
}
