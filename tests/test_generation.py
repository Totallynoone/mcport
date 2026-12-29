"""Unit tests for the Native Creation generation pipeline.

Covers: schema parsing/validation, deterministic generation, assets,
generated Java structure, safe output (collision, overwrite, stale cleanup,
rollback), JAR checks, CLI commands and base-dir texture handling.

Run with:  python3 tests/test_generation.py
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools" / "native_creation"))
sys.path.insert(0, str(REPO_ROOT))

from tools.native_creation.schema import parse_spec, SpecValidationError
from tools.native_creation.codegen import generate_sources
from tools.native_creation.assembly import ProjectAssembly, Manifest
from tools.native_creation.verify import (
    Verifier,
    check_jar_resources,
    parse_gametest_log,
    parse_java_errors,
    resolve_gradle,
)
from tools.native_creation.png import procedural_texture
from tools.native_creation.cli import main as cli_main

CRYSTAL_SPEC_PATH = REPO_ROOT / "examples" / "crystal_kit" / "spec.json"
SHOWCASE_SPEC_PATH = REPO_ROOT / "examples" / "showcase" / "spec.json"

SPEC_V1 = {
    "mod_id": "test_mod",
    "mod_name": "Test Mod",
    "version": "1.0.0",
    "mc_version": "26.3",
    "description": "A test mod for MCPort",
    "features": [
        {"name": "item", "class_name": "ItemHandler", "item_name": "test_item"},
        {"name": "block", "class_name": "BlockHandler", "block_name": "test_block"},
    ],
    "authors": [{"name": "Test"}],
    "package": "com.example",
}

SPEC_V2 = {
    "schema_version": 2,
    "mod_id": "test_mod",
    "mod_name": "Test Mod",
    "version": "1.0.0",
    "mc_version": "26.3",
    "description": "A test mod for MCPort",
    "features": [
        {"name": "item", "class_name": "ItemHandler", "item_name": "test_item"},
        {"name": "block", "class_name": "BlockHandler", "block_name": "test_block"},
    ],
    "authors": [{"name": "Test"}],
    "package": "com.example",
}


def expect_validation_error(spec: dict, label: str) -> None:
    try:
        parse_spec(spec)
    except SpecValidationError:
        return
    raise AssertionError(label + " should have been rejected")


def temp_dir() -> Path:
    return Path(tempfile.mkdtemp(prefix="nc_test_"))


def crystal_spec() -> dict:
    return json.loads(CRYSTAL_SPEC_PATH.read_text(encoding="utf-8"))


def generated_text(sources: dict[str, bytes], suffix: str) -> str:
    return "\n".join(
        data.decode("utf-8") for path, data in sorted(sources.items()) if path.endswith(suffix)
    )


def strip_java_literals(source: str) -> str:
    source = re.sub(r'"(?:\\.|[^"\\])*"', '""', source)
    source = re.sub(r"'(?:\\.|[^'\\])*'", "''", source)
    return source


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

def test_v1_parse():
    ir = parse_spec(SPEC_V1)
    assert ir.mod_id == "test_mod"
    assert len(ir.features) == 2
    assert ir.source_schema_version == 1
    assert ir.schema_version == 2


def test_v2_parse():
    ir = parse_spec(SPEC_V2)
    assert ir.schema_version == 2
    assert ir.source_schema_version == 2
    assert ir.mod_id == "test_mod"
    assert len(ir.features) == 2


def test_v1_v2_equivalence():
    ir1 = parse_spec(SPEC_V1)
    ir2 = parse_spec(SPEC_V2)
    assert ir1.mod_id == ir2.mod_id
    assert [f.type for f in ir1.features] == [f.type for f in ir2.features]
    assert [f.params["item_name"] for f in ir1.items()] == [f.params["item_name"] for f in ir2.items()]


def test_invalid_mod_id():
    expect_validation_error({
        "mod_id": "invalid-id with spaces",
        "mod_name": "Test",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [],
    }, "invalid mod_id")


def test_duplicate_item_id():
    expect_validation_error({
        "mod_id": "test_mod",
        "mod_name": "Test",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [
            {"name": "item", "item_name": "dup_item"},
            {"name": "item", "item_name": "dup_item"},
        ],
    }, "duplicate item id")


def test_missing_mod_id():
    expect_validation_error({
        "mod_name": "Test",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [],
    }, "missing mod_id")


def test_unknown_feature():
    expect_validation_error({
        "mod_id": "test_mod",
        "mod_name": "Test",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [{"name": "unsupported_feature", "item_name": "test"}],
    }, "unknown feature")


def test_missing_profile():
    expect_validation_error({
        "mod_id": "test_mod",
        "mod_name": "Test",
        "version": "1.0.0",
        "mc_version": "99.0",
        "features": [],
    }, "missing version profile")


def test_valid_resource_name():
    ir = parse_spec({
        "schema_version": 2,
        "mod_id": "test",
        "mod_name": "Test",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [{"name": "item", "item_name": "valid_name"}],
    })
    # v2 class_name is optional; a default class name is assigned.
    assert ir.items()[0].class_name == "ValidNameItem"
    expect_validation_error({
        "schema_version": 2,
        "mod_id": "test",
        "mod_name": "Test",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [{"name": "item", "item_name": "Bad Name"}],
    }, "invalid item_name")


def test_spec_without_features():
    ir = parse_spec({
        "mod_id": "empty_mod",
        "mod_name": "Empty",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [],
        "authors": [{"name": "Test"}],
    })
    assert ir.features == []


# ---------------------------------------------------------------------------
# Code generation
# ---------------------------------------------------------------------------

def test_v1_generation():
    ir = parse_spec(SPEC_V1)
    sources = generate_sources(ir)
    java_files = [k for k in sources if k.endswith(".java")]
    assert any("Initializer" in f for f in java_files), java_files
    assert "src/main/resources/fabric.mod.json" in sources
    assert "src/main/resources/assets/test_mod/lang/en_us.json" in sources


def test_v2_generation():
    ir = parse_spec(SPEC_V2)
    sources = generate_sources(ir)
    assert len(sources) > 10
    assert "src/main/resources/assets/test_mod/textures/item/test_item.png" in sources
    assert "src/main/resources/assets/test_mod/textures/block/test_block.png" in sources
    assert "src/main/resources/data/test_mod/loot_table/blocks/test_block.json" in sources


def test_deterministic_generation():
    sources1 = generate_sources(parse_spec(SPEC_V2))
    sources2 = generate_sources(parse_spec(SPEC_V2))
    assert sources1 == sources2


def test_assets_production():
    ir = parse_spec(crystal_spec())
    sources = generate_sources(ir)
    prefix = "src/main/resources/assets/crystal_kit/"
    assert prefix + "lang/en_us.json" in sources
    lang = json.loads(sources[prefix + "lang/en_us.json"])
    assert lang["item.crystal_kit.crystal_shard"] == "Crystal Shard"
    assert lang["block.crystal_kit.crystal_block"] == "Crystal Block"
    assert prefix + "items/crystal_shard.json" in sources
    assert prefix + "models/item/crystal_shard.json" in sources
    assert prefix + "blockstates/crystal_block.json" in sources
    assert prefix + "models/block/crystal_block.json" in sources
    for texture in (
        prefix + "textures/item/crystal_shard.png",
        prefix + "textures/block/crystal_block.png",
        prefix + "textures/entity/crystal_sprite.png",
    ):
        assert sources[texture][:8] == b"\x89PNG\r\n\x1a\n", texture
    assert "src/main/resources/data/crystal_kit/recipe/crystal_block_from_shard.json" in sources
    recipe = json.loads(sources["src/main/resources/data/crystal_kit/recipe/crystal_block_from_shard.json"])
    assert recipe["type"] == "minecraft:crafting_shaped"
    assert recipe["result"]["id"] == "crystal_kit:crystal_block"
    assert "src/main/resources/data/crystal_kit/loot_table/blocks/crystal_block.json" in sources


def test_generated_java_structure():
    sources = generate_sources(parse_spec(crystal_spec()))
    java_paths = [p for p in sources if p.endswith(".java")]
    assert len(java_paths) >= 8, java_paths
    for path in java_paths:
        src = sources[path].decode("utf-8")
        assert src.startswith("package "), path
        assert src.endswith("\n"), path
        assert "\r" not in src, path
        assert "mymod.MOD_ID" not in src, path
        assert "Placeholder" not in src, path
        for line in src.splitlines():
            if line.startswith("import "):
                assert line.endswith(";"), f"{path}: import without semicolon: {line}"
        stripped = strip_java_literals(src)
        assert stripped.count("{") == stripped.count("}"), f"{path}: unbalanced braces"
        assert stripped.count("(") == stripped.count(")"), f"{path}: unbalanced parentheses"

    game_tests = sources[
        "src/main/java/com/example/crystal_kit/CrystalKitGameTests.java"
    ].decode("utf-8")
    assert "import net.minecraft.gametest.framework.GameTestHelper;" in game_tests
    assert "import net.fabricmc.fabric.api.gametest.v1.GameTest;" in game_tests
    assert "testItem_crystal_shard" in game_tests
    assert "testBlock_crystal_block" in game_tests
    assert "testEntity_crystal_sprite" in game_tests
    assert "helper.succeed();" in game_tests

    item = sources["src/main/java/com/example/crystal_kit/CrystalShardHandler.java"].decode("utf-8")
    assert "import net.minecraft.world.item.Rarity;" in item

    client_init = sources[
        "src/main/java/com/example/crystal_kit/client/CrystalKitClient.java"
    ].decode("utf-8")
    assert "import com.example.crystal_kit.CrystalSpriteHandler;" in client_init

    renderer = sources[
        "src/main/java/com/example/crystal_kit/client/CrystalSpriteHandlerEntityRenderer.java"
    ].decode("utf-8")
    assert "import com.example.crystal_kit.CrystalKitInitializer;" in renderer


def test_effect_action_imports():
    spec = {
        "schema_version": 2,
        "mod_id": "fx_mod",
        "mod_name": "FX Mod",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [
            {"name": "block", "block_name": "fx_block",
             "interaction": {"actions": [{"type": "effect", "effect": "speed", "target": "self"}]}},
            {"name": "entity", "entity_name": "fx_mob",
             "interaction": {"actions": [{"type": "effect", "effect": "speed", "target": "self"}]}},
            {"name": "command", "command_name": "fx",
             "subcommands": [{"name": "buff",
                              "arguments": [{"name": "who", "type": "entity"}],
                              "actions": [{"type": "heal", "amount": 1.0, "target": "who"},
                                          {"type": "effect", "effect": "glowing", "target": "who"}]}]},
        ],
    }
    sources = generate_sources(parse_spec(spec))
    base = "src/main/java/com/example/fx_mod/"
    block = sources[base + "FxBlockBlock.java"].decode("utf-8")
    entity = sources[base + "FxMobEntityHandlerEntity.java"].decode("utf-8")
    command = sources[base + "FxCommand.java"].decode("utf-8")
    for label, source in (("block", block), ("entity", entity), ("command", command)):
        assert "import net.minecraft.world.effect.MobEffects;" in source, label
    assert "import net.minecraft.world.entity.LivingEntity;" in command


def test_gametest_covers_recipes_config_and_commands():
    spec = {
        "schema_version": 2,
        "mod_id": "gt_mod",
        "mod_name": "GT Mod",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [
            {"name": "item", "item_name": "gt_item"},
            {"name": "block", "block_name": "gt_block"},
            {"name": "recipe", "recipe_name": "gt_block_recipe", "type": "shaped",
             "result": "gt_mod:gt_block", "pattern": ["GG", "GG"], "key": {"G": "gt_mod:gt_item"}},
            {"name": "recipe", "recipe_name": "gt_smelt", "type": "smelting",
             "result": "gt_mod:gt_item", "ingredient": "gt_mod:gt_block"},
            {"name": "recipe", "recipe_name": "gt_mix", "type": "shapeless",
             "result": "gt_mod:gt_item", "ingredients": ["gt_mod:gt_item", "minecraft:stick"]},
            {"name": "config", "settings": [
                {"key": "enabled", "type": "bool", "default": True},
                {"key": "count", "type": "int", "default": 5, "min": 0, "max": 10},
                {"key": "ratio", "type": "float", "default": 1.5, "min": 0.0, "max": 10.0},
                {"key": "mode", "type": "enum", "default": "a", "values": ["a", "b"]},
                {"key": "label", "type": "string", "default": "x"},
            ]},
            {"name": "command", "command_name": "gtcmd",
             "actions": [{"type": "message", "text": "hi"}],
             "subcommands": [
                 {"name": "sub",
                  "arguments": [{"name": "n", "type": "integer", "min": 1, "max": 3}],
                  "actions": [{"type": "message", "text": "n={n}"},
                              {"type": "config_set", "key": "mode", "value": "b"}]},
                 {"name": "who",
                  "arguments": [{"name": "target", "type": "player"}],
                  "actions": [{"type": "message", "text": "hi {target}"}]},
             ]},
        ],
    }
    sources = generate_sources(parse_spec(spec))
    tests = sources["src/main/java/com/example/gt_mod/GtModGameTests.java"].decode("utf-8")

    assert "public void testItem_gt_item" in tests
    assert "public void testRecipe_gt_block_recipe" in tests
    assert "CraftingInput.of(2, 2" in tests
    assert "public void testRecipe_gt_smelt" in tests
    assert "RecipeType.SMELTING" in tests
    assert "SingleRecipeInput" in tests
    assert "public void testRecipe_gt_mix" in tests
    assert "RecipeType.CRAFTING" in tests
    assert "match.value().assemble(input)" in tests

    for key in ("enabled", "count", "ratio", "mode", "label"):
        assert "public void testConfig_" + key in tests, key
    assert "GtModConfig.set(" in tests
    assert "GtModConfig.load();" in tests
    assert "readConfig(configFile)" in tests
    assert "snapshotConfig(configFile)" in tests
    assert "restoreConfig(configFile, original)" in tests
    assert 'set("enabled", "maybe")' in tests
    assert 'set("count", "notanint")' in tests
    assert 'set("ratio", "notanumber")' in tests
    assert 'set("mode", "__gt_invalid__")' in tests

    assert "public void testCommand_gtcmd_" in tests
    assert 'execute("gtcmd", source)' in tests
    assert 'execute("gtcmd sub 1", source)' in tests
    assert 'execute("gtcmd who @p", source)' in tests
    assert "makeMockServerPlayerInLevel();" in tests
    assert "PermissionSet.ALL_PERMISSIONS" in tests
    assert "getRoot().getChild(\"gtcmd\") == null" in tests


def test_gametest_can_be_disabled():
    spec = dict(SPEC_V2)
    spec["verification"] = {"gametest": False}
    ir = parse_spec(spec)
    sources = generate_sources(ir)
    assert not any(p.endswith("GameTests.java") for p in sources)
    fabmod = json.loads(sources["src/main/resources/fabric.mod.json"])
    assert "fabric-gametest" not in fabmod["entrypoints"]

    default_ir = parse_spec(SPEC_V2)
    default_sources = generate_sources(default_ir)
    assert any(p.endswith("GameTests.java") for p in default_sources)
    default_fabmod = json.loads(default_sources["src/main/resources/fabric.mod.json"])
    assert "fabric-gametest" in default_fabmod["entrypoints"]


# ---------------------------------------------------------------------------
# Assembly / safe output
# ---------------------------------------------------------------------------

def test_manifest_roundtrip():
    tmp = temp_dir()
    try:
        manifest = Manifest()
        manifest["a.json"] = "hash-a"
        manifest["b.json"] = "hash-b"
        manifest.save(tmp / ".native_creation_manifest.json")
        loaded = Manifest.load(tmp / ".native_creation_manifest.json")
        assert dict(loaded) == dict(manifest)
        assert Manifest.load(tmp / "missing.json") == {}
        (tmp / "broken.json").write_text("{not json", encoding="utf-8")
        assert Manifest.load(tmp / "broken.json") == {}
    finally:
        shutil.rmtree(tmp)


def test_assembly_generate_and_overwrite():
    tmp = temp_dir()
    try:
        ir = parse_spec(SPEC_V2)
        sources = generate_sources(ir)

        assembly = ProjectAssembly(ir, tmp)
        assembly.plan(sources)
        assert not assembly.errors, assembly.errors
        assert assembly.commit() is True
        assert (tmp / "src/main/resources/fabric.mod.json").is_file()
        manifest = Manifest.load(tmp / ".native_creation_manifest.json")
        assert set(manifest) == set(sources)

        # Second run with the same content writes nothing and still succeeds.
        again = ProjectAssembly(ir, tmp)
        again.plan(sources)
        assert not again.errors, again.errors
        assert again.generated == {}
        assert len(again.unchanged) == len(sources)
        assert again.commit() is True

        # Changed spec content updates a tracked, unmodified generated file without --overwrite.
        changed = dict(sources)
        key = "src/main/resources/fabric.mod.json"
        changed[key] = sources[key] + b"\n"
        update = ProjectAssembly(ir, tmp)
        update.plan(changed)
        assert not update.errors, update.errors
        assert update.changed == [key], update.changed
        assert update.commit() is True
        assert (tmp / key).read_bytes() == changed[key]

        # A user edit must not be overwritten by default.
        user_edit = dict(changed)
        user_edit[key] = changed[key] + b"// user edit\n"
        (tmp / key).write_bytes(user_edit[key])
        conflict = ProjectAssembly(ir, tmp)
        conflict.plan(changed)
        assert conflict.errors, "expected a conflict error for a user-edited file"
        assert conflict.conflicts and conflict.conflicts[0][0] == key
        assert conflict.commit() is False
        assert (tmp / key).read_bytes() == user_edit[key]

        # With overwrite, the user-edited file is replaced.
        forced = ProjectAssembly(ir, tmp, overwrite=True)
        forced.plan(sources)
        assert not forced.errors, forced.errors
        assert forced.commit() is True
        assert (tmp / key).read_bytes() == sources[key]
    finally:
        shutil.rmtree(tmp)


def test_assembly_rejects_path_traversal():
    tmp = temp_dir()
    try:
        assembly = ProjectAssembly(parse_spec(SPEC_V2), tmp)
        assembly.plan({"../escape.txt": b"x"})
        assert assembly.errors, "expected a path traversal error"
        assert not (tmp.parent / "escape.txt").exists()
    finally:
        shutil.rmtree(tmp)


def test_stale_cleanup():
    tmp = temp_dir()
    try:
        a = ProjectAssembly(parse_spec(SPEC_V2), tmp, overwrite=True)
        a.plan({"a.txt": b"A", "b.txt": b"B"})
        assert a.commit() is True
        a.cleanup_stale()
        assert (tmp / "a.txt").read_bytes() == b"A"
        assert (tmp / "b.txt").read_bytes() == b"B"

        # Regenerate with only a.txt: tracked, unchanged b.txt must be removed.
        b = ProjectAssembly(parse_spec(SPEC_V2), tmp, overwrite=True)
        b.plan({"a.txt": b"A"})
        assert b.commit() is True
        b.cleanup_stale()
        assert (tmp / "a.txt").is_file()
        assert not (tmp / "b.txt").exists()
        assert set(Manifest.load(tmp / ".native_creation_manifest.json")) == {"a.txt"}
    finally:
        shutil.rmtree(tmp)


def test_stale_cleanup_keeps_user_edits_and_unrelated_files():
    tmp = temp_dir()
    try:
        (tmp / "unrelated.txt").write_text("mine", encoding="utf-8")
        a = ProjectAssembly(parse_spec(SPEC_V2), tmp, overwrite=True)
        a.plan({"a.txt": b"A", "b.txt": b"B"})
        assert a.commit() is True
        a.cleanup_stale()

        (tmp / "b.txt").write_text("edited by user", encoding="utf-8")

        b = ProjectAssembly(parse_spec(SPEC_V2), tmp, overwrite=True)
        b.plan({"a.txt": b"A"})
        assert b.commit() is True
        b.cleanup_stale()
        assert (tmp / "b.txt").read_text(encoding="utf-8") == "edited by user"
        assert (tmp / "unrelated.txt").read_text(encoding="utf-8") == "mine"
    finally:
        shutil.rmtree(tmp)


def test_rollback_restores_overwritten_files():
    tmp = temp_dir()
    try:
        (tmp / "a.txt").write_bytes(b"old-a")
        (tmp / "b.txt").mkdir()  # Cannot be written as a file -> forces failure.
        assembly = ProjectAssembly(parse_spec(SPEC_V2), tmp, overwrite=True)
        assembly.plan({"a.txt": b"new-a", "b.txt": b"new-b"})
        assert assembly.errors == [], assembly.errors
        assert assembly.commit() is False
        assert (tmp / "a.txt").read_bytes() == b"old-a"
        assert (tmp / "b.txt").is_dir()
    finally:
        shutil.rmtree(tmp)


# ---------------------------------------------------------------------------
# Verification helpers
# ---------------------------------------------------------------------------

def make_zip(path: Path, entries: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, "w") as z:
        for name, data in entries.items():
            z.writestr(name, data)


def test_jar_resource_checks():
    tmp = temp_dir()
    try:
        empty = tmp / "empty.jar"
        make_zip(empty, {})
        code, _ = check_jar_resources(empty)
        assert code == 1, "empty ZIP must fail"

        bad = tmp / "bad.jar"
        bad.write_bytes(b"not a zip")
        code, _ = check_jar_resources(bad)
        assert code == 1, "invalid ZIP must fail"

        missing_mod = tmp / "no_mod.jar"
        make_zip(missing_mod, {"a.txt": b"x"})
        code, _ = check_jar_resources(missing_mod)
        assert code == 1, "JAR without fabric.mod.json must fail"

        good = tmp / "good.jar"
        make_zip(good, {
            "fabric.mod.json": b"{}",
            "assets/test_mod/lang/en_us.json": b"{}",
        })
        code, _ = check_jar_resources(good, ["fabric.mod.json", "assets/test_mod/lang/en_us.json"])
        assert code == 0

        code, _ = check_jar_resources(good, ["assets/test_mod/recipe/missing.json"])
        assert code == 1, "missing expected resource must fail"

        code, _ = check_jar_resources(tmp / "nope.jar")
        assert code == 1, "missing JAR must fail"
    finally:
        shutil.rmtree(tmp)


def test_verifier_without_gradle_reports_blocked():
    tmp = temp_dir()
    try:
        project = tmp / "mod"
        project.mkdir()
        report_dir = tmp / "report"
        verifier = Verifier(project, report_dir, gradle_path=tmp / "missing-gradle")
        assert verifier.gradle_path is None
        report = verifier.run_all(run_server=False)
        by_name = {r.name: r for r in report.results}
        assert by_name["gradle_build"].status == "BLOCKED"
        assert by_name["runGameTest"].status == "NOT TESTED"
        assert by_name["jar_resources"].status == "FAIL"
        assert (report_dir / "summary.json").is_file()
        assert (report_dir / "summary.md").is_file()
        summary = json.loads((report_dir / "summary.json").read_text(encoding="utf-8"))
        assert summary["summary"]["fail"] == 1
    finally:
        shutil.rmtree(tmp)


def test_verifier_build_uses_plain_gradle():
    import tools.native_creation.verify as verify_mod

    tmp = temp_dir()
    original = verify_mod.run_gradle_build
    calls = []

    def fake_run(mod_dir, gradle_path, extra_args=None):
        calls.append(extra_args)
        return "", "", 0

    try:
        fake_gradle = tmp / "gradle"
        fake_gradle.write_text("#!/bin/sh\n", encoding="utf-8")
        verify_mod.run_gradle_build = fake_run
        verifier = verify_mod.Verifier(tmp / "mod", tmp / "report", gradle_path=fake_gradle)
        verifier.verify_build()
        assert calls == [None], f"expected a plain gradle build, got extra args: {calls}"
        assert verifier.report.results[-1].status == "PASS"
    finally:
        verify_mod.run_gradle_build = original
        shutil.rmtree(tmp)


def test_resolve_gradle_uses_path_lookup():
    tmp = temp_dir()
    try:
        assert resolve_gradle(tmp, "missing-gradle") is None
        wrapper = tmp / "gradlew"
        wrapper.write_text("#!/bin/sh\n", encoding="utf-8")
        # Wrapper name depends on the OS, so create both spellings for the test.
        (tmp / "gradlew.bat").write_text("@echo off\n", encoding="utf-8")
        assert resolve_gradle(tmp) == wrapper or resolve_gradle(tmp).name == "gradlew.bat"
    finally:
        shutil.rmtree(tmp)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def run_cli(args: list[str]) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli_main(args)
    return code, out.getvalue()


def test_cli_validate():
    code, output = run_cli(["validate", str(CRYSTAL_SPEC_PATH)])
    assert code == 0, output
    assert "Spec valid" in output

    bad = temp_dir()
    try:
        bad_spec = bad / "bad.json"
        bad_spec.write_text(json.dumps({"mod_id": "Bad Id"}), encoding="utf-8")
        code, output = run_cli(["validate", str(bad_spec)])
        assert code == 1, output
    finally:
        shutil.rmtree(bad)


def test_cli_generate_temp_and_idempotent():
    tmp = temp_dir()
    try:
        target = tmp / "out"
        code, output = run_cli(["generate", str(CRYSTAL_SPEC_PATH), "--target", str(target)])
        assert code == 0, output
        lang = target / "src/main/resources/assets/crystal_kit/lang/en_us.json"
        assert lang.is_file()
        assert (target / "src/main/resources/data/crystal_kit/recipe/crystal_block_from_shard.json").is_file()
        assert (target / "src/main/resources/assets/crystal_kit/textures/item/crystal_shard.png").is_file()

        code, output = run_cli(["generate", str(CRYSTAL_SPEC_PATH), "--target", str(target)])
        assert code == 0, output
        assert "0 added" in output and "unchanged" in output, output
    finally:
        shutil.rmtree(tmp)


def test_cli_base_dir_texture_file():
    tmp = temp_dir()
    try:
        spec_dir = tmp / "spec"
        texture_dir = tmp / "textures"
        spec_dir.mkdir()
        texture_dir.mkdir()
        texture_bytes = procedural_texture("generic", None, 1234)
        (texture_dir / "my_item.png").write_bytes(texture_bytes)

        spec = {
            "schema_version": 2,
            "mod_id": "texture_mod",
            "mod_name": "Texture Mod",
            "version": "1.0.0",
            "mc_version": "26.3",
            "features": [
                {"name": "item", "item_name": "my_item", "texture": {"file": "my_item.png"}},
            ],
        }
        spec_path = spec_dir / "spec.json"
        spec_path.write_text(json.dumps(spec), encoding="utf-8")

        target = tmp / "out"
        code, output = run_cli([
            "generate", str(spec_path), "--target", str(target), "--base-dir", str(texture_dir),
        ])
        assert code == 0, output
        generated = target / "src/main/resources/assets/texture_mod/textures/item/my_item.png"
        assert generated.read_bytes() == texture_bytes

        # Without the texture directory, validation must fail (no silent fallback).
        code, output = run_cli(["generate", str(spec_path), "--target", str(tmp / "out2")])
        assert code == 1, output
        assert "texture" in output.lower(), output
    finally:
        shutil.rmtree(tmp)


def test_event_feature_generation():
    spec = {
        "schema_version": 2,
        "mod_id": "event_mod",
        "mod_name": "Event Mod",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [
            {"name": "event", "event_name": "break_bonus", "trigger": "block_break", "actions": [{"type": "message", "text": "broken"}]},
            {"name": "event", "event_name": "death_bonus", "trigger": "entity_death", "actions": [{"type": "message", "text": "died"}]},
        ],
    }
    ir = parse_spec(spec)
    assert [f.type for f in ir.features] == ["event", "event"]
    sources = generate_sources(ir)
    event_java = generated_text(sources, "BreakBonusEvent.java")
    assert "PlayerBlockBreakEvents.AFTER.register" in event_java
    assert "handle(source);" in event_java
    assert "DeathBonusEvent.java" in "\n".join(sources)
    assert "ServerLivingEntityEvents.AFTER_DEATH.register" in generated_text(sources, "DeathBonusEvent.java")
    assert "BreakBonusEvent.register();" in generated_text(sources, "EventModInitializer.java")
    tests = generated_text(sources, "EventModGameTests.java")
    assert "testEvent_break_bonus" in tests
    assert "PlayerBlockBreakEvents.AFTER.invoker().afterBlockBreak" in tests
    assert "ServerLivingEntityEvents.AFTER_DEATH.invoker().afterDeath" in tests

    bad = json.loads(json.dumps(spec))
    bad["features"][0]["trigger"] = "tick"
    expect_validation_error(bad, "unknown event trigger")
    bad = json.loads(json.dumps(spec))
    bad["features"][0].pop("actions")
    expect_validation_error(bad, "event without actions")
    dup = json.loads(json.dumps(spec))
    dup["features"][1]["event_name"] = "break_bonus"
    expect_validation_error(dup, "duplicate event id")


def test_gametest_gameplay_coverage():
    raw = json.loads(SHOWCASE_SPEC_PATH.read_text(encoding="utf-8"))
    ir = parse_spec(raw, base_dir=SHOWCASE_SPEC_PATH.parent)
    sources = generate_sources(ir)
    tests = generated_text(sources, "RubyShowcaseGameTests.java")
    for needle in (
        "testBlockDrops_ruby_block",
        "testBlockDrops_ruby_ore",
        "testBlockInteraction_ruby_block",
        "testEntityInteraction_ruby_golem",
        "testCreativeTab_ruby_tab",
        "testTag_item_ruby_materials",
        "testTag_item_ruby_all",
        "testTag_block_ruby_blocks",
        "testEvent_on_block_break",
        "testEvent_on_entity_death",
        "Block.getDrops(",
        "useWithoutItem(",
        "mobInteract(player, InteractionHand.MAIN_HAND)",
        "TAB.buildContents(",
        "getTagOrEmpty(tag)",
        "countDrops(",
        "testTool_ruby_sword",
        "stack.getMaxDamage()",
        "DataComponents.TOOL",
        "Attributes.ATTACK_DAMAGE",
        "Attributes.ATTACK_SPEED",
    ):
        assert needle in tests, "missing gameplay test code: " + needle
    block_java = generated_text(sources, "RubyBlockBlock.java")
    assert "public InteractionResult useWithoutItem(" in block_java
    entity_java = generated_text(sources, "RubyGolemEntityHandlerEntity.java")
    assert "public InteractionResult mobInteract(" in entity_java


def test_gradle_wrapper_toolchain_and_readme():
    ir = parse_spec(json.loads(SHOWCASE_SPEC_PATH.read_text(encoding="utf-8")))
    sources = generate_sources(ir)
    for rel in (
        "gradlew",
        "gradlew.bat",
        "gradle/wrapper/gradle-wrapper.jar",
        "gradle/wrapper/gradle-wrapper.properties",
        "README.md",
    ):
        assert rel in sources, "missing generated file: " + rel
    props = sources["gradle/wrapper/gradle-wrapper.properties"].decode("utf-8")
    assert "gradle-9.9.4-bin.zip" in props
    build_gradle = sources["build.gradle"].decode("utf-8")
    assert "languageVersion = JavaLanguageVersion.of(25)" in build_gradle
    readme = sources["README.md"].decode("utf-8")
    for needle in ("Features", "ruby", "Config", "config/ruby_showcase.properties", "Controls and behaviour", "./gradlew build", "./gradlew runGameTest", "./gradlew runServer"):
        assert needle in readme, "README missing: " + needle

    tmp = temp_dir()
    try:
        assembly = ProjectAssembly(ir, tmp)
        assembly.plan(sources)
        assert assembly.commit() is True
        assert (tmp / "gradlew").is_file()
        assert os.access(tmp / "gradlew", os.X_OK), "gradlew must be executable"
        code, output = run_cli(["generate", str(SHOWCASE_SPEC_PATH), "--target", str(tmp / "out"), "--dry-run"])
        assert code == 0, output
        assert "Added: 41" in output or "Added:" in output, output
        assert (tmp / "out" / "build.gradle").exists() is False, "dry run must not write files"
    finally:
        shutil.rmtree(tmp)


def test_safe_update_dry_run_and_kept_user_edits():
    tmp = temp_dir()
    try:
        code, output = run_cli(["generate", str(CRYSTAL_SPEC_PATH), "--target", str(tmp / "out")])
        assert code == 0, output
        target = tmp / "out"
        gradle_file = target / "build.gradle"
        gradle_file.write_text(gradle_file.read_text(encoding="utf-8") + "\n// user edit\n", encoding="utf-8")

        code, output = run_cli(["generate", str(CRYSTAL_SPEC_PATH), "--target", str(target), "--dry-run"])
        assert code == 1, output
        assert "Conflicts: 1" in output, output
        assert "build.gradle" in output, output
        assert "// user edit" in gradle_file.read_text(encoding="utf-8")

        code, output = run_cli(["generate", str(CRYSTAL_SPEC_PATH), "--target", str(target)])
        assert code == 1, output
        assert "No files were written" in output, output
        assert "// user edit" in gradle_file.read_text(encoding="utf-8")

        spec = crystal_spec()
        spec["features"] = [f for f in spec["features"] if f.get("name") != "command"]
        changed_spec = tmp / "changed.json"
        changed_spec.write_text(json.dumps(spec), encoding="utf-8")
        code, output = run_cli(["generate", str(changed_spec), "--target", str(target), "--overwrite"])
        assert code == 0, output
        assert "Command" not in "\n".join(p.name for p in (target / "src/main/java/com/example/crystal_kit").glob("*.java"))
    finally:
        shutil.rmtree(tmp)


def test_parse_java_errors():
    output = (
        "/tmp/mod/src/main/java/com/example/Test.java:12: error: cannot find symbol\n"
        "    Foo.bar();\n"
        "/tmp/mod/src/main/java/com/example/Test.java:12: error: cannot find symbol\n"
        "/tmp/mod/src/main/java/com/example/Other.java:3: error: incompatible types\n"
    )
    errors = parse_java_errors(output)
    assert len(errors) == 2, errors
    assert errors[0].endswith("Test.java:12: cannot find symbol"), errors
    assert errors[1].endswith("Other.java:3: incompatible types"), errors
    assert parse_java_errors("") == []


def test_verifier_server_smoke_check():
    import tools.native_creation.verify as verify_mod

    tmp = temp_dir()
    original = verify_mod.dedicate_server_run
    try:
        project = tmp / "mod"
        (project / "src/main/resources").mkdir(parents=True)
        (project / "src/main/resources/fabric.mod.json").write_text('{"id": "smoke"}', encoding="utf-8")
        (project / ".native_creation_project.json").write_text(json.dumps({
            "mod_id": "smoke", "verification": {"server": True}, "commands": ["smoke"],
        }), encoding="utf-8")
        fake_gradle = tmp / "gradle"
        fake_gradle.write_text("#!/bin/sh\n", encoding="utf-8")
        calls = []

        def ok_run(mod_dir, gradle_path, commands=None, timeout=180, eula=True):
            calls.append(list(commands or []))
            (mod_dir / "run").mkdir(parents=True, exist_ok=True)
            (mod_dir / "run/eula.txt").write_text("eula=true\n", encoding="utf-8")
            return "Done (1.2s)! For help, type help\nStopping server\n", "", 0

        verify_mod.dedicate_server_run = ok_run
        verifier = verify_mod.Verifier(project, tmp / "report", gradle_path=fake_gradle)
        verifier.verify_server()
        result = verifier.report.results[-1]
        assert result.name == "dedicated_server"
        assert result.status == "PASS", result.details
        assert calls[0][0] == "list" and "help smoke" in calls[0], calls
        assert (project / "run/eula.txt").is_file()

        verify_mod.dedicate_server_run = lambda *a, **k: ("Done (1s)!\nStopping server\nUnknown or incomplete command\n", "", 0)
        verifier2 = verify_mod.Verifier(project, tmp / "report2", gradle_path=fake_gradle)
        verifier2.verify_server()
        assert verifier2.report.results[-1].status == "FAIL"

        (project / ".native_creation_project.json").write_text(json.dumps({
            "mod_id": "smoke", "verification": {"server": False}, "commands": [],
        }), encoding="utf-8")
        verifier3 = verify_mod.Verifier(project, tmp / "report3", gradle_path=fake_gradle)
        verifier3.verify_server()
        assert verifier3.report.results[-1].status == "NOT TESTED"
    finally:
        verify_mod.dedicate_server_run = original
        shutil.rmtree(tmp)


def test_parse_gametest_log():
    tmp = temp_dir()
    try:
        ok_log = tmp / "ok.log"
        ok_log.write_text(
            "===== 12 GAME TESTS COMPLETE IN 3.2s =====\nAll 12 required tests passed\n",
            encoding="utf-8",
        )
        info = parse_gametest_log(ok_log)
        assert info["success"] is True, info
        assert info["total"] == 12 and info["passed"] == 12 and info["failed"] == 0, info

        bad_log = tmp / "bad.log"
        bad_log.write_text(
            "===== 12 GAME TESTS COMPLETE IN 3.2s =====\n2 required tests failed\nAll 10 required tests passed\n",
            encoding="utf-8",
        )
        info = parse_gametest_log(bad_log)
        assert info["success"] is False, info
        assert info["failed"] == 2, info

        incomplete = tmp / "incomplete.log"
        incomplete.write_text("All 12 required tests passed\n", encoding="utf-8")
        assert parse_gametest_log(incomplete)["success"] is False
        assert parse_gametest_log(tmp / "missing.log")["success"] is False
    finally:
        shutil.rmtree(tmp)


def test_verifier_jar_classes_and_metadata():
    tmp = temp_dir()
    try:
        project = tmp / "mod"
        (project / "src/main/resources").mkdir(parents=True)
        (project / "src/main/java/com/example/demo").mkdir(parents=True)
        (project / "src/main/resources/fabric.mod.json").write_text(
            json.dumps({"id": "demo", "entrypoints": {"main": ["com.example.demo.DemoInitializer"]}}),
            encoding="utf-8",
        )
        (project / "src/main/java/com/example/demo/DemoInitializer.java").write_text(
            "package com.example.demo; public class DemoInitializer {}\n", encoding="utf-8"
        )
        libs = project / "build/libs"
        libs.mkdir(parents=True)
        jar = libs / "demo-1.0.0.jar"
        make_zip(jar, {
            "fabric.mod.json": (project / "src/main/resources/fabric.mod.json").read_bytes(),
            "com/example/demo/DemoInitializer.class": b"\xca\xfe\xba\xbe",
        })

        verifier = Verifier(project, tmp / "report", gradle_path=tmp / "missing")
        expected = verifier._expected_jar_entries()
        assert "fabric.mod.json" in expected, expected
        assert "com/example/demo/DemoInitializer.class" in expected, expected
        assert verifier._jar_metadata_problems(jar) == []
        verifier.verify_jar_resources()
        result = verifier.report.results[-1]
        assert result.name == "jar_resources"
        assert result.status == "PASS", result.details
        assert result.sha256 and len(result.sha256) == 64, result.sha256

        # A JAR without the compiled class or main entrypoint must fail.
        bad = libs / "bad-1.0.0.jar"
        make_zip(bad, {"fabric.mod.json": json.dumps({"id": "demo"}).encode("utf-8")})
        verifier2 = Verifier(project, tmp / "report2", gradle_path=tmp / "missing")
        assert verifier2._jar_metadata_problems(bad), "missing main entrypoint/classes must fail"
        code, details = check_jar_resources(bad, expected)
        assert code == 1 and "DemoInitializer.class" in details, details
    finally:
        shutil.rmtree(tmp)


def test_corpus_examples_valid():
    from tools.native_creation.corpus import example_specs
    specs = example_specs()
    names = {p.parent.name for p in specs}
    assert "crystal_kit" in names and "showcase" in names, names
    for spec_path in specs:
        raw = json.loads(spec_path.read_text(encoding="utf-8"))
        ir = parse_spec(raw, base_dir=spec_path.parent)
        assert ir.features, spec_path


def test_no_hardcoded_device_paths():
    device_paths = ("/data/user/" + "0", "ai." + "antigem")
    for root in (REPO_ROOT / "tools", REPO_ROOT / "tests"):
        for path in root.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for needle in device_paths:
                assert needle not in text, f"hard-coded device path in {path}"


TESTS = [
    test_v1_parse,
    test_v2_parse,
    test_v1_v2_equivalence,
    test_invalid_mod_id,
    test_duplicate_item_id,
    test_missing_mod_id,
    test_unknown_feature,
    test_missing_profile,
    test_valid_resource_name,
    test_spec_without_features,
    test_v1_generation,
    test_v2_generation,
    test_deterministic_generation,
    test_assets_production,
    test_generated_java_structure,
    test_effect_action_imports,
    test_gametest_covers_recipes_config_and_commands,
    test_gametest_can_be_disabled,
    test_manifest_roundtrip,
    test_assembly_generate_and_overwrite,
    test_assembly_rejects_path_traversal,
    test_stale_cleanup,
    test_stale_cleanup_keeps_user_edits_and_unrelated_files,
    test_rollback_restores_overwritten_files,
    test_jar_resource_checks,
    test_verifier_without_gradle_reports_blocked,
    test_verifier_build_uses_plain_gradle,
    test_resolve_gradle_uses_path_lookup,
    test_cli_validate,
    test_cli_generate_temp_and_idempotent,
    test_cli_base_dir_texture_file,
    test_event_feature_generation,
    test_gametest_gameplay_coverage,
    test_gradle_wrapper_toolchain_and_readme,
    test_safe_update_dry_run_and_kept_user_edits,
    test_parse_java_errors,
    test_parse_gametest_log,
    test_verifier_jar_classes_and_metadata,
    test_verifier_server_smoke_check,
    test_corpus_examples_valid,
    test_no_hardcoded_device_paths,
]


if __name__ == "__main__":
    passed = 0
    failed = 0
    for test in TESTS:
        try:
            test()
            passed += 1
            print(f"PASS: {test.__name__}")
        except Exception as exc:
            failed += 1
            print(f"FAIL: {test.__name__}: {exc}")
            import traceback
            traceback.print_exc()

    print(f"\n{'=' * 50}")
    print(f"Results: {passed} passed, {failed} failed out of {len(TESTS)} tests")
    if failed > 0:
        sys.exit(1)
    print("All tests passed!")
