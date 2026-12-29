"""Run real build and GameTest verification for every example spec.

Usage:
  python -m tools.native_creation.corpus [--work-dir DIR] [--gradle PATH] [--skip-server]

Each ``examples/*/spec.json`` is generated into its own directory under the work
directory, then verified with a real Gradle build, GameTests, JAR resource
checks, and a dedicated server smoke test.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

from .assembly import ProjectAssembly
from .codegen import generate_sources
from .constants import REPO_ROOT
from .schema import parse_spec
from .verify import Verifier


def example_specs() -> list[Path]:
    examples = REPO_ROOT / "examples"
    return sorted(path for path in examples.glob("*/spec.json") if path.is_file())


def run_corpus(
    work_dir: Path,
    gradle: str | None = None,
    skip_server: bool = False,
    only: list[str] | None = None,
) -> int:
    specs = example_specs()
    if only:
        wanted = set(only)
        specs = [spec for spec in specs if spec.parent.name in wanted]
    if not specs:
        print("No example specs found.")
        return 1
    work_dir.mkdir(parents=True, exist_ok=True)
    failures = 0
    for spec_path in specs:
        name = spec_path.parent.name
        target = work_dir / name
        if target.exists():
            shutil.rmtree(target)
        print(f"== {name}: generating {target}")
        raw = json.loads(spec_path.read_text(encoding="utf-8"))
        ir = parse_spec(raw, base_dir=spec_path.parent)
        sources = generate_sources(ir)
        assembly = ProjectAssembly(ir, target)
        assembly.plan(sources)
        if assembly.errors or not assembly.commit():
            for error in assembly.errors:
                print("  Error: " + error)
            failures += 1
            continue
        shutil.copyfile(spec_path, target / "spec.json")
        report_dir = work_dir / (name + "_report")
        verifier = Verifier(target, report_dir, gradle_path=gradle)
        report = verifier.run_all(run_server=not skip_server)
        summary = report.to_summary()
        for result in report.results:
            print(f"  {result.name}: {result.status}")
        print(f"  Summary: {summary['pass']} pass, {summary['fail']} fail, {summary['blocked']} blocked")
        if summary["fail"] or summary["blocked"]:
            failures += 1
            print(f"  Report: {report_dir / 'summary.json'}")
    print("Corpus failed: " + str(failures) + " example(s)" if failures else "Corpus passed for all examples.")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate, build and GameTest every example mod spec.")
    parser.add_argument("--work-dir", help="Directory for generated projects and reports (default: a temp directory)")
    parser.add_argument("--gradle", help="Path to the Gradle executable (default: each project's wrapper or PATH)")
    parser.add_argument("--skip-server", action="store_true", help="Skip the dedicated server smoke test")
    parser.add_argument("--only", nargs="+", metavar="NAME", help="Run only these example directory names")
    args = parser.parse_args(argv)
    work_dir = Path(args.work_dir) if args.work_dir else Path(tempfile.mkdtemp(prefix="nc_corpus_"))
    return run_corpus(work_dir, gradle=args.gradle, skip_server=args.skip_server, only=args.only)


if __name__ == "__main__":
    sys.exit(main())
