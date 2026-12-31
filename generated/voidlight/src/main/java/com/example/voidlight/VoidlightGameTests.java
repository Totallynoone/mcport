package com.example.voidlight;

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

/** Auto-generated game tests for Void Light */
public class VoidlightGameTests {

    // Item: lumine_shard
    @GameTest
    public void testItemLumineShard(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "lumine_shard"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item lumine_shard is not registered");
            return;
        }
        ItemStack stack = new ItemStack(item);
        if (item.getDefaultMaxStackSize() != 64) {
            helper.fail("Item lumine_shard stack size mismatch: expected 64");
            return;
        }
        helper.succeed();
    }

    // Item: resonant_gear
    @GameTest
    public void testItemResonantGear(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "resonant_gear"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item resonant_gear is not registered");
            return;
        }
        helper.succeed();
    }

    // Block: glowing_moss
    @GameTest
    public void testBlockGlowingMoss(GameTestHelper helper) {
        Block block = BuiltInRegistries.BLOCK.getValue(
            Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "glowing_moss"));
        if (block == null || block == net.minecraft.world.level.block.Blocks.AIR) {
            helper.fail("Block glowing_moss is not registered");
            return;
        }
        BlockPos pos = new BlockPos(1, 2, 1);
        helper.setBlock(pos, block);
        BlockState state = helper.getBlockState(pos);
        if (!state.is(block)) {
            helper.fail("Block glowing_moss was not placed");
            return;
        }
        float destroySpeed = state.getDestroySpeed(helper.getLevel(), pos);
        if (Math.abs(destroySpeed - 0.5F) > 0.001F) {
            helper.fail("Block glowing_moss hardness mismatch: expected 0.5 got " + destroySpeed);
            return;
        }
        helper.succeed();
    }

    // Block: resonant_crystal
    @GameTest
    public void testBlockResonantCrystal(GameTestHelper helper) {
        Block block = BuiltInRegistries.BLOCK.getValue(
            Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "resonant_crystal"));
        if (block == null || block == net.minecraft.world.level.block.Blocks.AIR) {
            helper.fail("Block resonant_crystal is not registered");
            return;
        }
        BlockPos pos = new BlockPos(1, 2, 1);
        helper.setBlock(pos, block);
        BlockState state = helper.getBlockState(pos);
        if (!state.is(block)) {
            helper.fail("Block resonant_crystal was not placed");
            return;
        }
        float destroySpeed = state.getDestroySpeed(helper.getLevel(), pos);
        if (Math.abs(destroySpeed - 3.0F) > 0.001F) {
            helper.fail("Block resonant_crystal hardness mismatch: expected 3.0 got " + destroySpeed);
            return;
        }
        helper.succeed();
    }

    // Recipe: shard_from_moss
    @GameTest
    public void testRecipeShardFromMoss(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "shard_from_moss")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe shard_from_moss is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: crystal_from_ingot
    @GameTest
    public void testRecipeCrystalFromIngot(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "crystal_from_ingot")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe crystal_from_ingot is not loaded");
            return;
        }
        helper.succeed();
    }

    // Creative tab: voidlight
    @GameTest
    public void testTabVoidlight(GameTestHelper helper) {
        var tab = BuiltInRegistries.CREATIVE_MODE_TAB.getValue(
            Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "voidlight"));
        if (tab == null) {
            helper.fail("Creative tab voidlight is not registered");
            return;
        }
        helper.succeed();
    }

    // Entity: void_wisp
    @GameTest
    public void testEntityVoidWisp(GameTestHelper helper) {
        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(
            Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "void_wisp"));
        if (entityType == null) {
            helper.fail("Entity void_wisp is not registered");
            return;
        }
        if (entityType.getCategory() == null) {
            helper.fail("Entity void_wisp has no category");
            return;
        }
        helper.succeed();
    }

    // Spawn egg: void_wisp_spawn_egg
    @GameTest
    public void testSpawnEggVoidWispSpawnEgg(GameTestHelper helper) {
        Item egg = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "void_wisp_spawn_egg"));
        if (egg == null || egg == net.minecraft.world.item.Items.AIR) {
            helper.fail("Spawn egg void_wisp_spawn_egg is not registered");
            return;
        }
        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(
            Identifier.fromNamespaceAndPath(VoidlightInitializer.MOD_ID, "void_wisp"));
        if (!net.minecraft.world.item.SpawnEggItem.spawnsEntity(new ItemStack(egg), entityType)) {
            helper.fail("Spawn egg void_wisp_spawn_egg does not spawn void_wisp");
            return;
        }
        helper.succeed();
    }

}
