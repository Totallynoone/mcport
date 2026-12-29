"""Java source and Gradle project file generation for Native Creation."""

from __future__ import annotations

from typing import Any

from .constants import DATA_DIR, GENERATOR_VERSION, SOUND_TYPE_NAMES
from .ir import FeatureIR, ModIR
from .javahelpers import (
    actions_class,
    emit_actions,
    java_effect_expr,
    java_item_expr,
    java_map_color,
    java_permission_requires,
    java_rarity,
    java_sound_type,
    java_tool_material,
    mod_pascal,
    pkg_dir,
)
from .util import (
    java_float,
    java_string,
    load_version_profile,
    pascal_case,
    split_resource_id,
    title_case,
)

MIT_LICENSE = """MIT License

Copyright (c) MCPort Native Creation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


def _java_file(pkg: str, name: str, lines: list[str]) -> str:
    return "src/main/java/" + pkg.replace(".", "/") + "/" + name + ".java"


def _class_header(pkg: str, imports: list[str], class_decl: str) -> list[str]:
    lines = ["package " + pkg + ";", ""]
    if imports:
        for imp in sorted(set(imports)):
            lines.append("import " + imp + ";")
        lines.append("")
    lines.append(class_decl)
    return lines


# ---------------------------------------------------------------------------
# Build files
# ---------------------------------------------------------------------------


def generate_build_files(ir: ModIR) -> dict[str, bytes]:
    profile = load_version_profile(ir.mc_version)
    files: dict[str, bytes] = {}
    settings = """pluginManagement {
    repositories {
        maven {
            name = 'Fabric'
            url = 'https://maven.fabricmc.net/'
        }
        gradlePluginPortal()
    }
}

rootProject.name = '%s'
""" % ir.archives_base_name
    files["settings.gradle"] = settings.encode("utf-8")

    build_gradle = """plugins {
    id 'net.fabricmc.fabric-loom' version '%s'
    id 'maven-publish'
}

version = '%s'
group = '%s'
base {
    archivesName = '%s'
}

repositories {}

dependencies {
    minecraft 'com.mojang:minecraft:%s'
    implementation 'net.fabricmc:fabric-loader:%s'
    implementation 'net.fabricmc.fabric-api:fabric-api:%s'
}

if (project.findProperty('nativeCreationGameTests') == 'true') {
    fabricApi {
        configureTests {
            enableGameTests = true
            eula = true
            clearRunDirectory = true
        }
    }
}

processResources {
    inputs.property 'version', project.version
    filteringCharset = 'UTF-8'
}

java {
    toolchain {
        languageVersion = JavaLanguageVersion.of(%s)
    }
    sourceCompatibility = JavaVersion.VERSION_%s
    targetCompatibility = JavaVersion.VERSION_%s
    withSourcesJar()
}

