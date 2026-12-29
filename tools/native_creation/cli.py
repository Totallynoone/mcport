"""CLI entry point for Native Creation.

Supports: validate, generate, build, verify, report.

Usage:
  python -m tools.native_creation.cli validate spec.json
  python -m tools.native_creation.cli generate spec.json --target ./mod_out
  python -m tools.native_creation.cli build ./mod_out
  python -m tools.native_creation.cli verify ./mod_out --report-dir ./report
  python -m tools.native_creation.cli report ./report
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .schema import parse_spec
from .codegen import generate_sources
from .assets import build_assets
from .assembly import ProjectAssembly
from .verify import (
    VerificationResult,
    Verifier,
    find_gradle_executable,
    run_gradle_build,
)


def _generate_all_files(ir):
    """Run the complete generation stage: Java + assets + data."""
    files = dict(generate_sources(ir))
    assets = build_assets(ir)
    for path, data in assets.items():
        if path in files and files[path] != data:
            # Java/build generation and asset generation must never disagree.
            raise ValueError("duplicate generated path with different content: " + path)
        files[path] = data
    return files


def _cmd_validate(args) -> int:
    try:
        spec_path = Path(args.spec_path)
        raw = json.loads(spec_path.read_text(encoding="utf-8"))
        ir = parse_spec(raw)
    except Exception as e:  # noqa: BLE001 - CLI boundary
        print(f"Validation error: {e}")
        return 1
    print(f"Spec valid: mod_id={ir.mod_id}, schema_version={ir.schema_version}")
    print(f"Schema: source v{ir.source_schema_version} -> canonical v{ir.schema_version}")
    print(f"Features: {[f.type for f in ir.features]}")
    print(f"Minecraft: {ir.mc_version}")
    return 0


def _cmd_generate(args) -> int:
    try:
        spec_path = Path(args.spec_path)
        raw = json.loads(spec_path.read_text(encoding="utf-8"))
        target = Path(args.target)
        base = Path(args.base_dir) if args.base_dir else spec_path.parent.resolve()

        ir = parse_spec(raw, base_dir=base)
        files = _generate_all_files(ir)

        assembly = ProjectAssembly(ir, target, base_dir=base, overwrite=args.overwrite)
        assembly.plan(files)

        if assembly.errors:
            for e in assembly.errors:
                print(f"Error: {e}")
            return 1

        if not assembly.commit():
            for e in assembly.errors:
                print(f"Error: {e}")
            return 1

        stale = assembly.cleanup_stale()

        print(f"Generated mod project in {target}")
        print(f"Files: {len(assembly.generated)} written, {len(stale)} stale removed")
        print(f"Mod ID: {ir.mod_id}")
        print(f"Minecraft: {ir.mc_version}")
        return 0
    except Exception as e:  # noqa: BLE001
        print(f"Generation error: {e}")
        import traceback
        traceback.print_exc()
        return 1


def _cmd_build(args) -> int:
    mod_dir = Path(args.mod_dir).resolve()
    if not mod_dir.is_dir():
        print(f"Build error: not a directory: {mod_dir}")
        return 2
    gradle = find_gradle_executable(mod_dir)
    if gradle is None:
        print("Build BLOCKED: no Gradle executable or wrapper found "
              "(set GRADLE env var, add gradle to PATH, or install a wrapper).")
        return 3

    print(f"Building {mod_dir} with {gradle}")
    stdout, stderr, exit_code = run_gradle_build(mod_dir, gradle)
    if stdout:
        print(stdout[-4000:])
    if stderr:
        print(stderr[-4000:], file=sys.stderr)
    if exit_code == -1:
        print("Build result: BLOCKED (Gradle timed out or could not start)")
        return 3
    if exit_code != 0:
        print(f"Build result: FAIL (exit code {exit_code})")
        return 1
    print("Build result: PASS")
    return 0


def _cmd_verify(args) -> int:
    mod_dir = Path(args.mod_dir).resolve()
    report_dir = Path(args.report_dir).resolve()
    if not mod_dir.is_dir():
        print(f"Verify error: not a directory: {mod_dir}")
        return 2

    verifier = Verifier(mod_dir, report_dir)

    # Build stage
    verifier.verify_build()

    # JAR structure / classes / resources derived from generated project + spec
    verifier.verify_jar_resources()

    # Game tests (only meaningful if build succeeded and a project exists)
    verifier.verify_game_tests()

    verifier.write_reports()

    summary = verifier.report.to_summary()
    print(f"Verification report written to {report_dir}/summary.json")
    print(f"Summary: total={summary['total']} pass={summary['pass']} "
          f"fail={summary['fail']} not_tested={summary['not_tested']} "
          f"blocked={summary['blocked']}")

    if summary["fail"] > 0:
        return 1
    if summary["blocked"] > 0:
        return 3
    return 0


def _cmd_report(args) -> int:
    report_dir = Path(args.report_dir)
    summary_path = report_dir / "summary.json"
    if not summary_path.exists():
        print(f"Report error: no summary.json in {report_dir}")
        return 1
    try:
        data = json.loads(summary_path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"Report error: unreadable summary.json: {e}")
        return 1
    print(f"Mod: {data.get('mod_id')}")
    print(f"Minecraft: {data.get('mc_version')}")
    summary = data.get("summary", {})
    print(f"Total: {summary.get('total')}  PASS: {summary.get('pass')}  "
          f"FAIL: {summary.get('fail')}  NOT TESTED: {summary.get('not_tested')}  "
          f"BLOCKED: {summary.get('blocked')}")
    for result in data.get("results", []):
        details = (result.get("details") or "").splitlines()
        first = details[0] if details else ""
        print(f"  [{result.get('status')}] {result.get('name')}: {first}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mcport-native-creation",
        description="MCPort Native Creation: Minecraft 26.3 Fabric mod generator",
    )
    sub = parser.add_subparsers(dest="command", required=False)

    p_validate = sub.add_parser("validate", help="Validate a mod specification")
    p_validate.add_argument("spec_path", help="Path to mod spec JSON")

    p_generate = sub.add_parser("generate", help="Generate a complete mod project (Java, assets, data)")
    p_generate.add_argument("spec_path", help="Path to mod spec JSON")
    p_generate.add_argument("--target", required=True, help="Target directory for generated project")
    p_generate.add_argument("--base-dir", help="Base directory for external resource resolution")
    p_generate.add_argument("--overwrite", action="store_true", help="Overwrite existing generated files")

    p_build = sub.add_parser("build", help="Build the generated project with Gradle")
    p_build.add_argument("mod_dir", help="Path to generated mod directory")

    p_verify = sub.add_parser("verify", help="Build, inspect the JAR, and run GameTests")
    p_verify.add_argument("mod_dir", help="Path to generated mod directory")
    p_verify.add_argument("--report-dir", default="native_creation_report",
                          help="Report output directory")

    p_report = sub.add_parser("report", help="Print a report from verification results")
    p_report.add_argument("report_dir", help="Directory containing summary.json")

    sub.add_parser("help", help="Show this help")

    args = parser.parse_args(argv)

    if args.command == "validate":
        return _cmd_validate(args)
    if args.command == "generate":
        return _cmd_generate(args)
    if args.command == "build":
        return _cmd_build(args)
    if args.command == "verify":
        return _cmd_verify(args)
    if args.command == "report":
        return _cmd_report(args)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
