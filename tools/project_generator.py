#!/usr/bin/env python3
"""Project Generator - creates valid Minecraft 26.x Fabric projects from a specification."""

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

SUPPORTED_FEATURES = ("item", "block", "recipe", "command", "entity", "config")

JAVA_KEYWORDS = {
    "abstract", "assert", "boolean", "break", "byte", "case", "catch", "char",
    "class", "const", "continue", "default", "do", "double", "else", "enum",
    "extends", "final", "finally", "float", "for", "goto", "if", "implements",
    "import", "instanceof", "int", "interface", "long", "native", "new",
    "package", "private", "protected", "public", "return", "short", "static",
    "strictfp", "super", "switch", "synchronized", "this", "throw", "throws",
    "transient", "try", "void", "volatile", "while", "true", "false", "null",
}

TOP_LEVEL_KEYS = {
    "mod_id", "mod_name", "version", "mc_version", "description", "authors",
    "contact", "license", "maven_group", "package", "archives_base_name", "features",
}

COMMON_FEATURE_KEYS = {"name", "class_name", "client"}
FEATURE_KEYS = {
    "item": COMMON_FEATURE_KEYS | {"item_name"},
    "block": COMMON_FEATURE_KEYS | {"block_name"},
    "recipe": COMMON_FEATURE_KEYS | {"recipe_name", "result", "ingredient"},
    "command": COMMON_FEATURE_KEYS | {"command_name"},
    "entity": COMMON_FEATURE_KEYS | {"entity_name"},
    "config": COMMON_FEATURE_KEYS,
}


def load_version_profile(profile_name="26.3"):
    """Load the version profile for the target Minecraft version."""
    profile_path = REPO_ROOT / "version_profiles" / (str(profile_name) + ".json")
    if not profile_path.is_file():
        raise ValueError("No version profile found for Minecraft " + str(profile_name))
    with open(profile_path, encoding="utf-8") as f:
        return json.load(f)


def make_png(width, height, r, g, b, a=255):
    """Return bytes of a minimal valid RGBA PNG of the given size and color."""
    raw = bytearray()
    for _ in range(height):
        raw.append(0)  # filter type: none
        for _ in range(width):
            raw.extend((r, g, b, a))
    compressed = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        body = tag + data
        crc = zlib.crc32(body) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", compressed)
            + chunk(b"IEND", b""))


def _is_java_identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value) is not None


def _is_java_package(value):
    if not isinstance(value, str) or not value:
        return False
    return all(_is_java_identifier(part) and part not in JAVA_KEYWORDS for part in value.split("."))


def _is_resource_name(value):
    return isinstance(value, str) and re.fullmatch(r"[a-z0-9_]+", value) is not None


def _is_valid_ref(value):
    if not isinstance(value, str) or not value:
        return False
    if ":" in value:
        return re.fullmatch(r"[a-z0-9_.-]+:[a-z0-9_./-]+", value) is not None
    return _is_resource_name(value)


def _pascal_case(value):
    return "".join(part[:1].upper() + part[1:] for part in value.split("_") if part)


def _title(value):
    return value.replace("_", " ").title()


def _java_escape(value):
    return (str(value).replace("\\", "\\\\").replace('"', '\\"')
            .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))


def _resource_id(value, mod_id):
    if ":" in value:
        return value
    return mod_id + ":" + value


