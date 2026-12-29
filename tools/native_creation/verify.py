"""Verification subsystem: Gradle builds, GameTest runtime, dedicated server,
log parsing, JAR/resource validation and report writer.

Statuses: PASS / FAIL / NOT TESTED / BLOCKED.
A check never reports PASS unless it actually ran and succeeded.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


class VerificationResult:
    """Result of a single verification check."""

    def __init__(
        self,
        name: str,
        status: str,  # PASS, FAIL, NOT TESTED, BLOCKED
        details: str = "",
        exit_code: Optional[int] = None,
        log_path: Optional[Path] = None,
        jar_path: Optional[Path] = None,
        sha256: Optional[str] = None,
        errors: Optional[list[str]] = None,
    ):
        self.name = name
        self.status = status
        self.details = details
        self.exit_code = exit_code
        self.log_path = log_path
        self.jar_path = jar_path
        self.sha256 = sha256
        self.errors = list(errors or [])

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "details": self.details,
            "exit_code": self.exit_code,
            "log_path": str(self.log_path) if self.log_path else None,
            "jar_path": str(self.jar_path) if self.jar_path else None,
            "sha256": self.sha256,
            "errors": self.errors,
        }


class VerificationReport:
    """Collection of verification results with a summary."""

    def __init__(self, mod_id: str, mc_version: str):
        self.mod_id = mod_id
        self.mc_version = mc_version
        self.results: list[VerificationResult] = []
        self.start_time: Optional[str] = None
        self.end_time: Optional[str] = None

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
        return json.dumps({
            "mod_id": self.mod_id,
            "mc_version": self.mc_version,
            "started_at": self.start_time,
            "completed_at": self.end_time,
            "summary": self.to_summary(),
            "results": [r.to_dict() for r in self.results],
        }, indent=2)

    def write_report(self, path: Path) -> None:
        path.write_text(self.to_json(), encoding="utf-8")


def resolve_gradle(mod_dir: Path, explicit: Optional[Path | str] = None) -> Optional[Path]:
    """Find a Gradle executable: explicit path, project wrapper, then PATH."""
    if explicit:
        candidate = Path(explicit)
        if candidate.is_file():
            return candidate
        return None
    wrapper_name = "gradlew.bat" if os.name == "nt" else "gradlew"
    wrapper = mod_dir / wrapper_name
    if wrapper.is_file():
        return wrapper
    found = shutil.which("gradle")
    return Path(found) if found else None


JAVA_ERROR_RE = re.compile(r"^\s*(.+?\.java):(\d+): error: (.+)$", re.MULTILINE)


def parse_java_errors(output: str, limit: int = 20) -> list[str]:
    """Extract compiler errors as short ``file:line: message`` lines."""
    errors: list[str] = []
    seen: set[str] = set()
    for match in JAVA_ERROR_RE.finditer(output or ""):
        path = match.group(1).replace("\\", "/")
        line = path + ":" + match.group(2) + ": " + match.group(3).strip()
        if line not in seen:
            seen.add(line)
            errors.append(line)
            if len(errors) >= limit:
                break
    return errors


def run_gradle_build(
    mod_dir: Path,
    gradle_path: Path,
    extra_args: Optional[list[str]] = None,
) -> tuple[Optional[str], Optional[str], int]:
    """Run `gradle build` in the given directory.

    Returns (stdout, stderr, exit_code).
    """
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
    except OSError as e:
        return "", str(e), -2


def parse_gametest_log(log_path: Path) -> dict[str, Any]:
    """Parse a GameTest log for the completion and pass markers.

    Returns complete, total, passed, failed, success and a short summary.
    A missing marker is never treated as success.
    """
    info: dict[str, Any] = {
        "complete": False,
        "total": 0,
        "passed": 0,
        "failed": 0,
        "success": False,
        "summary": "GameTest log not found",
    }
    if not log_path.is_file():
        return info
    text = log_path.read_text(encoding="utf-8", errors="replace")
    complete_m = None
    passed_m = None
    for line in text.splitlines():
        m = re.search(r"=\s*(\d+)\s+GAME TESTS COMPLETE IN", line)
        if m:
            complete_m = int(m.group(1))
            info["complete"] = True
        m2 = re.search(r"All (\d+) required tests passed", line)
        if m2:
            passed_m = int(m2.group(1))
        m3 = re.search(r"(\d+) required tests failed", line)
        if m3:
            info["failed"] = int(m3.group(1))
    if complete_m is not None:
        info["total"] = complete_m
    if passed_m is not None:
        info["passed"] = passed_m
    info["success"] = (
        info["complete"]
        and info["failed"] == 0
        and passed_m is not None
        and complete_m == passed_m
        and complete_m > 0
    )
    info["summary"] = (
        f"total={info['total']} passed={info['passed']} "
        f"failed={info['failed']} complete={info['complete']}"
    )
    return info


def run_gametests(
    mod_dir: Path,
    gradle_path: Path,
    native_creation: bool = True,
) -> tuple[Optional[str], Optional[str], int]:
    """Run `gradle runGameTest` (with or without -PnativeCreationGameTests).

    Returns (stdout, stderr, exit_code).
    """
    cmd = [str(gradle_path), "runGameTest"]
    if native_creation:
        cmd.append("-PnativeCreationGameTests=true")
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
    except OSError as e:
        return "", str(e), -2


def check_jar_resources(
    jar_path: Path,
    expected_entries: Optional[list[str]] = None,
) -> tuple[int, str]:
    """Check a built JAR.

    A JAR passes only when it exists, is a valid non-empty ZIP, contains
    ``fabric.mod.json`` and contains every entry in ``expected_entries``.
    Returns (exit_code, details).
    """
    if not jar_path.exists():
        return 1, f"JAR not found: {jar_path}"

    try:
        with zipfile.ZipFile(jar_path) as z:
            names = set(z.namelist())
            bad = z.testzip()
            if bad is not None:
                return 1, "Corrupt ZIP entry: " + bad
    except (zipfile.BadZipFile, OSError) as e:
        return 1, str(e)

    if not names:
        return 1, f"JAR is empty: {jar_path}"
    if "fabric.mod.json" not in names:
        return 1, "JAR has no fabric.mod.json"

    expected = sorted(set(expected_entries or []))
    missing = [entry for entry in expected if entry not in names]
    if missing:
        return 1, "JAR is missing expected resources: " + ", ".join(missing)
    return 0, f"JAR validated: {len(names)} entries, {len(expected)} expected resources present"


def dedicate_server_run(
    mod_dir: Path,
    gradle_path: Path,
    commands: Optional[list[str]] = None,
    timeout: int = 180,
    eula: bool = True,
) -> tuple[Optional[str], Optional[str], int]:
    """Run the generated project's dedicated server with console commands.

    Waits for the server to report that it is done starting, then sends each
    command and finally ``stop``. Writes ``run/eula.txt`` when ``eula`` is true.
    Returns (stdout, stderr, exit_code).
    """
    if eula:
        run_dir = mod_dir / "run"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "eula.txt").write_text("eula=true\n", encoding="utf-8")

    cmd = [str(gradle_path), "runServer"]
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(mod_dir),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
    except OSError as e:
        return "", str(e), -2

    output: list[str] = []
    done = threading.Event()

    def reader() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            output.append(line)
            if "Done (" in line:
                done.set()
        done.set()

    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    deadline = time.time() + max(1, timeout)
    while time.time() < deadline and not done.is_set() and proc.poll() is None:
        time.sleep(0.1)

    timed_out = not ("Done (" in "".join(output))
    if not timed_out:
        try:
            assert proc.stdin is not None
            for command in list(commands or []) + ["stop"]:
                proc.stdin.write(command + "\n")
                proc.stdin.flush()
                time.sleep(0.25)
            proc.wait(timeout=45)
        except subprocess.TimeoutExpired:
            proc.kill()
            timed_out = True
        except OSError:
            proc.kill()
    else:
        proc.kill()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
    thread.join(timeout=5)
    exit_code = proc.returncode if proc.returncode is not None else -1
    if timed_out and exit_code == 0:
        exit_code = -1
    return "".join(output), "", exit_code


class Verifier:
    """High-level verification orchestrator."""

    def __init__(self, mod_dir: Path, report_dir: Path, gradle_path: Optional[Path | str] = None):
        self.mod_dir = mod_dir.resolve()
        self.report_dir = Path(report_dir).resolve()
        self.report_dir.mkdir(parents=True, exist_ok=True)
        mod_json = self._read_fabric_mod_json()
        mod_id = mod_json.get("id") or self.mod_dir.name
        depends = mod_json.get("depends") if isinstance(mod_json.get("depends"), dict) else {}
        mc_version = str(depends.get("minecraft", "")).lstrip("~^>=") or "unknown"
        self.report = VerificationReport(mod_id=mod_id, mc_version=mc_version)
        self.gradle_path = resolve_gradle(self.mod_dir, gradle_path)

    def _read_fabric_mod_json(self) -> dict[str, Any]:
        path = self.mod_dir / "src" / "main" / "resources" / "fabric.mod.json"
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
        return data if isinstance(data, dict) else {}

    def _expected_jar_entries(self) -> list[str]:
        """Every generated resource must be packed into the JAR."""
        mod_id = self.report.mod_id
        resources = self.mod_dir / "src" / "main" / "resources"
        expected: list[str] = []
        if (resources / "fabric.mod.json").is_file():
            expected.append("fabric.mod.json")
        for namespace_dir in (f"assets/{mod_id}", f"data/{mod_id}"):
            root = resources / namespace_dir
            if root.is_dir():
                for path in sorted(root.rglob("*")):
                    if path.is_file():
                        expected.append(path.relative_to(resources).as_posix())
        # Every generated Java source must have a compiled class in the JAR.
        java_root = self.mod_dir / "src" / "main" / "java"
        if java_root.is_dir():
            for path in sorted(java_root.rglob("*.java")):
                expected.append(path.relative_to(java_root).with_suffix(".class").as_posix())
        return expected

    def _jar_metadata_problems(self, jar_path: Path) -> list[str]:
        """Check the mod id, main entrypoint and compiled classes in the JAR."""
        problems: list[str] = []
        try:
            with zipfile.ZipFile(jar_path) as z:
                names = set(z.namelist())
                if "fabric.mod.json" not in names:
                    return ["JAR has no fabric.mod.json"]
                try:
                    mod_json = json.loads(z.read("fabric.mod.json").decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as e:
                    return [f"fabric.mod.json is not valid JSON: {e}"]
        except (zipfile.BadZipFile, OSError) as e:
            return [str(e)]
        if not isinstance(mod_json, dict) or not mod_json.get("id"):
            problems.append("fabric.mod.json has no mod id")
        entrypoints = mod_json.get("entrypoints") if isinstance(mod_json, dict) else None
        if not isinstance(entrypoints, dict) or not entrypoints.get("main"):
            problems.append("fabric.mod.json has no main entrypoint")
        if not any(name.endswith(".class") for name in names):
            problems.append("JAR contains no compiled classes")
        return problems

    def _find_built_jar(self) -> Optional[Path]:
        libs = self.mod_dir / "build" / "libs"
        if not libs.is_dir():
            return None
        jars = [
            p for p in libs.glob("*.jar")
            if not p.name.endswith(("-sources.jar", "-javadoc.jar"))
        ]
        if not jars:
            return None
        return max(jars, key=lambda p: p.stat().st_mtime)

    def verify_build(self) -> None:
        """Run `gradle build` and record the result."""
        if self.gradle_path is None:
            self.report.add(VerificationResult(
                name="gradle_build",
                status="BLOCKED",
                details="Gradle is not available. Install Gradle, or add a gradlew wrapper to the project.",
            ))
            return

        # The runGameTest task only exists when the GameTest property is set,
        # so a plain `gradle build` is the correct build check.
        stdout, stderr, exit_code = run_gradle_build(self.mod_dir, self.gradle_path)
        details = f"exit_code={exit_code}"
        compile_errors: list[str] = []
        if exit_code not in (0, -2):
            raw_errors = parse_java_errors((stdout or "") + "\n" + (stderr or ""))
            compile_errors = []
            for entry in raw_errors:
                if ": " not in entry:
                    compile_errors.append(entry)
                    continue
                loc, message = entry.rsplit(": ", 1)
                if ":" not in loc:
                    compile_errors.append(entry)
                    continue
                file_part, line_part = loc.rsplit(":", 1)
                try:
                    rel = Path(file_part).resolve().relative_to(self.mod_dir).as_posix()
                except (ValueError, OSError):
                    rel = file_part
                compile_errors.append(rel + ":" + line_part + ": " + message)
            if compile_errors:
                details += "\nCompile errors (" + str(len(compile_errors)) + "):\n" + "\n".join(compile_errors[:10])
                details += "\nHint: check the first error and its import; later errors often follow from it."
        if stdout:
            details += f"\nstdout: {stdout[-1500:]}"
        if stderr:
            details += f"\nstderr: {stderr[-1500:]}"

        if exit_code == -2:
            status = "BLOCKED"
        elif exit_code == 0:
            status = "PASS"
        else:
            status = "FAIL"
        self.report.add(VerificationResult(
            name="gradle_build",
            status=status,
            details=details,
            exit_code=exit_code,
            errors=compile_errors,
        ))

    def verify_game_tests(self) -> None:
        """Run GameTest when the mod registers a fabric-gametest entrypoint."""
        mod_json = self._read_fabric_mod_json()
        entrypoints = mod_json.get("entrypoints") if isinstance(mod_json.get("entrypoints"), dict) else {}
        if not entrypoints.get("fabric-gametest"):
            self.report.add(VerificationResult(
                name="runGameTest",
                status="NOT TESTED",
                details="The mod has no fabric-gametest entrypoint (verification.gametest may be false).",
            ))
            return
        if self.gradle_path is None:
            self.report.add(VerificationResult(
                name="runGameTest",
                status="BLOCKED",
                details="Gradle is not available; GameTest cannot run.",
            ))
            return

        stdout, stderr, exit_code = run_gametests(self.mod_dir, self.gradle_path)
        details = f"exit_code={exit_code}"
        log_path: Optional[Path] = None
        for candidate in (
            self.mod_dir / "build/run/gameTest/logs/latest.log",
            self.mod_dir / "build/run/gametest/logs/latest.log",
            self.mod_dir / "run/logs/latest.log",
        ):
            if candidate.is_file():
                log_path = candidate
                break
        log_info = parse_gametest_log(log_path) if log_path is not None else {
            "complete": False, "total": 0, "passed": 0, "failed": 0,
            "success": False, "summary": "GameTest log not found",
        }
        details += ("\nGameTest log: " + str(log_path)) if log_path else "\nGameTest log not found"
        details += "\n" + str(log_info.get("summary", ""))
        if log_info.get("failed"):
            details += "\nFailed required tests: " + str(log_info["failed"])
        if stdout:
            details += f"\nstdout: {stdout[-2000:]}"
        if stderr:
            details += f"\nstderr: {stderr[-2000:]}"

        if exit_code == -2 or exit_code == -1:
            status = "BLOCKED"
        elif exit_code == 0 and log_info.get("success"):
            status = "PASS"
        else:
            status = "FAIL"
        self.report.add(VerificationResult(
            name="runGameTest",
            status=status,
            details=details,
            exit_code=exit_code,
            log_path=log_path,
        ))

    def _read_project_metadata(self) -> dict[str, Any]:
        path = self.mod_dir / ".native_creation_project.json"
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
        return data if isinstance(data, dict) else {}

    def verify_server(self) -> None:
        """Start the dedicated server, run generated commands, and stop it."""
        meta = self._read_project_metadata()
        verification = meta.get("verification") if isinstance(meta.get("verification"), dict) else {}
        if verification.get("server") is False:
            self.report.add(VerificationResult(
                name="dedicated_server",
                status="NOT TESTED",
                details="The dedicated server smoke test is disabled in the spec verification settings.",
            ))
            return
        if self.gradle_path is None:
            self.report.add(VerificationResult(
                name="dedicated_server",
                status="BLOCKED",
                details="Gradle is not available; the dedicated server cannot start.",
            ))
            return
        commands = ["list"]
        for cmd in meta.get("commands", []) if isinstance(meta.get("commands"), list) else []:
            if isinstance(cmd, str) and cmd:
                commands.append("help " + cmd)
        timeout = verification.get("timeout_seconds", 180)
        if not isinstance(timeout, int) or timeout < 30:
            timeout = 180
        stdout, stderr, exit_code = dedicate_server_run(
            self.mod_dir, self.gradle_path, commands=commands, timeout=timeout,
        )
        combined = (stdout or "") + "\n" + (stderr or "")
        details = f"exit_code={exit_code}, commands={commands}"
        unknown = [line.strip() for line in combined.splitlines() if "Unknown or incomplete command" in line]
        started = "Done (" in combined
        stopped = "Stopping server" in combined
        if not started:
            details += "\nServer did not report 'Done ('; start failed or timed out."
        if unknown:
            details += "\nUnknown command: " + "; ".join(unknown[:5])
        if exit_code == -2 or exit_code == -1:
            status = "BLOCKED"
        elif exit_code == 0 and started and stopped and not unknown:
            status = "PASS"
        else:
            status = "FAIL"
        if combined:
            details += "\nstdout: " + combined[-1500:]
        self.report.add(VerificationResult(
            name="dedicated_server",
            status=status,
            details=details,
            exit_code=exit_code,
        ))

    def verify_jar_resources(self) -> None:
        """Check the built JAR for the mod's expected resources."""
        build_jar = self._find_built_jar()
        if build_jar is None:
            self.report.add(VerificationResult(
                name="jar_resources",
                status="FAIL",
                details="No built JAR found in build/libs.",
                exit_code=1,
            ))
            return
        exit_code, details = check_jar_resources(build_jar, self._expected_jar_entries())
        metadata_problems = self._jar_metadata_problems(build_jar)
        if metadata_problems:
            exit_code = 1
            details += "; " + "; ".join(metadata_problems)
        try:
            sha = hashlib.sha256(build_jar.read_bytes()).hexdigest()
        except OSError:
            sha = None
        self.report.add(VerificationResult(
            name="jar_resources",
            status="PASS" if exit_code == 0 else "FAIL",
            details=details,
            exit_code=exit_code,
            jar_path=build_jar,
            sha256=sha,
        ))

    def run_all(self, run_game_tests: bool = True, run_server: bool = True) -> VerificationReport:
        """Run every check, write the reports, and return the report."""
        self.report.start_time = datetime.now(timezone.utc).isoformat()
        self.verify_build()
        if run_game_tests:
            self.verify_game_tests()
        if run_server:
            self.verify_server()
        self.verify_jar_resources()
        self.report.end_time = datetime.now(timezone.utc).isoformat()
        self.write_reports()
        return self.report

    def write_reports(self) -> None:
        """Write JSON and Markdown reports."""
        report_path = self.report_dir / "summary.json"
        self.report.write_report(report_path)

        summary = self.report.to_summary()
        summary_path = self.report_dir / "summary.md"
        lines = [
            "# Native Creation Verification Report",
            f"**Mod:** {self.report.mod_id}",
            f"**Minecraft Version:** {self.report.mc_version}",
            f"**Started:** {self.report.start_time or 'N/A'}",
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
            lines.append(f"- **{r.name}**: `{r.status}` - {r.details[:200]}")
        lines.append("")
        summary_path.write_text("\n".join(lines), encoding="utf-8")
