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
from .javahelpers import mod_pascal, sanitize_ident
from .util import java_string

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

    recipe_body = _recipe_tests(ir, imports)
    config_body = _config_tests(ir, imports)
    command_body = _command_tests(ir, imports)
    body += recipe_body
    body += config_body
    body += command_body

    helpers: list[str] = []
    if ir.recipes():
        helpers += _recipe_helpers()
        imports.update([
            "net.minecraft.core.Holder",
            "net.minecraft.tags.TagKey",
        ])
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
