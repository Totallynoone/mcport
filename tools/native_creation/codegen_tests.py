"""GameTest class generator for Native Creation mod specifications.

Generates real, feature-specific Fabric GameTest methods for Minecraft 26.3.
Every method name and assertion is derived from the ModIR; no placeholder
tests are emitted for features that do not exist in the specification.
"""

from __future__ import annotations

import re
from typing import Any

from .ir import FeatureIR, ModIR
from .javahelpers import java_string, pascal_case


def _method_suffix(value: str) -> str:
    plain = pascal_case(value)
    return plain or "Feature"


def gen_gametests(ir: ModIR) -> str:
    """Generate the <Mod>GameTests class with real @GameTest methods."""
    lines: list[str] = []
    lines.append("package " + ir.package + ";")
    lines.append("")
    imports = [
        "net.fabricmc.fabric.api.gametest.v1.GameTest",
        "net.minecraft.gametest.framework.GameTestHelper",
        "net.minecraft.core.BlockPos",
        "net.minecraft.core.registries.BuiltInRegistries",
        "net.minecraft.core.registries.Registries",
        "net.minecraft.resources.Identifier",
        "net.minecraft.resources.ResourceKey",
        "net.minecraft.server.level.ServerLevel",
        "net.minecraft.server.level.ServerPlayer",
        "net.minecraft.world.item.Item",
        "net.minecraft.world.item.ItemStack",
        "net.minecraft.world.level.block.Block",
        "net.minecraft.world.level.block.state.BlockState",
    ]
    for imp in imports:
        lines.append("import " + imp + ";")
    lines.append("")
    lines.append("/** Auto-generated game tests for " + ir.mod_name + " */")
    lines.append("public class " + ir.gametest_class + " {")
    lines.append("")
    has_method = False
    init_id = ir.initializer_class + ".MOD_ID"

    # ------------------------------------------------------------------ items
    for feature in ir.items():
        p = feature.params
        name = p["item_name"]
        suffix = _method_suffix(name)
        has_method = True
        lines.append("    // Item: " + name)
        lines.append("    @GameTest")
        lines.append("    public void testItem" + suffix + "(GameTestHelper helper) {")
        lines.append("        Item item = BuiltInRegistries.ITEM.getValue(")
        lines.append("            Identifier.fromNamespaceAndPath(" + init_id + ", " + java_string(name) + "));")
        lines.append("        if (item == null || item == net.minecraft.world.item.Items.AIR) {")
        lines.append("            helper.fail(\"Item " + name + " is not registered\");")
        lines.append("            return;")
        lines.append("        }")
        stack_size = p.get("stack_size", 64)
        if not p.get("tool") and p.get("durability", 0) <= 0:
            lines.append("        ItemStack stack = new ItemStack(item);")
            lines.append("        if (item.getDefaultMaxStackSize() != " + str(stack_size) + ") {")
            lines.append("            helper.fail(\"Item " + name + " stack size mismatch: expected " + str(stack_size) + "\");")
            lines.append("            return;")
            lines.append("        }")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # ----------------------------------------------------------------- blocks
    for feature in ir.blocks():
        p = feature.params
        name = p["block_name"]
        suffix = _method_suffix(name)
        has_method = True
        lines.append("    // Block: " + name)
        lines.append("    @GameTest")
        lines.append("    public void testBlock" + suffix + "(GameTestHelper helper) {")
        lines.append("        Block block = BuiltInRegistries.BLOCK.getValue(")
        lines.append("            Identifier.fromNamespaceAndPath(" + init_id + ", " + java_string(name) + "));")
        lines.append("        if (block == null || block == net.minecraft.world.level.block.Blocks.AIR) {")
        lines.append("            helper.fail(\"Block " + name + " is not registered\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        BlockPos pos = new BlockPos(1, 2, 1);")
        lines.append("        helper.setBlock(pos, block);")
        lines.append("        BlockState state = helper.getBlockState(pos);")
        lines.append("        if (!state.is(block)) {")
        lines.append("            helper.fail(\"Block " + name + " was not placed\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        float destroySpeed = state.getDestroySpeed(helper.getLevel(), pos);")
        lines.append("        if (Math.abs(destroySpeed - " + repr(float(p["hardness"])) + "F) > 0.001F) {")
        lines.append("            helper.fail(\"Block " + name + " hardness mismatch: expected " + repr(float(p["hardness"])) + " got \" + destroySpeed);")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # ---------------------------------------------------------------- recipes
    for feature in ir.recipes():
        p = feature.params
        name = p["recipe_name"]
        suffix = _method_suffix(name)
        has_method = True
        lines.append("    // Recipe: " + name)
        lines.append("    @GameTest")
        lines.append("    public void testRecipe" + suffix + "(GameTestHelper helper) {")
        lines.append("        ServerLevel level = helper.getLevel();")
        lines.append("        var recipeOpt = level.getServer().getRecipeManager().byKey(")
        lines.append("            ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath(" + init_id + ", " + java_string(name) + ")));")
        lines.append("        if (recipeOpt.isEmpty()) {")
        lines.append("            helper.fail(\"Recipe " + name + " is not loaded\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # --------------------------------------------------------------- commands
    for feature in ir.commands():
        p = feature.params
        name = p["command_name"]
        suffix = _method_suffix(name)
        has_method = True
        lines.append("    // Command: " + name)
        lines.append("    @GameTest")
        lines.append("    public void testCommand" + suffix + "(GameTestHelper helper) {")
        lines.append("        ServerPlayer player = helper.makeMockServerPlayerInLevel();")
        lines.append("        var source = player.createCommandSourceStack();")
        lines.append("        ServerLevel level = helper.getLevel();")
        lines.append("        var cmd = level.getServer().getCommands().getDispatcher().getRoot().getChild(" + java_string(name) + ");")
        lines.append("        if (cmd == null) {")
        lines.append("            helper.fail(\"Command " + name + " is not registered\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # ------------------------------------------------------------------- config
    config_feature = ir.config_feature()
    if config_feature is not None:
        settings = config_feature.params.get("settings", [])
        has_method = True
        config_cls = config_feature.class_name or (pascal_case(ir.mod_id) + "Config")
        lines.append("    // Config defaults and validation")
        lines.append("    @GameTest")
        lines.append("    public void testConfig(GameTestHelper helper) {")
        for setting in settings:
            key = setting["key"]
            stype = setting["type"]
            if stype == "bool":
                default = "true" if setting["default"] else "false"
                check = config_cls + "." + key + " != " + default
            elif stype == "int":
                check = config_cls + "." + key + " != " + str(setting["default"])
            elif stype == "float":
                default = repr(float(setting["default"])) + "F"
                check = "Math.abs(" + config_cls + "." + key + " - " + default + ") > 0.0001F"
            else:
                default = java_string(str(setting["default"]))
                check = "!" + config_cls + "." + key + ".equals(" + default + ")"
            lines.append("        if (" + check + ") {")
            lines.append("            helper.fail(\"Config default mismatch for " + key + "\");")
            lines.append("            return;")
            lines.append("        }")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # ------------------------------------------------------------ creative tab
    for feature in ir.creative_tabs():
        p = feature.params
        name = p["tab_name"]
        suffix = _method_suffix(name)
        has_method = True
        lines.append("    // Creative tab: " + name)
        lines.append("    @GameTest")
        lines.append("    public void testTab" + suffix + "(GameTestHelper helper) {")
        lines.append("        var tab = BuiltInRegistries.CREATIVE_MODE_TAB.getValue(")
        lines.append("            Identifier.fromNamespaceAndPath(" + init_id + ", " + java_string(name) + "));")
        lines.append("        if (tab == null) {")
        lines.append("            helper.fail(\"Creative tab " + name + " is not registered\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # -------------------------------------------------------------------- tags
    for feature in ir.tags():
        p = feature.params
        name = p["tag_name"]
        kind = p["kind"]
        suffix = _method_suffix(kind + "_" + name)
        has_method = True
        registry = "Registries.ITEM" if kind == "item" else "Registries.BLOCK"
        lines.append("    // Tag: " + kind + " " + name)
        lines.append("    @GameTest")
        lines.append("    public void testTag" + suffix + "(GameTestHelper helper) {")
        lines.append("        var tagKey = net.minecraft.tags.TagKey.create(" + registry + ",")
        lines.append("            Identifier.fromNamespaceAndPath(" + init_id + ", " + java_string(name) + "));")
        if kind == "item":
            lines.append("        boolean present = false;")
            lines.append("        for (var ignored : BuiltInRegistries.ITEM.getTagOrEmpty(tagKey)) { present = true; break; }")
        else:
            lines.append("        boolean present = false;")
            lines.append("        for (var ignored : BuiltInRegistries.BLOCK.getTagOrEmpty(tagKey)) { present = true; break; }")
        lines.append("        if (!present) {")
        lines.append("            helper.fail(\"Tag " + kind + ":" + name + " is empty or missing\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # --------------------------------------------------------------- entities
    for feature in ir.entities():
        p = feature.params
        name = p["entity_name"]
        suffix = _method_suffix(name)
        has_method = True
        lines.append("    // Entity: " + name)
        lines.append("    @GameTest")
        lines.append("    public void testEntity" + suffix + "(GameTestHelper helper) {")
        lines.append("        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(")
        lines.append("            Identifier.fromNamespaceAndPath(" + init_id + ", " + java_string(name) + "));")
        lines.append("        if (entityType == null) {")
        lines.append("            helper.fail(\"Entity " + name + " is not registered\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        if (entityType.getCategory() == null) {")
        lines.append("            helper.fail(\"Entity " + name + " has no category\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")
        if p.get("spawn_egg"):
            egg = p["spawn_egg_id"]
            esuffix = _method_suffix(egg)
            has_method = True
            lines.append("    // Spawn egg: " + egg)
            lines.append("    @GameTest")
            lines.append("    public void testSpawnEgg" + esuffix + "(GameTestHelper helper) {")
            lines.append("        Item egg = BuiltInRegistries.ITEM.getValue(")
            lines.append("            Identifier.fromNamespaceAndPath(" + init_id + ", " + java_string(egg) + "));")
            lines.append("        if (egg == null || egg == net.minecraft.world.item.Items.AIR) {")
            lines.append("            helper.fail(\"Spawn egg " + egg + " is not registered\");")
            lines.append("            return;")
            lines.append("        }")
            lines.append("        var entityType = BuiltInRegistries.ENTITY_TYPE.getValue(")
            lines.append("            Identifier.fromNamespaceAndPath(" + init_id + ", " + java_string(name) + "));")
            lines.append("        if (!net.minecraft.world.item.SpawnEggItem.spawnsEntity(new ItemStack(egg), entityType)) {")
            lines.append("            helper.fail(\"Spawn egg " + egg + " does not spawn " + name + "\");")
            lines.append("            return;")
            lines.append("        }")
            lines.append("        helper.succeed();")
            lines.append("    }")
            lines.append("")

    # ------------------------------------------------------------ ai companion
    companion_feature = ir.ai_companion_feature()
    if companion_feature is not None:
        p = companion_feature.params
        has_method = True
        lines.append("    // AI companion: API endpoint and config tests")
        lines.append("    @GameTest")
        lines.append("    public void testAiCompanionApiEndpoint(GameTestHelper helper) {")
        lines.append("        // Test Gemini endpoint: no /chat/completions appended")
        lines.append("        String geminiUrl = \"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent\";")
        lines.append("        String result = AiCompanionApiClient.endpoint(geminiUrl);")
        lines.append("        if (!result.equals(geminiUrl)) {")
        lines.append("            helper.fail(\"Gemini endpoint not routed correctly: \" + result);")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        // Test OpenAI endpoint: /chat/completions appended")
        lines.append("        String openaiUrl = \"https://api.openai.com/v1\";")
        lines.append("        String expected = openaiUrl + \"/chat/completions\";")
        lines.append("        result = AiCompanionApiClient.endpoint(openaiUrl);")
        lines.append("        if (!result.equals(expected)) {")
        lines.append("            helper.fail(\"OpenAI endpoint not routed correctly: \" + result + \", expected \" + expected);")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("    @GameTest")
        lines.append("    public void testAiCompanionIsLocalEndpoint(GameTestHelper helper) {")
        lines.append("        if (!AiCompanionApiClient.isLocalEndpoint(\"http://127.0.0.1:11434/v1\")) {")
        lines.append("            helper.fail(\"Loopback endpoint should be detected as local\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        if (!AiCompanionApiClient.isLocalEndpoint(\"http://localhost:1234/v1\")) {")
        lines.append("            helper.fail(\"Loopback endpoint should be detected as local\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        if (AiCompanionApiClient.isLocalEndpoint(\"https://api.openai.com/v1\")) {")
        lines.append("            helper.fail(\"Public endpoint must not be treated as local\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("    @GameTest")
        lines.append("    public void testAiCompanionConfig(GameTestHelper helper) {")
        lines.append("        if (AiCompanionConfig.companion_name.isEmpty()) {")
        lines.append("            helper.fail(\"Companion name should not be empty\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        if (AiCompanionConfig.api_url.isEmpty()) {")
        lines.append("            helper.fail(\"API URL should not be empty\");")
        lines.append("            return;")
        lines.append("        }")
        # Test rate limit defaults displayed in config describe
        lines.append("        if (AiCompanionConfig.rpm_limit != 15) {")
        lines.append("            helper.fail(\"RPM limit mismatch: expected 15, got \" + AiCompanionConfig.rpm_limit);")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        if (AiCompanionConfig.tpm_limit != 250000) {")
        lines.append("            helper.fail(\"TPM limit mismatch\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        if (AiCompanionConfig.rpd_limit != 500) {")
        lines.append("            helper.fail(\"RPD limit mismatch\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        if (AiCompanionConfig.qps_limit != 1000) {")
        lines.append("            helper.fail(\"QPS limit mismatch\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        helper.succeed();")
        lines.append("    }")

    # --------------------------------------------------------------- fallback
    if not has_method:
        lines.append("    // No features: verify mod initialization")
        lines.append("    @GameTest")
        lines.append("    public void testModLoaded(GameTestHelper helper) {")
        lines.append("        if (" + init_id + " == null || " + init_id + ".isEmpty()) {")
        lines.append("            helper.fail(\"MOD_ID was not initialized\");")
        lines.append("            return;")
        lines.append("        }")
        lines.append("        helper.succeed();")
        lines.append("    }")

    lines.append("}")
    lines.append("")
    return "\n".join(lines)