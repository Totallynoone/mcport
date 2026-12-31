package com.example.chronowarp;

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

/** Auto-generated game tests for Chrono Warp */
public class ChronowarpGameTests {

    // Item: temporal_shard
    @GameTest
    public void testItemTemporalShard(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "temporal_shard"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item temporal_shard is not registered");
            return;
        }
        ItemStack stack = new ItemStack(item);
        if (item.getDefaultMaxStackSize() != 64) {
            helper.fail("Item temporal_shard stack size mismatch: expected 64");
            return;
        }
        helper.succeed();
    }

    // Item: velocity_gloves
    @GameTest
    public void testItemVelocityGloves(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "velocity_gloves"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item velocity_gloves is not registered");
            return;
        }
        helper.succeed();
    }

    // Block: time_distortion
    @GameTest
    public void testBlockTimeDistortion(GameTestHelper helper) {
        Block block = BuiltInRegistries.BLOCK.getValue(
            Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "time_distortion"));
        if (block == null || block == net.minecraft.world.level.block.Blocks.AIR) {
            helper.fail("Block time_distortion is not registered");
            return;
        }
        BlockPos pos = new BlockPos(1, 2, 1);
        helper.setBlock(pos, block);
        BlockState state = helper.getBlockState(pos);
        if (!state.is(block)) {
            helper.fail("Block time_distortion was not placed");
            return;
        }
        float destroySpeed = state.getDestroySpeed(helper.getLevel(), pos);
        if (Math.abs(destroySpeed - 1.0F) > 0.001F) {
            helper.fail("Block time_distortion hardness mismatch: expected 1.0 got " + destroySpeed);
            return;
        }
        helper.succeed();
    }

    // Recipe: shard_from_glow
    @GameTest
    public void testRecipeShardFromGlow(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "shard_from_glow")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe shard_from_glow is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: gloves_from_ingots
    @GameTest
    public void testRecipeGlovesFromIngots(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "gloves_from_ingots")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe gloves_from_ingots is not loaded");
            return;
        }
        helper.succeed();
    }

    // Creative tab: chronowarp
    @GameTest
    public void testTabChronowarp(GameTestHelper helper) {
        var tab = BuiltInRegistries.CREATIVE_MODE_TAB.getValue(
            Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "chronowarp"));
        if (tab == null) {
            helper.fail("Creative tab chronowarp is not registered");
            return;
        }
        helper.succeed();
    }

    // Entity: time_rift
    @GameTest
    public void testEntityTimeRift(GameTestHelper helper) {
        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(
            Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "time_rift"));
        if (entityType == null) {
            helper.fail("Entity time_rift is not registered");
            return;
        }
        if (entityType.getCategory() == null) {
            helper.fail("Entity time_rift has no category");
            return;
        }
        helper.succeed();
    }

    // Spawn egg: time_rift_spawn_egg
    @GameTest
    public void testSpawnEggTimeRiftSpawnEgg(GameTestHelper helper) {
        Item egg = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "time_rift_spawn_egg"));
        if (egg == null || egg == net.minecraft.world.item.Items.AIR) {
            helper.fail("Spawn egg time_rift_spawn_egg is not registered");
            return;
        }
        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(
            Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "time_rift"));
        if (!net.minecraft.world.item.SpawnEggItem.spawnsEntity(new ItemStack(egg), entityType)) {
            helper.fail("Spawn egg time_rift_spawn_egg does not spawn time_rift");
            return;
        }
        helper.succeed();
    }

}
