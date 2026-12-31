package com.example.astraltools;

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

/** Auto-generated game tests for Astral Tools */
public class AstraltoolsGameTests {

    // Item: starling_ingot
    @GameTest
    public void testItemStarlingIngot(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "starling_ingot"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item starling_ingot is not registered");
            return;
        }
        ItemStack stack = new ItemStack(item);
        if (item.getDefaultMaxStackSize() != 64) {
            helper.fail("Item starling_ingot stack size mismatch: expected 64");
            return;
        }
        helper.succeed();
    }

    // Item: nova_sword
    @GameTest
    public void testItemNovaSword(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "nova_sword"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item nova_sword is not registered");
            return;
        }
        helper.succeed();
    }

    // Item: pulse_pickaxe
    @GameTest
    public void testItemPulsePickaxe(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "pulse_pickaxe"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item pulse_pickaxe is not registered");
            return;
        }
        helper.succeed();
    }

    // Block: starforged_anvil
    @GameTest
    public void testBlockStarforgedAnvil(GameTestHelper helper) {
        Block block = BuiltInRegistries.BLOCK.getValue(
            Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "starforged_anvil"));
        if (block == null || block == net.minecraft.world.level.block.Blocks.AIR) {
            helper.fail("Block starforged_anvil is not registered");
            return;
        }
        BlockPos pos = new BlockPos(1, 2, 1);
        helper.setBlock(pos, block);
        BlockState state = helper.getBlockState(pos);
        if (!state.is(block)) {
            helper.fail("Block starforged_anvil was not placed");
            return;
        }
        float destroySpeed = state.getDestroySpeed(helper.getLevel(), pos);
        if (Math.abs(destroySpeed - 8.0F) > 0.001F) {
            helper.fail("Block starforged_anvil hardness mismatch: expected 8.0 got " + destroySpeed);
            return;
        }
        helper.succeed();
    }

    // Recipe: ingot_from_shards
    @GameTest
    public void testRecipeIngotFromShards(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "ingot_from_shards")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe ingot_from_shards is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: nova_sword
    @GameTest
    public void testRecipeNovaSword(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "nova_sword")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe nova_sword is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: pulse_pickaxe
    @GameTest
    public void testRecipePulsePickaxe(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "pulse_pickaxe")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe pulse_pickaxe is not loaded");
            return;
        }
        helper.succeed();
    }

    // Creative tab: astraltools
    @GameTest
    public void testTabAstraltools(GameTestHelper helper) {
        var tab = BuiltInRegistries.CREATIVE_MODE_TAB.getValue(
            Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "astraltools"));
        if (tab == null) {
            helper.fail("Creative tab astraltools is not registered");
            return;
        }
        helper.succeed();
    }

    // Entity: star_sprite
    @GameTest
    public void testEntityStarSprite(GameTestHelper helper) {
        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(
            Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "star_sprite"));
        if (entityType == null) {
            helper.fail("Entity star_sprite is not registered");
            return;
        }
        if (entityType.getCategory() == null) {
            helper.fail("Entity star_sprite has no category");
            return;
        }
        helper.succeed();
    }

    // Spawn egg: star_sprite_spawn_egg
    @GameTest
    public void testSpawnEggStarSpriteSpawnEgg(GameTestHelper helper) {
        Item egg = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "star_sprite_spawn_egg"));
        if (egg == null || egg == net.minecraft.world.item.Items.AIR) {
            helper.fail("Spawn egg star_sprite_spawn_egg is not registered");
            return;
        }
        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(
            Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "star_sprite"));
        if (!net.minecraft.world.item.SpawnEggItem.spawnsEntity(new ItemStack(egg), entityType)) {
            helper.fail("Spawn egg star_sprite_spawn_egg does not spawn star_sprite");
            return;
        }
        helper.succeed();
    }

}
