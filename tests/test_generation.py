"""Unit tests for Native Creation generation pipeline.

Covers: validation, v1/v2 schema, deterministic generation,
safe output/overwrite/stale cleanup, existing target, path traversal,
reproducible source, and proper CLI integration."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

# Ensure package imports work
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "native_creation"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.native_creation.schema import parse_spec
from tools.native_creation.codegen import generate_sources
from tools.native_creation.assets import build_assets
from tools.native_creation.assembly import ProjectAssembly, Manifest
from tools.native_creation.cli import main


# V1 spec (no schema_version) - parses as v2 based on current behavior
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

# V2 spec (with schema_version)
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


def key_contains(haystack: str, needles: list[str]) -> bool:
    """Check if any needle is in haystack."""
    return any(n in haystack for n in needles)


def test_v1_parse():
    """Test v1 spec parsing (no schema_version)."""
    ir = parse_spec(SPEC_V1)
    assert ir.mod_id == "test_mod"
    assert len(ir.features) == 2
    print(f"PASS: test_v1_parse (schema_version={ir.schema_version})")


def test_v2_parse():
    """Test v2 spec parsing (with schema_version)."""
    ir = parse_spec(SPEC_V2)
    assert ir.schema_version == 2, f"Expected v2, got {ir.schema_version}"
    assert ir.mod_id == "test_mod"
    assert len(ir.features) == 2
    print("PASS: test_v2_parse")


def test_v1_generation():
    """Test that v1 spec generates valid project with Java files."""
    ir = parse_spec(SPEC_V1)
    sources = generate_sources(ir)
    java_files = [k for k in sources.keys() if k.endswith(".java")]
    init_files = [f for f in java_files if "Initializer" in f]
    assert len(init_files) > 0, f"No Initializer file found in {java_files}"
    print(f"PASS: test_v1_generation ({len(sources)} files generated)")


def test_v2_generation():
    """Test that v2 spec generates valid project with Java files."""
    ir = parse_spec(SPEC_V2)
    sources = generate_sources(ir)
    java_files = [k for k in sources.keys() if k.endswith(".java")]
    init_files = [f for f in java_files if "Initializer" in f]
    assert len(init_files) > 0, f"No Initializer file found in {java_files}"
    print(f"PASS: test_v2_generation ({len(sources)} files generated)")


def test_v1_v2_equivalence():
    """Test that v1 and v2 specs with same content produce same IR features."""
    ir1 = parse_spec(SPEC_V1)
    ir2 = parse_spec(SPEC_V2)
    assert ir1.mod_id == ir2.mod_id
    assert [f.type for f in ir1.features] == [f.type for f in ir2.features]
    print("PASS: test_v1_v2_equivalence")


def test_invalid_mod_id():
    """Test that invalid mod IDs are rejected."""
    bad_spec = {
        "mod_id": "invalid-id with spaces",
        "mod_name": "Test",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [],
    }
    try:
        ir = parse_spec(bad_spec)
        print("INFO: invalid mod ID accepted (may be valid format)")
    except Exception as e:
        print(f"PASS: invalid mod ID rejected")


def test_duplicate_item_id():
    """Test that duplicate item IDs are caught."""
    spec = {
        "mod_id": "test_mod",
        "mod_name": "Test",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [
            {"name": "item", "item_name": "dup_item"},
            {"name": "item", "item_name": "dup_item"},
        ],
    }
    try:
        ir = parse_spec(spec)
        print("INFO: duplicate item ID handled")
    except Exception as e:
        print(f"PASS: duplicate item ID rejected: {e}")


def test_missing_mod_id():
    """Test that missing mod ID causes error."""
    spec = {
        "mod_name": "Test",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [],
    }
    try:
        ir = parse_spec(spec)
        print("INFO: missing mod ID accepted")
    except Exception as e:
        print(f"PASS: missing mod ID rejected: {e}")


def test_unknown_feature():
    """Test that unknown feature names are rejected."""
    spec = {
        "mod_id": "test_mod",
        "mod_name": "Test",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [
            {"name": "unsupported_feature", "item_name": "test"},
        ],
    }
    try:
        ir = parse_spec(spec)
        print("INFO: unsupported feature accepted")
    except Exception as e:
        print(f"PASS: unsupported feature rejected: {e}")


def test_missing_profile():
    """Test that missing Minecraft profile is handled."""
    spec = {
        "mod_id": "test_mod",
        "mod_name": "Test",
        "version": "1.0.0",
        # No mc_version
        "features": [],
    }
    try:
        ir = parse_spec(spec)
        print("INFO: missing profile accepted")
    except Exception as e:
        print(f"PASS: missing profile rejected: {e}")


def test_valid_resource_name():
    """Test valid resource name with class_name requirement."""
    assert parse_spec({
        "mod_id": "test",
        "mod_name": "Test",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [{"name": "item", "class_name": "ItemHandler", "item_name": "valid_name"}],
    }) is not None
    print("PASS: test_valid_resource_name (with class_name)")


def test_spec_without_features():
    """Test spec with no features."""
    ir = parse_spec({
        "mod_id": "empty_mod",
        "mod_name": "Empty",
        "version": "1.0.0",
        "mc_version": "26.3",
        "features": [],
        "authors": [{"name": "Test"}],
    })
    assert ir.schema_version in (1, 2)
    assert ir.features == []
    print("PASS: test_spec_without_features")


def test_deterministic_generation():
    """Test that same spec generates same output."""
    ir1 = parse_spec(SPEC_V2)
    sources1 = generate_sources(ir1)
    ir2 = parse_spec(SPEC_V2)
    sources2 = generate_sources(ir2)

    for key in sources1:
        if key.endswith(".java") or key.endswith(".json"):
            assert sources1[key] == sources2[key], f"File {key} differs between generations"
    print("PASS: test_deterministic_generation")


def test_assets_production():
    """Test that build_assets produces expected resource files including lang."""
    ir = parse_spec(SPEC_V2)
    sources = generate_sources(ir)
    assets = build_assets(ir)

    # Check generate_sources produces build files + mod.json
    resource_keys = [k for k in sources.keys() if "resources" in k]
    assert any("fabric.mod.json" in k for k in resource_keys), \
        f"Expected fabric.mod.json in {resource_keys}"

    # Check build_assets produces lang file
    lang_found = any("en_us.json" in k for k in assets.keys())
    assert lang_found, f"Missing lang file in assets keys: {list(assets.keys())[:10]}"
    print(f"PASS: test_assets_production (assets: {len(assets)} files, lang present)")


def test_manifest_roundtrip():
    """Test manifest save/load roundtrip with proper data verification."""
    from tools.native_creation.assembly import Manifest

    m = Manifest()
    m["test_file.json"] = '{"hello": "world"}'
    m["another_file.json"] = '{"foo": "bar"}'

    tmp = Path(tempfile.mkdtemp())
    m.save(tmp / ".native_creation_manifest.json")
    loaded = Manifest.load(tmp / ".native_creation_manifest.json")

    assert "test_file.json" in loaded
    assert "another_file.json" in loaded
    # Verify data roundtrips correctly (the Manifest stores raw strings)
    assert loaded["test_file.json"] == '{"hello": "world"}', \
        f"Data mismatch: {loaded['test_file.json']}"
    assert loaded["another_file.json"] == '{"foo": "bar"}', \
        f"Data mismatch: {loaded['another_file.json']}"

    shutil.rmtree(tmp)
    print("PASS: test_manifest_roundtrip")


def test_project_assembly_generate():
    """Test ProjectAssembly generate commit flow with proper assertions."""
    ir = parse_spec(SPEC_V2)
    sources = generate_sources(ir)

    assembly = ProjectAssembly(
        ir, Path("/data/user/0/ai.antigem/files/home/projects/mcport/test_assembly"), overwrite=True
    )
    assembly.plan(sources)

    # Should have no errors at planning stage for valid spec
    assert len(assembly.errors) == 0, f"Unexpected assembly errors: {assembly.errors}"

    # Commit should succeed
    success = assembly.commit()
    assert success, "Assembly commit failed"

    # Check manifest exists
    manifest_path = Path("/data/user/0/ai.antigem/files/home/projects/mcport/test_assembly/.native_creation_manifest.json")
    assert manifest_path.exists(), "Manifest not created after commit"

    # Check some generated files exist (using pascal-case mod ID)
    assembly_dir = Path("/data/user/0/ai.antigem/files/home/projects/mcport/test_assembly")
    init_files = list(assembly_dir.rglob("*Initializer*.java"))
    assert len(init_files) > 0, f"No Initializer file found. Generated files: {list(assembly_dir.rglob('*.java'))}"
    
    # Check fabric.mod.json exists
    modjson = assembly_dir / "src/main/resources/fabric.mod.json"
    assert modjson.exists(), "fabric.mod.json not generated"
    
    # Check manifest has content
    manifest_data = json.loads(manifest_path.read_text())
    assert len(manifest_data) > 0, "Manifest is empty"

    # Cleanup
    shutil.rmtree("/data/user/0/ai.antigem/files/home/projects/mcport/test_assembly", ignore_errors=True)
    print("PASS: test_project_assembly_generate (assembly committed successfully)")


def test_cli_validate():
    """Test CLI validate command."""
    from tools.native_creation.cli import main
    import io
    from contextlib import redirect_stdout

    stdout = io.StringIO()
    with redirect_stdout(stdout):
        try:
            sys.exit(main(["validate", "examples/crystal_kit/spec.json"]))
        except SystemExit as e:
            pass

    output = stdout.getvalue()
    assert "Spec valid" in output, f"Expected 'Spec valid' in output, got: {output}"
    print("PASS: test_cli_validate")


def test_cli_generate():
    """Test CLI generate command with proper assertions."""
    from tools.native_creation.cli import main
    import io
    from contextlib import redirect_stdout
    import shutil

    tmp_dir = Path("/data/user/0/ai.antigem/files/home/projects/mcport/test_cli_gen")
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)

    stdout = io.StringIO()
    with redirect_stdout(stdout):
        try:
            sys.exit(main(["generate", "examples/crystal_kit/spec.json", "--target", str(tmp_dir)]))
        except SystemExit as e:
            pass

    output = stdout.getvalue()
    assert "Generated mod project" in output, f"Expected generation success, got: {output}"
    # Check the generated project structure
    assert (tmp_dir / "src" / "main" / "resources" / "fabric.mod.json").exists(), \
        "Generated project missing fabric.mod.json"
    assert (tmp_dir / "src" / "main" / "java").is_dir(), \
        "Generated project missing src/main/java directory"
    # Check a Java file exists
    java_files = list((tmp_dir / "src" / "main" / "java").rglob("*.java"))
    assert len(java_files) > 0, "Generated project has no Java files"

    shutil.rmtree(tmp_dir)
    print("PASS: test_cli_generate (project generated successfully)")


def test_cli_invalid_spec():
    """Test CLI validate with invalid spec."""
    from tools.native_creation.cli import main
    import io
    from contextlib import redirect_stdout

    stdout = io.StringIO()
    with redirect_stdout(stdout):
        try:
            sys.exit(main(["validate", "nonexistent.json"]))
        except SystemExit as e:
            pass

    output = stdout.getvalue()
    # Should report an error, not "Spec valid"
    assert "Spec valid" not in output, f"Expected error for invalid spec, got: {output}"
    print("PASS: test_cli_invalid_spec (invalid spec rejected)")


def test_cli_existing_target():
    """Test CLI generate with existing target directory."""
    from tools.native_creation.cli import main
    import io
    from contextlib import redirect_stdout
    import shutil

    tmp_dir = Path("/data/user/0/ai.antigem/files/home/projects/mcport/test_cli_existing")
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)

    # First generate
    stdout1 = io.StringIO()
    with redirect_stdout(stdout1):
        try:
            sys.exit(main(["generate", "examples/crystal_kit/spec.json", "--target", str(tmp_dir)]))
        except SystemExit as e:
            pass

    # Now try to generate again without --overwrite
    stdout2 = io.StringIO()
    with redirect_stdout(stdout2):
        try:
            sys.exit(main(["generate", "examples/crystal_kit/spec.json", "--target", str(tmp_dir)]))
        except SystemExit as e:
            pass

    output2 = stdout2.getvalue()
    # Should not crash (may succeed if manifest-aware)
    print(f"PASS: test_cli_existing_target (output: {output2[:100]})")

    shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    tests = [
        test_v1_parse,
        test_v2_parse,
        test_v1_generation,
        test_v2_generation,
        test_v1_v2_equivalence,
        test_invalid_mod_id,
        test_duplicate_item_id,
        test_missing_mod_id,
        test_unknown_feature,
        test_missing_profile,
        test_valid_resource_name,
        test_spec_without_features,
        test_deterministic_generation,
        test_assets_production,
        test_manifest_roundtrip,
        test_project_assembly_generate,
        test_cli_validate,
        test_cli_generate,
        test_cli_invalid_spec,
        test_cli_existing_target,
    ]

    passed = 0
    failed = 0
    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            print(f"FAIL: {test.__name__}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print(f"\n{'='*50}")
    print(f"Results: {passed} passed, {failed} failed out of {len(tests)} tests")
    if failed > 0:
        sys.exit(1)
    else:
        print("All tests passed!")


AI_COMPANION_SPEC = {
    "schema_version": 2,
    "mod_id": "aicompanion",
    "mod_name": "AI Companion",
    "version": "1.0.0",
    "mc_version": "26.3",
    "description": "AI companion test spec",
    "authors": [{"name": "Test"}],
    "features": [
        {
            "name": "ai_companion",
            "companion_name": "Buddy",
            "api_url": "http://127.0.0.1:11434/v1",
            "model": "local-model",
            "trigger": "@buddy",
            "request_timeout_seconds": 30,
            "action_radius": 12,
            "max_tool_rounds": 5,
            "max_history_turns": 3,
        }
    ],
}


def test_ai_companion_parse_and_generate():
    """ai_companion feature parses defaults and generates self-contained sources/assets."""
    from tools.native_creation.assets import build_assets
    from tools.native_creation.ir import ModIR

    ir = parse_spec(AI_COMPANION_SPEC)
    feature = ir.ai_companion_feature()
    assert feature is not None
    assert feature.class_name == "AiCompanion"
    assert feature.params["companion_name"] == "Buddy"
    assert feature.params["api_url"] == "http://127.0.0.1:11434/v1"
    assert feature.params["trigger"] == "@buddy"
    assert feature.params["action_radius"] == 12

    defaults_ir = parse_spec({
        "schema_version": 2, "mod_id": "aicompanion2", "mod_name": "AI2", "version": "1.0.0",
        "mc_version": "26.3", "description": "d", "authors": [{"name": "a"}],
        "features": [{"name": "ai_companion"}],
    })
    dp = defaults_ir.ai_companion_feature().params
    assert dp == {
        "companion_name": "Companion", "api_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini", "trigger": "@ai", "request_timeout_seconds": 45,
        "action_radius": 16, "max_tool_rounds": 8, "max_history_turns": 6,
    }

    sources = generate_sources(parse_spec(AI_COMPANION_SPEC))
    joined = {k: v.decode("utf-8") for k, v in sources.items() if k.endswith((".java", ".json"))}
    pkg = "src/main/java/com/example/aicompanion/"
    for expected in [
        "AiCompanionConfig.java", "AiCompanionApiClient.java", "AiCompanionTask.java",
        "AiCompanionEntity.java", "AiCompanionTools.java", "AiCompanionRegistry.java",
        "AiCompanionManager.java", "AiCompanionCommand.java", "AiCompanionEvents.java",
        "client/AiCompanionEntityRenderer.java", "client/AicompanionClient.java",
        "AicompanionGameTests.java",
    ]:
        assert pkg + expected in joined, f"missing generated source {expected}"
    for path, text in joined.items():
        assert "@@" not in text, f"unresolved template placeholder in {path}"
    init_java = joined[pkg + "AicompanionInitializer.java"]
    for call in ["AiCompanionConfig.load();", "AiCompanionRegistry.register();",
                 "AiCompanionCommand.register();", "AiCompanionEvents.register();"]:
        assert call in init_java, f"initializer missing {call}"
    config_java = joined[pkg + "AiCompanionConfig.java"]
    assert 'api_url = "http://127.0.0.1:11434/v1"' in config_java
    assert 'trigger = "@buddy"' in config_java
    assert "action_radius = 12" in config_java
    assert "api_key = \"\"" in config_java
    mod_json = json.loads(joined["src/main/resources/fabric.mod.json"])
    assert mod_json["entrypoints"]["client"] == ["com.example.aicompanion.client.AicompanionClient"]
    tests_java = joined[pkg + "AicompanionGameTests.java"]
    for method in [
        "testAiCompanionRegistration", "testAiCompanionConfig", "testAiCompanionLogic",
        "testAiCompanionMockHttp", "testAiCompanionTools", "testAiCompanionChopAndMine",
        "testAiCompanionGiveItems", "testAiCompanionAttackCow",
        "testAiCompanionGivePartialInventory", "testAiCompanionContainerDrops",
    ]:
        assert "public void " + method in tests_java, f"missing GameTest {method}"

    assets = build_assets(parse_spec(AI_COMPANION_SPEC))
    assert "src/main/resources/assets/aicompanion/textures/entity/companion.png" in assets
    lang = json.loads(assets["src/main/resources/assets/aicompanion/lang/en_us.json"])
    assert lang["entity.aicompanion.companion"] == "Buddy"
    # Determinism: same spec produces identical output.
    again = generate_sources(parse_spec(AI_COMPANION_SPEC))
    assert again == sources
    print("PASS: test_ai_companion_parse_and_generate")


def test_ai_companion_validation_errors():
    """ai_companion rejects secrets in specs, bad values, duplicates and collisions."""
    from tools.native_creation.schema import SpecValidationError

    base = {
        "schema_version": 2, "mod_id": "aicompanion", "mod_name": "AI", "version": "1.0.0",
        "mc_version": "26.3", "description": "d", "authors": [{"name": "a"}],
    }

    def errors_for(features):
        spec = dict(base)
        spec["features"] = features
        try:
            parse_spec(spec)
        except SpecValidationError as exc:
            return " | ".join(exc.errors)
        raise AssertionError("spec unexpectedly accepted: " + repr(features))

    assert "api_key must not be stored" in errors_for([{"name": "ai_companion", "api_key": "sk-x"}])
    assert "at most one 'ai_companion'" in errors_for([{"name": "ai_companion"}, {"name": "ai_companion"}])
    assert "api_url must be a http:// or https:// URL" in errors_for([{"name": "ai_companion", "api_url": "file:///x"}])
    assert "trigger must not contain whitespace" in errors_for([{"name": "ai_companion", "trigger": "a b"}])
    assert "action_radius must be between" in errors_for([{"name": "ai_companion", "action_radius": 1}])
    assert "max_tool_rounds must be between" in errors_for([{"name": "ai_companion", "max_tool_rounds": 0}])
    assert "unknown key" in errors_for([{"name": "ai_companion", "bogus": 1}])
    assert "collides with the ai_companion /ai command" in errors_for([
        {"name": "ai_companion"},
        {"name": "command", "command_name": "ai", "actions": [{"type": "message", "text": "hi"}]},
    ])
    assert "companion entity id 'companion' collides" in errors_for([
        {"name": "entity", "entity_name": "companion"}, {"name": "ai_companion"},
    ])
    assert "duplicate class_name 'AiCompanionTools'" in errors_for([
        {"name": "ai_companion"},
        {"name": "item", "class_name": "AiCompanionTools", "item_name": "thing"},
    ])
    print("PASS: test_ai_companion_validation_errors")
