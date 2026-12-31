package com.example.oceandepths;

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

/** Auto-generated game tests for Ocean Depths */
public class OceandepthsGameTests {

    // Item: marine_shard
    @GameTest
    public void testItemMarineShard(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(OceandepthsInitializer.MOD_ID, "marine_shard"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item marine_shard is not registered");
            return;
        }
        ItemStack stack = new ItemStack(item);
        if (item.getDefaultMaxStackSize() != 64) {
            helper.fail("Item marine_shard stack size mismatch: expected 64");
            return;
        }
        helper.succeed();
    }

    // Item: oxygen_mask
    @GameTest
    public void testItemOxygenMask(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(OceandepthsInitializer.MOD_ID, "oxygen_mask"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item oxygen_mask is not registered");
            return;
        }
        helper.succeed();
    }

    // Block: coral_reef
    @GameTest
    public void testBlockCoralReef(GameTestHelper helper) {
        Block block = BuiltInRegistries.BLOCK.getValue(
            Identifier.fromNamespaceAndPath(OceandepthsInitializer.MOD_ID, "coral_reef"));
        if (block == null || block == net.minecraft.world.level.block.Blocks.AIR) {
            helper.fail("Block coral_reef is not registered");
            return;
        }
        BlockPos pos = new BlockPos(1, 2, 1);
        helper.setBlock(pos, block);
        BlockState state = helper.getBlockState(pos);
        if (!state.is(block)) {
            helper.fail("Block coral_reef was not placed");
            return;
        }
        float destroySpeed = state.getDestroySpeed(helper.getLevel(), pos);
        if (Math.abs(destroySpeed - 0.8F) > 0.001F) {
            helper.fail("Block coral_reef hardness mismatch: expected 0.8 got " + destroySpeed);
            return;
        }
        helper.succeed();
    }

    // Recipe: shard_from_quartz
    @GameTest
    public void testRecipeShardFromQuartz(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(OceandepthsInitializer.MOD_ID, "shard_from_quartz")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe shard_from_quartz is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: mask_from_ingots
    @GameTest
    public void testRecipeMaskFromIngots(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(OceandepthsInitializer.MOD_ID, "mask_from_ingots")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe mask_from_ingots is not loaded");
            return;
        }
        helper.succeed();
    }

    // Creative tab: oceandepths
    @GameTest
    public void testTabOceandepths(GameTestHelper helper) {
        var tab = BuiltInRegistries.CREATIVE_MODE_TAB.getValue(
            Identifier.fromNamespaceAndPath(OceandepthsInitializer.MOD_ID, "oceandepths"));
        if (tab == null) {
            helper.fail("Creative tab oceandepths is not registered");
            return;
        }
        helper.succeed();
    }

    // Entity: abyssal_dweller
    @GameTest
    public void testEntityAbyssalDweller(GameTestHelper helper) {
        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(
            Identifier.fromNamespaceAndPath(OceandepthsInitializer.MOD_ID, "abyssal_dweller"));
        if (entityType == null) {
            helper.fail("Entity abyssal_dweller is not registered");
            return;
        }
        if (entityType.getCategory() == null) {
            helper.fail("Entity abyssal_dweller has no category");
            return;
        }
        helper.succeed();
    }

    // Spawn egg: abyssal_dweller_spawn_egg
    @GameTest
    public void testSpawnEggAbyssalDwellerSpawnEgg(GameTestHelper helper) {
        Item egg = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(OceandepthsInitializer.MOD_ID, "abyssal_dweller_spawn_egg"));
        if (egg == null || egg == net.minecraft.world.item.Items.AIR) {
            helper.fail("Spawn egg abyssal_dweller_spawn_egg is not registered");
            return;
        }
        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(
            Identifier.fromNamespaceAndPath(OceandepthsInitializer.MOD_ID, "abyssal_dweller"));
        if (!net.minecraft.world.item.SpawnEggItem.spawnsEntity(new ItemStack(egg), entityType)) {
            helper.fail("Spawn egg abyssal_dweller_spawn_egg does not spawn abyssal_dweller");
            return;
        }
        helper.succeed();
    }

}
