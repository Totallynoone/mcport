"""GameTest class generator for Native Creation mod specifications.

Generates Fabric GameTest methods for the mod:

* registry-presence tests for items, block items, blocks and entities;
* recipe tests that look up each generated recipe, match it against its
  ingredients and check the crafted result;
* config tests that load, change, save, reload and reject bad values for each
  config setting;
* command tests that register and execute every command node with actions.

Each test method is public, non-static and void, takes ``GameTestHelper``, and
uses the Fabric ``@GameTest`` annotation, as described in the project worklog.

This class is only generated when ``verification.gametest`` is true (the
default). Set ``"verification": {"gametest": false}`` in the spec to skip it.
"""

from __future__ import annotations

from typing import Any

from .ir import FeatureIR, ModIR
from .javahelpers import java_item_expr, mod_pascal, sanitize_ident
from .util import java_float, java_string

COOKING_RECIPE_TYPES = {
    "smelting": ("SMELTING", "SmeltingRecipe"),
    "blasting": ("BLASTING", "BlastingRecipe"),
    "smoking": ("SMOKING", "SmokingRecipe"),
    "campfire_cooking": ("CAMPFIRE_COOKING", "CampfireCookingRecipe"),
}


def _method(name: str, lines: list[str]) -> list[str]:
    out = ["    @GameTest", "    public void " + name + "(GameTestHelper helper) {"]
    out += ["        " + line for line in lines]
    out.append("        helper.succeed();")
    out.append("    }")
    out.append("")
    return out


def _registry_test(registry: str, kind_label: str, resource_id: str, method: str, mod_id_expr: str) -> list[str]:
    return _method(method, [
        "Identifier id = Identifier.fromNamespaceAndPath(" + mod_id_expr + ", \"" + resource_id + "\");",
        "if (BuiltInRegistries." + registry + ".getValue(id) == null) {",
        "    throw new AssertionError(\"Missing " + kind_label + ": \" + id);",
        "}",
    ])


TOOL_MATERIAL_DAMAGE_BONUS = {
    "wood": 0.0,
    "stone": 1.0,
    "copper": 1.0,
    "iron": 2.0,
    "diamond": 3.0,
    "gold": 0.0,
    "netherite": 4.0,
}


def _tool_tests(ir: ModIR, imports: set[str]) -> list[str]:
    """GameTests for real tool items: stack size, durability, modifiers and components."""
    body: list[str] = []
    mod_id_expr = ir.initializer_class + ".MOD_ID"
    for feature in ir.items():
        tool = feature.params.get("tool")
        if not tool:
            continue
        p = feature.params
        name = p["item_name"]
        expected_damage = tool["attack_damage"] + TOOL_MATERIAL_DAMAGE_BONUS[tool["material"]]
        expected_speed = tool["attack_speed"]
        lines = [
            "Identifier id = Identifier.fromNamespaceAndPath(" + mod_id_expr + ", " + java_string(name) + ");",
            "Item item = BuiltInRegistries.ITEM.getValue(id);",
            "if (item == null) {",
            "    throw new AssertionError(\"Missing tool item: \" + id);",
            "}",
            "ItemStack stack = new ItemStack(item);",
            "if (!stack.isDamageableItem()) {",
            "    throw new AssertionError(\"Tool must be damageable: \" + id);",
            "}",
            "if (stack.getMaxStackSize() != 1) {",
            "    throw new AssertionError(\"Tool max stack size must be 1: \" + id);",
            "}",
            "if (stack.getMaxDamage() != " + str(p["durability"]) + ") {",
            "    throw new AssertionError(\"Unexpected tool durability for \" + id + \": \" + stack.getMaxDamage());",
            "}",
            "if (stack.get(DataComponents.TOOL) == null) {",
            "    throw new AssertionError(\"Missing tool component: \" + id);",
            "}",
            "ItemAttributeModifiers mods = stack.get(DataComponents.ATTRIBUTE_MODIFIERS);",
            "if (mods == null) {",
            "    throw new AssertionError(\"Missing attribute modifiers: \" + id);",
            "}",
            "double damage = mods.compute(Attributes.ATTACK_DAMAGE, 0.0, EquipmentSlot.MAINHAND);",
            "double speed = mods.compute(Attributes.ATTACK_SPEED, 0.0, EquipmentSlot.MAINHAND);",
            "if (Math.abs(damage - (" + java_float(expected_damage) + ")) > 0.001) {",
            "    throw new AssertionError(\"Unexpected attack damage for \" + id + \": \" + damage);",
            "}",
            "if (Math.abs(speed - (" + java_float(expected_speed) + ")) > 0.001) {",
            "    throw new AssertionError(\"Unexpected attack speed for \" + id + \": \" + speed);",
            "}",
        ]
        body += _method("testTool_" + name, lines)
    if body:
        imports.update([
            "net.minecraft.core.component.DataComponents",
            "net.minecraft.world.entity.EquipmentSlot",
            "net.minecraft.world.entity.ai.attributes.Attributes",
            "net.minecraft.world.item.Item",
            "net.minecraft.world.item.ItemStack",
            "net.minecraft.world.item.component.ItemAttributeModifiers",
        ])
    return body


def _recipe_ref_items(refs: list[str]) -> list[str]:
    return ["recipeStack(" + java_string(ref) + ")" for ref in refs]


