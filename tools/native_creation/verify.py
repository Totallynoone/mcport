"""Verification subsystem: Gradle builds, GameTest runtime, dedicated server,
log parsing, JAR/resource validation, report writer.

Statuses exactly: PASS / FAIL / NOT TESTED / BLOCKED
never convert NOT TESTED to PASS."""

from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional


class VerificationResult:
    """Result of a single verification check."""

    def __init__(
        self,
        name: str,
        status: str,  # PASS, FAIL, NOT_TESTED, BLOCKED
        details: str = "",
        exit_code: Optional[int] = None,
        log_path: Optional[Path] = None,
        jar_path: Optional[Path] = None,
        sha256: Optional[str] = None,
    ):
        self.name = name
        self.status = status
        self.details = details
        self.exit_code = exit_code
        self.log_path = log_path
        self.jar_path = jar_path
        self.sha256 = sha256

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "details": self.details,
            "exit_code": self.exit_code,
            "log_path": str(self.log_path) if self.log_path else None,
            "jar_path": str(self.jar_path) if self.jar_path else None,
            "sha256": self.sha256,
        }


class VerificationReport:
    """Collection of verification results with summary."""

    def __init__(self, mod_id: str, mc_version: str):
        self.mod_id = mod_id
        self.mc_version = mc_version
        self.results: list[VerificationResult] = []
        self.start_time: Optional[float] = None
        self.end_time: Optional[float] = None

    def add(self, result: VerificationResult) -> None:
        self.results.append(result)

    def to_summary(self) -> dict[str, Any]:
        total = len(self.results)
        if total == 0:
            return {"total": 0, "pass": 0, "fail": 0, "not_tested": 0, "blocked": 0}
        pass_count = sum(1 for r in self.results if r.status == "PASS")
        fail_count = sum(1 for r in self.results if r.status == "FAIL")
        not_tested = sum(1 for r in self.results if r.status == "NOT TESTED")
        blocked = sum(1 for r in self.results if r.status == "BLOCKED")
        return {
            "total": total,
            "pass": pass_count,
            "fail": fail_count,
            "not_tested": not_tested,
            "blocked": blocked,
            "success_rate": f"{pass_count}/{total} ({pass_count * 100 // total}%)",
        }

    def to_json(self) -> str:
        return json.dumps(
            {"mod_id": self.mod_id, "mc_version": self.mc_version, "summary": self.to_summary(), "results": [r.to_dict() for r in self.results]},
            indent=2,
        )

    def write_report(self, path: Path) -> None:
        path.write_text(self.to_json(), encoding="utf-8")


def find_gradle_executable(mod_dir: Path) -> Optional[Path]:
    """Find a usable Gradle executable or wrapper.

    Priority:
    1. GRADLE environment variable
    2. ./gradlew in the mod directory
    3. "gradle" on PATH
    4. Gradle wrapper JAR in standard locations
    """
    import os

    # 1. Environment variable
    env_gradle = os.environ.get("GRADLE")
    if env_gradle:
        p = Path(env_gradle)
        if p.exists():
            return p

    # 2. ./gradlew in mod directory
    gradlew = mod_dir / "gradlew"
    if gradlew.exists() and os.access(str(gradlew), os.X_OK):
        return gradlew

    # 3. "gradle" on PATH
    import shutil
    gradle_cmd = shutil.which("gradle")
    if gradle_cmd:
        return Path(gradle_cmd)

    # 4. Gradle wrapper JAR in standard locations
    home = Path.home()
    wrapper = home / ".gradle" / "wrapper" / "gradle-wrapper.jar"
    if wrapper.exists():
        gradle_script = wrapper.parent / "gradle"
        if gradle_script.exists():
            return gradle_script

    return None


