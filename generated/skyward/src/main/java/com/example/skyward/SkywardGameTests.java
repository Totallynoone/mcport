package com.example.skyward;

import net.fabricmc.fabric.api.gametest.v1.GameTest;
import net.minecraft.gametest.framework.GameTestHelper;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;

/** Auto-generated game tests for Skyward */
public class SkywardGameTests {

    // Item: aerial_compass
    @GameTest
    public void testItemAerialCompass(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(SkywardInitializer.MOD_ID, "aerial_compass"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item aerial_compass is not registered");
            return;
        }
        helper.succeed();
    }

    // Item: windrider_boots
    @GameTest
    public void testItemWindriderBoots(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(SkywardInitializer.MOD_ID, "windrider_boots"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item windrider_boots is not registered");
            return;
        }
        helper.succeed();
    }

    // Block: sky_cloud
    @GameTest
    public void testBlockSkyCloud(GameTestHelper helper) {
        Block block = BuiltInRegistries.BLOCK.getValue(
            Identifier.fromNamespaceAndPath(SkywardInitializer.MOD_ID, "sky_cloud"));
        if (block == null || block == net.minecraft.world.level.block.Blocks.AIR) {
            helper.fail("Block sky_cloud is not registered");
            return;
        }
        BlockPos pos = new BlockPos(1, 2, 1);
        helper.setBlock(pos, block);
        BlockState state = helper.getBlockState(pos);
        if (!state.is(block)) {
            helper.fail("Block sky_cloud was not placed");
            return;
        }
        float destroySpeed = state.getDestroySpeed(helper.getLevel(), pos);
        if (Math.abs(destroySpeed - 0.1F) > 0.001F) {
            helper.fail("Block sky_cloud hardness mismatch: expected 0.1 got " + destroySpeed);
            return;
        }
        helper.succeed();
    }

    // Recipe: compass_from_quartz
    @GameTest
    public void testRecipeCompassFromQuartz(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(SkywardInitializer.MOD_ID, "compass_from_quartz")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe compass_from_quartz is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: boots_from_sand
    @GameTest
    public void testRecipeBootsFromSand(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(SkywardInitializer.MOD_ID, "boots_from_sand")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe boots_from_sand is not loaded");
            return;
        }
        helper.succeed();
    }

    // Creative tab: skyward
    @GameTest
    public void testTabSkyward(GameTestHelper helper) {
        var tab = BuiltInRegistries.CREATIVE_MODE_TAB.getValue(
            Identifier.fromNamespaceAndPath(SkywardInitializer.MOD_ID, "skyward"));
        if (tab == null) {
            helper.fail("Creative tab skyward is not registered");
            return;
        }
        helper.succeed();
    }

    // Entity: sky_whale
    @GameTest
    public void testEntitySkyWhale(GameTestHelper helper) {
        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(
            Identifier.fromNamespaceAndPath(SkywardInitializer.MOD_ID, "sky_whale"));
        if (entityType == null) {
            helper.fail("Entity sky_whale is not registered");
            return;
        }
        if (entityType.getCategory() == null) {
            helper.fail("Entity sky_whale has no category");
            return;
        }
        helper.succeed();
    }

    // Spawn egg: sky_whale_spawn_egg
    @GameTest
    public void testSpawnEggSkyWhaleSpawnEgg(GameTestHelper helper) {
        Item egg = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(SkywardInitializer.MOD_ID, "sky_whale_spawn_egg"));
        if (egg == null || egg == net.minecraft.world.item.Items.AIR) {
            helper.fail("Spawn egg sky_whale_spawn_egg is not registered");
            return;
        }
        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(
            Identifier.fromNamespaceAndPath(SkywardInitializer.MOD_ID, "sky_whale"));
        if (!net.minecraft.world.item.SpawnEggItem.spawnsEntity(new ItemStack(egg), entityType)) {
            helper.fail("Spawn egg sky_whale_spawn_egg does not spawn sky_whale");
            return;
        }
        helper.succeed();
    }

}
