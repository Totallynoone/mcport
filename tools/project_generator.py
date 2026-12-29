#!/usr/bin/env python3
"""Project Generator - creates valid Minecraft 26.x Fabric projects from a specification."""

import json
import os
import struct
import sys
import zlib
from pathlib import Path

VERSION_PROFILE_263 = "version_profiles/26.3.json"


def load_version_profile(profile_name="26.3"):
    profile_path = Path(__file__).resolve().parent.parent / "version_profiles" / (profile_name + ".json")
    with open(profile_path) as f:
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


def validate_mod_spec(spec):
    """Validate the mod specification for ambiguity or contradiction."""
    errors = []

    mod_id = spec.get("mod_id", "")
    if not mod_id:
        errors.append("mod_id is required and must be non-empty")
    elif not mod_id.isidentifier() and not all(c.isalnum() or c == "_" for c in mod_id):
        errors.append("mod_id contains invalid characters")
    elif mod_id.startswith("_") or mod_id.startswith("0"):
        errors.append("mod_id should not start with underscore or digit")

    mc_version = spec.get("mc_version", "")
    if not mc_version:
        errors.append("mc_version is required")
    elif mc_version not in ("26.3", "1.21.5"):
        errors.append("Unsupported mc_version")

    features = spec.get("features", [])
    for f in features:
        if f.get("name") not in ("item", "block", "recipe", "command", "entity", "gui", "config"):
            errors.append("Unknown feature")

    return errors