def run_gradle_build(
    mod_dir: Path,
    gradle_path: Optional[Path] = None,
    extra_args: Optional[list[str]] = None,
) -> tuple[Optional[str], Optional[str], int]:
    """Run `gradle build` in the given directory.

    Returns (stdout, stderr, exit_code).
    If gradle_path is None, attempts to discover Gradle automatically.
    """
    if gradle_path is None:
        gradle_path = find_gradle_executable(mod_dir)
    if gradle_path is None:
        return None, None, -1

    cmd = [str(gradle_path), "build"]
    if extra_args:
        cmd.extend(extra_args)
    try:
        result = subprocess.run(
            cmd,
            cwd=str(mod_dir),
            capture_output=True,
            text=True,
            timeout=600,
        )
        return result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired as e:
        return e.stdout or "", e.stderr or "", -1


def run_gametests(
    mod_dir: Path,
    gradle_path: Path,
    native_creation: bool = True,
) -> tuple[Optional[str], Optional[str], int]:
    """Run `gradle runGameTest` (with or without -PnativeCreationGameTests).

    Returns (stdout, stderr, exit_code).
    """
    if native_creation:
        cmd = [str(gradle_path), "runGameTest", "-PnativeCreationGameTests=true"]
    else:
        cmd = [str(gradle_path), "runGameTest"]
    try:
        result = subprocess.run(
            cmd,
            cwd=str(mod_dir),
            capture_output=True,
            text=True,
            timeout=600,
        )
        return result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired as e:
        return e.stdout or "", e.stderr or "", -1


def check_jar_resources(
    jar_path: Path,
    expected_items: Optional[list[str]] = None,
    expected_blocks: Optional[list[str]] = None,
) -> tuple[int, str]:
    """Check JAR for expected mod items/blocks.

    Returns (exit_code, details).
    """
    if not jar_path.exists():
        return 1, f"JAR not found: {jar_path}"

    try:
        with zipfile.ZipFile(jar_path) as z:
            names = z.namelist()
            if not names:
                return 1, f"JAR is empty: {jar_path}"

            if expected_items is not None:
                mod_id = jar_path.parent.name
                found = 0
                total = len(expected_items)
                for exp_mod_id, exp_item in expected_items:
                    for pattern in [f"{exp_mod_id}:{exp_item}", f"minecraft:{exp_item}"]:
                        if any(n == pattern or n.endswith("/" + pattern) for n in names):
                            found += 1
                            break
                if found < total:
                    missing = total - found
                    return 1, f"Missing {missing} expected item/s"

            if expected_blocks is not None:
                mod_id = jar_path.parent.name
                found = 0
                total = len(expected_blocks)
                for exp_mod_id, exp_block in expected_blocks:
                    for pattern in [f"{exp_mod_id}:{exp_block}", f"minecraft:{exp_block}"]:
                        if any(n == pattern or n.endswith("/" + pattern) for n in names):
                            found += 1
                            break
                if found < total:
                    missing = total - found
                    return 1, f"Missing {missing} expected block/s"

        return 0, "JAR validated successfully"
    except zipfile.BadZipFile as e:
        return 1, f"Invalid ZIP: {e}"
    except FileNotFoundError as e:
        return 1, f"File not found: {e}"


