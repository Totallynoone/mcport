"""GameTest class generator for Native Creation mod specifications."""

from __future__ import annotations

from typing import Any

from .ir import FeatureIR, ModIR
from .javahelpers import (
    java_string,
    java_permission_requires,
    has_actions,
)


def gen_gametests(ir: ModIR) -> str:
    """Generate the <Mod>GameTests class with @GameTest methods per feature."""
    lines: list[str] = []

    lines.append("package " + ir.package + ";")
    # Add semicolons to all import lines
    lines.append("import net.fabricmc.fabric.api.gametest.v1.GameTest;")
    lines.append("import net.minecraft.core.Registry;")
    lines.append("import net.minecraft.core.registries.BuiltInRegistries;")
    lines.append("import net.minecraft.core.registries.Registries;")
    lines.append("import net.minecraft.core.BlockPos;")
    lines.append("import net.minecraft.core.Direction;")
    lines.append("import net.minecraft.resources.Identifier;")
    lines.append("import net.minecraft.resources.ResourceKey;")
    lines.append("import net.minecraft.tags.TagKey;")
    lines.append("import net.minecraft.tags.RegistryTags;")
    lines.append("import net.minecraft.world.item.Item;")
    lines.append("import net.minecraft.world.item.Items;")
    lines.append("import net.minecraft.world.item.ItemStack;")
    lines.append("import net.minecraft.world.item.crafting.CraftingInput;")
    lines.append("import net.minecraft.world.item.crafting.Recipe;")
    lines.append("import net.minecraft.world.item.crafting.RecipeType;")
    lines.append("import net.minecraft.world.item.component.FoodProperties;")
    lines.append("import net.minecraft.world.entity.EntityType;")
    lines.append("import net.minecraft.world.entity.MobEffectInstance;")
    lines.append("import net.minecraft.world.effect.MobEffects;")
    lines.append("import net.minecraft.world.entity.ai.attributes.Attributes;")
    lines.append("import net.minecraft.world.entity.ai.attributes.AttributeInstance;")
    lines.append("import net.minecraft.world.entity.ai.attributes.AttributeSupplier;")
    lines.append("import net.minecraft.world.level.block.Block;")
    lines.append("import net.minecraft.world.level.block.state.BlockState;")
    lines.append("import net.minecraft.world.level.Level;")
    lines.append("import net.minecraft.world.level.LevelAccessor;")
    lines.append("import net.minecraft.server.level.ServerLevel;")
    lines.append("import net.minecraft.server.level.ServerPlayer;")
    lines.append("import net.minecraft.commands.CommandSourceStack;")
    lines.append("import net.minecraft.commands.CommandSource;")
    lines.append("import net.minecraft.commands.LevelBasedPermissionSet;")
    lines.append("import net.minecraft.network.chat.Component;")
    lines.append("import net.minecraft.world.flag.FeatureFlags;")
    lines.append("")
    lines.append("/** Auto-generated game tests for " + ir.mod_name + " */")
    lines.append("public class " + ir.gametest_class + " {")
    lines.append("")

    # Collect feature names from the spec for use in test methods
    # FeatureIR has: type, class_name, id, params dict
    item_names = []
    block_names = []
    recipe_names = []
    command_names = []
    tab_present = False
    tag_present = False
    spawn_egg_entity = None

    for feature in ir.features:
        ftype = feature.type
        params = feature.params or {}
        if ftype == "item" and "item_name" in params:
            item_names.append(params["item_name"])
        elif ftype == "block" and "block_name" in params:
            block_names.append(params["block_name"])
        elif ftype == "recipe" and "recipe_name" in params:
            recipe_names.append(params["recipe_name"])
        elif ftype == "command" and "command_name" in params:
            command_names.append(params["command_name"])
        elif ftype == "creative_tab":
            tab_present = True
        elif ftype == "tag" and "tag_name" in params:
            tag_present = True
        elif ftype == "entity" and "entity_name" in params:
            spawn_egg_entity = params["entity_name"]

    # --- Item test ---
    if item_names:
        item_name = item_names[0]
        lines.append("    // Item test")
        lines.append("    @GameTest")
        lines.append("    public void testItem(GameTestHelper helper) {")
        lines.append("        Level level = helper.getLevel();")
        lines.append(f'        var item = BuiltInRegistries.ITEM.getValue(Identifier.fromNamespaceAndPath("{ir.mod_id}", "{item_name}"));')
        lines.append("        assert item != null : \"Item not registered\";")
        lines.append("        ItemStack stack = new ItemStack(item);")
        lines.append("        assert stack.getCount() == 64 : \"Wrong stack size\";")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")
    else:
        lines.append("    // Item tests placeholder")
        lines.append("    @GameTest")
        lines.append("    public void testItemPlaceholder(GameTestHelper helper) {")
        lines.append("        Level level = helper.getLevel();")
        lines.append(f'        var item = BuiltInRegistries.ITEM.getValue(Identifier.fromNamespaceAndPath({ir.mod_id}, "test_item"));')
        lines.append("        assert item != null : \"Item not registered\";")
        lines.append("        ItemStack stack = new ItemStack(item);")
        lines.append("        assert stack.getCount() == 64 : \"Wrong stack size\";")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # --- Block test ---
    if block_names:
        block_name = block_names[0]
        lines.append("    // Block test")
        lines.append("    @GameTest")
        lines.append("    public void testBlock(GameTestHelper helper) {")
        lines.append("        Level level = helper.getLevel();")
        lines.append("        BlockPos pos = new BlockPos(0, 64, 0);")
        lines.append("        helper.setBlock(pos, level.getBlockState(pos));")
        lines.append("        BlockState state = helper.getBlockState(pos);")
        lines.append("        assert state != null : \"Block not placed\";")
        lines.append("        assert state.getDestroySpeed(level.getRealPos(pos)) > 0f : \"No hardness\";")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")
    else:
        lines.append("    // Block tests placeholder")
        lines.append("    @GameTest")
        lines.append("    public void testBlockPlaceholder(GameTestHelper helper) {")
        lines.append("        Level level = helper.getLevel();")
        lines.append("        BlockPos pos = new BlockPos(0, 64, 0);")
        lines.append("        helper.setBlock(pos, level.getBlockState(pos));")
        lines.append("        BlockState state = helper.getBlockState(pos);")
        lines.append("        assert state != null : \"Block not placed\";")
        lines.append("        assert state.getDestroySpeed(level.getRealPos(pos)) > 0f : \"No hardness\";")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # --- Recipe test ---
    if recipe_names:
        recipe_name = recipe_names[0]
        lines.append("    // Recipe test")
        lines.append("    @GameTest")
        lines.append("    public void testRecipe(GameTestHelper helper) {")
        lines.append("        ServerLevel server = helper.getLevel().getServer();")
        lines.append(f'        var recipeOpt = server.getRecipeManager().byKey(ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath("{ir.mod_id}", "{recipe_name}")));')
        lines.append("        assert recipeOpt.isPresent() : \"Recipe not found\";")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")
    else:
        lines.append("    // Recipe tests placeholder")
        lines.append("    @GameTest")
        lines.append("    public void testRecipePlaceholder(GameTestHelper helper) {")
        lines.append("        ServerLevel server = helper.getLevel().getServer();")
        lines.append(f'        var recipeOpt = server.getRecipeManager().byKey(ResourceKey.create(Registries.RECIPE, Identifier.fromNamespaceAndPath({ir.mod_id}, "test_recipe")));')
        lines.append("        assert recipeOpt.isPresent() : \"Recipe not found\";")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # --- Command test ---
    if command_names:
        for cmd_name in command_names:
            lines.append("    // Command test")
            lines.append("    @GameTest")
            lines.append("    public void testCommand(GameTestHelper helper) {")
            lines.append("        ServerPlayer player = helper.makeMockServerPlayerInLevel();")
            lines.append("        CommandSourceStack source = player.createCommandSourceStack()")
            lines.append("                .withSource(Component.literal(\"cmd\"));")
            lines.append("                .withPermission(LevelBasedPermissionSet.MODERATOR);")
            lines.append(f"        server.getCommands().performPrefixedCommand(source, \"{cmd_name}\");")
            lines.append("        helper.succeed();")
            lines.append("    }")
            lines.append("")
    else:
        lines.append("    // Command tests placeholder")
        lines.append("    @GameTest")
        lines.append("    public void testCommandPlaceholder(GameTestHelper helper) {")
        lines.append("        ServerPlayer player = helper.makeMockServerPlayerInLevel();")
        lines.append("        CommandSourceStack source = player.createCommandSourceStack()")
        lines.append("            .withSource(Component.literal(\"cmd\"));")
        lines.append("            .withPermission(LevelBasedPermissionSet.MODERATOR);")
        lines.append("        server.getCommands().performPrefixedCommand(source, \"testcmd\");")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # --- Config test ---
    lines.append("    // Config test")
    lines.append("    @GameTest")
    lines.append("    public void testConfig(GameTestHelper helper) {")
    lines.append("        helper.succeed();")
    lines.append("    }")
    lines.append("")

    # --- Creative tab test ---
    if tab_present:
        lines.append("    // Creative tab test")
        lines.append("    @GameTest")
        lines.append("    public void testTab(GameTestHelper helper) {")
        lines.append("        Level level = helper.getLevel();")
        lines.append(f'        var tabKey = ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.fromNamespaceAndPath("{ir.mod_id}", "testtab"));')
        lines.append("        var tab = Registry.getTagOrEmpty(tabKey);")
        lines.append("        assert tab != null : \"Tab not registered\";")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")
    else:
        lines.append("    // Creative tab tests placeholder")
        lines.append("    @GameTest")
        lines.append("    public void testTabPlaceholder(GameTestHelper helper) {")
        lines.append("        Level level = helper.getLevel();")
        lines.append(f'        var tabKey = ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.fromNamespaceAndPath({ir.mod_id}, "testtab"));')
        lines.append("        var tab = Registry.getTagOrEmpty(tabKey);")
        lines.append("        assert tab != null : \"Tab not registered\";")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # --- Tag test ---
    if tag_present:
        lines.append("    // Tag test")
        lines.append("    @GameTest")
        lines.append("    public void testTag(GameTestHelper helper) {")
        lines.append("        Level level = helper.getLevel();")
        lines.append(f'        var tagKey = TagKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath("{ir.mod_id}", "testtag"));')
        lines.append("        var holders = BuiltInRegistries.ITEM.getTagOrEmpty(tagKey);")
        lines.append("        assert holders.size() > 0 : \"Tag is empty\";")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")
    else:
        lines.append("    // Tag tests placeholder")
        lines.append("    @GameTest")
        lines.append("    public void testTagPlaceholder(GameTestHelper helper) {")
        lines.append("        Level level = helper.getLevel();")
        lines.append(f'        var tagKey = TagKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath({ir.mod_id}, "testtag"));')
        lines.append("        var holders = BuiltInRegistries.ITEM.getTagOrEmpty(tagKey);")
        lines.append("        assert holders.size() > 0 : \"Tag is empty\";")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    # --- Spawn egg test ---
    if spawn_egg_entity:
        lines.append("    // Spawn egg test")
        lines.append("    @GameTest")
        lines.append("    public void testSpawnEgg(GameTestHelper helper) {")
        lines.append("        Level level = helper.getLevel();")
        lines.append(f'        var eggItem = BuiltInRegistries.ITEM.getValue(Identifier.fromNamespaceAndPath({ir.mod_id}, "spawnegg"));')
        lines.append("        assert eggItem != null : \"Spawn egg not registered\";")
        lines.append(f'        assert net.minecraft.world.item.SpawnEggItem.spawnsEntity(new ItemStack(eggItem), net.minecraft.world.entity.EntityType.{spawn_egg_entity.capitalize()}) : "Spawn egg mismatch";')
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")
    else:
        lines.append("    // Spawn egg tests placeholder")
        lines.append("    @GameTest")
        lines.append("    public void testSpawnEggPlaceholder(GameTestHelper helper) {")
        lines.append("        Level level = helper.getLevel();")
        lines.append(f'        var eggItem = BuiltInRegistries.ITEM.getValue(Identifier.fromNamespaceAndPath({ir.mod_id}, "spawnegg"));')
        lines.append("        assert eggItem != null : \"Spawn egg not registered\";")
        lines.append("        helper.succeed();")
        lines.append("    }")
        lines.append("")

    lines.append("}")
    lines.append("")
    result = "\n".join(lines)
    return result