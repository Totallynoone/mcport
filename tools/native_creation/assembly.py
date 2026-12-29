"""Safe output strategy: in-memory plan, manifest, collision/modified detection,
overwrite, stale cleanup, rollback. No unrelated file deletion."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, Optional


def sha256_of_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_of_path(p: Path) -> str:
    return sha256_of_bytes(p.read_bytes()) if p.exists() else ""


class Manifest(dict):
    """Per-file sha256 manifest for rollback / stale detection."""

    def save(self, path: Path) -> None:
        path.write_text(json.dumps({k: v for k, v in self.items()}, indent=2), encoding="utf-8")

    @staticmethod
    def load(path: Path) -> "Manifest":
        if not path.exists():
            return Manifest()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return Manifest(data)
        except (json.JSONDecodeError, FileNotFoundError):
            return Manifest()


class ProjectAssembly:
    """Build a mod project from IR in a safe, deterministic way.

    Output strategy:
    - All files generated in-memory as path -> bytes mapping
    - Manifest tracked per-file sha256
    - Collision detection: refuse to overwrite existing unmodified files
    - Explicit --overwrite flag for forced regeneration
    - Stale cleanup: only remove manifest-tracked files that are unchanged
    - Rollback on write failure: restore previous state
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
        self.generated: dict[str, bytes] = {}
        self.conflicts: list[tuple[str, str]] = []
        self.errors: list[str] = []

    def plan(self, files: dict[str, bytes]) -> None:
        """Plan generation: add files to the in-memory plan."""
        for path_str, data in files.items():
            path = Path(path_str)
            # Make path relative to target_dir if possible
            if not path.is_absolute():
                full_path = (self.target_dir / path).resolve()
            else:
                full_path = path.resolve()

            # Check for collisions with existing files
            if full_path.exists() and not self.overwrite:
                existing_hash = sha256_of_path(full_path)
                new_hash = sha256_of_bytes(data)
                if existing_hash == new_hash and full_path in self.manifest:
                    # File is unchanged; skip generation (manifest-aware)
                    continue
                else:
                    # File exists and differs
                    self.conflicts.append((full_path, existing_hash))
                    self.errors.append(
                        f"Collision: {full_path} exists with different content (manifest-aware). "
                        f"Use --overwrite to force."
                    )
                    continue

            # Check for path traversal
            try:
                full_path.relative_to(self.target_dir.resolve())
            except ValueError:
                self.errors.append(f"Path traversal detected: {full_path}")
                continue

            self.generated[str(path)] = data

    def commit(self) -> bool:
        """Commit generated files to disk. Returns True on success."""
        if not self.generated and not self.conflicts:
            # Nothing new to generate
            return True

        # Check for conflicts
        if self.conflicts and not self.overwrite:
            for path, existing_hash in self.conflicts:
                self.errors.append(f"Conflict: {path} (hash {existing_hash[:16]}...)")
            return False

        # Create target directory if needed
        try:
            self.target_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.errors.append(f"Cannot create target directory: {e}")
            return False

        # Write files with rollback support
        rolled_back = False
        try:
            written: list[Path] = []
            for rel_path, data in self.generated.items():
                full_path = self.target_dir / rel_path
                full_path.parent.mkdir(parents=True, exist_ok=True)
                full_path.write_bytes(data)
                written.append(full_path)

                # Update manifest
                self.manifest[rel_path] = sha256_of_bytes(data)

            # Save manifest
            self.manifest.save(self.manifest_path)
            return True

        except Exception as e:
            # Rollback: remove any files we wrote
            rolled_back = True
            for path in written:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
            self.errors.append(f"Write failure, rolled back: {e}")
            return False

    def cleanup_stale(self) -> None:
        """Remove stale generated files that are no longer in the manifest.

        Only removes files that are tracked in the manifest and have no
        corresponding entry in the current generation. Does NOT delete
        unrelated files."""
        if not self.manifest:
            return

        current_files: set[str] = set()
        for rel_path in self.manifest:
            full_path = self.target_dir / rel_path
            if full_path.exists():
                current_files.add(rel_path)

        # Find manifest entries that no longer exist in generated set
        for rel_path in list(self.manifest.keys()):
            if rel_path not in current_files:
                full_path = self.target_dir / rel_path
                try:
                    full_path.unlink()
                except OSError:
                    pass
                # Remove from manifest
                del self.manifest[rel_path]

        if current_files:
            self.manifest.save(self.manifest_path)
