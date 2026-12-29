"""Safe output strategy: in-memory plan, manifest, collision/modified detection,
overwrite, stale cleanup, rollback. No unrelated file deletion."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Optional

ALLOWED_ASSEMBLY_SUBDIRS = {""}


def sha256_of_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_of_path(p: Path) -> str:
    return sha256_of_bytes(p.read_bytes()) if p.exists() else ""


class Manifest(dict):
    """Per-file sha256 manifest for ownership and stale detection."""

    def save(self, path: Path) -> None:
        path.write_text(
            json.dumps({k: v for k, v in sorted(self.items())}, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def load(path: Path) -> "Manifest":
        if not path.exists():
            return Manifest()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return Manifest()
            clean = {}
            for k, v in data.items():
                if isinstance(k, str) and isinstance(v, str):
                    clean[k] = v
            return Manifest(clean)
        except (json.JSONDecodeError, TypeError):
            return Manifest()


class ProjectAssembly:
    """Build a mod project from IR in a safe, deterministic way.

    Output strategy:
    - Every file for this assembly run is generated in memory as a
      rel-path -> sha256(content) mapping.
    - Manifest records every generated file's sha256 (ownership).
    - On a run, any path planned but already present with *different*
      content than what we would produce is a collision: refused unless
      --overwrite. Content that matches the manifest (or our output) is
      left untouched.
    - Stale cleanup: manifest entries whose rel path is not part of the
      current plan are removed, but only if the on-disk content still
      matches the manifest hash (never delete user-modified files).
    - Rollback on a mid-commit failure: restore every path we already
      wrote to its pre-commit bytes (or remove it if it did not exist).
    """

    def __init__(
        self,
        ir: Any,
        target_dir: Path,
        base_dir: Optional[Path] = None,
        overwrite: bool = False,
    ):
        self.ir = ir
        self.target_dir = target_dir.resolve()
        self.base_dir = base_dir.resolve() if base_dir else None
        self.overwrite = overwrite
        self.manifest_path = self.target_dir / ".native_creation_manifest.json"
        self.manifest = Manifest.load(self.manifest_path)
        self.generated: dict[str, bytes] = {}          # rel path -> bytes that will be written
        self.planned: set[str] = set()                 # every rel path in this run's plan
        self.conflicts: list[str] = []                 # human-readable conflict messages
        self.errors: list[str] = []

    # ------------------------------------------------------------------ paths
    def _resolve(self, rel: str) -> Path:
        """Return the absolute path for a plan rel path, rejecting escapes."""
        p = Path(rel)
        if p.is_absolute():
            raise ValueError("absolute path not allowed: " + rel)
        norm = p.as_posix()
        if norm.startswith("../") or norm == ".." or "/../" in "/" + norm:
            raise ValueError("path traversal not allowed: " + rel)
        if norm.startswith("/"):
            raise ValueError("absolute path not allowed: " + rel)
        full = (self.target_dir / norm).resolve()
        if full != self.target_dir and self.target_dir not in full.parents:
            raise ValueError("path escapes target directory: " + rel)
        return full

    def plan(self, files: dict[str, bytes]) -> None:
        """Plan generation: record the full intended file set."""
        seen: set[str] = set()
        for raw_rel, data in files.items():
            rel = str(raw_rel).replace("\\", "/")
            if rel in seen:
                self.errors.append(f"Duplicate planned path: {rel}")
                continue
            seen.add(rel)
            try:
                full = self._resolve(rel)
            except ValueError as e:
                self.errors.append(str(e))
                continue

            self.planned.add(rel)
            new_hash = sha256_of_bytes(data)
            if full.exists():
                existing_hash = sha256_of_path(full)
                tracked = self.manifest.get(rel)
                if existing_hash == new_hash:
                    # Already exactly what we produce; manifest-aware skip.
                    self.manifest[rel] = new_hash
                    continue
                if tracked is not None and existing_hash == tracked:
                    # We (or a previous run) generated this; it is safe to update
                    # on an overwrite run. Without --overwrite a plan that wants
                    # different content is a collision.
                    if not self.overwrite:
                        self.conflicts.append(
                            f"{rel}: exists with previous generated content. "
                            "Use --overwrite to apply the new content."
                        )
                        continue
                    self.generated[rel] = data
                    continue
                # Untracked or user-modified file at a path we need.
                self.conflicts.append(
                    f"{rel}: exists and is not tracked as generated "
                    "(user file or modified). Refusing to overwrite without --overwrite."
                )
                continue
            self.generated[rel] = data

    @property
    def has_fatal_plan_errors(self) -> bool:
        return bool(self.errors)

    def commit(self) -> bool:
        """Write planned files to disk with full rollback. Returns True on success."""
        # Conflicts block the run outright (unless they are absent).
        if self.conflicts and not self.overwrite:
            self.errors.extend(self.conflicts)
            return False

        if not self.generated and not self.planned:
            # Nothing to do; ensure manifest exists if we own files.
            return True

        try:
            self.target_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.errors.append(f"Cannot create target directory: {e}")
            return False

        # Snapshot current on-disk state for rollback.
        backups: dict[str, tuple[bytes | None, str]] = {}
        for rel in self.generated:
            full = self.target_dir / rel
            backups[rel] = (full.read_bytes() if full.exists() else None, rel)

        written_marker = False
        try:
            for rel in sorted(self.generated):
                full = self.target_dir / rel
                full.parent.mkdir(parents=True, exist_ok=True)
                full.write_bytes(self.generated[rel])
            # Manifest is written only after all files succeed.
            for rel in self.generated:
                self.manifest[rel] = sha256_of_bytes(self.generated[rel])
            self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
            self.manifest.save(self.manifest_path)
            written_marker = True
            return True
        except Exception as e:  # noqa: BLE001 - transactional rollback
            # Roll back every file we may have written in this run.
            for rel, (prev_bytes, _) in backups.items():
                full = self.target_dir / rel
                try:
                    if prev_bytes is None:
                        full.unlink(missing_ok=True)
                    else:
                        full.write_bytes(prev_bytes)
                except OSError:
                    pass
            if written_marker:
                # Best effort: restore old manifest.
                try:
                    self.manifest_path.unlink(missing_ok=True)
                except OSError:
                    pass
            self.errors.append(f"Write failure, rolled back: {e}")
            return False

    def cleanup_stale(self) -> list[str]:
        """Remove manifest-tracked files absent from this run's plan.

        Only removes files whose on-disk content still matches the manifest
        (i.e. previously generated and not subsequently user-modified).
        Returns relative paths removed.
        """
        removed: list[str] = []
        for rel in list(self.manifest.keys()):
            if rel in self.planned:
                continue
            full = self.target_dir / rel
            if full.exists():
                if sha256_of_path(full) != self.manifest[rel]:
                    # User modified this generated file; leave it alone.
                    continue
                try:
                    full.unlink()
                    removed.append(rel)
                except OSError:
                    continue
            else:
                removed.append(rel)
            self.manifest.pop(rel, None)
        if removed:
            try:
                self.manifest.save(self.manifest_path)
            except OSError:
                pass
        return removed