def _recipe_tests(ir: ModIR, imports: set[str]) -> list[str]:
    mod_id_expr = ir.initializer_class + ".MOD_ID"
    body: list[str] = []
    imports.update([
        "java.util.List",
        "net.minecraft.resources.ResourceKey",
        "net.minecraft.core.registries.Registries",
        "net.minecraft.world.item.Item",
        "net.minecraft.world.item.ItemStack",
        "net.minecraft.world.item.Items",
        "net.minecraft.world.item.crafting.Recipe",
        "net.minecraft.world.item.crafting.RecipeHolder",
        "net.minecraft.world.item.crafting.RecipeManager",
        "net.minecraft.world.item.crafting.RecipeType",
    ])
    for feature in ir.recipes():
        p = feature.params
        recipe_name = p["recipe_name"]
        rtype = p["type"]
        method = "testRecipe_" + recipe_name
        lines: list[str] = [
            "RecipeManager manager = helper.getLevel().recipeAccess();",
            "Identifier id = Identifier.fromNamespaceAndPath(" + mod_id_expr + ", " + java_string(recipe_name) + ");",
            "ResourceKey<Recipe<?>> key = ResourceKey.create(Registries.RECIPE, id);",
            "RecipeHolder<?> holder = manager.byKey(key).orElse(null);",
            "if (holder == null) {",
            "    throw new AssertionError(\"Missing recipe: \" + id);",
            "}",
        ]
        if rtype == "shaped":
            imports.add("net.minecraft.world.item.crafting.CraftingInput")
            imports.add("net.minecraft.world.item.crafting.CraftingRecipe")
            pattern = p["pattern"]
            key_map = p["key"]
            width = len(pattern[0])
            height = len(pattern)
            cells: list[str] = []
            for row in pattern:
                for ch in row:
                    if ch == " ":
                        cells.append("ItemStack.EMPTY")
                    else:
                        cells.append(_recipe_ref_items(key_map[ch])[0])
            lines.append("CraftingInput input = CraftingInput.of(" + str(width) + ", " + str(height) + ", List.of(")
            lines.append("    " + ", ".join(cells))
            lines.append("));")
            lines.append("RecipeHolder<CraftingRecipe> match = manager.getRecipeFor(RecipeType.CRAFTING, input, helper.getLevel()).orElse(null);")
            lines.append("if (match == null || !match.id().equals(key)) {")
            lines.append("    throw new AssertionError(\"Recipe input did not match \" + id + \": \" + (match == null ? \"no match\" : match.id()));")
            lines.append("}")
            lines.append("ItemStack result = match.value().assemble(input);")
        elif rtype == "shapeless":
            imports.add("net.minecraft.world.item.crafting.CraftingInput")
            imports.add("net.minecraft.world.item.crafting.CraftingRecipe")
            ingredients = p["ingredients"]
            cells = [_recipe_ref_items(refs)[0] for refs in ingredients]
            lines.append("CraftingInput input = CraftingInput.of(" + str(len(cells)) + ", 1, List.of(")
            lines.append("    " + ", ".join(cells))
            lines.append("));")
            lines.append("RecipeHolder<CraftingRecipe> match = manager.getRecipeFor(RecipeType.CRAFTING, input, helper.getLevel()).orElse(null);")
            lines.append("if (match == null || !match.id().equals(key)) {")
            lines.append("    throw new AssertionError(\"Recipe input did not match \" + id + \": \" + (match == null ? \"no match\" : match.id()));")
            lines.append("}")
            lines.append("ItemStack result = match.value().assemble(input);")
        else:
            recipe_type, recipe_class = COOKING_RECIPE_TYPES[rtype]
            imports.add("net.minecraft.world.item.crafting.SingleRecipeInput")
            imports.add("net.minecraft.world.item.crafting." + recipe_class)
            ingredient = _recipe_ref_items(p["ingredient"])[0]
            lines.append("SingleRecipeInput input = new SingleRecipeInput(" + ingredient + ");")
            lines.append("RecipeHolder<" + recipe_class + "> match = manager.getRecipeFor(RecipeType." + recipe_type + ", input, helper.getLevel()).orElse(null);")
            lines.append("if (match == null || !match.id().equals(key)) {")
            lines.append("    throw new AssertionError(\"Recipe input did not match \" + id + \": \" + (match == null ? \"no match\" : match.id()));")
            lines.append("}")
            lines.append("ItemStack result = match.value().assemble(input);")
        expected_item = "BuiltInRegistries.ITEM.getValue(Identifier.parse(" + java_string(p["result_id"]) + "))"
        lines += [
            "if (result.getItem() != " + expected_item + ") {",
            "    throw new AssertionError(\"Unexpected recipe result item for \" + id + \": \" + result);",
            "}",
            "if (result.getCount() != " + str(p["count"]) + ") {",
            "    throw new AssertionError(\"Unexpected recipe result count for \" + id + \": \" + result.getCount());",
            "}",
        ]
        body += _method(method, lines)
    return body


def _recipe_helpers() -> list[str]:
    return [
        "    private static ItemStack recipeStack(String ref) {",
        "        Item item;",
        "        if (ref.startsWith(\"#\")) {",
        "            item = null;",
        "            Identifier tagId = Identifier.parse(ref.substring(1));",
        "            for (Holder<Item> holder : BuiltInRegistries.ITEM.getTagOrEmpty(TagKey.create(Registries.ITEM, tagId))) {",
        "                item = holder.value();",
        "                break;",
        "            }",
        "        } else {",
        "            item = BuiltInRegistries.ITEM.getValue(Identifier.parse(ref));",
        "        }",
        "        if (item == null || item == Items.AIR) {",
        "            throw new AssertionError(\"Unknown recipe item reference: \" + ref);",
        "        }",
        "        return new ItemStack(item);",
        "    }",
        "",
    ]


