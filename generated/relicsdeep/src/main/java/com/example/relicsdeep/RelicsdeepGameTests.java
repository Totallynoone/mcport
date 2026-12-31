package com.example.relicsdeep;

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

/** Auto-generated game tests for Relics of the Deep */
public class RelicsdeepGameTests {

    // Item: ancient_shard
    @GameTest
    public void testItemAncientShard(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "ancient_shard"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item ancient_shard is not registered");
            return;
        }
        ItemStack stack = new ItemStack(item);
        if (item.getDefaultMaxStackSize() != 64) {
            helper.fail("Item ancient_shard stack size mismatch: expected 64");
            return;
        }
        helper.succeed();
    }

    // Item: abyssal_ingot
    @GameTest
    public void testItemAbyssalIngot(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_ingot"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item abyssal_ingot is not registered");
            return;
        }
        ItemStack stack = new ItemStack(item);
        if (item.getDefaultMaxStackSize() != 64) {
            helper.fail("Item abyssal_ingot stack size mismatch: expected 64");
            return;
        }
        helper.succeed();
    }

    // Item: relic_fragment
    @GameTest
    public void testItemRelicFragment(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "relic_fragment"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item relic_fragment is not registered");
            return;
        }
        ItemStack stack = new ItemStack(item);
        if (item.getDefaultMaxStackSize() != 16) {
            helper.fail("Item relic_fragment stack size mismatch: expected 16");
            return;
        }
        helper.succeed();
    }

    // Item: abyssal_crystal
    @GameTest
    public void testItemAbyssalCrystal(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_crystal"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item abyssal_crystal is not registered");
            return;
        }
        ItemStack stack = new ItemStack(item);
        if (item.getDefaultMaxStackSize() != 1) {
            helper.fail("Item abyssal_crystal stack size mismatch: expected 1");
            return;
        }
        helper.succeed();
    }

    // Item: abyssal_sword
    @GameTest
    public void testItemAbyssalSword(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_sword"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item abyssal_sword is not registered");
            return;
        }
        helper.succeed();
    }

    // Item: abyssal_pickaxe
    @GameTest
    public void testItemAbyssalPickaxe(GameTestHelper helper) {
        Item item = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_pickaxe"));
        if (item == null || item == net.minecraft.world.item.Items.AIR) {
            helper.fail("Item abyssal_pickaxe is not registered");
            return;
        }
        helper.succeed();
    }

    // Block: abyssal_ore
    @GameTest
    public void testBlockAbyssalOre(GameTestHelper helper) {
        Block block = BuiltInRegistries.BLOCK.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_ore"));
        if (block == null || block == net.minecraft.world.level.block.Blocks.AIR) {
            helper.fail("Block abyssal_ore is not registered");
            return;
        }
        BlockPos pos = new BlockPos(1, 2, 1);
        helper.setBlock(pos, block);
        BlockState state = helper.getBlockState(pos);
        if (!state.is(block)) {
            helper.fail("Block abyssal_ore was not placed");
            return;
        }
        float destroySpeed = state.getDestroySpeed(helper.getLevel(), pos);
        if (Math.abs(destroySpeed - 3.0F) > 0.001F) {
            helper.fail("Block abyssal_ore hardness mismatch: expected 3.0 got " + destroySpeed);
            return;
        }
        helper.succeed();
    }

    // Block: ancient_relic_block
    @GameTest
    public void testBlockAncientRelicBlock(GameTestHelper helper) {
        Block block = BuiltInRegistries.BLOCK.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "ancient_relic_block"));
        if (block == null || block == net.minecraft.world.level.block.Blocks.AIR) {
            helper.fail("Block ancient_relic_block is not registered");
            return;
        }
        BlockPos pos = new BlockPos(1, 2, 1);
        helper.setBlock(pos, block);
        BlockState state = helper.getBlockState(pos);
        if (!state.is(block)) {
            helper.fail("Block ancient_relic_block was not placed");
            return;
        }
        float destroySpeed = state.getDestroySpeed(helper.getLevel(), pos);
        if (Math.abs(destroySpeed - 3.5F) > 0.001F) {
            helper.fail("Block ancient_relic_block hardness mismatch: expected 3.5 got " + destroySpeed);
            return;
        }
        helper.succeed();
    }

    // Block: abyssal_crystal_block
    @GameTest
    public void testBlockAbyssalCrystalBlock(GameTestHelper helper) {
        Block block = BuiltInRegistries.BLOCK.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_crystal_block"));
        if (block == null || block == net.minecraft.world.level.block.Blocks.AIR) {
            helper.fail("Block abyssal_crystal_block is not registered");
            return;
        }
        BlockPos pos = new BlockPos(1, 2, 1);
        helper.setBlock(pos, block);
        BlockState state = helper.getBlockState(pos);
        if (!state.is(block)) {
            helper.fail("Block abyssal_crystal_block was not placed");
            return;
        }
        float destroySpeed = state.getDestroySpeed(helper.getLevel(), pos);
        if (Math.abs(destroySpeed - 4.0F) > 0.001F) {
            helper.fail("Block abyssal_crystal_block hardness mismatch: expected 4.0 got " + destroySpeed);
            return;
        }
        helper.succeed();
    }

    // Recipe: abyssal_ingot_from_shards
    @GameTest
    public void testRecipeAbyssalIngotFromShards(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_ingot_from_shards")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe abyssal_ingot_from_shards is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: abyssal_sword
    @GameTest
    public void testRecipeAbyssalSword(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_sword")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe abyssal_sword is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: abyssal_pickaxe
    @GameTest
    public void testRecipeAbyssalPickaxe(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_pickaxe")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe abyssal_pickaxe is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: relic_fragment_from_ingot
    @GameTest
    public void testRecipeRelicFragmentFromIngot(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "relic_fragment_from_ingot")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe relic_fragment_from_ingot is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: ancient_relic_block
    @GameTest
    public void testRecipeAncientRelicBlock(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "ancient_relic_block")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe ancient_relic_block is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: relic_fragment_from_block
    @GameTest
    public void testRecipeRelicFragmentFromBlock(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "relic_fragment_from_block")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe relic_fragment_from_block is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: abyssal_crystal_from_fragment
    @GameTest
    public void testRecipeAbyssalCrystalFromFragment(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_crystal_from_fragment")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe abyssal_crystal_from_fragment is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: abyssal_crystal_block
    @GameTest
    public void testRecipeAbyssalCrystalBlock(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_crystal_block")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe abyssal_crystal_block is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: abyssal_crystal_from_block
    @GameTest
    public void testRecipeAbyssalCrystalFromBlock(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_crystal_from_block")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe abyssal_crystal_from_block is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: smelt_ancient_shard
    @GameTest
    public void testRecipeSmeltAncientShard(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "smelt_ancient_shard")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe smelt_ancient_shard is not loaded");
            return;
        }
        helper.succeed();
    }

    // Recipe: blast_ancient_shard
    @GameTest
    public void testRecipeBlastAncientShard(GameTestHelper helper) {
        ServerLevel level = helper.getLevel();
        var recipeOpt = level.getServer().getRecipeManager().byKey(
            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "blast_ancient_shard")));
        if (recipeOpt.isEmpty()) {
            helper.fail("Recipe blast_ancient_shard is not loaded");
            return;
        }
        helper.succeed();
    }

    // Creative tab: relicsdeep
    @GameTest
    public void testTabRelicsdeep(GameTestHelper helper) {
        var tab = BuiltInRegistries.CREATIVE_MODE_TAB.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "relicsdeep"));
        if (tab == null) {
            helper.fail("Creative tab relicsdeep is not registered");
            return;
        }
        helper.succeed();
    }

    // Entity: abyssal_monster
    @GameTest
    public void testEntityAbyssalMonster(GameTestHelper helper) {
        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_monster"));
        if (entityType == null) {
            helper.fail("Entity abyssal_monster is not registered");
            return;
        }
        if (entityType.getCategory() == null) {
            helper.fail("Entity abyssal_monster has no category");
            return;
        }
        helper.succeed();
    }

    // Spawn egg: abyssal_monster_spawn_egg
    @GameTest
    public void testSpawnEggAbyssalMonsterSpawnEgg(GameTestHelper helper) {
        Item egg = BuiltInRegistries.ITEM.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_monster_spawn_egg"));
        if (egg == null || egg == net.minecraft.world.item.Items.AIR) {
            helper.fail("Spawn egg abyssal_monster_spawn_egg is not registered");
            return;
        }
        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(
            Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_monster"));
        if (!net.minecraft.world.item.SpawnEggItem.spawnsEntity(new ItemStack(egg), entityType)) {
            helper.fail("Spawn egg abyssal_monster_spawn_egg does not spawn abyssal_monster");
            return;
        }
        helper.succeed();
    }

}
