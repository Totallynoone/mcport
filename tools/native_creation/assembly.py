"""Safe output strategy: in-memory plan, manifest, collision/modified detection,
overwrite, stale cleanup and rollback. It never deletes unrelated files."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Optional


def sha256_of_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_of_path(p: Path) -> str:
    return sha256_of_bytes(p.read_bytes()) if p.is_file() else ""


class Manifest(dict):
    """Per-file sha256 manifest for rollback and stale detection."""

    def save(self, path: Path) -> None:
        path.write_text(json.dumps({k: v for k, v in self.items()}, indent=2), encoding="utf-8")

    @staticmethod
    def load(path: Path) -> "Manifest":
        if not path.exists():
            return Manifest()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return Manifest(data if isinstance(data, dict) else {})
        except (json.JSONDecodeError, OSError):
            return Manifest()


class ProjectAssembly:
    """Build a mod project from in-memory files in a safe, deterministic way.

    Output strategy:
    - All files are planned in memory as project-relative path -> bytes
    - A manifest tracks the sha256 of every generated file
    - Collision detection: refuse to overwrite an existing file with different content
    - Explicit ``overwrite`` flag forces regeneration
    - Stale cleanup: only remove manifest-tracked files that the spec no longer
      generates and that the user has not edited
    - Rollback on write failure: restore the previous content of overwritten files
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
        self.previous_manifest = Manifest(self.manifest)
        self.generated: dict[str, bytes] = {}
        self.unchanged: dict[str, str] = {}
        self.conflicts: list[tuple[str, str]] = []
        self.errors: list[str] = []

    def _relative(self, path_str: str) -> tuple[Optional[str], Path]:
        path = Path(path_str)
        full_path = path.resolve() if path.is_absolute() else (self.target_dir / path).resolve()
        try:
            rel = full_path.relative_to(self.target_dir)
        except ValueError:
            return None, full_path
        return rel.as_posix(), full_path

    def plan(self, files: dict[str, bytes]) -> None:
        """Plan generation: add files to the in-memory plan."""
        for path_str, data in files.items():
            rel, full_path = self._relative(path_str)
            if rel is None:
                self.errors.append(f"Path traversal detected: {full_path}")
                continue

            new_hash = sha256_of_bytes(data)
            if full_path.exists():
                existing_hash = sha256_of_path(full_path)
                if existing_hash == new_hash:
                    # Same content already on disk: nothing to write.
                    self.unchanged[rel] = new_hash
                    continue
                if not self.overwrite:
                    self.conflicts.append((rel, existing_hash))
                    self.errors.append(
                        f"Collision: {rel} exists with different content. "
                        f"Use --overwrite to force."
                    )
                    continue

            self.generated[rel] = data

    def commit(self) -> bool:
        """Commit planned files to disk. Return True on success."""
        if self.conflicts and not self.overwrite:
            for rel, existing_hash in self.conflicts:
                self.errors.append(f"Conflict: {rel} (hash {existing_hash[:16]}...)")
            return False

        if not self.generated:
            changed = False
            for rel, new_hash in self.unchanged.items():
                if self.manifest.get(rel) != new_hash:
                    self.manifest[rel] = new_hash
                    changed = True
            if changed:
                try:
                    self.target_dir.mkdir(parents=True, exist_ok=True)
                    self.manifest.save(self.manifest_path)
                except OSError as e:
                    self.errors.append(f"Cannot write manifest: {e}")
                    return False
            return True

        try:
            self.target_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.errors.append(f"Cannot create target directory: {e}")
            return False

        backups: dict[str, Optional[bytes]] = {}
        written: list[str] = []
        try:
            for rel, data in self.generated.items():
                full_path = self.target_dir / rel
                backups[rel] = full_path.read_bytes() if full_path.is_file() else None
                full_path.parent.mkdir(parents=True, exist_ok=True)
                full_path.write_bytes(data)
                written.append(rel)

            for rel, data in self.generated.items():
                self.manifest[rel] = sha256_of_bytes(data)
            for rel, new_hash in self.unchanged.items():
                self.manifest[rel] = new_hash
            self.manifest.save(self.manifest_path)
            return True

        except Exception as e:
            # Rollback: restore overwritten files, remove files that did not exist.
            for rel in reversed(written):
                full_path = self.target_dir / rel
                old = backups.get(rel)
                try:
                    if old is None:
                        full_path.unlink(missing_ok=True)
                    else:
                        full_path.write_bytes(old)
                except OSError:
                    pass
            self.errors.append(f"Write failure, rolled back: {e}")
            return False

    def cleanup_stale(self) -> None:
        """Remove stale generated files.

        Only files tracked in the previous manifest that are no longer part of
        the current manifest are considered. A stale file is removed only when
        its content still matches the manifest hash. Files edited by the user
        are kept. Unrelated files are never touched.
        """
        if not self.previous_manifest:
            return

        # Files that this run wrote or confirmed as already up to date.
        current = set(self.generated) | set(self.unchanged)
        removed = False
        for rel, old_hash in self.previous_manifest.items():
            if rel in current:
                continue
            # No longer generated: drop it from the manifest, then remove the
            # file only when its content still matches what was generated.
            self.manifest.pop(rel, None)
            full_path = self.target_dir / rel
            if not full_path.is_file():
                continue
            try:
                if sha256_of_path(full_path) != old_hash:
                    continue  # The user edited this file; keep it.
                full_path.unlink()
                removed = True
            except OSError:
                continue

        if removed or self.previous_manifest != self.manifest:
            try:
                self.manifest.save(self.manifest_path)
            except OSError:
                pass