# ---------------------------------------------------------------------------
# Config tests
# ---------------------------------------------------------------------------

def _config_class_name(ir: ModIR, feature: FeatureIR) -> str:
    return feature.class_name or (mod_pascal(ir) + "Config")


def _config_test_method(ir: ModIR, feature: FeatureIR, setting: dict[str, Any], imports: set[str]) -> list[str]:
    cfg = _config_class_name(ir, feature)
    key = setting["key"]
    stype = setting["type"]
    method = "testConfig_" + sanitize_ident(key)
    lines: list[str] = [
        cfg + ".load();",
        "if (!" + cfg + ".getLastErrors().isEmpty()) {",
        "    throw new AssertionError(\"Config.load reported errors: \" + " + cfg + ".getLastErrors());",
        "}",
    ]

    if stype == "bool":
        lines += [
            "boolean before = " + cfg + "." + key + ";",
            "boolean expected = !before;",
            "String next = expected ? \"true\" : \"false\";",
            "if (!" + cfg + ".set(" + java_string(key) + ", next)) {",
            "    throw new AssertionError(\"Config.set rejected a valid boolean for " + key + "\");",
            "}",
            "if (" + cfg + "." + key + " != expected) {",
            "    throw new AssertionError(\"Config value did not change for " + key + "\");",
            "}",
            "if (!readConfig(configFile).contains(" + java_string(key + "=") + " + next)) {",
            "    throw new AssertionError(\"Saved config file does not contain " + key + "=\" + next);",
            "}",
            "if (!" + cfg + ".reload() || " + cfg + "." + key + " != expected) {",
            "    throw new AssertionError(\"Config value did not survive reload for " + key + "\");",
            "}",
            "if (" + cfg + ".set(" + java_string(key) + ", \"maybe\")) {",
            "    throw new AssertionError(\"Config.set accepted an invalid boolean for " + key + "\");",
            "}",
            "if (" + cfg + "." + key + " != expected) {",
            "    throw new AssertionError(\"Rejected config set changed the value for " + key + "\");",
            "}",
        ]
    elif stype == "int":
        amin, amax = setting["min"], setting["max"]
        can_alternate = not (amin is not None and amax is not None and amin == amax)
        if can_alternate:
            upper = str(amax) if amax is not None else "Integer.MAX_VALUE"
            lines += [
                "int before = " + cfg + "." + key + ";",
                "int expected = before < " + upper + " ? before + 1 : before - 1;",
                "String next = String.valueOf(expected);",
                "if (!" + cfg + ".set(" + java_string(key) + ", next)) {",
                "    throw new AssertionError(\"Config.set rejected a valid integer for " + key + "\");",
                "}",
                "if (" + cfg + "." + key + " != expected) {",
                "    throw new AssertionError(\"Config value did not change for " + key + "\");",
                "}",
                "if (!readConfig(configFile).contains(" + java_string(key + "=") + " + next)) {",
                "    throw new AssertionError(\"Saved config file does not contain " + key + "=\" + next);",
                "}",
                "if (!" + cfg + ".reload() || " + cfg + "." + key + " != expected) {",
                "    throw new AssertionError(\"Config value did not survive reload for " + key + "\");",
                "}",
            ]
        lines += [
            "int kept = " + cfg + "." + key + ";",
            "if (" + cfg + ".set(" + java_string(key) + ", \"notanint\")) {",
            "    throw new AssertionError(\"Config.set accepted an invalid integer for " + key + "\");",
            "}",
            "if (" + cfg + "." + key + " != kept) {",
            "    throw new AssertionError(\"Rejected config set changed the value for " + key + "\");",
            "}",
        ]
        oor = None
        if amin is not None and amin > -2147483648:
            oor = str(amin - 1)
        elif amax is not None and amax < 2147483647:
            oor = str(amax + 1)
        if oor is not None:
            lines += [
                "if (" + cfg + ".set(" + java_string(key) + ", " + java_string(oor) + ")) {",
                "    throw new AssertionError(\"Config.set accepted an out-of-range integer for " + key + "\");",
                "}",
                "if (" + cfg + "." + key + " != kept) {",
                "    throw new AssertionError(\"Out-of-range config set changed the value for " + key + "\");",
                "}",
            ]
    elif stype == "float":
        amin, amax = setting["min"], setting["max"]
        can_alternate = not (amin is not None and amax is not None and amin == amax)
        lo_expr = "(" + repr(float(amin)) + "F)" if amin is not None else "(-Float.MAX_VALUE)"
        hi_expr = "(" + repr(float(amax)) + "F)" if amax is not None else "Float.MAX_VALUE"
        if can_alternate:
            lines += [
                "float before = " + cfg + "." + key + ";",
                "float expected = before;",
                "for (float candidate : new float[] {before + 1.0F, before - 1.0F, before + 0.5F, before - 0.5F, before + 1.0E-4F, before - 1.0E-4F}) {",
                "    if (candidate != before && candidate >= " + lo_expr + " && candidate <= " + hi_expr + ") {",
                "        expected = candidate;",
                "        break;",
                "    }",
                "}",
                "if (expected == before) {",
                "    throw new AssertionError(\"No alternate float value is valid for " + key + "\");",
                "}",
                "String next = Float.toString(expected);",
                "if (!" + cfg + ".set(" + java_string(key) + ", next)) {",
                "    throw new AssertionError(\"Config.set rejected a valid number for " + key + "\");",
                "}",
                "if (Float.compare(" + cfg + "." + key + ", expected) != 0) {",
                "    throw new AssertionError(\"Config value did not change for " + key + "\");",
                "}",
                "if (!readConfig(configFile).contains(" + java_string(key + "=") + " + next)) {",
                "    throw new AssertionError(\"Saved config file does not contain " + key + "=\" + next);",
                "}",
                "if (!" + cfg + ".reload() || Float.compare(" + cfg + "." + key + ", expected) != 0) {",
                "    throw new AssertionError(\"Config value did not survive reload for " + key + "\");",
                "}",
            ]
        lines += [
            "float kept = " + cfg + "." + key + ";",
            "if (" + cfg + ".set(" + java_string(key) + ", \"notanumber\")) {",
            "    throw new AssertionError(\"Config.set accepted an invalid number for " + key + "\");",
            "}",
            "if (Float.compare(" + cfg + "." + key + ", kept) != 0 && !Float.isNaN(kept)) {",
            "    throw new AssertionError(\"Rejected config set changed the value for " + key + "\");",
            "}",
        ]
    elif stype == "string":
        lines += [
            "String before = " + cfg + "." + key + ";",
            "String expected = before + \"_gt\";",
            "if (!" + cfg + ".set(" + java_string(key) + ", expected)) {",
            "    throw new AssertionError(\"Config.set rejected a valid string for " + key + "\");",
            "}",
            "if (!expected.equals(" + cfg + "." + key + ")) {",
            "    throw new AssertionError(\"Config value did not change for " + key + "\");",
            "}",
            "if (!" + cfg + ".reload() || !expected.equals(" + cfg + "." + key + ")) {",
            "    throw new AssertionError(\"Config string value did not survive reload for " + key + "\");",
            "}",
            "if (" + cfg + ".set(" + java_string(key) + ", null)) {",
            "    throw new AssertionError(\"Config.set accepted a null string for " + key + "\");",
            "}",
            "if (!expected.equals(" + cfg + "." + key + ")) {",
            "    throw new AssertionError(\"Rejected config set changed the string value for " + key + "\");",
            "}",
        ]
    elif stype == "enum":
        values = setting["values"] or []
        if len(values) >= 2:
            value_list = ", ".join(java_string(v) for v in values)
            lines += [
                "String before = " + cfg + "." + key + ";",
                "String expected = null;",
                "for (String candidate : List.of(" + value_list + ")) {",
                "    if (!candidate.equals(before)) {",
                "        expected = candidate;",
                "        break;",
                "    }",
                "}",
                "if (expected == null) {",
                "    throw new AssertionError(\"No alternate enum value is valid for " + key + "\");",
                "}",
                "if (!" + cfg + ".set(" + java_string(key) + ", expected)) {",
                "    throw new AssertionError(\"Config.set rejected a valid enum value for " + key + "\");",
                "}",
                "if (!expected.equals(" + cfg + "." + key + ")) {",
                "    throw new AssertionError(\"Config value did not change for " + key + "\");",
                "}",
                "if (!readConfig(configFile).contains(" + java_string(key + "=") + " + expected)) {",
                "    throw new AssertionError(\"Saved config file does not contain " + key + "=\" + expected);",
                "}",
                "if (!" + cfg + ".reload() || !expected.equals(" + cfg + "." + key + ")) {",
                "    throw new AssertionError(\"Config enum value did not survive reload for " + key + "\");",
                "}",
            ]
        lines += [
            "String kept = " + cfg + "." + key + ";",
            "if (" + cfg + ".set(" + java_string(key) + ", \"__gt_invalid__\")) {",
            "    throw new AssertionError(\"Config.set accepted an invalid enum value for " + key + "\");",
            "}",
            "if (!kept.equals(" + cfg + "." + key + ")) {",
            "    throw new AssertionError(\"Rejected config set changed the enum value for " + key + "\");",
            "}",
        ]

    imports.update([
        "java.io.IOException",
        "java.nio.file.Files",
        "java.nio.file.Path",
    ])
    if stype == "enum":
        imports.add("java.util.List")
    imports.add("net.fabricmc.loader.api.FabricLoader")

    body = [
        "Path configFile = FabricLoader.getInstance().getConfigDir().resolve(" + java_string(ir.mod_id + ".properties") + ");",
        "byte[] original = snapshotConfig(configFile);",
        "try {",
    ]
    body += ["    " + line for line in lines]
    body += [
        "} finally {",
        "    restoreConfig(configFile, original);",
        "}",
    ]
    return _method(method, body)


