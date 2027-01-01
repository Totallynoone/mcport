package com.example.aicompanion;

import net.fabricmc.fabric.api.gametest.v1.GameTest;
import net.minecraft.gametest.framework.GameTestHelper;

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
}