def dedicate_server_run(
    server_dir: Path,
    eula: bool = True,
    commands: Optional[list[str]] = None,
    timeout: int = 120,
) -> tuple[Optional[str], Optional[str], int]:
    """Run a dedicated server with optional stdin commands.

    Returns (stdout, stderr, exit_code).
    """
    eula_path = server_dir / "eula.txt"
    if eula:
        eula_path.write_text("eula=true" + "\n", encoding="utf-8")

    cmd = ["gradle", "runServer"]
    if commands:
        script = f"(sleep 3; echo '{commands[0] if commands else 'stop'}'; sleep 2; echo 'stop') | gradle runServer"
    else:
        script = "gradle runServer"

    try:
        result = subprocess.run(
            cmd,
            cwd=str(server_dir),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired as e:
        return e.stdout or "", e.stderr or "", -1


class Verifier:
    """High-level verification orchestrator."""

    def __init__(self, mod_dir: Path, report_dir: Path):
        self.mod_dir = mod_dir.resolve()
        self.report_dir = Path(report_dir).resolve()
        self.report_dir.mkdir(parents=True, exist_ok=True)
        self.report = VerificationReport(mod_id=self.mod_dir.name, mc_version="26.3")
        self.gradle_path = self._find_gradle()

    def _find_gradle(self) -> Optional[Path]:
        from tools.native_creation.verify import find_gradle_executable
        return find_gradle_executable(self.mod_dir)

    def verify_build(self) -> None:
        stdout, stderr, exit_code = run_gradle_build(
            self.mod_dir, self.gradle_path, extra_args=["-x", "runGameTest"]
        )
        details = f"exit_code={exit_code}"
        if stdout:
            details += f"\nstdout: {stdout[-500:]}"
        if stderr:
            details += f"\nstderr: {stderr[-500:]}"
        status = "PASS" if exit_code == 0 else "FAIL"
        self.report.add(VerificationResult(name="gradle_build", status=status, details=details, exit_code=exit_code))

    def verify_game_tests(self) -> None:
        stdout, stderr, exit_code = run_gametests(self.mod_dir, self.gradle_path)
        details = f"exit_code={exit_code}"
        if stdout:
            details += f"\nstdout: {stdout[-1000:]}"
        if stderr:
            details += f"\nstderr: {stderr[-1000:]}"
        if exit_code == 0:
            status = "PASS"
        elif exit_code == -1:
            status = "BLOCKED"
        else:
            status = "FAIL"
        self.report.add(VerificationResult(name="runGameTest", status=status, details=details, exit_code=exit_code))

    def verify_jar_resources(self, expected_items: Optional[list] = None, expected_blocks: Optional[list] = None) -> None:
        build_jar = self._find_jar()
        if build_jar is None:
            self.report.add(VerificationResult(name="jar_resources", status="NOT TESTED", details="Could not locate generated JAR", exit_code=None, jar_path=None))
            return
        exit_code, details = check_jar_resources(build_jar, expected_items, expected_blocks)
        status = "PASS" if exit_code == 0 else "FAIL"
        self.report.add(VerificationResult(name="jar_resources", status=status, details=details, exit_code=exit_code, jar_path=build_jar))

    def _find_jar(self) -> Optional[Path]:
        libs = self.mod_dir / "build" / "libs"
        if not libs.is_dir():
            return None
        for jar in sorted(libs.rglob("*.jar")):
            if jar.is_file() and jar.stat().st_size > 0:
                return jar
        for jar in sorted(libs.glob("*.jar")):
            if jar.is_file() and jar.stat().st_size > 0:
                return jar
        return None

    def write_reports(self) -> None:
        report_path = self.report_dir / "summary.json"
        self.report.write_report(report_path)
        summary = self.report.to_summary()
        summary_path = self.report_dir / "summary.md"
        lines = [
            "# Native Creation Verification Report",
            f"**Mod:** {self.report.mod_id}",
            f"**Minecraft Version:** {self.report.mc_version}",
            f"**Generated:** {self.report.start_time or 'N/A'}",
            f"**Completed:** {self.report.end_time or 'N/A'}",
            "",
            "## Summary",
            f"- **Total tests:** {summary['total']}",
            f"- **PASS:** {summary['pass']}",
            f"- **FAIL:** {summary['fail']}",
            f"- **NOT TESTED:** {summary['not_tested']}",
            f"- **BLOCKED:** {summary['blocked']}",
            f"- **Success rate:** {summary['success_rate']}",
            "",
            "## Individual Results",
        ]
        for r in self.report.results:
            lines.append(f"- **{r.name}**: `{r.status}` - {r.details[:100]}")
        lines.append("")
        summary_path.write_text("\n".join(lines), encoding="utf-8")
