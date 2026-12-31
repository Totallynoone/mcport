package com.example.aicompanion;

import com.google.gson.JsonArray;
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

/** Auto-generated game tests for AI Companion */
public class AicompanionGameTests {

    // AI companion: API endpoint and config tests
    @GameTest
    public void testAiCompanionApiEndpoint(GameTestHelper helper) {
        // Test Gemini endpoint: no /chat/completions appended
        String geminiUrl = "https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent";
        String result = AiCompanionApiClient.endpoint(geminiUrl);
        if (!result.equals(geminiUrl)) {
            helper.fail("Gemini endpoint not routed correctly: " + result);
            return;
        }
        // Test OpenAI endpoint: /chat/completions appended
        String openaiUrl = "https://api.openai.com/v1";
        String expected = openaiUrl + "/chat/completions";
        result = AiCompanionApiClient.endpoint(openaiUrl);
        if (!result.equals(expected)) {
            helper.fail("OpenAI endpoint not routed correctly: " + result + ", expected " + expected);
            return;
        }
        helper.succeed();
    }
    @GameTest
    public void testAiCompanionIsLocalEndpoint(GameTestHelper helper) {
        if (!AiCompanionApiClient.isLocalEndpoint("http://127.0.0.1:11434/v1")) {
            helper.fail("Loopback endpoint should be detected as local");
            return;
        }
        if (!AiCompanionApiClient.isLocalEndpoint("http://localhost:1234/v1")) {
            helper.fail("Loopback endpoint should be detected as local");
            return;
        }
        if (AiCompanionApiClient.isLocalEndpoint("https://api.openai.com/v1")) {
            helper.fail("Public endpoint must not be treated as local");
            return;
        }
        helper.succeed();
    }
    @GameTest
    public void testAiCompanionConfig(GameTestHelper helper) {
        if (AiCompanionConfig.companion_name.isEmpty()) {
            helper.fail("Companion name should not be empty");
            return;
        }
        if (AiCompanionConfig.api_url.isEmpty()) {
            helper.fail("API URL should not be empty");
            return;
        }
        if (AiCompanionConfig.rpm_limit != 15) {
            helper.fail("RPM limit mismatch: expected 15, got " + AiCompanionConfig.rpm_limit);
            return;
        }
        if (AiCompanionConfig.tpm_limit != 250000) {
            helper.fail("TPM limit mismatch");
            return;
        }
        if (AiCompanionConfig.rpd_limit != 500) {
            helper.fail("RPD limit mismatch");
            return;
        }
        if (AiCompanionConfig.qps_limit != 1000) {
            helper.fail("QPS limit mismatch");
            return;
        }
        helper.succeed();
    }

    @GameTest
    public void testToolResolution(GameTestHelper helper) {
        if (AiCompanionTask.resolveItem("oak_log") == null) {
            helper.fail("oak_log should resolve to an item");
            return;
        }
        if (AiCompanionTask.resolveItem("not_a_real_item") != null) {
            helper.fail("unknown items must resolve to null");
            return;
        }
        if (AiCompanionTask.resolveBlock("stone") == null) {
            helper.fail("stone should resolve to a block");
            return;
        }
        if (AiCompanionTask.resolveBlock("not_a_real_block") != null) {
            helper.fail("unknown blocks must resolve to null");
            return;
        }
        if (AiCompanionTask.resolveEntityType("zombie") == null) {
            helper.fail("zombie should resolve to an entity type");
            return;
        }
        Identifier id = AiCompanionTask.parseId("oak_log");
        if (id == null || !id.toString().equals("minecraft:oak_log")) {
            helper.fail("parseId should add the minecraft namespace");
            return;
        }
        helper.succeed();
    }

    @GameTest
    public void testTextToolCallFallback(GameTestHelper helper) {
        JsonArray calls = AiCompanionApiClient.parseTextToolCall("{\"tool\":\"chop_tree\",\"arguments\":{\"count\":3}}", 0);
        if (calls == null || calls.size() != 1) {
            helper.fail("plain-text JSON tool call should parse");
            return;
        }
        String name = calls.get(0).getAsJsonObject().getAsJsonObject("function").get("name").getAsString();
        if (!"chop_tree".equals(name)) {
            helper.fail("wrong tool name: " + name);
            return;
        }
        helper.succeed();
    }

    @GameTest
    public void testConfigKeyRoundTrip(GameTestHelper helper) {
        boolean saved = AiCompanionConfig.set("api_key", "test-key-123");
        boolean reloaded = AiCompanionConfig.reload();
        String active = AiCompanionConfig.activeApiKey();
        AiCompanionConfig.set("api_key", "");
        AiCompanionConfig.reload();
        if (!saved || !reloaded || !"test-key-123".equals(active)) {
            helper.fail("api_key did not survive save and reload (saved=" + saved + ", reloaded=" + reloaded + ", active=" + active + ")");
            return;
        }
        helper.succeed();
    }
}