def _config_tests(ir: ModIR, imports: set[str]) -> list[str]:
    feature = ir.config_feature()
    if feature is None:
        return []
    body: list[str] = []
    for setting in feature.params["settings"]:
        body += _config_test_method(ir, feature, setting, imports)
    return body


def _config_helpers(ir: ModIR) -> list[str]:
    cfg = _config_class_name(ir, ir.config_feature())  # type: ignore[arg-type]
    return [
        "    private static byte[] snapshotConfig(Path path) {",
        "        try {",
        "            return Files.exists(path) ? Files.readAllBytes(path) : null;",
        "        } catch (IOException e) {",
        "            throw new AssertionError(\"Could not read config file \" + path, e);",
        "        }",
        "    }",
        "",
        "    private static String readConfig(Path path) {",
        "        try {",
        "            return Files.readString(path);",
        "        } catch (IOException e) {",
        "            throw new AssertionError(\"Could not read config file \" + path, e);",
        "        }",
        "    }",
        "",
        "    private static void restoreConfig(Path path, byte[] data) {",
        "        try {",
        "            if (data == null) {",
        "                Files.deleteIfExists(path);",
        "            } else {",
        "                Path parent = path.getParent();",
        "                if (parent != null) {",
        "                    Files.createDirectories(parent);",
        "                }",
        "                Files.write(path, data);",
        "            }",
        "        } catch (IOException e) {",
        "            throw new AssertionError(\"Could not restore config file \" + path, e);",
        "        }",
        "        " + cfg + ".load();",
        "    }",
        "",
    ]


