"""CLI entry point for Native Creation.

Supports: validate, generate, build, verify, report.

Usage:
  python -m tools.native_creation.cli validate spec.json
  python -m tools.native_creation.cli generate spec.json --target ./mod_out
  python -m tools.native_creation.cli build ./mod_out
  python -m tools.native_creation.cli verify ./mod_out --report ./report
  python -m tools.native_creation.cli report ./report
""NOT cliff, just a namespace module for CLI logic."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .schema import parse_spec
from .codegen import generate_sources
from .assembly import ProjectAssembly, Manifest
from .verify import VerificationReport, Verifier


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mcport-native-creation",
        description="MCPort Native Creation: Minecraft 26.3 Fabric mod generator",
    )
    sub = parser.add_subparsers(dest="command", required=False)

    # validate
    p_validate = sub.add_parser("validate", help="Validate a mod spec")
    p_validate.add_argument("spec_path", help="Path to mod spec JSON")

    # generate
    p_generate = sub.add_parser("generate", help="Generate mod project from spec")
    p_generate.add_argument("spec_path", help="Path to mod spec JSON")
    p_generate.add_argument("--target", required=True, help="Target directory for generated project")
    p_generate.add_argument("--base-dir", help="Base directory for resource resolution")
    p_generate.add_argument("--overwrite", action="store_true", help="Overwrite existing files")

    # build
    p_build = sub.add_parser("build", help="Build generated mod project")
    p_build.add_argument("mod_dir", help="Path to generated mod directory")
    p_build.add_argument("--verify", action="store_true", help="Run verification after build")

    # verify
    p_verify = sub.add_parser("verify", help="Run verification on generated mod")
    p_verify.add_argument("mod_dir", help="Path to generated mod directory")
    p_verify.add_argument("--report-dir", default="native_creation_report", help="Report output directory")

    # report
    p_report = sub.add_parser("report", help="Generate report from verification results")
    p_report.add_argument("report_dir", help="Directory containing summary.json")

    args = parser.parse_args(argv)

    if args.command == "validate":
        try:
            spec_path = Path(args.spec_path)
            raw = json.loads(spec_path.read_text())
            ir = parse_spec(raw)
            print(f"Spec valid: mod_id={ir.mod_id}, schema_version={ir.schema_version}")
            print(f"Features: {[f.type for f in ir.features]}")
            return 0
        except Exception as e:
            print(f"Validation error: {e}")
            return 1

    elif args.command == "generate":
        try:
            spec_path = Path(args.spec_path)
            raw = json.loads(spec_path.read_text())
            target = Path(args.target)
            base = Path(args.base_dir) if args.base_dir else None

            ir = parse_spec(raw)
            sources = generate_sources(ir)

            assembly = ProjectAssembly(ir, target, base_dir=base, overwrite=args.overwrite)
            assembly.plan(sources)

            if assembly.errors:
                for e in assembly.errors:
                    print(f"Error: {e}")
                return 1

            if not assembly.commit():
                for e in assembly.errors:
                    print(f"Error: {e}")
                return 1

            # Cleanup stale files
            assembly.cleanup_stale()

            print(f"Generated mod project in {target}")
            print(f"Files: {len(assembly.generated)} generated")
            return 0
        except Exception as e:
            print(f"Generation error: {e}")
            import traceback
            traceback.print_exc()
            return 1

    elif args.command == "build":
        try:
            mod_dir = Path(args.mod_dir)
            report_dir = Path("native_creation_report")

            verifier = Verifier(mod_dir, report_dir)
            verifier.start_time = None

            # Build
            verifier.verify_build()

            # Game tests
            try:
                verifier.verify_game_tests()
            except Exception as e:
                verifier.report.add(VerificationResult(
                    name="runGameTest",
                    status="BLOCKED",
                    details=str(e),
                ))

            # JAR resources
            verifier.verify_jar_resources()

            # Write reports
            verifier.end_time = None
            verifier.write_reports()

            print(f"Verification complete. Report in {report_dir}/")
            return 0
        except Exception as e:
            print(f"Build/verify error: {e}")
            import traceback
            traceback.print_exc()
            return 1

    elif args.command == "verify":
        try:
            report_dir = Path(args.report_dir)
            report_path = report_dir / "summary.json"
            if not report_path.exists():
                print(f"No summary.json found in {report_dir}")
                return 1

            data = json.loads(report_path.read_text())
            print(json.dumps(data, indent=2))
            return 0
        except Exception as e:
            print(f"Report error: {e}")
            return 1

    else:
        parser.print_help()
        return 0


if __name__ == "__main__":
    sys.exit(main())