jar {
    from('LICENSE')
}
""" % (
        profile["loom_plugin"],
        ir.version,
        ir.maven_group,
        ir.archives_base_name,
        profile["minecraft_version"],
        profile["fabric_loader"],
        profile["fabric_api"],
        profile["java_release"],
        profile["java_release"],
        profile["java_release"],
    )
    files["build.gradle"] = build_gradle.encode("utf-8")
    files["gradle.properties"] = (
        "org.gradle.jvmargs=-Xmx2G\norg.gradle.daemon=false\n"
    ).encode("utf-8")
    if ir.license.strip().upper() == "MIT":
        license_text = MIT_LICENSE
    else:
        license_text = ir.license.strip() + "\n"
    files["LICENSE"] = license_text.encode("utf-8")
    files[".gitignore"] = "build/\n.gradle/\nrun/\n*.log\n".encode("utf-8")
    wrapper_dir = DATA_DIR / "gradle_wrapper"
    wrapper_files = {
        "gradlew": wrapper_dir / "gradlew",
        "gradlew.bat": wrapper_dir / "gradlew.bat",
        "gradle/wrapper/gradle-wrapper.jar": wrapper_dir / "gradle/wrapper/gradle-wrapper.jar",
        "gradle/wrapper/gradle-wrapper.properties": wrapper_dir / "gradle/wrapper/gradle-wrapper.properties",
    }
    for rel, src in wrapper_files.items():
        if not src.is_file():
            raise FileNotFoundError("Missing Gradle wrapper template: " + str(src))
        files[rel] = src.read_bytes()
    files["README.md"] = _generate_readme(ir).encode("utf-8")
    return files


def _generate_readme(ir: ModIR) -> str:
    lines = [
        "# " + ir.mod_name,
        "",
        ir.description,
        "",
        "Generated by MCPort Native Creation " + GENERATOR_VERSION
        + " (schema v2, Minecraft " + ir.mc_version + ").",
        "",
        "## Features",
        "",
    ]
    if not ir.features:
        lines.append("- No gameplay features.")
    for feature in ir.features:
        p = feature.params
        if feature.type == "item":
            lines.append("- Item `" + ir.mod_id + ":" + p["item_name"] + "` (" + p["display_name"] + ")")
        elif feature.type == "block":
            lines.append("- Block `" + ir.mod_id + ":" + p["block_name"] + "` (" + p["display_name"] + ")")
        elif feature.type == "entity":
            lines.append("- Entity `" + ir.mod_id + ":" + p["entity_name"] + "` (" + p["display_name"] + ")")
        elif feature.type == "recipe":
            lines.append("- Recipe `" + p["recipe_name"] + "` (" + p["type"] + ") -> `" + p["result_id"] + "`")
        elif feature.type == "command":
            lines.append("- Command `/" + p["command_name"] + "`")
        elif feature.type == "config":
            keys = ", ".join("`" + s["key"] + "`" for s in p["settings"])
            lines.append("- Config settings: " + keys)
        elif feature.type == "creative_tab":
            lines.append("- Creative tab `" + ir.mod_id + ":" + p["tab_name"] + "` (" + p["display_name"] + ")")
        elif feature.type == "tag":
            lines.append("- " + p["kind"].capitalize() + " tag `" + ir.mod_id + ":" + p["tag_name"] + "`")
        elif feature.type == "event":
            lines.append("- Event handler `" + p["event_name"] + "` on `" + p["trigger"] + "`")
    lines += ["", "## Controls and behaviour", ""]
    behaviours: list[str] = []
    for feature in ir.blocks():
        if feature.params.get("interaction"):
            behaviours.append("Right-click `" + feature.params["block_name"] + "` to run its actions.")
    for feature in ir.entities():
        if feature.params.get("interaction"):
            behaviours.append("Interact with `" + feature.params["entity_name"] + "` to run its actions.")
    for feature in ir.commands():
        behaviours.append("Run `/" + feature.params["command_name"] + "` in chat or from the server console.")
    for feature in ir.events():
        behaviours.append("Breaking a block" if feature.params["trigger"] == "block_break" else "An entity death")
        behaviours[-1] += " runs event `" + feature.params["event_name"] + "`."
    if not behaviours:
        behaviours.append("This mod adds content but no interactive actions.")
    lines += ["- " + b for b in behaviours]
    lines += ["", "## Config", ""]
    cfg = ir.config_feature()
    if cfg is None:
        lines.append("This mod has no config file.")
    else:
        lines.append("Config file: `config/" + ir.mod_id + ".properties` (in the game or server run directory).")
        lines.append("")
        for setting in cfg.params["settings"]:
            default = str(setting["default"]).lower() if setting["type"] == "bool" else str(setting["default"])
            desc = setting.get("description", "")
            suffix = " - " + desc if desc else ""
            lines.append("- `" + setting["key"] + "` (" + setting["type"] + ", default `" + default + "`)" + suffix)
    lines += [
        "",
        "## Build and test",
        "",
        "The project includes a Gradle wrapper and targets Java " + str(profile_java(ir)) + ".",
        "",
        "```",
        "./gradlew build",
    ]
    if ir.verification.get("gametest", True):
        lines.append("./gradlew runGameTest -PnativeCreationGameTests=true")
    lines += [
        "./gradlew runServer",
        "```",
        "",
        "For `runServer`, create `run/eula.txt` with `eula=true` first.",
        "",
    ]
    return "\n".join(lines)


def profile_java(ir: ModIR) -> str:
    return str(load_version_profile(ir.mc_version)["java_release"])


# ---------------------------------------------------------------------------
# fabric.mod.json
# ---------------------------------------------------------------------------


def generate_fabric_mod_json(ir: ModIR, has_client: bool, has_gametests: bool = True) -> bytes:
    import json

    profile = load_version_profile(ir.mc_version)
    authors = []
    for author in ir.authors:
        entry: dict[str, Any] = {"name": author.get("name", "Unknown")}
        contact = author.get("contact")
        if isinstance(contact, (str, dict)):
            entry["contact"] = contact
        authors.append(entry)
    entrypoints: dict[str, Any] = {
        "main": [ir.package + "." + ir.initializer_class],
    }
    if has_client:
        entrypoints["client"] = [ir.package + ".client." + ir.client_initializer_class]
    if has_gametests:
        entrypoints["fabric-gametest"] = [ir.package + "." + ir.gametest_class]
    data = {
        "schemaVersion": 1,
        "id": ir.mod_id,
        "version": ir.version,
        "name": ir.mod_name,
        "description": ir.description,
        "authors": authors,
        "contact": ir.contact,
        "license": ir.license,
        "environment": "*",
        "entrypoints": entrypoints,
        "depends": {
            "fabricloader": ">=" + profile["fabric_loader"],
            "minecraft": "~" + profile["minecraft_version"],
            "java": ">=" + str(profile["java_release"]),
            "fabric-api": "*",
        },
    }
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------


def _item_properties_expr(ir: ModIR, feature: FeatureIR) -> str:
    p = feature.params
    parts = ["new Item.Properties().setId(ITEM_KEY)"]
    tool = p["tool"]
    if tool is not None:
        method = {"sword": "sword", "pickaxe": "pickaxe", "axe": "axe", "shovel": "shovel", "hoe": "hoe"}[tool["kind"]]
        parts.append(
            "." + method + "(" + java_tool_material(tool["material"]) + ", "
            + java_float(tool["attack_damage"]) + ", " + java_float(tool["attack_speed"]) + ")"
        )
    parts.append(".stacksTo(" + str(p["stack_size"]) + ")")
    if p["durability"] > 0:
        parts.append(".durability(" + str(p["durability"]) + ")")
    parts.append(".rarity(" + java_rarity(p["rarity"]) + ")")
    if p["fire_resistant"]:
        parts.append(".fireResistant()")
    food = p["food"]
    if food is not None:
        food_expr = (
            "new FoodProperties.Builder().nutrition(" + str(food["nutrition"]) + ")"
            ".saturationModifier(" + java_float(food["saturation"]) + ")"
            + (".alwaysEdible()" if food["always_edible"] else "")
            + ".build()"
        )
        animation = "DRINK" if food["animation"] == "drink" else "EAT"
        sound = "GENERIC_DRINK" if food["animation"] == "drink" else "GENERIC_EAT"
        consumable_expr = (
            "Consumable.builder().consumeSeconds(" + java_float(food["consume_seconds"]) + ")"
            ".animation(ItemUseAnimation." + animation + ")"
            ".sound(SoundEvents." + sound + ").build()"
        )
        parts.append(".food(" + food_expr + ", " + consumable_expr + ")")
    return "".join(parts)


def _creative_tab_event_lines(item_expr: str, tab: str, indent: str) -> list[str]:
    return [
        indent + "CreativeModeTabEvents.modifyOutputEvent(ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.withDefaultNamespace("
        + java_string(tab) + ")))",
        indent + "    .register(output -> output.accept(" + item_expr + "));",
    ]


def _gen_item_class(ir: ModIR, feature: FeatureIR) -> str:
    p = feature.params
    name = p["item_name"]
    cls = feature.class_name or (pascal_case(name) + "Item")
    imports = [
        "net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents",
        "net.minecraft.core.Registry",
        "net.minecraft.core.registries.BuiltInRegistries",
        "net.minecraft.core.registries.Registries",
        "net.minecraft.resources.Identifier",
        "net.minecraft.resources.ResourceKey",
        "net.minecraft.world.item.Item",
    ]
    if p["tool"] is not None:
        imports.append("net.minecraft.world.item.ToolMaterial")
    # .rarity(...) is always emitted, so Rarity is always referenced.
    imports.append("net.minecraft.world.item.Rarity")
    if p["food"] is not None:
        imports += [
            "net.minecraft.world.food.FoodProperties",
            "net.minecraft.world.item.ItemUseAnimation",
            "net.minecraft.world.item.component.Consumable",
            "net.minecraft.sounds.SoundEvents",
        ]
    lines = _class_header(ir.package, imports, "public class " + cls + " {")
    lines.append("    public static final ResourceKey<Item> ITEM_KEY = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath("
                 + ir.initializer_class + ".MOD_ID, " + java_string(name) + "));")
    lines.append("    public static final Item ITEM = Registry.register(BuiltInRegistries.ITEM, ITEM_KEY, new Item("
                 + _item_properties_expr(ir, feature) + "));")
    lines.append("")
    lines.append("    public static void register() {")
    tab = p["creative_tab"]
    from .constants import MODIFIABLE_VANILLA_TABS
    if tab in MODIFIABLE_VANILLA_TABS:
        lines += _creative_tab_event_lines("ITEM", tab, "        ")
    lines.append("    }")
    lines.append("}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------


def _block_properties_expr(feature: FeatureIR) -> str:
    p = feature.params
    parts = ["BlockBehaviour.Properties.of().setId(BLOCK_KEY)"]
    parts.append(".strength(" + java_float(p["hardness"]) + ", " + java_float(p["resistance"]) + ")")
    parts.append(".sound(" + java_sound_type(p["sound"]) + ")")
    if p["light_level"] > 0:
        parts.append(".lightLevel(state -> " + str(p["light_level"]) + ")")
    if p["no_collision"]:
        parts.append(".noCollision()")
    if p["no_occlusion"]:
        parts.append(".noOcclusion()")
    if p["requires_correct_tool"]:
        parts.append(".requiresCorrectToolForDrops()")
    if p["map_color"] is not None:
        parts.append(".mapColor(" + java_map_color(p["map_color"]) + ")")
    return "".join(parts)


def _gen_block_class(ir: ModIR, feature: FeatureIR) -> str:
    p = feature.params
    name = p["block_name"]
    cls = feature.class_name or (pascal_case(name) + "Block")
    imports = [
        "net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents",
        "net.minecraft.core.Registry",
        "net.minecraft.core.registries.BuiltInRegistries",
        "net.minecraft.core.registries.Registries",
        "net.minecraft.resources.Identifier",
        "net.minecraft.resources.ResourceKey",
        "net.minecraft.world.item.BlockItem",
        "net.minecraft.world.item.Item",
        "net.minecraft.world.level.block.Block",
        "net.minecraft.world.level.block.SoundType",
        "net.minecraft.world.level.block.state.BlockBehaviour",
    ]
    if p["map_color"] is not None:
        imports.append("net.minecraft.world.level.material.MapColor")
    interaction = p.get("interaction")
    if interaction is not None:
        imports += [
            "net.minecraft.core.BlockPos",
            "net.minecraft.server.level.ServerPlayer",
            "net.minecraft.world.InteractionResult",
            "net.minecraft.world.effect.MobEffects",
            "net.minecraft.world.entity.LivingEntity",
            "net.minecraft.world.entity.player.Player",
            "net.minecraft.world.level.Level",
            "net.minecraft.world.level.block.state.BlockState",
            "net.minecraft.world.phys.BlockHitResult",
            "net.minecraft.commands.CommandSourceStack",
        ]
        from .javahelpers import has_actions  # noqa: F401
    lines = _class_header(ir.package, imports, "public class " + cls + " {")
    if interaction is not None:
        lines.append("    public static class CustomBlock extends Block {")
        lines.append("        public CustomBlock(Properties properties) {")
        lines.append("            super(properties);")
        lines.append("        }")
        lines.append("")
        lines.append("        @Override")
        lines.append("        public InteractionResult useWithoutItem(BlockState state, Level level, BlockPos pos, Player player, BlockHitResult hit) {")
        lines.append("            if (level.isClientSide()) {")
        lines.append("                return InteractionResult.SUCCESS;")
        lines.append("            }")
        lines.append("            if (player instanceof ServerPlayer serverPlayer) {")
        lines.append("                CommandSourceStack source = serverPlayer.createCommandSourceStack();")
        lines += emit_actions(interaction["actions"], ir, "source", {}, "                ")
        lines.append("                return InteractionResult.SUCCESS_SERVER;")
        lines.append("            }")
        lines.append("            return InteractionResult.PASS;")
        lines.append("        }")
        lines.append("    }")
        lines.append("")
        ctor = "new CustomBlock(" + _block_properties_expr(feature) + ")"
    else:
        ctor = "new Block(" + _block_properties_expr(feature) + ")"
    lines.append("    public static final ResourceKey<Block> BLOCK_KEY = ResourceKey.create(Registries.BLOCK, Identifier.fromNamespaceAndPath("
                 + ir.initializer_class + ".MOD_ID, " + java_string(name) + "));")
    lines.append("    public static final Block BLOCK = Registry.register(BuiltInRegistries.BLOCK, BLOCK_KEY, " + ctor + ");")
    lines.append("    public static final ResourceKey<Item> BLOCK_ITEM_KEY = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath("
                 + ir.initializer_class + ".MOD_ID, " + java_string(name) + "));")
    lines.append("    public static final Item BLOCK_ITEM = Registry.register(BuiltInRegistries.ITEM, BLOCK_ITEM_KEY, "
                 "new BlockItem(BLOCK, new Item.Properties().setId(BLOCK_ITEM_KEY).useBlockDescriptionPrefix()));")
    lines.append("")
    lines.append("    public static void register() {")
    from .constants import MODIFIABLE_VANILLA_TABS
    tab = p["creative_tab"]
    if tab in MODIFIABLE_VANILLA_TABS:
        lines += _creative_tab_event_lines("BLOCK_ITEM", tab, "        ")
    lines.append("    }")
    lines.append("}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Creative tabs
# ---------------------------------------------------------------------------


def _gen_creative_tab_class(ir: ModIR, feature: FeatureIR) -> str:
    p = feature.params
    tab_name = p["tab_name"]
    cls = feature.class_name or (pascal_case(tab_name) + "Tab")
    imports = [
        "net.fabricmc.fabric.api.creativetab.v1.FabricCreativeModeTab",
        "net.minecraft.core.Registry",
        "net.minecraft.core.registries.BuiltInRegistries",
        "net.minecraft.core.registries.Registries",
        "net.minecraft.network.chat.Component",
        "net.minecraft.resources.Identifier",
        "net.minecraft.resources.ResourceKey",
        "net.minecraft.world.item.CreativeModeTab",
        "net.minecraft.world.item.ItemStack",
    ]
    # Ordered, deduplicated item list: explicit items first, then features whose creative_tab targets this tab.
    ordered: list[str] = []

    def add(ref: str) -> None:
        canonical = ref if ":" in ref else ir.mod_id + ":" + ref
        if canonical not in ordered:
            ordered.append(canonical)

    for ref in p.get("item_ids", []):
        add(ref)
    for item in ir.items():
        if item.params.get("creative_tab") == tab_name:
            add(ir.mod_id + ":" + item.params["item_name"])
    for block in ir.blocks():
        if block.params.get("creative_tab") == tab_name:
            add(ir.mod_id + ":" + block.params["block_name"])
    lines = _class_header(ir.package, imports, "public class " + cls + " {")
    lines.append("    public static final ResourceKey<CreativeModeTab> TAB_KEY = ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.fromNamespaceAndPath("
                 + ir.initializer_class + ".MOD_ID, " + java_string(tab_name) + "));")
    lines.append("    public static final CreativeModeTab TAB = FabricCreativeModeTab.builder()")
    lines.append("        .title(Component.translatable(" + java_string("itemGroup." + ir.mod_id + "." + tab_name) + "))")
    icon_id = p.get("icon_id")
    if icon_id:
        lines.append("        .icon(() -> new ItemStack(" + java_item_expr(ir, icon_id) + "))")
    lines.append("        .displayItems((params, output) -> {")
    for ref in ordered:
        lines.append("            output.accept(" + java_item_expr(ir, ref) + ");")
    lines.append("        })")
    lines.append("        .build();")
    lines.append("")
    lines.append("    public static void register() {")
    lines.append("        Registry.register(BuiltInRegistries.CREATIVE_MODE_TAB, TAB_KEY, TAB);")
    lines.append("    }")
    lines.append("}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------


def _config_class(ir: ModIR, feature: FeatureIR) -> str:
    return feature.class_name or (mod_pascal(ir) + "Config")


def _gen_config_class(ir: ModIR, feature: FeatureIR) -> str:
    cls = _config_class(ir, feature)
    settings = feature.params["settings"]
    init = ir.initializer_class
    imports = [
        "java.io.IOException",
        "java.nio.charset.StandardCharsets",
        "java.nio.file.Files",
        "java.nio.file.Path",
        "java.util.ArrayList",
        "java.util.List",
        "net.fabricmc.loader.api.FabricLoader",
    ]
    lines = _class_header(ir.package, imports, "public final class " + cls + " {")
    lines.append("    public static final String CONFIG_FILE = " + java_string("config/" + ir.mod_id + ".properties") + ";")
    lines.append("    private static final List<String> LAST_ERRORS = new ArrayList<>();")
    lines.append("")
    for setting in settings:
        key = setting["key"]
        stype = setting["type"]
        if stype == "bool":
            jtype, default = "boolean", ("true" if setting["default"] else "false")
        elif stype == "int":
            jtype, default = "int", str(setting["default"])
        elif stype == "float":
            jtype, default = "float", java_float(setting["default"])
        else:
            jtype, default = "String", java_string(setting["default"])
        lines.append("    public static " + jtype + " " + key + " = " + default + ";")
    lines.append("")
    lines.append("    private " + cls + "() {")
    lines.append("    }")
    lines.append("")
    lines.append("    public static List<String> getLastErrors() {")
    lines.append("        return List.copyOf(LAST_ERRORS);")
    lines.append("    }")
    lines.append("")
    lines.append("    private static void recordError(String message) {")
    lines.append("        LAST_ERRORS.add(message);")
    lines.append("    }")
    lines.append("")
    lines.append("    private static Path configPath() {")
    lines.append("        return FabricLoader.getInstance().getConfigDir().resolve(" + java_string(ir.mod_id + ".properties") + ");")
    lines.append("    }")
    lines.append("")
    # load()
    lines.append("    public static void load() {")
    lines.append("        LAST_ERRORS.clear();")
    for setting in settings:
        key = setting["key"]
        stype = setting["type"]
        if stype == "bool":
            default = "true" if setting["default"] else "false"
        elif stype == "int":
            default = str(setting["default"])
        elif stype == "float":
            default = java_float(setting["default"])
        else:
            default = java_string(setting["default"])
        lines.append("        " + key + " = " + default + ";")
    lines.append("        Path path = configPath();")
    lines.append("        if (!Files.exists(path)) {")
    lines.append("            if (!save()) {")
    lines.append("                recordError(\"Failed to create default config file \" + CONFIG_FILE);")
    lines.append("            }")
    lines.append("        } else {")
    lines.append("            List<String> lines;")
    lines.append("            try {")
    lines.append("                lines = Files.readAllLines(path, StandardCharsets.UTF_8);")
    lines.append("            } catch (IOException e) {")
    lines.append("                recordError(\"Failed to read \" + CONFIG_FILE + \": \" + e.getMessage());")
    lines.append("                lines = List.of();")
    lines.append("            }")
    lines.append("            int lineNo = 0;")
    lines.append("            for (String rawLine : lines) {")
    lines.append("                lineNo++;")
    lines.append("                String trimmed = rawLine.trim();")
    lines.append("                if (trimmed.isEmpty() || trimmed.startsWith(\"#\")) {")
    lines.append("                    continue;")
    lines.append("                }")
    lines.append("                int eq = rawLine.indexOf('=');")
    lines.append("                if (eq <= 0) {")
    lines.append("                    recordError(\"Line \" + lineNo + \": expected key=value\");")
    lines.append("                    continue;")
    lines.append("                }")
    lines.append("                String key = rawLine.substring(0, eq).trim();")
    lines.append("                String rawValue = rawLine.substring(eq + 1);")
    lines.append("                switch (key) {")
    for setting in settings:
        key = setting["key"]
        stype = setting["type"]
        lines.append("                    case " + java_string(key) + ": {")
        if stype == "bool":
            lines.append("                        Boolean parsed = parseBool(rawValue);")
            lines.append("                        if (parsed == null) {")
            lines.append("                            recordError(\"Line \" + lineNo + \": invalid boolean for '" + key + "' (expected true or false)\");")
            lines.append("                        } else {")
            lines.append("                            " + key + " = parsed;")
            lines.append("                        }")
        elif stype == "int":
            lines.append("                        String value = rawValue.trim();")
            lines.append("                        try {")
            lines.append("                            int parsed = Integer.parseInt(value);")
            conds = []
            if setting["min"] is not None:
                conds.append("parsed < " + str(setting["min"]))
            if setting["max"] is not None:
                conds.append("parsed > " + str(setting["max"]))
            if conds:
                lines.append("                            if (" + " || ".join(conds) + ") {")
                lines.append("                                recordError(\"Line \" + lineNo + \": '" + key + "' is out of range\");")
                lines.append("                            } else {")
                lines.append("                                " + key + " = parsed;")
                lines.append("                            }")
            else:
                lines.append("                            " + key + " = parsed;")
            lines.append("                        } catch (NumberFormatException e) {")
            lines.append("                            recordError(\"Line \" + lineNo + \": invalid integer for '" + key + "'\");")
            lines.append("                        }")
        elif stype == "float":
            lines.append("                        String value = rawValue.trim();")
            lines.append("                        try {")
            lines.append("                            float parsed = Float.parseFloat(value);")
            conds = ["!Float.isFinite(parsed)"]
            if setting["min"] is not None:
                conds.append("parsed < " + java_float(setting["min"]))
            if setting["max"] is not None:
                conds.append("parsed > " + java_float(setting["max"]))
            lines.append("                            if (" + " || ".join(conds) + ") {")
            lines.append("                                recordError(\"Line \" + lineNo + \": '" + key + "' is out of range\");")
            lines.append("                            } else {")
            lines.append("                                " + key + " = parsed;")
            lines.append("                            }")
            lines.append("                        } catch (NumberFormatException e) {")
            lines.append("                            recordError(\"Line \" + lineNo + \": invalid number for '" + key + "'\");")
            lines.append("                        }")
        elif stype == "string":
            lines.append("                        " + key + " = unescapeValue(rawValue);")
        elif stype == "enum":
            values = setting["values"] or []
            checks = " && ".join("!value.equals(" + java_string(v) + ")" for v in values)
            lines.append("                        String value = rawValue.trim();")
            lines.append("                        if (" + checks + ") {")
            lines.append("                            recordError(\"Line \" + lineNo + \": '" + key + "' must be one of: " + ", ".join(values) + "\");")
            lines.append("                        } else {")
            lines.append("                            " + key + " = value;")
            lines.append("                        }")
        lines.append("                        break;")
        lines.append("                    }")
    lines.append("                    default:")
    lines.append("                        recordError(\"Line \" + lineNo + \": unknown setting '\" + key + \"'\");")
    lines.append("                        break;")
    lines.append("                }")
    lines.append("            }")
    lines.append("        }")
    lines.append("        for (String error : LAST_ERRORS) {")
    lines.append("            " + init + ".LOGGER.error(\"Config {}: {}\", CONFIG_FILE, error);")
    lines.append("        }")
    lines.append("    }")
    lines.append("")
    # reload()
    lines.append("    public static boolean reload() {")
    lines.append("        load();")
    lines.append("        return LAST_ERRORS.isEmpty();")
    lines.append("    }")
    lines.append("")
    # save()
    lines.append("    public static boolean save() {")
    lines.append("        Path path = configPath();")
    lines.append("        StringBuilder sb = new StringBuilder();")
    header = (ir.mod_name + " configuration").replace("\r", " ").replace("\n", " ")
    lines.append("        sb.append(\"# " + header.replace("\\", "\\\\").replace('"', '\\"') + "\\n\");")
    lines.append("        sb.append(\"# Edited values are validated when the file is loaded.\\n\\n\");")
    for setting in settings:
        key = setting["key"]
        desc = setting.get("description", "").replace("\r", " ").replace("\n", " ")
        if desc:
            lines.append("        sb.append(\"# " + desc.replace("\\", "\\\\").replace('"', '\\"') + "\\n\");")
        lines.append("        sb.append(" + java_string(key + "=") + ").append(escapeValue(String.valueOf(" + key + "))).append(\"\\n\\n\");")
    lines.append("        try {")
    lines.append("            Path parent = path.getParent();")
    lines.append("            if (parent != null) {")
    lines.append("                Files.createDirectories(parent);")
    lines.append("            }")
    lines.append("            Files.writeString(path, sb.toString(), StandardCharsets.UTF_8);")
    lines.append("            return true;")
    lines.append("        } catch (IOException e) {")
    lines.append("            " + init + ".LOGGER.error(\"Failed to save config {}: {}\", CONFIG_FILE, e.toString());")
    lines.append("            return false;")
    lines.append("        }")
    lines.append("    }")
    lines.append("")
    # set()
    lines.append("    public static boolean set(String key, String raw) {")
    lines.append("        if (raw == null) {")
    lines.append("            " + init + ".LOGGER.error(\"Config setting '{}' cannot be null\", key);")
    lines.append("            return false;")
    lines.append("        }")
    lines.append("        switch (key) {")
    for setting in settings:
        key = setting["key"]
        stype = setting["type"]
        lines.append("            case " + java_string(key) + ": {")
        if stype == "bool":
            lines.append("                Boolean parsed = parseBool(raw);")
            lines.append("                if (parsed == null) {")
            lines.append("                    " + init + ".LOGGER.error(\"Invalid boolean for config setting '{}': {}\", key, raw);")
            lines.append("                    return false;")
            lines.append("                }")
            lines.append("                " + key + " = parsed;")
            lines.append("                return save();")
        elif stype == "int":
            lines.append("                String value = raw.trim();")
            lines.append("                int parsed;")
            lines.append("                try {")
            lines.append("                    parsed = Integer.parseInt(value);")
            lines.append("                } catch (NumberFormatException e) {")
            lines.append("                    " + init + ".LOGGER.error(\"Invalid integer for config setting '{}': {}\", key, raw);")
            lines.append("                    return false;")
            lines.append("                }")
            conds = []
            if setting["min"] is not None:
                conds.append("parsed < " + str(setting["min"]))
            if setting["max"] is not None:
                conds.append("parsed > " + str(setting["max"]))
            if conds:
                lines.append("                if (" + " || ".join(conds) + ") {")
                lines.append("                    " + init + ".LOGGER.error(\"Config setting '{}' is out of range: {}\", key, raw);")
                lines.append("                    return false;")
                lines.append("                }")
            lines.append("                " + key + " = parsed;")
            lines.append("                return save();")
        elif stype == "float":
            lines.append("                String value = raw.trim();")
            lines.append("                float parsed;")
            lines.append("                try {")
            lines.append("                    parsed = Float.parseFloat(value);")
            lines.append("                } catch (NumberFormatException e) {")
            lines.append("                    " + init + ".LOGGER.error(\"Invalid number for config setting '{}': {}\", key, raw);")
            lines.append("                    return false;")
            lines.append("                }")
            conds = ["!Float.isFinite(parsed)"]
            if setting["min"] is not None:
                conds.append("parsed < " + java_float(setting["min"]))
            if setting["max"] is not None:
                conds.append("parsed > " + java_float(setting["max"]))
            lines.append("                if (" + " || ".join(conds) + ") {")
            lines.append("                    " + init + ".LOGGER.error(\"Config setting '{}' is out of range: {}\", key, raw);")
            lines.append("                    return false;")
            lines.append("                }")
            lines.append("                " + key + " = parsed;")
            lines.append("                return save();")
        elif stype == "string":
            lines.append("                " + key + " = raw;")
            lines.append("                return save();")
        elif stype == "enum":
            values = setting["values"] or []
            checks = " && ".join("!value.equals(" + java_string(v) + ")" for v in values)
            lines.append("                String value = raw.trim();")
            lines.append("                if (" + checks + ") {")
            lines.append("                    " + init + ".LOGGER.error(\"Invalid value for config setting '{}': {}\", key, raw);")
            lines.append("                    return false;")
            lines.append("                }")
            lines.append("                " + key + " = value;")
            lines.append("                return save();")
        lines.append("            }")
    lines.append("            default:")
    lines.append("                " + init + ".LOGGER.error(\"Unknown config setting '{}'\", key);")
    lines.append("                return false;")
    lines.append("        }")
    lines.append("    }")
    lines.append("")
    # helpers
    lines += [
        "    private static Boolean parseBool(String raw) {",
        "        String value = raw.trim();",
        "        if (value.equals(\"true\")) {",
        "            return Boolean.TRUE;",
        "        }",
        "        if (value.equals(\"false\")) {",
        "            return Boolean.FALSE;",
        "        }",
        "        return null;",
        "    }",
        "",
        "    private static String escapeValue(String value) {",
        "        StringBuilder sb = new StringBuilder();",
        "        for (int i = 0; i < value.length(); i++) {",
        "            char c = value.charAt(i);",
        "            if (c == '\\\\') {",
        "                sb.append(\"\\\\\\\\\");",
        "            } else if (c == '\\n') {",
        "                sb.append(\"\\\\n\");",
        "            } else if (c == '\\r') {",
        "                sb.append(\"\\\\r\");",
        "            } else if (c == '\\t') {",
        "                sb.append(\"\\\\t\");",
        "            } else {",
        "                sb.append(c);",
        "            }",
        "        }",
        "        return sb.toString();",
        "    }",
        "",
        "    private static String unescapeValue(String value) {",
        "        StringBuilder sb = new StringBuilder();",
        "        for (int i = 0; i < value.length(); i++) {",
        "            char c = value.charAt(i);",
        "            if (c == '\\\\' && i + 1 < value.length()) {",
        "                char next = value.charAt(++i);",
        "                if (next == 'n') {",
        "                    sb.append('\\n');",
        "                } else if (next == 'r') {",
        "                    sb.append('\\r');",
        "                } else if (next == 't') {",
        "                    sb.append('\\t');",
        "                } else if (next == '\\\\') {",
        "                    sb.append('\\\\');",
        "                } else {",
        "                    sb.append('\\\\').append(next);",
        "                }",
        "            } else {",
        "                sb.append(c);",
        "            }",
        "        }",
        "        return sb.toString();",
        "    }",
        "}",
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Entities
# ---------------------------------------------------------------------------


def _entity_base_class(feature: FeatureIR) -> str:
    return "Monster" if feature.params["category"] == "monster" else "PathfinderMob"


def _gen_entity_impl(ir: ModIR, feature: FeatureIR) -> str:
    p = feature.params
    name = p["entity_name"]
    handler_cls = feature.class_name or (pascal_case(name) + "EntityHandler")
    impl = handler_cls + "Entity"
    base = _entity_base_class(feature)
    imports = [
        "net.minecraft.core.Holder",
        "net.minecraft.nbt.CompoundTag",
        "net.minecraft.network.chat.Component",
        "net.minecraft.server.level.ServerLevel",
        "net.minecraft.world.InteractionHand",
        "net.minecraft.world.InteractionResult",
        "net.minecraft.world.damagesource.DamageSource",
        "net.minecraft.world.effect.MobEffects",
        "net.minecraft.world.entity.EntitySpawnReason",
        "net.minecraft.world.entity.EntityType",
        "net.minecraft.world.entity.LivingEntity",
        "net.minecraft.world.entity.Mob",
        "net.minecraft.world.entity.PathfinderMob",
        "net.minecraft.world.entity.SpawnGroupData",
        "net.minecraft.world.entity.ai.attributes.AttributeInstance",
        "net.minecraft.world.entity.ai.attributes.AttributeSupplier",
        "net.minecraft.world.entity.ai.attributes.Attributes",
        "net.minecraft.world.entity.player.Player",
        "net.minecraft.world.level.Level",
        "net.minecraft.world.level.LevelAccessor",
        "net.minecraft.world.level.ServerLevelAccessor",
        "net.minecraft.world.DifficultyInstance",
        "net.minecraft.world.level.storage.ValueInput",
        "net.minecraft.world.level.storage.ValueOutput",
    ]
    if base == "Monster":
        imports.append("net.minecraft.world.entity.monster.Monster")
    ai = p["ai"]
    if ai in ("hostile", "passive"):
        imports += [
            "net.minecraft.world.entity.ai.goal.FloatGoal",
            "net.minecraft.world.entity.ai.goal.LookAtPlayerGoal",
            "net.minecraft.world.entity.ai.goal.RandomLookAroundGoal",
            "net.minecraft.world.entity.ai.goal.WaterAvoidingRandomStrollGoal",
        ]
    if ai == "hostile":
        imports += [
            "net.minecraft.world.entity.ai.goal.MeleeAttackGoal",
            "net.minecraft.world.entity.ai.goal.target.HurtByTargetGoal",
            "net.minecraft.world.entity.ai.goal.target.NearestAttackableTargetGoal",
        ]
    if ai == "passive":
        imports.append("net.minecraft.world.entity.ai.goal.PanicGoal")
    interaction = p.get("interaction")
    if interaction is not None:
        imports += [
            "net.minecraft.commands.CommandSourceStack",
            "net.minecraft.server.level.ServerPlayer",
        ]
    lines = _class_header(ir.package, imports, "public class " + impl + " extends " + base + " {")
    lines.append("    private int hitsTaken = 0;")
    lines.append("")
    lines.append("    public " + impl + "(EntityType<? extends " + base + "> entityType, Level level) {")
    lines.append("        super(entityType, level);")
    lines.append("    }")
    lines.append("")
    lines.append("    public static AttributeSupplier.Builder createAttributes() {")
    factory = "Monster.createMonsterAttributes()" if base == "Monster" else "Mob.createMobAttributes()"
    lines.append("        return " + factory)
    lines.append("            .add(Attributes.MAX_HEALTH, " + repr(float(p["health"])) + "D)")
    lines.append("            .add(Attributes.MOVEMENT_SPEED, " + repr(float(p["speed"])) + "D)")
    lines.append("            .add(Attributes.ATTACK_DAMAGE, " + repr(float(p["attack_damage"])) + "D)")
    lines.append("            .add(Attributes.FOLLOW_RANGE, " + repr(float(p["follow_range"])) + "D)")
    lines.append("            .add(Attributes.ARMOR, " + repr(float(p["armor"])) + "D);")
    lines.append("    }")
    lines.append("")
    if ai == "hostile":
        lines.append("    @Override")
        lines.append("    protected void registerGoals() {")
        lines.append("        this.goalSelector.addGoal(0, new FloatGoal(this));")
        lines.append("        this.goalSelector.addGoal(2, new MeleeAttackGoal(this, 1.0D, true));")
        lines.append("        this.goalSelector.addGoal(7, new WaterAvoidingRandomStrollGoal(this, 1.0D));")
        lines.append("        this.goalSelector.addGoal(8, new LookAtPlayerGoal(this, Player.class, 8.0F));")
        lines.append("        this.goalSelector.addGoal(8, new RandomLookAroundGoal(this));")
        lines.append("        this.targetSelector.addGoal(1, new HurtByTargetGoal(this));")
        lines.append("        this.targetSelector.addGoal(2, new NearestAttackableTargetGoal<>(this, Player.class, true));")
        lines.append("    }")
        lines.append("")
    elif ai == "passive":
        lines.append("    @Override")
        lines.append("    protected void registerGoals() {")
        lines.append("        this.goalSelector.addGoal(0, new FloatGoal(this));")
        lines.append("        this.goalSelector.addGoal(1, new PanicGoal(this, 1.25D));")
        lines.append("        this.goalSelector.addGoal(6, new WaterAvoidingRandomStrollGoal(this, 1.0D));")
        lines.append("        this.goalSelector.addGoal(7, new LookAtPlayerGoal(this, Player.class, 8.0F));")
        lines.append("        this.goalSelector.addGoal(8, new RandomLookAroundGoal(this));")
        lines.append("    }")
        lines.append("")
    config_cls = _config_class(ir, ir.config_feature()) if ir.config_feature() else None
    health_cfg = p.get("health_config")
    speed_cfg = p.get("speed_config")
    attack_cfg = p.get("attack_damage_config")
    spawn_cfg = p.get("spawn_enabled_config")
    if health_cfg or speed_cfg or attack_cfg or p["persistent"]:
        lines.append("    @Override")
        lines.append("    public SpawnGroupData finalizeSpawn(ServerLevelAccessor level, DifficultyInstance difficulty, EntitySpawnReason reason, SpawnGroupData spawnGroupData) {")
        lines.append("        SpawnGroupData data = super.finalizeSpawn(level, difficulty, reason, spawnGroupData);")
        if health_cfg:
            lines.append("        AttributeInstance maxHealth = this.getAttribute(Attributes.MAX_HEALTH);")
            lines.append("        if (maxHealth != null) {")
            lines.append("            maxHealth.setBaseValue((double) " + config_cls + "." + health_cfg + ");")
            lines.append("            this.setHealth(this.getMaxHealth());")
            lines.append("        }")
        if speed_cfg:
            lines.append("        AttributeInstance speed = this.getAttribute(Attributes.MOVEMENT_SPEED);")
            lines.append("        if (speed != null) {")
            lines.append("            speed.setBaseValue((double) " + config_cls + "." + speed_cfg + ");")
            lines.append("        }")
        if attack_cfg:
            lines.append("        AttributeInstance attack = this.getAttribute(Attributes.ATTACK_DAMAGE);")
            lines.append("        if (attack != null) {")
            lines.append("            attack.setBaseValue((double) " + config_cls + "." + attack_cfg + ");")
            lines.append("        }")
        if p["persistent"]:
            lines.append("        this.setPersistenceRequired();")
        lines.append("        return data;")
        lines.append("    }")
        lines.append("")
    if spawn_cfg:
        lines.append("    @Override")
        lines.append("    public boolean checkSpawnRules(LevelAccessor level, EntitySpawnReason reason) {")
        lines.append("        if (!" + config_cls + "." + spawn_cfg + ") {")
        lines.append("            return false;")
        lines.append("        }")
        lines.append("        return super.checkSpawnRules(level, reason);")
        lines.append("    }")
        lines.append("")
    lines.append("    @Override")
    lines.append("    public boolean hurtServer(ServerLevel level, DamageSource damageSource, float amount) {")
    lines.append("        boolean damaged = super.hurtServer(level, damageSource, amount);")
    lines.append("        if (damaged) {")
    lines.append("            this.hitsTaken++;")
    lines.append("        }")
    lines.append("        return damaged;")
    lines.append("    }")
    lines.append("")
    lines.append("    public int getHitsTaken() {")
    lines.append("        return this.hitsTaken;")
    lines.append("    }")
    lines.append("")
    lines.append("    @Override")
    lines.append("    public void addAdditionalSaveData(ValueOutput output) {")
    lines.append("        super.addAdditionalSaveData(output);")
    lines.append("        output.putInt(\"HitsTaken\", this.hitsTaken);")
    lines.append("    }")
    lines.append("")
    lines.append("    @Override")
    lines.append("    public void readAdditionalSaveData(ValueInput input) {")
    lines.append("        super.readAdditionalSaveData(input);")
    lines.append("        this.hitsTaken = input.getIntOr(\"HitsTaken\", 0);")
    lines.append("    }")
    if interaction is not None:
        lines.append("")
        lines.append("    @Override")
        lines.append("    public InteractionResult mobInteract(Player player, InteractionHand hand) {")
        lines.append("        if (this.level().isClientSide()) {")
        lines.append("            return InteractionResult.SUCCESS;")
        lines.append("        }")
        lines.append("        if (player instanceof ServerPlayer serverPlayer) {")
        lines.append("            CommandSourceStack source = serverPlayer.createCommandSourceStack();")
        lines += emit_actions(interaction["actions"], ir, "source", {}, "            ")
        lines.append("            return InteractionResult.SUCCESS_SERVER;")
        lines.append("        }")
        lines.append("        return InteractionResult.PASS;")
        lines.append("    }")
    lines.append("}")
    return "\n".join(lines) + "\n"


def _gen_entity_handler(ir: ModIR, feature: FeatureIR) -> str:
    p = feature.params
    name = p["entity_name"]
    handler = feature.class_name or (pascal_case(name) + "EntityHandler")
    impl = handler + "Entity"
    category = "MONSTER" if p["category"] == "monster" else "CREATURE"
    imports = [
        "net.fabricmc.fabric.api.biome.v1.BiomeModifications",
        "net.fabricmc.fabric.api.biome.v1.BiomeSelectors",
        "net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents",
        "net.fabricmc.fabric.api.object.builder.v1.entity.FabricDefaultAttributeRegistry",
        "net.minecraft.core.Registry",
        "net.minecraft.core.registries.BuiltInRegistries",
        "net.minecraft.core.registries.Registries",
        "net.minecraft.resources.Identifier",
        "net.minecraft.resources.ResourceKey",
        "net.minecraft.world.entity.EntityType",
        "net.minecraft.world.entity.MobCategory",
        "net.minecraft.world.item.Item",
        "net.minecraft.world.item.SpawnEggItem",
    ]
    lines = _class_header(ir.package, imports, "public class " + handler + " {")
    lines.append("    public static final ResourceKey<EntityType<?>> ENTITY_KEY = ResourceKey.create(Registries.ENTITY_TYPE, Identifier.fromNamespaceAndPath("
                 + ir.initializer_class + ".MOD_ID, " + java_string(name) + "));")
    lines.append("    public static final EntityType<" + impl + "> ENTITY = Registry.register(")
    lines.append("        BuiltInRegistries.ENTITY_TYPE,")
    lines.append("        ENTITY_KEY,")
    lines.append("        EntityType.Builder.of(" + impl + "::new, MobCategory." + category + ")")
    lines.append("            .sized(" + java_float(p["width"]) + ", " + java_float(p["height"]) + ")")
    lines.append("            .build(ENTITY_KEY)")
    lines.append("    );")
    if p["spawn_egg"]:
        egg = p["spawn_egg_id"]
        lines.append("    public static final ResourceKey<Item> SPAWN_EGG_KEY = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath("
                     + ir.initializer_class + ".MOD_ID, " + java_string(egg) + "));")
        lines.append("    public static final Item SPAWN_EGG = Registry.register(BuiltInRegistries.ITEM, SPAWN_EGG_KEY, "
                     "new SpawnEggItem(new Item.Properties().setId(SPAWN_EGG_KEY).spawnEgg(ENTITY)));")
    lines.append("")
    lines.append("    public static void register() {")
    lines.append("        FabricDefaultAttributeRegistry.register(ENTITY, " + impl + ".createAttributes());")
    natural = p["natural_spawn"]
    if natural["enabled"]:
        lines.append("        BiomeModifications.addSpawn(BiomeSelectors.foundInOverworld(), MobCategory." + category + ", ENTITY, "
                     + str(natural["weight"]) + ", " + str(natural["min"]) + ", " + str(natural["max"]) + ");")
    if p["spawn_egg"]:
        lines += _creative_tab_event_lines("SPAWN_EGG", "spawn_eggs", "        ")
    lines.append("    }")
    lines.append("}")
    return "\n".join(lines) + "\n"


def _gen_client_sources(ir: ModIR) -> dict[str, str]:
    render_entities = [f for f in ir.entities() if f.params.get("client_render")]
    if not render_entities:
        return {}
    pkg = ir.package + ".client"
    init_cls = ir.client_initializer_class
    files: dict[str, str] = {}
    imports = [
        "net.fabricmc.api.ClientModInitializer",
        "net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry",
        "net.fabricmc.fabric.api.client.rendering.v1.ModelLayerRegistry",
    ]
    for feature in render_entities:
        handler = feature.class_name or (pascal_case(feature.params["entity_name"]) + "EntityHandler")
        imports.append(ir.package + "." + handler)
    lines = _class_header(pkg, imports, "public class " + init_cls + " implements ClientModInitializer {")
    lines.append("    @Override")
    lines.append("    public void onInitializeClient() {")
    for feature in render_entities:
        p = feature.params
        name = p["entity_name"]
        handler = feature.class_name or (pascal_case(name) + "EntityHandler")
        renderer = handler + "EntityRenderer"
        lines.append("        ModelLayerRegistry.registerModelLayer(" + renderer + ".LAYER_LOCATION, " + renderer + "::createLayerDefinition);")
        lines.append("        EntityRendererRegistry.register(" + handler + ".ENTITY, " + renderer + "::new);")
    lines.append("    }")
    lines.append("}")
    files[_java_file(pkg, init_cls, [])] = "\n".join(lines) + "\n"

    for feature in render_entities:
        p = feature.params
        name = p["entity_name"]
        handler = feature.class_name or (pascal_case(name) + "EntityHandler")
        impl = handler + "Entity"
        renderer = handler + "EntityRenderer"
        rimports = [
            "net.minecraft.client.model.HumanoidModel",
            "net.minecraft.client.model.geom.ModelLayerLocation",
            "net.minecraft.client.model.geom.builders.CubeDeformation",
            "net.minecraft.client.model.geom.builders.LayerDefinition",
            "net.minecraft.client.renderer.entity.EntityRendererProvider",
            "net.minecraft.client.renderer.entity.HumanoidMobRenderer",
            "net.minecraft.client.renderer.entity.state.HumanoidRenderState",
            "net.minecraft.resources.Identifier",
            ir.package + "." + ir.initializer_class,
            ir.package + "." + handler,
            ir.package + "." + impl,
        ]
        rlines = _class_header(
            pkg,
            rimports,
            "public class " + renderer + " extends HumanoidMobRenderer<" + impl + ", HumanoidRenderState, HumanoidModel<HumanoidRenderState>> {",
        )
        rlines.append("    public static final ModelLayerLocation LAYER_LOCATION = new ModelLayerLocation(")
        rlines.append("        Identifier.fromNamespaceAndPath(" + ir.initializer_class + ".MOD_ID, " + java_string(name) + "), \"main\");")
        rlines.append("")
        rlines.append("    public " + renderer + "(EntityRendererProvider.Context context) {")
        rlines.append("        super(context, new HumanoidModel<>(context.bakeLayer(LAYER_LOCATION)), 0.5F);")
        rlines.append("    }")
        rlines.append("")
        rlines.append("    public static LayerDefinition createLayerDefinition() {")
        rlines.append("        return LayerDefinition.create(HumanoidModel.createMesh(CubeDeformation.NONE, 0.0F), 64, 64);")
        rlines.append("    }")
        rlines.append("")
        rlines.append("    @Override")
        rlines.append("    public HumanoidRenderState createRenderState() {")
        rlines.append("        return new HumanoidRenderState();")
        rlines.append("    }")
        rlines.append("")
        rlines.append("    @Override")
        rlines.append("    public Identifier getTextureLocation(HumanoidRenderState state) {")
        rlines.append("        return Identifier.fromNamespaceAndPath(" + ir.initializer_class + ".MOD_ID, \"textures/entity/" + name + ".png\");")
        rlines.append("    }")
        rlines.append("}")
        files[_java_file(pkg, renderer, [])] = "\n".join(rlines) + "\n"
    return files


# ---------------------------------------------------------------------------
# Actions helper
# ---------------------------------------------------------------------------


def _gen_actions_class(ir: ModIR) -> str:
    cls = actions_class(ir)
    config_feature = ir.config_feature()
    imports = [
        "net.minecraft.commands.CommandSourceStack",
        "net.minecraft.core.BlockPos",
        "net.minecraft.core.Holder",
        "net.minecraft.core.registries.BuiltInRegistries",
        "net.minecraft.network.chat.Component",
        "net.minecraft.resources.Identifier",
        "net.minecraft.server.level.ServerLevel",
        "net.minecraft.server.level.ServerPlayer",
        "net.minecraft.world.effect.MobEffect",
        "net.minecraft.world.effect.MobEffectInstance",
        "net.minecraft.world.entity.Entity",
        "net.minecraft.world.entity.EntitySpawnReason",
        "net.minecraft.world.entity.EntityType",
        "net.minecraft.world.entity.LivingEntity",
        "net.minecraft.world.item.Item",
        "net.minecraft.world.item.ItemStack",
        "net.minecraft.world.item.Items",
    ]
    lines = _class_header(ir.package, imports, "public final class " + cls + " {")
    lines += [
        "    private " + cls + "() {",
        "    }",
        "",
        "    public static void message(CommandSourceStack source, String text) {",
        "        source.sendSuccess(() -> Component.literal(text), false);",
        "    }",
        "",
        "    public static void giveItem(CommandSourceStack source, Item item, int count) {",
        "        ServerPlayer player = source.getPlayer();",
        "        if (player == null) {",
        "            source.sendFailure(Component.literal(\"This action requires a player.\"));",
        "            return;",
        "        }",
        "        if (item == null || item == Items.AIR) {",
        "            source.sendFailure(Component.literal(\"Unknown item.\"));",
        "            return;",
        "        }",
        "        int max = Math.max(1, new ItemStack(item).getMaxStackSize());",
        "        int remaining = count;",
        "        while (remaining > 0) {",
        "            int size = Math.min(remaining, max);",
        "            ItemStack stack = new ItemStack(item, size);",
        "            remaining -= size;",
        "            if (!player.getInventory().add(stack)) {",
        "                player.spawnAtLocation(source.getLevel(), stack);",
        "            }",
        "        }",
        "    }",
        "",
        "    public static void applyEffect(CommandSourceStack source, LivingEntity target, Holder<MobEffect> effect, int duration, int amplifier) {",
        "        if (target == null) {",
        "            source.sendFailure(Component.literal(\"This action requires a living target.\"));",
        "            return;",
        "        }",
        "        target.addEffect(new MobEffectInstance(effect, duration, amplifier));",
        "    }",
        "",
        "    public static void heal(CommandSourceStack source, LivingEntity target, float amount) {",
        "        if (target == null) {",
        "            source.sendFailure(Component.literal(\"This action requires a living target.\"));",
        "            return;",
        "        }",
        "        target.heal(amount);",
        "    }",
        "",
        "    public static void spawnEntity(CommandSourceStack source, EntityType<?> type) {",
        "        ServerLevel level = source.getLevel();",
        "        BlockPos pos = BlockPos.containing(source.getPosition());",
        "        Entity spawned = type.spawn(level, pos, EntitySpawnReason.COMMAND);",
        "        if (spawned == null) {",
        "            source.sendFailure(Component.literal(\"Could not spawn entity.\"));",
        "        }",
        "    }",
    ]
    if config_feature is not None:
        config_cls = _config_class(ir, config_feature)
        lines += [
            "",
            "    public static void configReload(CommandSourceStack source) {",
            "        if (!" + config_cls + ".reload()) {",
            "            source.sendFailure(Component.literal(\"Config reload failed; see server log for details.\"));",
            "        }",
            "    }",
            "",
            "    public static void configSet(CommandSourceStack source, String key, String value) {",
            "        if (!" + config_cls + ".set(key, value)) {",
            "            source.sendFailure(Component.literal(\"Failed to set config setting '\" + key + \"'.\"));",
            "        }",
            "    }",
        ]
    lines.append("}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def _arg_java_type(atype: str) -> str:
    return {"string": "String", "integer": "int", "bool": "boolean", "player": "ServerPlayer", "entity": "Entity"}[atype]


def _arg_brigadier_expr(arg: dict[str, Any]) -> str:
    atype = arg["type"]
    if atype == "string":
        return "StringArgumentType.string()"
    if atype == "integer":
        amin, amax = arg.get("min"), arg.get("max")
        if amin is not None and amax is not None:
            return "IntegerArgumentType.integer(" + str(amin) + ", " + str(amax) + ")"
        if amin is not None:
            return "IntegerArgumentType.integer(" + str(amin) + ")"
        if amax is not None:
            return "IntegerArgumentType.integer(Integer.MIN_VALUE, " + str(amax) + ")"
        return "IntegerArgumentType.integer()"
    if atype == "bool":
        return "BoolArgumentType.bool()"
    if atype == "player":
        return "EntityArgument.player()"
    if atype == "entity":
        return "EntityArgument.entity()"
    raise ValueError("unknown argument type " + atype)


def _gen_command_class(ir: ModIR, feature: FeatureIR) -> str:
    p = feature.params
    cmd_name = p["command_name"]
    cls = feature.class_name or (pascal_case(cmd_name) + "Command")
    imports = [
        "com.mojang.brigadier.arguments.BoolArgumentType",
        "com.mojang.brigadier.arguments.IntegerArgumentType",
        "com.mojang.brigadier.arguments.StringArgumentType",
        "com.mojang.brigadier.builder.LiteralArgumentBuilder",
        "com.mojang.brigadier.context.CommandContext",
        "com.mojang.brigadier.exceptions.CommandSyntaxException",
        "net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback",
        "net.minecraft.commands.CommandSourceStack",
        "net.minecraft.commands.Commands",
        "net.minecraft.commands.arguments.EntityArgument",
        "net.minecraft.server.level.ServerPlayer",
        "net.minecraft.server.permissions.Permissions",
        "net.minecraft.world.effect.MobEffects",
        "net.minecraft.world.entity.Entity",
        "net.minecraft.world.entity.LivingEntity",
    ]
    config_feature = ir.config_feature()
    uses_actions = False

    builder_methods: list[str] = []
    run_methods: list[str] = []
    node_id = [0]

    def visit(node: dict[str, Any], is_root: bool, inherited_scope: list[dict[str, Any]], inherited_permission: str) -> str:
        nonlocal uses_actions
        my_id = node_id[0]
        node_id[0] += 1
        method_name = "buildNode" + str(my_id)
        literal = cmd_name if is_root else node["name"]
        permission = node.get("permission", inherited_permission)
        explicit = permission if is_root else node.get("explicit_permission")
        own_args = node.get("arguments", [])
        scope = list(inherited_scope) + list(own_args)
        actions = node.get("actions", [])

        child_methods: list[str] = []
        for sub in node.get("subcommands", []):
            child_methods.append(visit(sub, False, scope, permission))

        lines = ["    private static LiteralArgumentBuilder<CommandSourceStack> " + method_name + "() {"]
        lines.append("        LiteralArgumentBuilder<CommandSourceStack> node = Commands.literal(" + java_string(literal) + ");")
        requires = java_permission_requires(explicit) if explicit else None
        if requires:
            lines.append("        node.requires(" + requires + ");")
        for child in child_methods:
            lines.append("        node.then(" + child + "());")

        run_name = None
        if actions:
            uses_actions = True
            run_name = "runNode" + str(my_id)
            rlines = ["    private static int " + run_name + "(CommandContext<CommandSourceStack> ctx) throws CommandSyntaxException {"]
            rlines.append("        CommandSourceStack source = ctx.getSource();")
            scope_vars: dict[str, dict[str, str]] = {}
            for arg in scope:
                aname = arg["name"]
                atype = arg["type"]
                var = "arg_" + aname
                jtype = _arg_java_type(atype)
                scope_vars[aname] = {"name": aname, "type": atype, "var": var}
                helper = {"string": "getStringArg", "integer": "getIntArg", "bool": "getBoolArg", "player": "getPlayerArg", "entity": "getEntityArg"}[atype]
                rlines.append("        " + jtype + " " + var + " = " + helper + "(ctx, " + java_string(aname) + ");")
            rlines += emit_actions(actions, ir, "source", scope_vars, "        ")
            rlines.append("        return 1;")
            rlines.append("    }")
            run_methods.append("\n".join(rlines))

        if own_args:
            for i, arg in enumerate(own_args):
                lines.append("        var arg" + str(i) + " = Commands.argument(" + java_string(arg["name"]) + ", " + _arg_brigadier_expr(arg) + ");")
            last_required = -1
            for i, arg in enumerate(own_args):
                if not arg.get("optional", False):
                    last_required = i
            if run_name and last_required == -1:
                lines.append("        node.executes(" + cls + "::" + run_name + ");")
            if run_name:
                for i in range(len(own_args)):
                    if i >= last_required:
                        lines.append("        arg" + str(i) + ".executes(" + cls + "::" + run_name + ");")
            for i in range(len(own_args) - 1, 0, -1):
                lines.append("        arg" + str(i - 1) + ".then(arg" + str(i) + ");")
            lines.append("        node.then(arg0);")
        elif run_name:
            lines.append("        node.executes(" + cls + "::" + run_name + ");")
        lines.append("        return node;")
        lines.append("    }")
        builder_methods.append("\n".join(lines))
        return method_name

    root_builder = visit(p, True, [], "none")

    lines = _class_header(ir.package, imports, "public class " + cls + " {")
    lines.append("    public static void register() {")
    lines.append("        CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) -> {")
    lines.append("            dispatcher.register(" + root_builder + "());")
    lines.append("        });")
    lines.append("    }")
    lines.append("")
    for method in builder_methods:
        lines.append(method)
        lines.append("")
    for method in run_methods:
        lines.append(method)
        lines.append("")
    lines += [
        "    private static boolean hasArg(CommandContext<CommandSourceStack> ctx, String name) {",
        "        return ctx.getNodes().stream().anyMatch(node -> node.getNode().getName().equals(name));",
        "    }",
        "",
        "    private static String getStringArg(CommandContext<CommandSourceStack> ctx, String name) {",
        "        return hasArg(ctx, name) ? StringArgumentType.getString(ctx, name) : \"\";",
        "    }",
        "",
        "    private static int getIntArg(CommandContext<CommandSourceStack> ctx, String name) {",
        "        return hasArg(ctx, name) ? IntegerArgumentType.getInteger(ctx, name) : 0;",
        "    }",
        "",
        "    private static boolean getBoolArg(CommandContext<CommandSourceStack> ctx, String name) {",
        "        return hasArg(ctx, name) && BoolArgumentType.getBool(ctx, name);",
        "    }",
        "",
        "    private static ServerPlayer getPlayerArg(CommandContext<CommandSourceStack> ctx, String name) throws CommandSyntaxException {",
        "        return hasArg(ctx, name) ? EntityArgument.getPlayer(ctx, name) : null;",
        "    }",
        "",
        "    private static Entity getEntityArg(CommandContext<CommandSourceStack> ctx, String name) throws CommandSyntaxException {",
        "        return hasArg(ctx, name) ? EntityArgument.getEntity(ctx, name) : null;",
        "    }",
        "}",
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------


def _gen_event_class(ir: ModIR, feature: FeatureIR) -> str:
    p = feature.params
    trigger = p["trigger"]
    cls = feature.class_name or (pascal_case(p["event_name"]) + "Event")
    imports = [
        "net.minecraft.commands.CommandSourceStack",
        "net.minecraft.server.level.ServerLevel",
        "net.minecraft.server.level.ServerPlayer",
        "net.minecraft.world.effect.MobEffects",
        "net.minecraft.world.entity.Entity",
        "net.minecraft.world.entity.LivingEntity",
        "net.minecraft.world.entity.player.Player",
        "net.minecraft.world.level.Level",
        "net.minecraft.world.level.block.entity.BlockEntity",
        "net.minecraft.world.level.block.state.BlockState",
    ]
    if trigger == "block_break":
        imports.insert(0, "net.fabricmc.fabric.api.event.player.PlayerBlockBreakEvents")
        param_sig = "(Level level, Player player, BlockPos pos, BlockState state, BlockEntity blockEntity)"
        source_expr = "source"
    else:
        imports.insert(0, "net.fabricmc.fabric.api.entity.event.v1.ServerLivingEntityEvents")
        param_sig = "(LivingEntity entity, DamageSource damageSource)"
        source_expr = "source"
        imports.append("net.minecraft.world.damagesource.DamageSource")
    lines = _class_header(ir.package, imports, "public final class " + cls + " {")
    lines.append("    private static int triggerCount = 0;")
    lines.append("")
    lines.append("    private " + cls + "() {")
    lines.append("    }")
    lines.append("")
    lines.append("    public static int getTriggerCount() {")
    lines.append("        return triggerCount;")
    lines.append("    }")
    lines.append("")
    lines.append("    public static void register() {")
    if trigger == "block_break":
        lines.append("        PlayerBlockBreakEvents.AFTER.register((world, player, pos, state, blockEntity) -> {")
        lines.append("            if (!(world instanceof ServerLevel level) || !(player instanceof ServerPlayer serverPlayer)) {")
        lines.append("                return;")
        lines.append("            }")
        lines.append("            CommandSourceStack source = serverPlayer.createCommandSourceStack().withLevel(level);")
        lines.append("            handle(source);")
        lines.append("        });")
    else:
        lines.append("        ServerLivingEntityEvents.AFTER_DEATH.register((entity, damageSource) -> {")
        lines.append("            if (!(entity.level() instanceof ServerLevel level) || level.getServer() == null) {")
        lines.append("                return;")
        lines.append("            }")
        lines.append("            CommandSourceStack source = level.getServer().createCommandSourceStack().withLevel(level);")
        lines.append("            handle(source);")
        lines.append("        });")
    lines.append("    }")
    lines.append("")
    lines.append("    public static void handle(CommandSourceStack source) {")
    lines += emit_actions(p["actions"], ir, source_expr, {}, "        ")
    lines.append("        triggerCount++;")
    lines.append("    }")
    lines.append("}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Initializer
# ---------------------------------------------------------------------------


def _gen_initializer(ir: ModIR) -> str:
    imports = [
        "net.fabricmc.api.ModInitializer",
        "org.slf4j.Logger",
        "org.slf4j.LoggerFactory",
    ]
    lines = _class_header(ir.package, imports, "public class " + ir.initializer_class + " implements ModInitializer {")
    lines.append("    public static final String MOD_ID = " + java_string(ir.mod_id) + ";")
    lines.append("    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);")
    lines.append("")
    lines.append("    @Override")
    lines.append("    public void onInitialize() {")
    config_feature = ir.config_feature()
    if config_feature is not None:
        lines.append("        " + _config_class(ir, config_feature) + ".load();")
    for feature in ir.items():
        lines.append("        " + (feature.class_name or "") + ".register();")
    for feature in ir.blocks():
        lines.append("        " + (feature.class_name or "") + ".register();")
    for feature in ir.entities():
        lines.append("        " + (feature.class_name or "") + ".register();")
    for feature in ir.creative_tabs():
        lines.append("        " + (feature.class_name or "") + ".register();")
    for feature in ir.commands():
        lines.append("        " + (feature.class_name or "") + ".register();")
    for feature in ir.events():
        lines.append("        " + (feature.class_name or "") + ".register();")
    lines.append("        LOGGER.info(\"Initialized {}\", MOD_ID);")
    lines.append("    }")
    lines.append("}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def generate_sources(ir: ModIR) -> dict[str, bytes]:
    """Generate all Java sources, build files and fabric.mod.json as bytes."""
    files: dict[str, bytes] = {}
    for path, data in generate_build_files(ir).items():
        files[path] = data

    pkg = ir.package
    files[_java_file(pkg, ir.initializer_class, [])] = _gen_initializer(ir).encode("utf-8")

    for feature in ir.items():
        cls = feature.class_name or ""
        files[_java_file(pkg, cls, [])] = _gen_item_class(ir, feature).encode("utf-8")
    for feature in ir.blocks():
        cls = feature.class_name or ""
        files[_java_file(pkg, cls, [])] = _gen_block_class(ir, feature).encode("utf-8")
    for feature in ir.creative_tabs():
        cls = feature.class_name or ""
        files[_java_file(pkg, cls, [])] = _gen_creative_tab_class(ir, feature).encode("utf-8")
    config_feature = ir.config_feature()
    if config_feature is not None:
        files[_java_file(pkg, _config_class(ir, config_feature), [])] = _gen_config_class(ir, config_feature).encode("utf-8")
    for feature in ir.entities():
        handler = feature.class_name or ""
        files[_java_file(pkg, handler, [])] = _gen_entity_handler(ir, feature).encode("utf-8")
        files[_java_file(pkg, handler + "Entity", [])] = _gen_entity_impl(ir, feature).encode("utf-8")
    for feature in ir.commands():
        cls = feature.class_name or ""
        files[_java_file(pkg, cls, [])] = _gen_command_class(ir, feature).encode("utf-8")
    for feature in ir.events():
        cls = feature.class_name or ""
        files[_java_file(pkg, cls, [])] = _gen_event_class(ir, feature).encode("utf-8")

    from .javahelpers import has_actions
    if has_actions(ir):
        files[_java_file(pkg, actions_class(ir), [])] = _gen_actions_class(ir).encode("utf-8")

    client_sources = _gen_client_sources(ir)
    for rel, source in client_sources.items():
        files[rel] = source.encode("utf-8")
    has_client = bool(client_sources)

    from .assets import build_assets
    for path, data in build_assets(ir).items():
        files[path] = data

    has_gametests = bool(ir.verification.get("gametest", True))
    if has_gametests:
        from .codegen_tests import gen_gametests
        files[_java_file(pkg, ir.gametest_class, [])] = gen_gametests(ir).encode("utf-8")

    files["src/main/resources/fabric.mod.json"] = generate_fabric_mod_json(ir, has_client, has_gametests)
    import json
    metadata = {
        "mod_id": ir.mod_id,
        "mc_version": ir.mc_version,
        "gametest": has_gametests,
        "verification": ir.verification,
        "commands": [f.params["command_name"] for f in ir.commands()],
    }
    files[".native_creation_project.json"] = (json.dumps(metadata, indent=2) + "\n").encode("utf-8")
    return files