# ---------------------------------------------------------------------------
# Command tests
# ---------------------------------------------------------------------------

def _arg_token(arg: dict[str, Any]) -> tuple[str, str]:
    atype = arg["type"]
    if atype == "string":
        return "\"test\"", "none"
    if atype == "integer":
        lo, hi = arg.get("min"), arg.get("max")
        if lo is not None:
            value = lo
        elif hi is not None and hi < 0:
            value = hi
        else:
            value = 0
        if hi is not None and value > hi:
            value = hi
        if lo is not None and value < lo:
            value = lo
        return str(value), "none"
    if atype == "bool":
        return "true", "none"
    if atype == "entity":
        return "@e[limit=1]", "entity"
    if atype == "player":
        return "@p", "player"
    raise ValueError("unknown command argument type " + atype)


def _command_cases(feature: FeatureIR) -> list[dict[str, Any]]:
    p = feature.params
    cases: list[dict[str, Any]] = []
    counter = [0]

    def visit(node: dict[str, Any], literals: list[str]) -> None:
        if node.get("actions"):
            tokens = list(literals)
            needs_player = False
            needs_entity = False
            for arg in node.get("arguments", []):
                if arg.get("optional", False):
                    continue
                token, need = _arg_token(arg)
                tokens.append(token)
                if need == "player":
                    needs_player = True
                elif need == "entity":
                    needs_entity = True
            label = "_".join(sanitize_ident(part) for part in literals)
            cases.append({
                "method": "testCommand_" + label + "_" + str(counter[0]),
                "invocation": " ".join(tokens),
                "needs_player": needs_player,
                "needs_entity": needs_entity,
            })
            counter[0] += 1
        for sub in node.get("subcommands", []):
            visit(sub, literals + [sub["name"]])

    visit(p, [p["command_name"]])
    return cases


def _command_tests(ir: ModIR, imports: set[str]) -> list[str]:
    imports.update([
        "com.mojang.brigadier.exceptions.CommandSyntaxException",
        "net.minecraft.commands.CommandSourceStack",
        "net.minecraft.server.MinecraftServer",
        "net.minecraft.server.permissions.PermissionSet",
    ])
    body: list[str] = []
    for feature in ir.commands():
        cmd_name = feature.params["command_name"]
        for case in _command_cases(feature):
            if case["needs_player"]:
                imports.add("net.minecraft.server.level.ServerPlayer")
            if case["needs_entity"]:
                imports.update([
                    "net.minecraft.core.BlockPos",
                    "net.minecraft.world.entity.EntitySpawnReason",
                    "net.minecraft.world.entity.EntityType",
                ])
            lines: list[str] = [
                "MinecraftServer server = helper.getLevel().getServer();",
                "CommandSourceStack source = server.createCommandSourceStack()",
                "    .withLevel(helper.getLevel())",
                "    .withMaximumPermission(PermissionSet.ALL_PERMISSIONS);",
                "if (server.getCommands().getDispatcher().getRoot().getChild(" + java_string(cmd_name) + ") == null) {",
                "    throw new AssertionError(\"Command is not registered: " + cmd_name + "\");",
                "}",
            ]
            if case["needs_player"]:
                lines.append("helper.makeMockServerPlayerInLevel();")
            if case["needs_entity"]:
                lines += [
                    "EntityType<?> selectorType = BuiltInRegistries.ENTITY_TYPE.getValue(Identifier.parse(\"minecraft:pig\"));",
                    "if (selectorType == null) { throw new AssertionError(\"Missing vanilla pig entity type\"); }",
                    "selectorType.spawn(helper.getLevel(), helper.absolutePos(new BlockPos(1, 1, 1)), EntitySpawnReason.COMMAND);",
                ]
            lines += [
                "try {",
                "    int result = server.getCommands().getDispatcher().execute(" + java_string(case["invocation"]) + ", source);",
                "    if (result <= 0) {",
                "        throw new AssertionError(\"Command returned \" + result + \": " + case["invocation"].replace("\"", "\\\"") + "\");",
                "    }",
                "} catch (CommandSyntaxException e) {",
                "    throw new AssertionError(\"Command failed: " + case["invocation"].replace("\"", "\\\"") + "\", e);",
                "}",
            ]
            body += _method(case["method"], lines)
    return body



# ---------------------------------------------------------------------------
# Block, entity, creative tab, tag and event tests
# ---------------------------------------------------------------------------

def _test_block_expr(ir: ModIR, ref: str) -> str:
    ns, path = (ref.split(":", 1) if ":" in ref else (ir.mod_id, ref))
    if ns == ir.mod_id:
        handler = ir.block_handler(path)
        if handler is not None:
            return handler[0] + ".BLOCK"
    return "BuiltInRegistries.BLOCK.getValue(Identifier.parse(" + java_string(ref) + "))"


