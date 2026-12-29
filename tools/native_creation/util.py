"""Small helpers shared by the Native Creation modules."""

from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from .constants import DATA_DIR, JAVA_KEYWORDS, REPO_ROOT


def is_java_identifier(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value) is not None


def is_java_package(value: Any) -> bool:
    if not isinstance(value, str) or not value:
        return False
    return all(is_java_identifier(part) and part not in JAVA_KEYWORDS for part in value.split("."))


def is_resource_name(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[a-z0-9_]+", value) is not None


def is_resource_path(value: Any) -> bool:
    """Resource path segment sequence, e.g. ``material`` or ``my_tag`` (no slashes)."""
    return isinstance(value, str) and re.fullmatch(r"[a-z0-9_]+", value) is not None


def is_tag_path(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[a-z0-9_]+(?:/[a-z0-9_]+)*", value) is not None


def is_java_style_literal(value: Any) -> bool:
    """Check that a string can be emitted as a Java string literal safely (after escaping)."""
    if not isinstance(value, str):
        return False
    return not any(ord(ch) < 0x20 and ch not in "\n\r\t" for ch in value)


def java_escape(value: Any) -> str:
    text = str(value)
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def java_string(value: Any) -> str:
    return '"' + java_escape(value) + '"'


def java_float(value: float) -> str:
    """Format a Python float as a Java float literal."""
    text = repr(float(value))
    if text in ("inf", "-inf", "nan"):
        raise ValueError("non-finite float")
    if "." not in text and "e" not in text and "E" not in text:
        text += ".0"
    return text + "F"


def java_double(value: float) -> str:
    text = repr(float(value))
    if text in ("inf", "-inf", "nan"):
        raise ValueError("non-finite float")
    if "." not in text and "e" not in text and "E" not in text:
        text += ".0"
    return text + "D"


def pascal_case(value: str) -> str:
    return "".join(part[:1].upper() + part[1:] for part in re.split(r"[^A-Za-z0-9]+", value) if part)


def title_case(value: str) -> str:
    return " ".join(part.capitalize() for part in value.replace("-", "_").split("_") if part)


def resource_id(value: str, mod_id: str) -> str:
    if ":" in value:
        return value
    return mod_id + ":" + value


def split_resource_id(value: str, default_namespace: str = "minecraft") -> tuple[str, str]:
    if ":" in value:
        namespace, path = value.split(":", 1)
        return namespace, path
    return default_namespace, value


def is_valid_ref_syntax(value: Any) -> bool:
    """Item/block/entity reference: ``name`` or ``namespace:path`` (no tags)."""
    if not isinstance(value, str) or not value:
        return False
    if ":" in value:
        return re.fullmatch(r"[a-z0-9_.-]+:[a-z0-9_./-]+", value) is not None
    return is_resource_name(value)


def is_valid_tag_ref_syntax(value: Any) -> bool:
    if not isinstance(value, str) or not value.startswith("#"):
        return False
    return is_valid_ref_syntax(value[1:])


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_bool(value: Any) -> bool:
    return isinstance(value, bool)


def is_nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


@lru_cache(maxsize=1)
def vanilla_item_ids() -> frozenset[str]:
    path = DATA_DIR / "vanilla_items_26.3.txt"
    return frozenset(line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


@lru_cache(maxsize=1)
def vanilla_block_ids() -> frozenset[str]:
    path = DATA_DIR / "vanilla_blocks_26.3.txt"
    return frozenset(line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


@lru_cache(maxsize=1)
def vanilla_tags() -> dict[str, frozenset[str]]:
    raw = json.loads((DATA_DIR / "vanilla_tags_26.3.json").read_text(encoding="utf-8"))
    return {kind: frozenset(values) for kind, values in raw.items()}


def load_version_profile(profile_name: str = "26.3") -> dict[str, Any]:
    profile_path = REPO_ROOT / "version_profiles" / (str(profile_name) + ".json")
    if not profile_path.is_file():
        raise ValueError("No version profile found for Minecraft " + str(profile_name))
    with open(profile_path, encoding="utf-8") as handle:
        return json.load(handle)


def relative_posix(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()