def validate_mod_spec(spec):
    """Validate the mod specification; return a list of error strings."""
    errors = []

    if not isinstance(spec, dict):
        return ["spec must be a JSON object"]

    unknown_top = sorted(set(spec) - TOP_LEVEL_KEYS)
    if unknown_top:
        errors.append("Unknown top-level key(s): " + ", ".join(unknown_top))

    mod_id = spec.get("mod_id", "")
    if not isinstance(mod_id, str) or not mod_id:
        errors.append("mod_id is required and must be non-empty")
    elif not re.fullmatch(r"[a-z][a-z0-9_]*", mod_id):
        errors.append("mod_id must match [a-z][a-z0-9_]*")
    elif mod_id in JAVA_KEYWORDS:
        errors.append("mod_id must not be a Java keyword")

    mc_version = spec.get("mc_version", "")
    if not isinstance(mc_version, str) or not mc_version:
        errors.append("mc_version is required")
    else:
        profile_path = REPO_ROOT / "version_profiles" / (mc_version + ".json")
        if not profile_path.is_file():
            errors.append("Unsupported mc_version '" + mc_version + "' (no version profile)")

    version = spec.get("version", "1.0.0")
    if not isinstance(version, str) or not version or any(c.isspace() for c in version):
        errors.append("version must be a non-empty string without whitespace")

    if "mod_name" in spec:
        if not isinstance(spec["mod_name"], str) or not spec["mod_name"].strip():
            errors.append("mod_name must be a non-empty string when provided")

    if "description" in spec:
        if not isinstance(spec["description"], str) or not spec["description"].strip():
            errors.append("description must be a non-empty string when provided")

    mg = spec.get("maven_group", spec.get("package", "com.example"))
    if not _is_java_package(mg):
        errors.append("maven_group/package must be a dot-separated Java package name")

    ab = spec.get("archives_base_name", mod_id if isinstance(mod_id, str) else "")
    if not isinstance(ab, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", ab):
        errors.append("archives_base_name must match [A-Za-z0-9_.-]+")

    license_value = spec.get("license", "MIT")
    if not isinstance(license_value, str) or not license_value.strip():
        errors.append("license must be a non-empty string")

    contact = spec.get("contact", {})
    if not isinstance(contact, dict):
        errors.append("contact must be an object")

    authors = spec.get("authors", [])
    if not isinstance(authors, list):
        errors.append("authors must be a list")
    else:
        for i, author in enumerate(authors):
            if isinstance(author, str):
                if not author.strip():
                    errors.append("authors[" + str(i) + "] must not be empty")
            elif isinstance(author, dict):
                if not isinstance(author.get("name"), str) or not author["name"].strip():
                    errors.append("authors[" + str(i) + "] object requires a non-empty 'name'")
            else:
                errors.append("authors[" + str(i) + "] must be a string or an object")

    features = spec.get("features", [])
    if not isinstance(features, list):
        errors.append("features must be a list")
        return errors

    has_item_or_block = any(
        isinstance(f, dict) and f.get("name") in ("item", "block") for f in features
    )

    seen_classes = set()
    if isinstance(mod_id, str) and mod_id:
        seen_classes.add(_pascal_case(mod_id) + "Initializer")

    seen_items = set()
    seen_blocks = set()
    seen_entities = set()
    seen_commands = set()
    seen_recipes = set()

    for i, feature in enumerate(features):
        prefix = "features[" + str(i) + "]"
        if not isinstance(feature, dict):
            errors.append(prefix + " must be an object")
            continue
        ftype = feature.get("name", "")
        if ftype not in SUPPORTED_FEATURES:
            errors.append(prefix + ": unsupported feature name '" + str(ftype) +
                          "' (supported: " + ", ".join(SUPPORTED_FEATURES) + ")")
            continue

        unknown_keys = sorted(set(feature) - FEATURE_KEYS[ftype])
        if unknown_keys:
            errors.append(prefix + ": unknown key(s) for '" + ftype + "': " + ", ".join(unknown_keys))

        if feature.get("client", False):
            errors.append(prefix + ": client-only features are not supported "
                          "(all supported features are common-side)")

        class_name = feature.get("class_name", "")
        if not _is_java_identifier(class_name):
            errors.append(prefix + ": class_name is required and must be a valid Java class name")
        elif class_name in JAVA_KEYWORDS:
            errors.append(prefix + ": class_name must not be a Java keyword")
        elif class_name in seen_classes:
            errors.append(prefix + ": duplicate class_name '" + class_name + "'")
        else:
            seen_classes.add(class_name)

        if ftype == "item":
            item_name = feature.get("item_name", mod_id)
            if not _is_resource_name(item_name):
                errors.append(prefix + ": item_name must match [a-z0-9_]+")
            elif item_name in seen_items:
                errors.append(prefix + ": duplicate item id '" + item_name + "'")
            else:
                seen_items.add(item_name)
        elif ftype == "block":
            block_name = feature.get("block_name", mod_id)
            if not _is_resource_name(block_name):
                errors.append(prefix + ": block_name must match [a-z0-9_]+")
            else:
                if block_name in seen_blocks:
                    errors.append(prefix + ": duplicate block id '" + block_name + "'")
                else:
                    seen_blocks.add(block_name)
                if block_name in seen_items:
                    errors.append(prefix + ": item id '" + block_name + "' already used by an item feature")
                else:
                    seen_items.add(block_name)
        elif ftype == "entity":
            entity_name = feature.get("entity_name", mod_id)
            if not _is_resource_name(entity_name):
                errors.append(prefix + ": entity_name must match [a-z0-9_]+")
            elif entity_name in seen_entities:
                errors.append(prefix + ": duplicate entity id '" + entity_name + "'")
            else:
                seen_entities.add(entity_name)
            if isinstance(class_name, str) and _is_java_identifier(class_name):
                impl_name = class_name + "Entity"
                if impl_name in seen_classes:
                    errors.append(prefix + ": generated entity class '" + impl_name +
                                  "' collides with another class")
                else:
                    seen_classes.add(impl_name)
        elif ftype == "command":
            command_name = feature.get("command_name", mod_id)
            if not _is_resource_name(command_name):
                errors.append(prefix + ": command_name must match [a-z0-9_]+")
            elif command_name in seen_commands:
                errors.append(prefix + ": duplicate command name '" + command_name + "'")
            else:
                seen_commands.add(command_name)
        elif ftype == "recipe":
            recipe_name = feature.get("recipe_name", mod_id)
            if not _is_resource_name(recipe_name):
                errors.append(prefix + ": recipe_name must match [a-z0-9_]+")
            elif recipe_name in seen_recipes:
                errors.append(prefix + ": duplicate recipe name '" + recipe_name + "'")
            else:
                seen_recipes.add(recipe_name)
            for key in ("result", "ingredient"):
                if key in feature and not _is_valid_ref(feature[key]):
                    errors.append(prefix + ": " + key + " must be a resource name or namespace:path")
            if "result" not in feature and not has_item_or_block:
                errors.append(prefix + ": recipe requires an item or block feature, or an explicit 'result'")

    return errors


def generate_project(spec, target_dir):
    """Generate a complete Minecraft Fabric mod project from a specification."""
    errors = validate_mod_spec(spec)
    if errors:
        raise ValueError("Invalid mod specification: " + "; ".join(errors))

    mc_version = spec.get("mc_version", "26.3")
    profile = load_version_profile(mc_version)
    mod_id = spec["mod_id"]
    mod_name = spec.get("mod_name", mod_id.replace("_", " ").title())
    version = spec.get("version", "1.0.0")
    mg = spec.get("maven_group", spec.get("package", "com.example"))
    ab = spec.get("archives_base_name", mod_id)
    license_value = spec.get("license", "MIT")
    contact = spec.get("contact", {})
    authors = []
    for author in spec.get("authors", []):
        if isinstance(author, str):
            authors.append({"name": author})
        else:
            authors.append(dict(author))
    features = spec.get("features", [])

    project_dir = Path(target_dir)
    project_dir.mkdir(parents=True, exist_ok=True)

    java_root = project_dir / "src" / "main" / "java"
    pkg = mg + "." + mod_id
    pkg_dir = java_root.joinpath(*mg.split("."), mod_id)
    res_root = project_dir / "src" / "main" / "resources"

    written = []

    def write_text(path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        written.append(str(path.relative_to(project_dir)))

    def write_json(path, obj):
        write_text(path, json.dumps(obj, indent=2) + "\n")

    def write_bytes(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        written.append(str(path.relative_to(project_dir)))

    # ------------------------------------------------------------------ metadata
    init_class = _pascal_case(mod_id) + "Initializer"
    fabric_mod = {
        "schemaVersion": 1,
        "id": mod_id,
        "version": version,
        "name": mod_name,
        "description": spec.get("description", mod_name + " for Minecraft " + mc_version),
        "authors": authors,
        "contact": contact,
        "license": license_value,
        "environment": "*",
        "entrypoints": {"main": [pkg + "." + init_class], "client": []},
        "depends": {
            "fabricloader": ">=" + profile["fabric_loader"],
            "fabric-api": "*",
            "minecraft": "~" + profile["minecraft_version"],
        },
    }
    write_json(res_root / "fabric.mod.json", fabric_mod)

    # ------------------------------------------------------------- build scripts
    loom_v = profile["loom_plugin"]
    mc_ver = profile["minecraft_version"]
    fab_api = profile["fabric_api"]
    loader = profile["fabric_loader"]
    java_ver = profile["java_version"]

    bg = []
    bg.append("plugins {")
    bg.append("    id 'net.fabricmc.fabric-loom' version '" + loom_v + "'")
    bg.append("    id 'maven-publish'")
    bg.append("}")
    bg.append("")
    bg.append("version = " + repr(version))
    bg.append("group = " + repr(mg))
    bg.append("base {")
    bg.append("    archivesName = " + repr(ab))
    bg.append("}")
    bg.append("")
    bg.append("repositories {}")
    bg.append("")
    bg.append("dependencies {")
    bg.append("    minecraft 'com.mojang:minecraft:" + mc_ver + "'")
    bg.append("    implementation 'net.fabricmc:fabric-loader:" + loader + "'")
    bg.append("    implementation 'net.fabricmc.fabric-api:fabric-api:" + fab_api + "'")
    bg.append("}")
    bg.append("")
    bg.append("processResources {")
    bg.append("    inputs.property 'version', project.version")
    bg.append("    filteringCharset = 'UTF-8'")
    bg.append("}")
    bg.append("")
    bg.append("java {")
    bg.append("    sourceCompatibility = JavaVersion.VERSION_" + str(java_ver))
    bg.append("    targetCompatibility = JavaVersion.VERSION_" + str(java_ver))
    bg.append("    withSourcesJar()")
    bg.append("}")
    bg.append("")
    bg.append("jar {")
    bg.append("    from('LICENSE')")
    bg.append("}")
    write_text(project_dir / "build.gradle", "\n".join(bg) + "\n")

    sg_lines = [
        "pluginManagement {",
        "    repositories {",
        "        maven {",
        "            name = 'Fabric'",
        "            url = 'https://maven.fabricmc.net/'",
        "        }",
        "        gradlePluginPortal()",
        "    }",
        "}",
        "",
        "rootProject.name = " + repr(ab),
    ]
    write_text(project_dir / "settings.gradle", "\n".join(sg_lines) + "\n")

    # ------------------------------------------------------------- initializer
    init_lines = [
        "package " + pkg + ";",
        "",
        "import net.fabricmc.api.ModInitializer;",
        "import org.slf4j.Logger;",
        "import org.slf4j.LoggerFactory;",
        "",
        "public class " + init_class + " implements ModInitializer {",
        "    public static final String MOD_ID = \"" + _java_escape(mod_id) + "\";",
        "    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);",
        "",
        "    @Override",
        "    public void onInitialize() {",
        "        LOGGER.info(\"" + _java_escape("[" + mod_id + "] Initializing " + mod_name + " v" + version + "...") + "\");",
    ]
    for feature in features:
        init_lines.append("        " + feature["class_name"] + ".register();")
    init_lines += [
        "        LOGGER.info(\"" + _java_escape("[" + mod_id + "] Initialization complete.") + "\");",
        "    }",
        "}",
    ]
    write_text(pkg_dir / (init_class + ".java"), "\n".join(init_lines) + "\n")

    # --------------------------------------------------------------- handlers
    for feature in features:
        class_name = feature["class_name"]
        ftype = feature["name"]
        feature_path = pkg_dir / (class_name + ".java")

        if ftype == "item":
            item_name = feature.get("item_name", mod_id)
            handler_body = [
                "package " + pkg + ";",
                "",
                "import net.minecraft.core.Registry;",
                "import net.minecraft.core.registries.BuiltInRegistries;",
                "import net.minecraft.core.registries.Registries;",
                "import net.minecraft.resources.Identifier;",
                "import net.minecraft.resources.ResourceKey;",
                "import net.minecraft.world.item.Item;",
                "",
                "public class " + class_name + " {",
                "    public static final ResourceKey<Item> ITEM_KEY = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath(\"" + mod_id + "\", \"" + item_name + "\"));",
                "    public static final Item ITEM = new Item(new Item.Properties().setId(ITEM_KEY));",
                "",
                "    public static void register() {",
                "        Registry.register(BuiltInRegistries.ITEM, ITEM_KEY, ITEM);",
                "    }",
                "}",
            ]
        elif ftype == "block":
            block_name = feature.get("block_name", mod_id)
            handler_body = [
                "package " + pkg + ";",
                "",
                "import net.minecraft.core.Registry;",
                "import net.minecraft.core.registries.BuiltInRegistries;",
                "import net.minecraft.core.registries.Registries;",
                "import net.minecraft.resources.Identifier;",
                "import net.minecraft.resources.ResourceKey;",
                "import net.minecraft.world.item.BlockItem;",
                "import net.minecraft.world.item.Item;",
                "import net.minecraft.world.level.block.Block;",
                "import net.minecraft.world.level.block.state.BlockBehaviour;",
                "",
                "public class " + class_name + " {",
                "    public static final ResourceKey<Block> BLOCK_KEY = ResourceKey.create(Registries.BLOCK, Identifier.fromNamespaceAndPath(\"" + mod_id + "\", \"" + block_name + "\"));",
                "    public static final Block BLOCK = new Block(BlockBehaviour.Properties.of().setId(BLOCK_KEY));",
                "    public static final ResourceKey<Item> BLOCK_ITEM_KEY = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath(\"" + mod_id + "\", \"" + block_name + "\"));",
                "    public static final BlockItem BLOCK_ITEM = new BlockItem(BLOCK, new Item.Properties().setId(BLOCK_ITEM_KEY).useBlockDescriptionPrefix());",
                "",
                "    public static void register() {",
                "        Registry.register(BuiltInRegistries.BLOCK, BLOCK_KEY, BLOCK);",
                "        Registry.register(BuiltInRegistries.ITEM, BLOCK_ITEM_KEY, BLOCK_ITEM);",
                "    }",
                "}",
            ]
        elif ftype == "entity":
            entity_name = feature.get("entity_name", mod_id)
            impl_class = class_name + "Entity"
            handler_body = [
                "package " + pkg + ";",
                "",
                "import net.minecraft.core.Registry;",
                "import net.minecraft.core.registries.BuiltInRegistries;",
                "import net.minecraft.core.registries.Registries;",
                "import net.minecraft.resources.Identifier;",
                "import net.minecraft.resources.ResourceKey;",
                "import net.minecraft.world.entity.EntityType;",
                "import net.minecraft.world.entity.MobCategory;",
                "",
                "public class " + class_name + " {",
                "    public static final ResourceKey<EntityType<?>> ENTITY_KEY = ResourceKey.create(Registries.ENTITY_TYPE, Identifier.fromNamespaceAndPath(\"" + mod_id + "\", \"" + entity_name + "\"));",
                "    public static final EntityType<" + impl_class + "> ENTITY = EntityType.Builder.of(" + impl_class + "::new, MobCategory.MISC).sized(0.6F, 1.8F).build(ENTITY_KEY);",
                "",
                "    public static void register() {",
                "        Registry.register(BuiltInRegistries.ENTITY_TYPE, ENTITY_KEY, ENTITY);",
                "    }",
                "}",
            ]
            entity_impl = [
                "package " + pkg + ";",
                "",
                "import net.minecraft.network.syncher.SynchedEntityData;",
                "import net.minecraft.server.level.ServerLevel;",
                "import net.minecraft.world.damagesource.DamageSource;",
                "import net.minecraft.world.entity.Entity;",
                "import net.minecraft.world.entity.EntityType;",
                "import net.minecraft.world.level.Level;",
                "import net.minecraft.world.level.storage.ValueInput;",
                "import net.minecraft.world.level.storage.ValueOutput;",
                "",
                "public class " + impl_class + " extends Entity {",
                "    public " + impl_class + "(EntityType<? extends " + impl_class + "> type, Level level) {",
                "        super(type, level);",
                "    }",
                "",
                "    @Override",
                "    protected void defineSynchedData(SynchedEntityData.Builder builder) {",
                "    }",
                "",
                "    @Override",
                "    public boolean hurtServer(ServerLevel level, DamageSource source, float amount) {",
                "        return false;",
                "    }",
                "",
                "    @Override",
                "    protected void readAdditionalSaveData(ValueInput input) {",
                "    }",
                "",
                "    @Override",
                "    protected void addAdditionalSaveData(ValueOutput output) {",
                "    }",
                "}",
            ]
            write_text(pkg_dir / (impl_class + ".java"), "\n".join(entity_impl) + "\n")
        elif ftype == "command":
            command_name = feature.get("command_name", mod_id)
            command_message = _java_escape(mod_name + " command executed!")
            handler_body = [
                "package " + pkg + ";",
                "",
                "import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;",
                "import net.minecraft.commands.Commands;",
                "import net.minecraft.network.chat.Component;",
                "",
                "public class " + class_name + " {",
                "    public static void register() {",
                "        CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) -> {",
                "            dispatcher.register(Commands.literal(\"" + _java_escape(command_name) + "\").executes(context -> {",
                "                context.getSource().sendSuccess(() -> Component.literal(\"" + command_message + "\"), false);",
                "                return 1;",
                "            }));",
                "        });",
                "    }",
                "}",
            ]
        elif ftype == "config":
            config_file = "config/" + mod_id + ".properties"
            handler_body = [
                "package " + pkg + ";",
                "",
                "import java.io.IOException;",
                "import java.io.InputStream;",
                "import java.io.OutputStream;",
                "import java.nio.file.Files;",
                "import java.nio.file.Path;",
                "import java.util.Properties;",
                "",
                "public class " + class_name + " {",
                "    public static final String CONFIG_FILE = \"" + _java_escape(config_file) + "\";",
                "    public static boolean enabled = true;",
                "",
                "    public static void register() {",
                "        Path path = Path.of(CONFIG_FILE);",
                "        Properties props = new Properties();",
                "        props.setProperty(\"enabled\", \"true\");",
                "        try {",
                "            if (Files.exists(path)) {",
                "                try (InputStream in = Files.newInputStream(path)) {",
                "                    props.load(in);",
                "                }",
                "            } else {",
                "                Files.createDirectories(path.getParent());",
                "                try (OutputStream out = Files.newOutputStream(path)) {",
                "                    props.store(out, \"" + _java_escape(mod_id + " configuration") + "\");",
                "                }",
                "            }",
                "            enabled = Boolean.parseBoolean(props.getProperty(\"enabled\", \"true\"));",
                "        } catch (IOException e) {",
                "            // Keep defaults when the config file cannot be read or written.",
                "        }",
                "    }",
                "}",
            ]
        elif ftype == "recipe":
            handler_body = [
                "package " + pkg + ";",
                "",
                "public class " + class_name + " {",
                "    // Recipe data is data-driven via JSON in resources/data.",
                "    public static void register() {}",
                "}",
            ]
        else:  # pragma: no cover - guarded by validate_mod_spec
            handler_body = [
                "package " + pkg + ";",
                "",
                "public class " + class_name + " {",
                "    public static void register() {}",
                "}",
            ]

        write_text(feature_path, "\n".join(handler_body) + "\n")

    # ------------------------------------------------------------------ assets
    res_assets = res_root / "assets" / mod_id
    res_data = res_root / "data" / mod_id
    assets_items = res_assets / "items"
    assets_models_item = res_assets / "models" / "item"
    assets_models_block = res_assets / "models" / "block"
    assets_blockstates = res_assets / "blockstates"
    assets_tex_item = res_assets / "textures" / "item"
    assets_tex_block = res_assets / "textures" / "block"

    item_names = [f.get("item_name", mod_id) for f in features if f.get("name") == "item"]
    block_names = [f.get("block_name", mod_id) for f in features if f.get("name") == "block"]
    default_recipe_target = item_names[0] if item_names else (block_names[0] if block_names else mod_id)

    lang = {}
    for feature in features:
        ftype = feature["name"]
        if ftype == "item":
            item_name = feature.get("item_name", mod_id)
            write_json(assets_items / (item_name + ".json"),
                       {"model": {"type": "minecraft:model", "model": mod_id + ":item/" + item_name}})
            write_json(assets_models_item / (item_name + ".json"),
                       {"parent": "minecraft:item/generated",
                        "textures": {"layer0": mod_id + ":item/" + item_name}})
            write_bytes(assets_tex_item / (item_name + ".png"), make_png(16, 16, 200, 120, 40))
            lang["item." + mod_id + "." + item_name] = _title(item_name)
        elif ftype == "block":
            block_name = feature.get("block_name", mod_id)
            write_json(assets_items / (block_name + ".json"),
                       {"model": {"type": "minecraft:model", "model": mod_id + ":block/" + block_name}})
            write_json(assets_blockstates / (block_name + ".json"),
                       {"variants": {"": {"model": mod_id + ":block/" + block_name}}})
            write_json(assets_models_block / (block_name + ".json"),
                       {"parent": "minecraft:block/cube_all",
                        "textures": {"all": mod_id + ":block/" + block_name}})
            write_bytes(assets_tex_block / (block_name + ".png"), make_png(16, 16, 90, 110, 130))
            write_json(res_data / "loot_table" / "blocks" / (block_name + ".json"), {
                "type": "minecraft:block",
                "pools": [{
                    "rolls": 1,
                    "entries": [{"type": "minecraft:item", "name": mod_id + ":" + block_name}],
                    "conditions": [{"condition": "minecraft:survives_explosion"}],
                }],
                "random_sequence": mod_id + ":blocks/" + block_name,
            })
            lang["block." + mod_id + "." + block_name] = _title(block_name)
        elif ftype == "entity":
            entity_name = feature.get("entity_name", mod_id)
            lang["entity." + mod_id + "." + entity_name] = _title(entity_name)
        elif ftype == "recipe":
            recipe_name = feature.get("recipe_name", mod_id)
            result = feature.get("result") or default_recipe_target
            ingredient = feature.get("ingredient") or result
            write_json(res_data / "recipe" / (recipe_name + ".json"), {
                "type": "minecraft:crafting_shaped",
                "pattern": ["#"],
                "key": {"#": _resource_id(ingredient, mod_id)},
                "result": {"count": 1, "id": _resource_id(result, mod_id)},
            })

    write_json(res_assets / "lang" / "en_us.json", lang)

    # ----------------------------------------------------------------- license
    license_path = project_dir / "LICENSE"
    if not license_path.exists():
        if license_value.strip().upper() == "MIT":
            license_text = (
                "MIT License\n\n"
                "Permission is hereby granted, free of charge, to any person obtaining a copy\n"
                "of this software and associated documentation files (the \"Software\"), to deal\n"
                "in the Software without restriction, including without limitation the rights\n"
                "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell\n"
                "copies of the Software, and to permit persons to whom the Software is\n"
                "furnished to do so, subject to the following conditions:\n\n"
                "The above copyright notice and this permission notice shall be included in all\n"
                "copies or substantial portions of the Software.\n\n"
                "THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\n"
                "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\n"
                "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE\n"
                "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER\n"
                "LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,\n"
                "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE\n"
                "SOFTWARE.\n"
            )
        else:
            license_text = license_value + "\n"
        write_text(license_path, license_text)

    return {
        "project_dir": str(project_dir),
        "mod_id": mod_id,
        "mc_version": mc_version,
        "features_count": len(features),
        "generated_files": sorted(written),
        "version_profile": profile["version"],
    }


def generate_from_spec(spec, target_dir):
    """Public API: generate a full mod project from a specification dict."""
    return generate_project(spec, target_dir)


def _find_gradle():
    env_bin = os.environ.get("GRADLE_BIN")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    found = shutil.which("gradle")
    if found:
        return found
    fallback = Path.home() / "gradle-9.9.4" / "bin" / "gradle"
    if fallback.is_file():
        return str(fallback)
    return None


def build_project(project_dir):
    """Run Gradle build for a generated project and report JAR + SHA-256."""
    gradle = _find_gradle()
    if gradle is None:
        print("ERROR: Gradle not found. Set GRADLE_BIN or add gradle to PATH.")
        return 1
    print("Running: " + gradle + " build --no-daemon")
    proc = subprocess.run([gradle, "build", "--no-daemon"], cwd=str(project_dir))
    if proc.returncode != 0:
        print("BUILD FAILED (exit " + str(proc.returncode) + ")")
        return proc.returncode
    libs_dir = Path(project_dir) / "build" / "libs"
    jars = sorted(p for p in libs_dir.glob("*.jar") if not p.name.endswith("-sources.jar"))
    for jar in jars:
        digest = hashlib.sha256(jar.read_bytes()).hexdigest()
        print("JAR: " + str(jar))
        print("SHA-256: " + digest)
    print("BUILD SUCCESSFUL")
    return 0


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        print("Usage: python3 tools/project_generator.py <spec_json_file> <target_directory> [--build]")
        sys.exit(1)
    spec_path = args[0]
    target_dir = args[1]
    do_build = "--build" in args[2:]
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    try:
        result = generate_from_spec(spec, target_dir)
    except ValueError as exc:
        print("ERROR: " + str(exc))
        sys.exit(1)
    print("Project generated at: " + result["project_dir"])
    print("Mod ID: " + result["mod_id"])
    print("Minecraft version: " + result["mc_version"])
    print("Features: " + str(result["features_count"]))
    print("Generated " + str(len(result["generated_files"])) + " file(s)")
    if do_build:
        sys.exit(build_project(result["project_dir"]))


if __name__ == "__main__":
    main()