def _block_drop_tests(ir: ModIR, imports: set[str]) -> list[str]:
    body: list[str] = []
    for feature in ir.blocks():
        p = feature.params
        cls = feature.class_name or ""
        name = p["block_name"]
        drops = p["drops"]
        lines = [
            "BlockPos localPos = new BlockPos(1, 1, 1);",
            "BlockPos pos = helper.absolutePos(localPos);",
            "helper.setBlock(localPos, " + cls + ".BLOCK);",
            "List<ItemStack> drops = Block.getDrops(helper.getLevel().getBlockState(pos), helper.getLevel(), pos, null);",
        ]
        if drops["mode"] == "none":
            lines += [
                "if (!drops.isEmpty()) {",
                "    throw new AssertionError(\"Expected no drops for " + name + ", got \" + drops);",
                "}",
            ]
        elif drops["mode"] == "self":
            lines += [
                "int count = countDrops(drops, " + cls + ".BLOCK_ITEM);",
                "if (count != 1) {",
                "    throw new AssertionError(\"Expected one self drop for " + name + ", got \" + count);",
                "}",
            ]
        else:
            for i, entry in enumerate(drops["entries"]):
                if entry["chance"] < 1.0:
                    continue
                item_expr = java_item_expr(ir, entry["item_id"])
                lines += [
                    "int count" + str(i) + " = countDrops(drops, " + item_expr + ");",
                    "if (count" + str(i) + " < " + str(entry["min"]) + " || count" + str(i) + " > " + str(entry["max"]) + ") {",
                    "    throw new AssertionError(\"Unexpected drop count for " + name + ": \" + count" + str(i) + " + \" (\" + drops + \")\");",
                    "}",
                ]
        body += _method("testBlockDrops_" + name, lines)
    if body:
        imports.update([
            "java.util.List",
            "net.minecraft.core.BlockPos",
            "net.minecraft.world.item.Item",
            "net.minecraft.world.item.ItemStack",
            "net.minecraft.world.level.block.Block",
        ])
    return body


def _block_interaction_tests(ir: ModIR, imports: set[str]) -> list[str]:
    body: list[str] = []
    for feature in ir.blocks():
        if not feature.params.get("interaction"):
            continue
        p = feature.params
        cls = feature.class_name or ""
        name = p["block_name"]
        lines = [
            "BlockPos localPos = new BlockPos(1, 1, 1);",
            "BlockPos pos = helper.absolutePos(localPos);",
            "helper.setBlock(localPos, " + cls + ".BLOCK);",
            "ServerPlayer player = helper.makeMockServerPlayerInLevel();",
            "BlockState state = helper.getLevel().getBlockState(pos);",
            "BlockHitResult hit = new BlockHitResult(new Vec3(pos.getX() + 0.5, pos.getY() + 0.5, pos.getZ() + 0.5), Direction.UP, pos, false);",
            "InteractionResult result = ((" + cls + ".CustomBlock) state.getBlock()).useWithoutItem(state, helper.getLevel(), pos, player, hit);",
            "if (!result.consumesAction()) {",
            "    throw new AssertionError(\"Block interaction did not run for " + name + ": \" + result);",
            "}",
        ]
        body += _method("testBlockInteraction_" + name, lines)
    if body:
        imports.update([
            "net.minecraft.core.BlockPos",
            "net.minecraft.core.Direction",
            "net.minecraft.server.level.ServerPlayer",
            "net.minecraft.world.InteractionResult",
            "net.minecraft.world.level.block.state.BlockState",
            "net.minecraft.world.phys.BlockHitResult",
            "net.minecraft.world.phys.Vec3",
        ])
    return body


def _entity_interaction_tests(ir: ModIR, imports: set[str]) -> list[str]:
    body: list[str] = []
    for feature in ir.entities():
        if not feature.params.get("interaction"):
            continue
        p = feature.params
        handler = feature.class_name or ""
        impl = handler + "Entity"
        name = p["entity_name"]
        lines = [
            "BlockPos pos = helper.absolutePos(new BlockPos(1, 1, 1));",
            impl + " entity = " + handler + ".ENTITY.spawn(helper.getLevel(), pos, EntitySpawnReason.COMMAND);",
            "if (entity == null) {",
            "    throw new AssertionError(\"Could not spawn entity " + name + "\");",
            "}",
            "ServerPlayer player = helper.makeMockServerPlayerInLevel();",
            "InteractionResult result = entity.mobInteract(player, InteractionHand.MAIN_HAND);",
            "if (!result.consumesAction()) {",
            "    throw new AssertionError(\"Entity interaction did not run for " + name + ": \" + result);",
            "}",
        ]
        body += _method("testEntityInteraction_" + name, lines)
    if body:
        imports.update([
            "net.minecraft.core.BlockPos",
            "net.minecraft.server.level.ServerPlayer",
            "net.minecraft.world.InteractionHand",
            "net.minecraft.world.InteractionResult",
            "net.minecraft.world.entity.EntitySpawnReason",
        ])
    return body