def generate_project(spec, target_dir):
    """Generate a complete Minecraft Fabric mod project from a specification."""
    errors = validate_mod_spec(spec)
    if errors:
        raise ValueError("Invalid mod specification: " + "; ".join(errors))

    profile = load_version_profile(spec.get("mc_version", "26.3"))
    mod_id = spec["mod_id"]
    mod_name = spec.get("mod_name", mod_id.replace("_", " ").title())
    version = spec.get("version", "1.0.0")

    # Create project directory structure
    project_dir = Path(target_dir)
    project_dir.mkdir(parents=True, exist_ok=True)

    src_main_java = project_dir / "src" / "main" / "java" / mod_id
    src_main_res = project_dir / "src" / "main" / "resources"

    src_main_java.mkdir(parents=True, exist_ok=True)
    src_main_res.mkdir(parents=True, exist_ok=True)

    # Generate fabric.mod.json
    fabric_mod = {
        "schemaVersion": 1,
        "id": mod_id,
        "version": version,
        "name": mod_name,
        "description": spec.get("description", mod_name + " for Minecraft " + spec.get("mc_version", "26.3")),
        "authors": spec.get("authors", []),
        "contact": spec.get("contact", {}),
        "license": spec.get("license", "MIT"),
        "environment": "*",
        "entrypoints": {"main": [], "client": []},
        "depends": {
            "fabricloader": ">=" + profile["fabric_loader"],
            "fabric-api": "*",
            "minecraft": "~" + profile["minecraft_version"]
        }
    }

    # Add feature entrypoints
    for feature in spec.get("features", []):
        if feature.get("client", False):
            etype = feature.get("entrypoint_type", "main")
            cname = feature.get("client_class", "")
            if etype == "main" and cname:
                fabric_mod["entrypoints"]["main"].append(cname)
            elif etype == "client" and cname:
                fabric_mod["entrypoints"]["client"].append(cname)

    # The generated initializer is always a main entrypoint
    mg_for_ep = spec.get("maven_group", "com.example")
    fabric_mod["entrypoints"]["main"].append(mg_for_ep + "." + mod_id + "." + mod_id + "_initializer")

    with open(src_main_res / "fabric.mod.json", "w") as f:
        json.dump(fabric_mod, f, indent=2)

    # Generate build.gradle using line list (avoids brace/quote issues)
    loom_v = profile["loom_plugin"]
    mg = spec.get("maven_group", "com.example")
    ab = spec.get("archives_base_name", mod_id)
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
    bg.append("    withSourcesJar()")
    bg.append("}")
    bg.append("")
    bg.append("jar {")
    bg.append("    from('LICENSE')")
    bg.append("}")

    with open(project_dir / "build.gradle", "w") as f:
        f.write("\n".join(bg) + "\n")

    # Generate settings.gradle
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
    with open(project_dir / "settings.gradle", "w") as f:
        f.write("\n".join(sg_lines) + "\n")

    # Generate the initializer (mod main entrypoint)
    init_path = src_main_java / (mod_id + "_initializer.java")
    # Build onInitialize body from spec features
    on_init_body = [
        "        LOGGER.info(\"" + "[" + mod_id + "] Initializing " + mod_name + " v" + version + "...\");",
    ]
    for feature in spec.get("features", []):
        class_name = feature.get("class_name", "")
        if class_name:
            ep_pkg = mg + "." + mod_id + (".client" if feature.get("client", False) else "")
            on_init_body.append(
                "        " + ep_pkg + "." + class_name + ".register();"
            )
    on_init_body.append(
        "        LOGGER.info(\"" + "[" + mod_id + "] Initialization complete.\");"
    )

    # Build full initializer from spec features
    init_lines = [
        "package " + mg + "." + mod_id + ";",
        "",
        "import net.fabricmc.api.ModInitializer;",
        "import org.slf4j.Logger;",
        "import org.slf4j.LoggerFactory;",
        "",
        "public class " + mod_id + "_initializer implements ModInitializer {",
        "    public static final String MOD_ID = \"" + mod_id + "\";",
        "    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);",
        "",
        "    @Override",
        "    public void onInitialize() {",
    ] + on_init_body + [
        "    }",
        "}",
    ]
    with open(init_path, "w") as f:
        f.write("\n".join(init_lines) + "\n")

    # Generate feature handlers
    for feature in spec.get("features", []):
        class_name = feature.get("class_name", "")
        if not class_name:
            continue
        is_client = feature.get("client", False)
        feature_path = src_main_java / ("client/" if is_client else "") / (class_name + ".java")
        feature_path.parent.mkdir(parents=True, exist_ok=True)
        pkg = mg + "." + mod_id + (".client" if is_client else "")

        ftype = feature.get("name", "")
        if ftype == "item":
            item_name = feature.get("item_name", mod_id)
            handler_body = [
                "package " + pkg + ";",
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
        elif ftype == "recipe":
            handler_body = [
                "package " + pkg + ";",
                "",
                "public class " + class_name + " {",
                "    // Recipe data is data-driven via JSON in resources/data.",
                "    public static void register() {}",
                "}",
            ]
        elif ftype == "command":
            handler_body = [
                "package " + pkg + ";",
                "import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;",
                "",
                "public class " + class_name + " {",
                "    public static void register() {",
                "        CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) -> {});",
                "    }",
                "}",
            ]
        elif ftype == "entity":
            entity_id = feature.get("entity_name", mod_id)
            handler_body = [
                "package " + pkg + ";",
                "import net.minecraft.core.Registry;",
                "import net.minecraft.core.registries.BuiltInRegistries;",
                "import net.minecraft.core.registries.Registries;",
                "import net.minecraft.resources.Identifier;",
                "import net.minecraft.resources.ResourceKey;",
                "import net.minecraft.world.entity.EntityType;",
                "import net.minecraft.world.entity.MobCategory;",
                "",
                "public class " + class_name + " {",
                "    public static final ResourceKey<EntityType<?>> ENTITY_KEY = ResourceKey.create(Registries.ENTITY_TYPE, Identifier.fromNamespaceAndPath(\"" + mod_id + "\", \"" + entity_id + "\"));",
                "    public static final EntityType<" + class_name + "Entity> ENTITY = EntityType.Builder.of(" + class_name + "Entity::new, MobCategory.MISC).sized(0.6F, 1.8F).build(ENTITY_KEY);",
                "",
                "    public static void register() {",
                "        Registry.register(BuiltInRegistries.ENTITY_TYPE, ENTITY_KEY, ENTITY);",
                "    }",
                "}",
            ]
            entity_impl_path = feature_path.parent / (class_name + "Entity.java")
            entity_impl = [
                "package " + pkg + ";",
                "import net.minecraft.network.syncher.SynchedEntityData;",
                "import net.minecraft.server.level.ServerLevel;",
                "import net.minecraft.world.damagesource.DamageSource;",
                "import net.minecraft.world.entity.Entity;",
                "import net.minecraft.world.entity.EntityType;",
                "import net.minecraft.world.level.Level;",
                "import net.minecraft.world.level.storage.ValueInput;",
                "import net.minecraft.world.level.storage.ValueOutput;",
                "",
                "public class " + class_name + "Entity extends Entity {",
                "    public " + class_name + "Entity(EntityType<? extends " + class_name + "Entity> type, Level level) {",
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
            with open(entity_impl_path, "w") as f:
                f.write("\n".join(entity_impl) + "\n")
        elif ftype == "config":
            handler_body = [
                "package " + pkg + ";",
                "",
                "public class " + class_name + " {",
                "    // Config loading hook; data lives in resources.",
                "    public static void register() {}",
                "}",
            ]
        else:
            handler_body = [
                "package " + pkg + ";",
                "",
                "public class " + class_name + " {",
                "    public static void register() {}",
                "}",
            ]

        with open(feature_path, "w") as f:
            f.write("\n".join(handler_body) + "\n")

    # Generate client assets (26.3 layout: items/, models/, blockstates/, textures/, lang/)
    res_root = project_dir / "src" / "main" / "resources"
    res_assets = res_root / "assets" / mod_id
    res_data = res_root / "data" / mod_id

    assets_items = res_assets / "items"
    assets_models_item = res_assets / "models" / "item"
    assets_models_block = res_assets / "models" / "block"
    assets_blockstates = res_assets / "blockstates"
    assets_tex_item = res_assets / "textures" / "item"
    assets_tex_block = res_assets / "textures" / "block"
    assets_lang = res_assets / "lang"
    for d in (assets_items, assets_models_item, assets_models_block,
              assets_blockstates, assets_tex_item, assets_tex_block, assets_lang):
        d.mkdir(parents=True, exist_ok=True)

    data_loot = res_data / "loot_table" / "blocks"
    data_recipe = res_data / "recipe"

    lang = {}
    for feature in spec.get("features", []):
        ftype = feature.get("name", "")
        if ftype == "item":
            item_name = feature.get("item_name", mod_id)
            with open(assets_items / (item_name + ".json"), "w") as f:
                json.dump({"model": {"type": "minecraft:model", "model": mod_id + ":item/" + item_name}}, f, indent=2)
            with open(assets_models_item / (item_name + ".json"), "w") as f:
                json.dump({"parent": "minecraft:item/generated",
                           "textures": {"layer0": mod_id + ":item/" + item_name}}, f, indent=2)
            (assets_tex_item / (item_name + ".png")).write_bytes(make_png(16, 16, 200, 120, 40))
            lang["item." + mod_id + "." + item_name] = mod_name + " Item"
        elif ftype == "block":
            block_name = feature.get("block_name", mod_id)
            with open(assets_items / (block_name + ".json"), "w") as f:
                json.dump({"model": {"type": "minecraft:model", "model": mod_id + ":block/" + block_name}}, f, indent=2)
            with open(assets_blockstates / (block_name + ".json"), "w") as f:
                json.dump({"variants": {"": {"model": mod_id + ":block/" + block_name}}}, f, indent=2)
            with open(assets_models_block / (block_name + ".json"), "w") as f:
                json.dump({"parent": "minecraft:block/cube_all",
                           "textures": {"all": mod_id + ":block/" + block_name}}, f, indent=2)
            (assets_tex_block / (block_name + ".png")).write_bytes(make_png(16, 16, 90, 110, 130))
            data_loot.mkdir(parents=True, exist_ok=True)
            with open(data_loot / (block_name + ".json"), "w") as f:
                json.dump({
                    "type": "minecraft:block",
                    "pools": [{
                        "rolls": 1,
                        "entries": [{"type": "minecraft:item", "name": mod_id + ":" + block_name}],
                        "conditions": [{"condition": "minecraft:survives_explosion"}]
                    }],
                    "random_sequence": mod_id + ":blocks/" + block_name
                }, f, indent=2)
            lang["block." + mod_id + "." + block_name] = mod_name + " Block"
        elif ftype == "recipe":
            recipe_name = feature.get("recipe_name", mod_id)
            data_recipe.mkdir(parents=True, exist_ok=True)
            with open(data_recipe / (recipe_name + ".json"), "w") as f:
                json.dump({
                    "type": "minecraft:crafting_shaped",
                    "pattern": ["#"],
                    "key": {"#": mod_id + ":" + mod_id},
                    "result": {"count": 1, "id": mod_id + ":" + mod_id}
                }, f, indent=2)

    with open(assets_lang / "en_us.json", "w") as f:
        json.dump(lang, f, indent=2)

    # Ensure LICENSE exists (referenced by jar.from('LICENSE'))
    license_path = project_dir / "LICENSE"
    if not license_path.exists():
        with open(license_path, "w") as f:
            f.write("MIT License\n")

    # Return result
    generated_java = sorted(
        str(p.relative_to(project_dir)) for p in src_main_java.rglob("*.java")
    )
    return {
        "project_dir": str(project_dir),
        "mod_id": mod_id,
        "mc_version": spec.get("mc_version", "26.3"),
        "features_count": len(spec.get("features", [])),
        "generated_files": [
            "fabric.mod.json",
            "build.gradle",
            "settings.gradle",
            mod_id + "_initializer.java",
            "LICENSE"
        ] + generated_java,
        "version_profile": profile["version"]
    }


def generate_from_spec(spec, target_dir):
    """Public API: generate a full mod project from a specification dict."""
    return generate_project(spec, target_dir)


def main():
    if len(sys.argv) < 3:
        print("Usage: python3 tools/project_generator.py <spec_json_file> <target_directory>")
        sys.exit(1)
    spec_path = sys.argv[1]
    target_dir = sys.argv[2]
    with open(spec_path) as f:
        spec = json.load(f)
    result = generate_from_spec(spec, target_dir)
    print("Project generated at: " + result["project_dir"])
    print("Mod ID: " + result["mod_id"])
    print("Minecraft version: " + result["mc_version"])
    print("Features: " + str(result["features_count"]))
    print("Generated " + str(len(result["generated_files"])) + " file(s)")


if __name__ == "__main__":
    main()
