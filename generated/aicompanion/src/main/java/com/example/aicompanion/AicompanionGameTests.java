package com.example.aicompanion;

import net.fabricmc.fabric.api.gametest.v1.GameTest;
import net.minecraft.core.BlockPos;
import net.minecraft.gametest.framework.GameTestHelper;
import net.minecraft.world.entity.EquipmentSlot;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;

/** Game tests for the script-based AI Companion. */
public class AicompanionGameTests {
    @GameTest
    public void testCompanionConfig(GameTestHelper helper) {
        if (AiCompanionConfig.companion_name == null || AiCompanionConfig.companion_name.isEmpty()) {
            helper.fail("Companion name should not be empty");
            return;
        }
        if (AiCompanionConfig.action_radius < 4 || AiCompanionConfig.action_radius > 32) {
            helper.fail("Action radius out of range: " + AiCompanionConfig.action_radius);
            return;
        }
        if (!AiCompanionConfig.describe().contains("script-only")) {
            helper.fail("Config should describe script-only mode");
            return;
        }
        helper.succeed();
    }

    @GameTest
    public void testNoApiConfiguration(GameTestHelper helper) {
        if (AiCompanionConfig.set("api_url", "https://example.invalid/v1")) {
            helper.fail("api_url must not be configurable anymore");
            return;
        }
        if (AiCompanionConfig.set("api_keys", "sk-test")) {
            helper.fail("api_keys must not be configurable anymore");
            return;
        }
        if (AiCompanionConfig.set("model", "gpt-4o-mini")) {
            helper.fail("model must not be configurable anymore");
            return;
        }
        if (AiCompanionConfig.set("action_radius", "999")) {
            helper.fail("Out-of-range action_radius should be rejected");
            return;
        }
        if (AiCompanionConfig.set("chatter", "maybe")) {
            helper.fail("Invalid boolean for chatter should be rejected");
            return;
        }
        if (AiCompanionConfig.set("auto_respawn", "maybe")) {
            helper.fail("Invalid boolean for auto_respawn should be rejected");
            return;
        }
        if (!AiCompanionConfig.describe().contains("auto_respawn=") || !AiCompanionConfig.describe().contains("chatter=")) {
            helper.fail("Config summary should include auto_respawn and chatter");
            return;
        }
        helper.succeed();
    }

    @GameTest
    public void testScriptTasks(GameTestHelper helper) {
        if (AiCompanionTask.resolveBlock("stone") == null || AiCompanionTask.resolveItem("oak_log") == null) {
            helper.fail("Vanilla block/item lookup failed");
            return;
        }
        AiCompanionTask attackPlayer = AiCompanionTask.attack("player", 1);
        if (!attackPlayer.isFinished()) {
            helper.fail("Companion must refuse to attack players");
            return;
        }
        AiCompanionTask attackZombie = AiCompanionTask.attack("zombie", 1);
        if (attackZombie.isFinished()) {
            helper.fail("Attacking a zombie should create a runnable task");
            return;
        }
        AiCompanionTask mineStone = AiCompanionTask.mineBlock("stone", 2);
        if (mineStone.isFinished()) {
            helper.fail("Mining stone should create a runnable task");
            return;
        }
        helper.succeed();
    }