def _creative_tab_tests(ir: ModIR, imports: set[str]) -> list[str]:
    body: list[str] = []
    for feature in ir.creative_tabs():
        p = feature.params
        cls = feature.class_name or ""
        tab_name = p["tab_name"]
        ordered: list[str] = []
        for ref in p.get("item_ids", []):
            canonical = ref if ":" in ref else ir.mod_id + ":" + ref
            if canonical not in ordered:
                ordered.append(canonical)
        for item in ir.items():
            if item.params.get("creative_tab") == tab_name:
                ref = ir.mod_id + ":" + item.params["item_name"]
                if ref not in ordered:
                    ordered.append(ref)
        for block in ir.blocks():
            if block.params.get("creative_tab") == tab_name:
                ref = ir.mod_id + ":" + block.params["block_name"]
                if ref not in ordered:
                    ordered.append(ref)
        lines = [
            cls + ".TAB.buildContents(new CreativeModeTab.ItemDisplayParameters(helper.getLevel().enabledFeatures(), true, helper.getLevel().registryAccess()));",
            "Collection<ItemStack> items = " + cls + ".TAB.getDisplayItems();",
        ]
        for i, ref in enumerate(ordered):
            expr = java_item_expr(ir, ref)
            lines += [
                "boolean found" + str(i) + " = false;",
                "for (ItemStack stack : items) {",
                "    if (stack.getItem() == " + expr + ") {",
                "        found" + str(i) + " = true;",
                "        break;",
                "    }",
                "}",
                "if (!found" + str(i) + ") {",
                "    throw new AssertionError(\"Creative tab " + tab_name + " is missing " + ref + "\");",
                "}",
            ]
        if not ordered:
            lines.append("if (items == null) { throw new AssertionError(\"Creative tab " + tab_name + " has no item list\"); }")
        body += _method("testCreativeTab_" + tab_name, lines)
    if body:
        imports.update([
            "java.util.Collection",
            "net.minecraft.world.item.CreativeModeTab",
            "net.minecraft.world.item.ItemStack",
        ])
    return body


def _tag_tests(ir: ModIR, imports: set[str]) -> list[str]:
    body: list[str] = []
    for feature in ir.tags():
        p = feature.params
        kind = p["kind"]
        tag_name = p["tag_name"]
        reg = "ITEM" if kind == "item" else "BLOCK"
        type_name = "Item" if kind == "item" else "Block"
        lines = [
            "TagKey<" + type_name + "> tag = TagKey.create(Registries." + reg + ", Identifier.fromNamespaceAndPath(" + ir.initializer_class + ".MOD_ID, " + java_string(tag_name) + "));",
        ]
        for i, value in enumerate(p.get("resolved_values", [])):
            if value.startswith("#"):
                nested_ref = value[1:]
                lines += [
                    "Identifier nestedId" + str(i) + " = Identifier.parse(" + java_string(nested_ref) + ");",
                    "TagKey<" + type_name + "> nested" + str(i) + " = TagKey.create(Registries." + reg + ", nestedId" + str(i) + ");",
                    "boolean nestedHasAny" + str(i) + " = false;",
                    "boolean nestedFound" + str(i) + " = false;",
                    "for (Holder<" + type_name + "> outer : BuiltInRegistries." + reg + ".getTagOrEmpty(tag)) {",
                    "    for (Holder<" + type_name + "> inner : BuiltInRegistries." + reg + ".getTagOrEmpty(nested" + str(i) + ")) {",
                    "        nestedHasAny" + str(i) + " = true;",
                    "        if (outer.value() == inner.value()) {",
                    "            nestedFound" + str(i) + " = true;",
                    "            break;",
                    "        }",
                    "    }",
                    "    if (nestedFound" + str(i) + ") { break; }",
                    "}",
                    "if (!nestedHasAny" + str(i) + ") {",
                    "    throw new AssertionError(\"Nested tag is empty: " + nested_ref + "\");",
                    "}",
                    "if (!nestedFound" + str(i) + ") {",
                    "    throw new AssertionError(\"Tag " + tag_name + " does not include any entry of " + nested_ref + "\");",
                    "}",
                ]
            else:
                expr = java_item_expr(ir, value) if kind == "item" else _test_block_expr(ir, value)
                helper = "itemTagHas" if kind == "item" else "blockTagHas"
                lines += [
                    "if (!" + helper + "(tag, " + expr + ")) {",
                    "    throw new AssertionError(\"Tag " + tag_name + " is missing " + value + "\");",
                    "}",
                ]
        body += _method("testTag_" + kind + "_" + tag_name, lines)
    if body:
        imports.update([
            "net.minecraft.core.registries.Registries",
            "net.minecraft.tags.TagKey",
        ])
        if ir.tags():
            imports.add("net.minecraft.core.Holder")
        kinds = {f.params["kind"] for f in ir.tags()}
        if "item" in kinds:
            imports.add("net.minecraft.world.item.Item")
        if "block" in kinds:
            imports.add("net.minecraft.world.level.block.Block")
    return body


def _tag_helpers(ir: ModIR) -> list[str]:
    kinds = {f.params["kind"] for f in ir.tags()}
    out: list[str] = []
    if "item" in kinds:
        out += [
            "    private static boolean itemTagHas(TagKey<Item> key, Item item) {",
            "        if (item == null) { return false; }",
            "        for (Holder<Item> holder : BuiltInRegistries.ITEM.getTagOrEmpty(key)) {",
            "            if (holder.value() == item) { return true; }",
            "        }",
            "        return false;",
            "    }",
            "",
        ]
    if "block" in kinds:
        out += [
            "    private static boolean blockTagHas(TagKey<Block> key, Block block) {",
            "        if (block == null) { return false; }",
            "        for (Holder<Block> holder : BuiltInRegistries.BLOCK.getTagOrEmpty(key)) {",
            "            if (holder.value() == block) { return true; }",
            "        }",
            "        return false;",
            "    }",
            "",
        ]
    return out


