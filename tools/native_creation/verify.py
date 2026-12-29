"""Verification subsystem: Gradle builds, GameTest runtime, dedicated server,
log parsing, JAR/resource validation, report writer.

Statuses exactly: PASS / FAIL / NOT TESTED / BLOCKED
never convert NOT TESTED to PASS."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import zipfile
from pathlib import Path
from typing import Any, Optional


VALID_STATUSES = ("PASS", "FAIL", "NOT TESTED", "BLOCKED")


class VerificationResult:
    """Result of a single verification check."""

    def __init__(
        self,
        name: str,
        status: str,
        details: str = "",
        exit_code: Optional[int] = None,
        log_path: Optional[Path] = None,
        jar_path: Optional[Path] = None,
        sha256: Optional[str] = None,
    ):
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid verification status: {status!r}")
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
            {
                "mod_id": self.mod_id,
                "mc_version": self.mc_version,
                "summary": self.to_summary(),
                "results": [r.to_dict() for r in self.results],
            },
            indent=2,
        )

    def write_report(self, path: Path) -> None:
        path.write_text(self.to_json(), encoding="utf-8")


# ---------------------------------------------------------------------------
# Gradle discovery
# ---------------------------------------------------------------------------


def _is_executable_file(p: Path) -> bool:
    return p.is_file() and os.access(str(p), os.X_OK)


def find_gradle_executable(mod_dir: Path) -> Optional[Path]:
    """Find a usable Gradle executable or wrapper.

    Priority:
    1. GRADLE environment variable (explicit override)
    2. ./gradlew in the mod directory (project wrapper script)
    3. "gradle" on PATH
    4. Common local installs: $HOME/gradle-*/bin/gradle, /opt/gradle*/bin/gradle
    Never executes a gradle-wrapper.jar directly.
    """
    # 1. explicit override
    env_gradle = os.environ.get("GRADLE")
    if env_gradle:
        p = Path(env_gradle).expanduser()
        if _is_executable_file(p):
            return p
        # allow a directory containing bin/gradle
        if p.is_dir() and _is_executable_file(p / "bin" / "gradle"):
            return p / "bin" / "gradle"

    # 2. ./gradlew in the mod directory
    gradlew = mod_dir / "gradlew"
    if _is_executable_file(gradlew):
        return gradlew

    # 3. "gradle" on PATH
    gradle_cmd = shutil.which("gradle")
    if gradle_cmd:
        return Path(gradle_cmd)

    # 4. common local Gradle installations (newest first)
    candidates: list[Path] = []
    home = Path.home()
    for base in (home, Path("/opt"), Path("/usr/local")):
        if not base.is_dir():
            continue
        try:
            for entry in base.iterdir():
                if entry.is_dir() and entry.name.startswith("gradle"):
                    cand = entry / "bin" / "gradle"
                    if _is_executable_file(cand):
                        candidates.append(cand)
        except OSError:
            continue
    if candidates:
        def _version_key(p: Path) -> tuple:
            m = re.search(r"gradle-?([0-9]+(?:\.[0-9]+)*)", p.parent.parent.name)
            if not m:
                return (0,)
            return tuple(int(x) for x in m.group(1).split("."))
        candidates.sort(key=_version_key, reverse=True)
        return candidates[0]

    return None


# ---------------------------------------------------------------------------
# Gradle execution
# ---------------------------------------------------------------------------


def _run(cmd: list[str], cwd: Path, timeout: int) -> tuple[str, str, int]:
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return result.stdout or "", result.stderr or "", result.returncode
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
        return out, err, -1
    except OSError as e:
        return "", str(e), -1


def run_gradle_build(
    mod_dir: Path,
    gradle_path: Optional[Path] = None,
    extra_args: Optional[list[str]] = None,
    timeout: int = 900,
) -> tuple[Optional[str], Optional[str], int]:
    """Run `gradle build` in the given directory. Returns (stdout, stderr, exit_code)."""
    if gradle_path is None:
        gradle_path = find_gradle_executable(mod_dir)
    if gradle_path is None:
        return None, None, -1

    cmd = [str(gradle_path), "build", "--no-daemon"]
    if extra_args:
        cmd.extend(extra_args)
    return _run(cmd, mod_dir, timeout)


def run_gametests(
    mod_dir: Path,
    gradle_path: Path,
    native_creation: bool = True,
    timeout: int = 900,
) -> tuple[Optional[str], Optional[str], int]:
    """Run `gradle runGameTest`. Returns (stdout, stderr, exit_code)."""
    cmd = [str(gradle_path), "runGameTest", "--no-daemon"]
    if native_creation:
        cmd.append("-PnativeCreationGameTests=true")
    return _run(cmd, mod_dir, timeout)


# ---------------------------------------------------------------------------
# GameTest log parsing
# ---------------------------------------------------------------------------


def parse_gametest_log(log_path: Path) -> dict[str, Any]:
    """Parse a Minecraft server log for GameTest results.

    Returns dict with keys: complete(bool), total(int), passed(int),
    failed(int), success(bool), summary(str).
    """
    info = {
        "complete": False,
        "total": 0,
        "passed": 0,
        "failed": 0,
        "success": False,
        "summary": "",
        "lines": [],
    }
    if not log_path.is_file():
        info["summary"] = "GameTest log not found"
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
        info["success"] = (complete_m == passed_m and complete_m > 0)
    info["summary"] = (
        f"total={info['total']} passed={info['passed']} "
        f"failed={info['failed']} complete={info['complete']}"
    )
    return info


# ---------------------------------------------------------------------------
# JAR inspection
# ---------------------------------------------------------------------------


def inspect_jar(jar_path: Path) -> tuple[bool, str, dict[str, Any]]:
    """Validate JAR existence, size, ZIP integrity and fabric.mod.json.

    Returns (ok, message, info).
    """
    info: dict[str, Any] = {"names": [], "mod_json": None, "size": 0}
    if not jar_path.exists():
        return False, f"JAR not found: {jar_path}", info
    size = jar_path.stat().st_size
    info["size"] = size
    if size <= 0:
        return False, f"JAR is empty (0 bytes): {jar_path}", info
    try:
        with zipfile.ZipFile(jar_path) as z:
            names = z.namelist()
            info["names"] = names
            if not names:
                return False, f"JAR archive contains no entries: {jar_path}", info
            if "fabric.mod.json" not in names:
                return False, "JAR missing fabric.mod.json", info
            try:
                info["mod_json"] = json.loads(z.read("fabric.mod.json").decode("utf-8"))
            except Exception as e:  # noqa: BLE001
                return False, f"fabric.mod.json is not valid JSON: {e}", info
            bad = z.testzip()
            if bad is not None:
                return False, f"Corrupt ZIP entry: {bad}", info
    except zipfile.BadZipFile as e:
        return False, f"Invalid ZIP: {e}", info
    return True, "JAR archive is valid", info


def _expected_project_resources(mod_dir: Path) -> list[str]:
    """Resource paths (relative to JAR root) expected from src/main/resources."""
    res_root = mod_dir / "src" / "main" / "resources"
    if not res_root.is_dir():
        return []
    out: list[str] = []
    for p in sorted(res_root.rglob("*")):
        if p.is_file():
            out.append(p.relative_to(res_root).as_posix())
    return out


def _expected_compiled_classes(mod_dir: Path) -> list[str]:
    """Top-level class names expected from every .java source file."""
    src_root = mod_dir / "src" / "main" / "java"
    if not src_root.is_dir():
        return []
    out: list[str] = []
    for p in sorted(src_root.rglob("*.java")):
        out.append(p.stem + ".class")
    return out


def verify_jar_contents(
    jar_path: Path,
    mod_dir: Optional[Path] = None,
) -> tuple[bool, str]:
    """Check JAR structure against generated project files."""
    ok, msg, info = inspect_jar(jar_path)
    if not ok:
        return False, msg
    names = set(info["names"])
    mod_json = info["mod_json"] or {}

    problems: list[str] = []
    if not mod_json.get("id"):
        problems.append("fabric.mod.json has no mod id")
    entrypoints = mod_json.get("entrypoints") or {}
    if not entrypoints.get("main"):
        problems.append("fabric.mod.json has no 'main' entrypoint")
    classes = [n for n in names if n.endswith(".class")]
    if not classes:
        problems.append("JAR contains no compiled classes")

    if mod_dir is not None:
        # Verify every generated resource is present.
        for rel in _expected_project_resources(mod_dir):
            if rel == "fabric.mod.json" or rel.endswith(".java"):
                continue
            if rel not in names:
                problems.append(f"missing resource in JAR: {rel}")
        # Verify compiled classes for every generated source file.
        for cls in _expected_compiled_classes(mod_dir):
            if not any(n.endswith("/" + cls) or n == cls for n in names):
                problems.append(f"missing compiled class in JAR: {cls}")

    if problems:
        return False, "; ".join(problems[:20])
    return True, f"JAR contents validated ({len(classes)} classes, {len(names)} entries)"


def check_jar_resources(
    jar_path: Path,
    expected_items: Optional[list] = None,
    expected_blocks: Optional[list] = None,
) -> tuple[int, str]:
    """Legacy helper: check JAR for expected items/blocks by resource path."""
    ok, msg, info = inspect_jar(jar_path)
    if not ok:
        return 1, msg
    names = info["names"]
    mod_id = (info["mod_json"] or {}).get("id", "")
    for label, expected in (("item", expected_items), ("block", expected_blocks)):
        if expected:
            for exp in expected:
                if isinstance(exp, (tuple, list)) and len(exp) == 2:
                    ns, path = exp
                else:
                    ns, path = mod_id, str(exp)
                wanted = f"assets/{ns}/items/{path}.json"
                if wanted not in names:
                    return 1, f"Missing expected {label} resource: {wanted}"
    return 0, "JAR resources validated"


# ---------------------------------------------------------------------------
# Dedicated server run
# ---------------------------------------------------------------------------


def dedicate_server_run(
    server_dir: Path,
    gradle_path: Optional[Path] = None,
    eula: bool = True,
    commands: Optional[list[str]] = None,
    timeout: int = 180,
) -> tuple[str, str, int]:
    """Run the mod's dedicated server, optionally sending console commands.

    Feeds stdin commands after server start and sends `stop` when finished.
    Returns (stdout, stderr, exit_code). exit_code -1 means blocked/timeout.
    """
    gradle = gradle_path or find_gradle_executable(server_dir)
    if gradle is None:
        return "", "no gradle executable found", -1

    run_dir = server_dir / "run"
    run_dir.mkdir(parents=True, exist_ok=True)
    if eula:
        (run_dir / "eula.txt").write_text("eula=true\n", encoding="utf-8")

    cmd = [str(gradle), "runServer", "--no-daemon"]
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(server_dir),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
    except OSError as e:
        return "", str(e), -1

    stdout_lines: list[str] = []
    started = threading.Event()
    sent = threading.Event()
    console_cmds = list(commands or [])

    def reader() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            stdout_lines.append(line)
            if "Done (" in line and not started.is_set():
                started.set()
            if started.is_set() and not sent.is_set():
                try:
                    time.sleep(1.0)
                    for c in console_cmds:
                        proc.stdin.write(c + "\n")  # type: ignore[union-attr]
                        proc.stdin.flush()  # type: ignore[union-attr]
                    proc.stdin.write("stop\n")  # type: ignore[union-attr]
                    proc.stdin.flush()  # type: ignore[union-attr]
                except Exception:  # noqa: BLE001
                    pass
                sent.set()

    t = threading.Thread(target=reader, daemon=True)
    t.start()

    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        time.sleep(0.5)
    if proc.poll() is None:
        # Timed out waiting for server; kill and report blocked.
        try:
            proc.kill()
        except OSError:
            pass
        t.join(timeout=5)
        return "".join(stdout_lines), "server timed out", -1

    t.join(timeout=10)
    return "".join(stdout_lines), "", proc.returncode


# ---------------------------------------------------------------------------
# Verifier orchestration
# ---------------------------------------------------------------------------


class Verifier:
    """High-level verification orchestrator."""

    def __init__(self, mod_dir: Path, report_dir: Path):
        self.mod_dir = mod_dir.resolve()
        self.report_dir = Path(report_dir).resolve()
        self.report_dir.mkdir(parents=True, exist_ok=True)
        mod_id = self.mod_dir.name
        fmod = self.mod_dir / "src" / "main" / "resources" / "fabric.mod.json"
        if fmod.is_file():
            try:
                mod_id = json.loads(fmod.read_text(encoding="utf-8")).get("id", mod_id)
            except Exception:  # noqa: BLE001
                pass
        self.report = VerificationReport(mod_id=mod_id, mc_version="26.3")
        self.gradle_path = find_gradle_executable(self.mod_dir)

    def _find_gradle(self) -> Optional[Path]:
        return find_gradle_executable(self.mod_dir)

    def verify_build(self) -> None:
        if self.gradle_path is None:
            self.report.add(VerificationResult(
                name="gradle_build",
                status="BLOCKED",
                details="No Gradle executable or wrapper found (set GRADLE, add gradle to PATH, or provide ./gradlew)",
                exit_code=None,
            ))
            return
        stdout, stderr, exit_code = run_gradle_build(self.mod_dir, self.gradle_path)
        if exit_code == -1:
            self.report.add(VerificationResult(
                name="gradle_build",
                status="BLOCKED",
                details="Gradle build timed out or could not start\n" + (stderr or stdout or "")[-1000:],
                exit_code=-1,
            ))
            return
        details = f"exit_code={exit_code}"
        if stdout:
            details += "\nstdout: " + stdout[-1500:]
        if stderr:
            details += "\nstderr: " + stderr[-1500:]
        status = "PASS" if exit_code == 0 else "FAIL"
        self.report.add(VerificationResult(
            name="gradle_build",
            status=status,
            details=details,
            exit_code=exit_code,
        ))

    def verify_game_tests(self) -> None:
        if self.gradle_path is None:
            self.report.add(VerificationResult(
                name="runGameTest",
                status="BLOCKED",
                details="No Gradle executable found; cannot run GameTests",
            ))
            return
        stdout, stderr, exit_code = run_gametests(self.mod_dir, self.gradle_path)
        if exit_code == -1:
            self.report.add(VerificationResult(
                name="runGameTest",
                status="BLOCKED",
                details="GameTest run timed out or could not start",
                exit_code=-1,
            ))
            return
        log_path = self.mod_dir / "build" / "run" / "gameTest" / "logs" / "latest.log"
        parsed = parse_gametest_log(log_path)
        details = f"exit_code={exit_code}; {parsed['summary']}"
        if parsed["complete"] and parsed["success"]:
            if exit_code == 0:
                status = "PASS"
            else:
                # Tests reported success but gradle returned nonzero.
                status = "FAIL"
                details += "; gradle returned nonzero despite passing tests"
        elif parsed["complete"] and parsed["total"] == 0:
            status = "FAIL"
            details += "; zero tests executed"
        elif parsed["complete"]:
            status = "FAIL"
        else:
            status = "FAIL"
            details += "; GameTest completion marker not found in log"
            if stderr:
                details += "\nstderr: " + stderr[-800:]
            if stdout:
                details += "\nstdout: " + stdout[-800:]
        self.report.add(VerificationResult(
            name="runGameTest",
            status=status,
            details=details,
            exit_code=exit_code,
            log_path=log_path if log_path.is_file() else None,
        ))

    def verify_jar_resources(self) -> None:
        build_jar = self._find_jar()
        if build_jar is None:
            self.report.add(VerificationResult(
                name="jar_resources",
                status="NOT TESTED",
                details="Could not locate generated JAR in build/libs",
                exit_code=None,
                jar_path=None,
            ))
            return
        ok, details = verify_jar_contents(build_jar, self.mod_dir)
        sha = None
        try:
            import hashlib
            sha = hashlib.sha256(build_jar.read_bytes()).hexdigest()
        except OSError:
            pass
        self.report.add(VerificationResult(
            name="jar_resources",
            status="PASS" if ok else "FAIL",
            details=details,
            exit_code=0 if ok else 1,
            jar_path=build_jar,
            sha256=sha,
        ))

    def _find_jar(self) -> Optional[Path]:
        libs = self.mod_dir / "build" / "libs"
        if not libs.is_dir():
            return None
        candidates = [
            j for j in sorted(libs.glob("*.jar"))
            if j.is_file() and j.stat().st_size > 0 and not j.name.endswith("-sources.jar")
        ]
        if candidates:
            return candidates[0]
        # Fallback: any non-empty jar
        for jar in sorted(libs.rglob("*.jar")):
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
            "",
            "## Summary",
            f"- **Total checks:** {summary['total']}",
            f"- **PASS:** {summary['pass']}",
            f"- **FAIL:** {summary['fail']}",
            f"- **NOT TESTED:** {summary['not_tested']}",
            f"- **BLOCKED:** {summary['blocked']}",
            "",
            "## Individual Results",
        ]
        for r in self.report.results:
            first = (r.details or "").splitlines()[0] if r.details else ""
            lines.append(f"- **{r.name}**: `{r.status}` - {first}")
        lines.append("")
        summary_path.write_text("\n".join(lines), encoding="utf-8")