    @GameTest
    public void testModesAndResourceIds(GameTestHelper helper) {
        if (AiCompanionMode.parse("miner") != AiCompanionMode.MINER) {
            helper.fail("'miner' should map to MINER mode");
            return;
        }
        if (AiCompanionMode.parse("attack") != AiCompanionMode.GUARD) {
            helper.fail("'attack' should map to GUARD mode");
            return;
        }
        if (AiCompanionMode.parse("give") != AiCompanionMode.QUARTERMASTER) {
            helper.fail("'give' should map to QUARTERMASTER mode");
            return;
        }
        if (AiCompanionMode.parse("definitely_not_a_mode") != null) {
            helper.fail("Unknown modes should not parse");
            return;
        }
        if (!AiCompanionMode.ids().contains("quartermaster") || !AiCompanionMode.ids().contains("miner")) {
            helper.fail("Mode id list is incomplete");
            return;
        }
        if (AiCompanionTask.resolveItem("minecraft:oak_wood") == null) {
            helper.fail("Full Minecraft item ids must resolve");
            return;
        }
        if (!AiCompanionTask.sourceBlocksForItem("minecraft:oak_wood").contains("minecraft:oak_wood")) {
            helper.fail("oak_wood should be gathered from its own block");
            return;
        }
        if (!AiCompanionTask.sourceBlocksForItem("diamond").contains("diamond_ore")) {
            helper.fail("diamond should map to diamond_ore");
            return;
        }
        AiCompanionTask giveWood = AiCompanionTask.give("minecraft:oak_wood", 2);
        if (giveWood.isFinished()) {
            helper.fail("Give task with a valid item id should be runnable");
            return;
        }
        AiCompanionTask giveUnknown = AiCompanionTask.give("minecraft:not_a_real_item", 1);
        if (!giveUnknown.isFinished()) {
            helper.fail("Give task with an unknown item should fail immediately");
            return;
        }
        AiCompanionTask autoMine = AiCompanionTask.autoMine(3);
        if (autoMine.isFinished()) {
            helper.fail("Auto-mine task should be runnable");
            return;
        }
        helper.succeed();
    }

    @GameTest
    public void testEquipmentWaypointsAndNavigationHelpers(GameTestHelper helper) {
        if (!AiCompanionEntity.isShield(new ItemStack(Items.SHIELD))) {
            helper.fail("Shield item should be detected as a shield");
            return;
        }
        if (AiCompanionEntity.isShield(new ItemStack(Items.IRON_SWORD))) {
            helper.fail("A sword must not be treated as a shield");
            return;
        }
        if (!AiCompanionEntity.isArrow(new ItemStack(Items.ARROW))) {
            helper.fail("Arrow should be detected as ammo");
            return;
        }
        double leather = AiCompanionEntity.armorScore(new ItemStack(Items.LEATHER_CHESTPLATE), EquipmentSlot.CHEST);
        double iron = AiCompanionEntity.armorScore(new ItemStack(Items.IRON_CHESTPLATE), EquipmentSlot.CHEST);
        if (leather <= 0.0D || iron <= leather) {
            helper.fail("Iron chestplate should score higher than leather: " + leather + " vs " + iron);
            return;
        }
        if (AiCompanionEntity.armorScore(new ItemStack(Items.IRON_CHESTPLATE), EquipmentSlot.HEAD) != 0.0D) {
            helper.fail("Chestplate must not score for the head slot");
            return;
        }
        String encoded = AiCompanionEntity.encodeWaypoint("cave", new BlockPos(12, 64, -7));
        AiCompanionEntity.WaypointData decoded = AiCompanionEntity.parseWaypoint(encoded);
        if (decoded == null || !decoded.name().equals("cave") || !decoded.pos().equals(new BlockPos(12, 64, -7))) {
            helper.fail("Waypoint encoding/decoding failed: " + encoded);
            return;
        }
        if (AiCompanionEntity.parseWaypoint("broken") != null) {
            helper.fail("Malformed waypoint strings should not parse");
            return;
        }
        if (!AiCompanionEntity.cleanWaypointName("  My Base  ").equals("my base")) {
            helper.fail("Waypoint names should normalize to lowercase");
            return;
        }
        AiCompanionTask waypointTask = AiCompanionTask.goWaypoint("cave", new BlockPos(12, 64, -7));
        if (waypointTask.isFinished() || !waypointTask.describe().contains("cave")) {
            helper.fail("Go-to-waypoint task should be runnable and describe its target");
            return;
        }
        if (!AiCompanionTask.attack("zombie", 1).handlesCombat() || AiCompanionTask.chopTree(1).handlesCombat()) {
            helper.fail("Only attack tasks should claim combat handling");
            return;
        }
        helper.succeed();
    }
}