def _event_tests(ir: ModIR, imports: set[str]) -> list[str]:
    body: list[str] = []
    for feature in ir.events():
        p = feature.params
        cls = feature.class_name or ""
        name = p["event_name"]
        trigger = p["trigger"]
        if trigger == "block_break":
            imports.update([
                "net.fabricmc.fabric.api.event.player.PlayerBlockBreakEvents",
                "net.minecraft.core.BlockPos",
                "net.minecraft.server.level.ServerPlayer",
                "net.minecraft.world.level.block.Blocks",
                "net.minecraft.world.level.block.state.BlockState",
            ])
            lines = [
                "BlockPos localPos = new BlockPos(1, 1, 1);",
                "BlockPos pos = helper.absolutePos(localPos);",
                "helper.setBlock(localPos, Blocks.STONE);",
                "ServerPlayer player = helper.makeMockServerPlayerInLevel();",
                "BlockState state = helper.getLevel().getBlockState(pos);",
                "int before = " + cls + ".getTriggerCount();",
                "PlayerBlockBreakEvents.AFTER.invoker().afterBlockBreak(helper.getLevel(), player, pos, state, null);",
                "if (" + cls + ".getTriggerCount() != before + 1) {",
                "    throw new AssertionError(\"Block break event " + name + " did not run\");",
                "}",
            ]
        else:
            imports.update([
                "net.fabricmc.fabric.api.entity.event.v1.ServerLivingEntityEvents",
                "net.minecraft.core.BlockPos",
                "net.minecraft.world.entity.Entity",
                "net.minecraft.world.entity.EntitySpawnReason",
                "net.minecraft.world.entity.EntityType",
                "net.minecraft.world.entity.LivingEntity",
            ])
            lines = [
                "BlockPos pos = helper.absolutePos(new BlockPos(1, 1, 1));",
                "EntityType<?> pigType = BuiltInRegistries.ENTITY_TYPE.getValue(Identifier.parse(\"minecraft:pig\"));",
                "if (pigType == null) { throw new AssertionError(\"Missing vanilla pig entity type\"); }",
                "Entity spawned = pigType.spawn(helper.getLevel(), pos, EntitySpawnReason.COMMAND);",
                "if (!(spawned instanceof LivingEntity living)) { throw new AssertionError(\"Could not spawn pig for event test\"); }",
                "int before = " + cls + ".getTriggerCount();",
                "ServerLivingEntityEvents.AFTER_DEATH.invoker().afterDeath(living, helper.getLevel().damageSources().generic());",
                "if (" + cls + ".getTriggerCount() != before + 1) {",
                "    throw new AssertionError(\"Entity death event " + name + " did not run\");",
                "}",
            ]
        body += _method("testEvent_" + name, lines)
    return body


def gen_gametests(ir: ModIR) -> str:
    """Generate the <Mod>GameTests class for the spec's features."""
    mod_id_expr = ir.initializer_class + ".MOD_ID"
    imports: set[str] = {
        "net.fabricmc.fabric.api.gametest.v1.GameTest",
        "net.minecraft.core.registries.BuiltInRegistries",
        "net.minecraft.gametest.framework.GameTestHelper",
        "net.minecraft.resources.Identifier",
    }
    body: list[str] = []
    for feature in ir.items():
        name = feature.params["item_name"]
        body += _registry_test("ITEM", "item", name, "testItem_" + name, mod_id_expr)
    for feature in ir.blocks():
        name = feature.params["block_name"]
        body += _registry_test("BLOCK", "block", name, "testBlock_" + name, mod_id_expr)
        body += _registry_test("ITEM", "block item", name, "testBlockItem_" + name, mod_id_expr)
    for feature in ir.entities():
        name = feature.params["entity_name"]
        body += _registry_test("ENTITY_TYPE", "entity type", name, "testEntity_" + name, mod_id_expr)
    body += _tool_tests(ir, imports)

    recipe_body = _recipe_tests(ir, imports)
    config_body = _config_tests(ir, imports)
    command_body = _command_tests(ir, imports)
    body += recipe_body
    body += config_body
    body += command_body
    body += _block_drop_tests(ir, imports)
    body += _block_interaction_tests(ir, imports)
    body += _entity_interaction_tests(ir, imports)
    body += _creative_tab_tests(ir, imports)
    body += _tag_tests(ir, imports)
    body += _event_tests(ir, imports)

    helpers: list[str] = []
    if ir.recipes():
        helpers += _recipe_helpers()
        imports.update([
            "net.minecraft.core.Holder",
            "net.minecraft.tags.TagKey",
        ])
    if ir.blocks():
        helpers += [
            "    private static int countDrops(List<ItemStack> drops, Item item) {",
            "        int total = 0;",
            "        for (ItemStack stack : drops) {",
            "            if (stack.getItem() == item) { total += stack.getCount(); }",
            "        }",
            "        return total;",
            "    }",
            "",
        ]
        imports.update([
            "java.util.List",
            "net.minecraft.world.item.Item",
            "net.minecraft.world.item.ItemStack",
        ])
    if ir.tags():
        helpers += _tag_helpers(ir)
    if ir.configs():
        helpers += _config_helpers(ir)

    if not body:
        body = _method("testModLoads", [])

    lines: list[str] = ["package " + ir.package + ";", ""]
    for imp in sorted(imports):
        lines.append("import " + imp + ";")
    lines += [
        "",
        "/** Auto-generated game tests for " + ir.mod_name + ". */",
        "public class " + ir.gametest_class + " {",
        "",
    ]
    lines += body
    lines += helpers
    if helpers and helpers[-1] == "":
        lines.pop()
        lines.append("")
    lines.append("}")
    return "\n".join(lines) + "\n"
