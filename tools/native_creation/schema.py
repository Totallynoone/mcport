"""Schema v2 parsing, v1 migration and strict validation for Native Creation."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from .constants import (
    AI_COMPANION_DEFAULTS,
    AI_COMPANION_INT_SETTINGS,
    BLOCK_TEXTURE_STYLES,
    BLOCK_TOOL_LEVELS,
    BLOCK_TOOLS,
    COMMAND_ACTION_TYPES,
    COMMAND_ARG_TYPES,
    CONFIG_TYPES,
    COOKING_CATEGORIES,
    COOKING_RECIPE_TYPES,
    CRAFTING_CATEGORIES,
    DEPENDENCY_SCOPES,
    ENTITY_AI_MODES,
    ENTITY_CATEGORIES,
    ENTITY_TEXTURE_STYLES,
    FEATURE_KEYS_V1,
    FEATURE_KEYS_V2,
    ITEM_TEXTURE_STYLES,
    JAVA_KEYWORDS,
    MAP_COLOR_NAMES,
    MAX_FEATURES,
    MAX_MESSAGE_LENGTH,
    MAX_NESTING_DEPTH,
    MAX_STRING_LENGTH,
    MOB_EFFECTS,
    PERMISSIONS,
    RARITIES,
    RECIPE_TYPES,
    SCHEMA_VERSION,
    SOUND_TYPE_NAMES,
    SUPPORTED_FEATURES,
    TOOL_DEFAULTS,
    TOOL_DURABILITY,
    TOOL_KINDS,
    TOOL_MATERIALS,
    TOOL_RECIPE_PATTERNS,
    TOP_LEVEL_KEYS_V1,
    TOP_LEVEL_KEYS_V2,
    UNSUPPORTED_FEATURES,
    UNSUPPORTED_FEATURE_KEYS,
    VERIFIED_EXTERNAL_DEPENDENCIES,
    VANILLA_CREATIVE_TABS,
)
from .ir import FeatureIR, ModIR
from .png import parse_hex_color, validate_user_texture
from .util import (
    is_bool,
    is_int,
    is_java_identifier,
    is_java_package,
    is_number,
    is_resource_name,
    is_tag_path,
    is_valid_ref_syntax,
    is_valid_tag_ref_syntax,
    load_version_profile,
    pascal_case,
    title_case,
)

RESOURCE_NAME_RE = re.compile(r"[a-z0-9_]+")
MOD_ID_RE = re.compile(r"[a-z][a-z0-9_]*")
ARG_NAME_RE = re.compile(r"[a-z][a-z0-9_]*")
SETTING_KEY_RE = re.compile(r"[a-z][a-z0-9_]*")
LITERAL_NAME_RE = re.compile(r"[a-z0-9_.-]+")
RECIPE_GROUP_RE = re.compile(r"[a-z0-9_]+")
PATTERN_CHAR_RE = re.compile(r"[A-Za-z0-9#*+._-]")
ENUM_VALUE_RE = re.compile(r"[A-Za-z0-9_.-]+")
COORD_RE = re.compile(r"[A-Za-z0-9_.-]+")
VERSION_RE = re.compile(r"[A-Za-z0-9_.+-]+")
ARCHIVE_RE = re.compile(r"[A-Za-z0-9_.-]+")
PLACEHOLDER_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


class SpecValidationError(ValueError):
    """Raised when a mod specification fails validation."""

    def __init__(self, errors: list[str]):
        self.errors = list(errors)
        super().__init__("Invalid mod specification: " + "; ".join(self.errors))


class _Errors:
    def __init__(self) -> None:
        self.items: list[str] = []

    def add(self, message: str) -> None:
        self.items.append(message)


def _is_number_in_range(value: Any, lo: float, hi: float) -> bool:
    return is_number(value) and math.isfinite(float(value)) and lo <= float(value) <= hi


def _check_unknown_keys(obj: dict, allowed: set[str], prefix: str, errors: _Errors, context: str) -> None:
    for key in sorted(set(obj) - allowed):
        if key in UNSUPPORTED_FEATURE_KEYS:
            errors.add(prefix + ": key '" + key + "' is not supported: " + UNSUPPORTED_FEATURE_KEYS[key])
        else:
            errors.add(prefix + ": unknown key '" + key + "' for " + context)


# ---------------------------------------------------------------------------
# Texture references
# ---------------------------------------------------------------------------

def _norm_texture(
    value: Any,
    styles: tuple[str, ...],
    size: int,
    default_style: str,
    prefix: str,
    errors: _Errors,
    base_dir: Path | None,
) -> dict[str, Any]:
    if value is None:
        return {"style": default_style, "palette": None}
    if isinstance(value, str):
        if value not in styles:
            errors.add(prefix + ": texture style '" + value + "' is not one of: " + ", ".join(styles))
            return {"style": default_style, "palette": None}
        return {"style": value, "palette": None}
    if not isinstance(value, dict):
        errors.add(prefix + ": texture must be a style name or an object with 'style' or 'file'")
        return {"style": default_style, "palette": None}
    _check_unknown_keys(value, {"style", "palette", "file"}, prefix + ".texture", errors, "texture")
    has_style = "style" in value
    has_file = "file" in value
    if has_style == has_file:
        errors.add(prefix + ".texture: specify exactly one of 'style' or 'file'")
        return {"style": default_style, "palette": None}
    if has_style:
        if "palette" in value:
            pass
        style = value.get("style")
        if not isinstance(style, str) or style not in styles:
            errors.add(prefix + ".texture.style must be one of: " + ", ".join(styles))
            style = default_style
        palette = None
        if "palette" in value:
            raw_palette = value["palette"]
            if not isinstance(raw_palette, list) or not (1 <= len(raw_palette) <= 6):
                errors.add(prefix + ".texture.palette must be a list of 1 to 6 hex colours")
            else:
                palette = []
                for i, colour in enumerate(raw_palette):
                    try:
                        parse_hex_color(colour)
                    except ValueError as exc:
                        errors.add(prefix + ".texture.palette[" + str(i) + "]: " + str(exc))
                    else:
                        palette.append(str(colour))
        return {"style": style, "palette": palette}
    if "palette" in value:
        errors.add(prefix + ".texture: 'palette' is only valid with 'style'")
    raw_file = value.get("file")
    if not isinstance(raw_file, str) or not raw_file.strip():
        errors.add(prefix + ".texture.file must be a non-empty relative path")
        return {"style": default_style, "palette": None}
    if "\x00" in raw_file or Path(raw_file).is_absolute():
        errors.add(prefix + ".texture.file must be a relative path inside the spec directory")
        return {"style": default_style, "palette": None}
    parts = Path(raw_file).parts
    if any(part == ".." for part in parts):
        errors.add(prefix + ".texture.file must not contain '..' path traversal")
        return {"style": default_style, "palette": None}
    if base_dir is None:
        errors.add(prefix + ".texture.file requires the specification to be loaded from a file (no base directory available)")
        return {"style": default_style, "palette": None}
    root = Path(base_dir).resolve()
    candidate = (root / raw_file).resolve()
    try:
        rel = candidate.relative_to(root)
    except ValueError:
        errors.add(prefix + ".texture.file resolves outside the spec directory")
        return {"style": default_style, "palette": None}
    if not candidate.is_file():
        errors.add(prefix + ".texture.file does not exist: " + raw_file)
        return {"style": default_style, "palette": None}
    try:
        validate_user_texture(candidate, size)
    except ValueError as exc:
        errors.add(prefix + ".texture.file: " + str(exc))
        return {"style": default_style, "palette": None}
    return {"file": rel.as_posix(), "path": str(candidate)}


# ---------------------------------------------------------------------------
# Action DSL
# ---------------------------------------------------------------------------

def _norm_actions(raw: Any, prefix: str, errors: _Errors) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        errors.add(prefix + " must be a non-empty list of actions")
        return []
    out: list[dict[str, Any]] = []
    for i, action in enumerate(raw):
        ap = prefix + "[" + str(i) + "]"
        if not isinstance(action, dict):
            errors.add(ap + " must be an object")
            continue
        atype = action.get("type")
        if atype not in COMMAND_ACTION_TYPES:
            errors.add(ap + ": unknown action type '" + str(atype) + "' (supported: " + ", ".join(COMMAND_ACTION_TYPES) + ")")
            continue
        if atype == "message":
            _check_unknown_keys(action, {"type", "text"}, ap, errors, "message action")
            text = action.get("text")
            if not isinstance(text, str) or not text.strip():
                errors.add(ap + ": text must be a non-empty string")
            elif len(text) > MAX_MESSAGE_LENGTH:
                errors.add(ap + ": text must be at most " + str(MAX_MESSAGE_LENGTH) + " characters")
            else:
                out.append({"type": "message", "text": text})
        elif atype == "give_item":
            _check_unknown_keys(action, {"type", "item", "count"}, ap, errors, "give_item action")
            item = action.get("item")
            if not is_valid_ref_syntax(item) or (isinstance(item, str) and item.startswith("#")):
                errors.add(ap + ": item must be a resource name or namespace:path")
            count = action.get("count", 1)
            if not is_int(count) or not (1 <= count <= 64):
                errors.add(ap + ": count must be an integer between 1 and 64")
                count = 1
            if is_valid_ref_syntax(item) and not item.startswith("#"):
                out.append({"type": "give_item", "item": item, "count": count})
        elif atype == "effect":
            _check_unknown_keys(action, {"type", "effect", "duration", "amplifier", "target"}, ap, errors, "effect action")
            effect = action.get("effect")
            if not isinstance(effect, str) or effect not in MOB_EFFECTS:
                errors.add(ap + ": effect must be one of: " + ", ".join(sorted(MOB_EFFECTS)))
            duration = action.get("duration", 200)
            if not is_int(duration) or not (1 <= duration <= 72000):
                errors.add(ap + ": duration must be an integer between 1 and 72000 ticks")
                duration = 200
            amplifier = action.get("amplifier", 0)
            if not is_int(amplifier) or not (0 <= amplifier <= 255):
                errors.add(ap + ": amplifier must be an integer between 0 and 255")
                amplifier = 0
            target = action.get("target", "self")
            if target != "self" and (not isinstance(target, str) or not ARG_NAME_RE.fullmatch(target)):
                errors.add(ap + ": target must be 'self' or an argument name")
                target = "self"
            if isinstance(effect, str) and effect in MOB_EFFECTS:
                out.append({"type": "effect", "effect": effect, "duration": duration, "amplifier": amplifier, "target": target})
        elif atype == "spawn_entity":
            _check_unknown_keys(action, {"type", "entity"}, ap, errors, "spawn_entity action")
            entity = action.get("entity")
            if not is_valid_ref_syntax(entity) or (isinstance(entity, str) and entity.startswith("#")):
                errors.add(ap + ": entity must be a resource name or namespace:path")
            else:
                out.append({"type": "spawn_entity", "entity": entity})
        elif atype == "heal":
            _check_unknown_keys(action, {"type", "amount", "target"}, ap, errors, "heal action")
            amount = action.get("amount")
            if not _is_number_in_range(amount, 0.5, 1024.0):
                errors.add(ap + ": amount must be a number between 0.5 and 1024")
                amount = 1.0
            target = action.get("target", "self")
            if target != "self" and (not isinstance(target, str) or not ARG_NAME_RE.fullmatch(target)):
                errors.add(ap + ": target must be 'self' or an argument name")
                target = "self"
            out.append({"type": "heal", "amount": float(amount), "target": target})
        elif atype == "config_reload":
            _check_unknown_keys(action, {"type"}, ap, errors, "config_reload action")
            out.append({"type": "config_reload"})
        elif atype == "config_set":
            _check_unknown_keys(action, {"type", "key", "value"}, ap, errors, "config_set action")
            key = action.get("key")
            if not isinstance(key, str) or not SETTING_KEY_RE.fullmatch(key):
                errors.add(ap + ": key must match [a-z][a-z0-9_]*")
                continue
            if "value" not in action:
                errors.add(ap + ": value is required")
                continue
            value = action["value"]
            if not (is_bool(value) or is_int(value) or is_number(value) or isinstance(value, str)):
                errors.add(ap + ": value must be a boolean, number or string")
                continue
            out.append({"type": "config_set", "key": key, "value": value})
    return out


# ---------------------------------------------------------------------------
# Feature normalisers (v2). Each returns a normalised dict or None on error.
# ---------------------------------------------------------------------------

def _norm_creative_tab_value(raw: Any, prefix: str, errors: _Errors, field: str = "creative_tab") -> Any:
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw:
        errors.add(prefix + ": " + field + " must be null or a tab name")
        return None
    return raw


def _norm_item(raw: dict, prefix: str, errors: _Errors, base_dir: Path | None, mod_id: str) -> dict[str, Any] | None:
    _check_unknown_keys(raw, FEATURE_KEYS_V2["item"], prefix, errors, "item feature")
    item_name = raw.get("item_name")
    if not is_resource_name(item_name):
        errors.add(prefix + ": item_name is required and must match [a-z0-9_]+")
        return None
    display_name = raw.get("display_name", title_case(item_name))
    if not isinstance(display_name, str) or not display_name.strip() or len(display_name) > 128:
        errors.add(prefix + ": display_name must be a non-empty string (max 128 chars)")
        display_name = title_case(item_name)
    tab = _norm_creative_tab_value(raw["creative_tab"], prefix, errors) if "creative_tab" in raw else "ingredients"

    explicit_stack = "stack_size" in raw
    stack_size = raw.get("stack_size", 64)
    if not is_int(stack_size) or not (1 <= stack_size <= 99):
        errors.add(prefix + ": stack_size must be an integer between 1 and 99")
        stack_size = 64
        explicit_stack = True

    durability = raw.get("durability", 0)
    if not is_int(durability) or not (0 <= durability <= 100000):
        errors.add(prefix + ": durability must be an integer between 0 and 100000")
        durability = 0

    rarity = raw.get("rarity", "common")
    if rarity not in RARITIES:
        errors.add(prefix + ": rarity must be one of: " + ", ".join(RARITIES))
        rarity = "common"

    fire_resistant = raw.get("fire_resistant", False)
    if not is_bool(fire_resistant):
        errors.add(prefix + ": fire_resistant must be a boolean")
        fire_resistant = False

    food = None
    if "food" in raw:
        rf = raw["food"]
        if not isinstance(rf, dict):
            errors.add(prefix + ".food must be an object")
        else:
            _check_unknown_keys(rf, {"nutrition", "saturation", "always_edible", "consume_seconds", "animation"}, prefix + ".food", errors, "food")
            nutrition = rf.get("nutrition")
            if not is_int(nutrition) or not (0 <= nutrition <= 20):
                errors.add(prefix + ".food.nutrition is required and must be an integer between 0 and 20")
                nutrition = 0
            saturation = rf.get("saturation", 0.6)
            if not _is_number_in_range(saturation, 0.0, 20.0):
                errors.add(prefix + ".food.saturation must be a number between 0 and 20")
                saturation = 0.6
            always_edible = rf.get("always_edible", False)
            if not is_bool(always_edible):
                errors.add(prefix + ".food.always_edible must be a boolean")
                always_edible = False
            consume_seconds = rf.get("consume_seconds", 1.6)
            if not _is_number_in_range(consume_seconds, 0.1, 10.0):
                errors.add(prefix + ".food.consume_seconds must be a number between 0.1 and 10")
                consume_seconds = 1.6
            animation = rf.get("animation", "eat")
            if animation not in ("eat", "drink"):
                errors.add(prefix + ".food.animation must be 'eat' or 'drink'")
                animation = "eat"
            food = {
                "nutrition": nutrition,
                "saturation": float(saturation),
                "always_edible": always_edible,
                "consume_seconds": float(consume_seconds),
                "animation": animation,
            }

    tool = None
    if "tool" in raw:
        rt = raw["tool"]
        if not isinstance(rt, dict):
            errors.add(prefix + ".tool must be an object")
        else:
            _check_unknown_keys(rt, {"kind", "material", "attack_damage", "attack_speed"}, prefix + ".tool", errors, "tool")
            kind = rt.get("kind")
            material = rt.get("material")
            if kind not in TOOL_KINDS:
                errors.add(prefix + ".tool.kind must be one of: " + ", ".join(TOOL_KINDS))
                kind = None
            if material not in TOOL_MATERIALS:
                errors.add(prefix + ".tool.material must be one of: " + ", ".join(TOOL_MATERIALS))
                material = None
            if kind and material:
                default_damage, default_speed = TOOL_DEFAULTS[kind]
                attack_damage = rt.get("attack_damage", default_damage)
                attack_speed = rt.get("attack_speed", default_speed)
                if not _is_number_in_range(attack_damage, -100.0, 100.0):
                    errors.add(prefix + ".tool.attack_damage must be a number between -100 and 100")
                    attack_damage = default_damage
                if not _is_number_in_range(attack_speed, -100.0, 100.0):
                    errors.add(prefix + ".tool.attack_speed must be a number between -100 and 100")
                    attack_speed = default_speed
                tool = {
                    "kind": kind,
                    "material": material,
                    "attack_damage": float(attack_damage),
                    "attack_speed": float(attack_speed),
                }
                if durability == 0:
                    durability = TOOL_DURABILITY[material]
                elif durability > TOOL_DURABILITY[material] * 4:
                    pass  # explicit durability is allowed to differ from the tier default

    if durability > 0:
        if not explicit_stack:
            stack_size = 1
        elif stack_size != 1:
            errors.add(prefix + ": durability requires stack_size 1 (got " + str(stack_size) + ")")

    default_style = "food" if food else ("gem")
    if tool:
        default_style = tool["kind"]
    texture = _norm_texture(raw.get("texture"), ITEM_TEXTURE_STYLES, 16, default_style, prefix, errors, base_dir)

    return {
        "item_name": item_name,
        "display_name": display_name,
        "creative_tab": tab,
        "stack_size": stack_size,
        "durability": durability,
        "rarity": rarity,
        "fire_resistant": fire_resistant,
        "food": food,
        "tool": tool,
        "texture": texture,
    }


def _norm_drops(raw: Any, prefix: str, errors: _Errors) -> dict[str, Any]:
    if raw is None or raw == "self":
        return {"mode": "self", "entries": []}
    if raw == "none":
        return {"mode": "none", "entries": []}
    if not isinstance(raw, list) or not raw:
        errors.add(prefix + ".drops must be 'self', 'none' or a non-empty list of drop entries")
        return {"mode": "self", "entries": []}
    entries = []
    for i, entry in enumerate(raw):
        ep = prefix + ".drops[" + str(i) + "]"
        if not isinstance(entry, dict):
            errors.add(ep + " must be an object")
            continue
        _check_unknown_keys(entry, {"item", "min", "max", "chance"}, ep, errors, "drop entry")
        item = entry.get("item")
        if not is_valid_ref_syntax(item) or (isinstance(item, str) and item.startswith("#")):
            errors.add(ep + ": item must be a resource name or namespace:path")
            continue
        dmin = entry.get("min", 1)
        dmax = entry.get("max", dmin)
        if not is_int(dmin) or not (1 <= dmin <= 64):
            errors.add(ep + ": min must be an integer between 1 and 64")
            dmin = 1
        if not is_int(dmax) or not (1 <= dmax <= 64):
            errors.add(ep + ": max must be an integer between 1 and 64")
            dmax = dmin
        if dmin > dmax:
            errors.add(ep + ": min must not be greater than max")
        chance = entry.get("chance", 1.0)
        if not _is_number_in_range(chance, 0.0, 1.0):
            errors.add(ep + ": chance must be a number between 0 and 1")
            chance = 1.0
        entries.append({"item": item, "min": dmin, "max": dmax, "chance": float(chance)})
    if not entries:
        return {"mode": "self", "entries": []}
    return {"mode": "list", "entries": entries}


def _norm_interaction(raw: Any, prefix: str, errors: _Errors) -> dict[str, Any] | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        errors.add(prefix + ".interaction must be an object with 'actions'")
        return None
    _check_unknown_keys(raw, {"actions"}, prefix + ".interaction", errors, "interaction")
    if "actions" not in raw:
        errors.add(prefix + ".interaction.actions is required")
        return None
    actions = _norm_actions(raw["actions"], prefix + ".interaction.actions", errors)
    if not actions:
        return None
    return {"actions": actions}


def _norm_block(raw: dict, prefix: str, errors: _Errors, base_dir: Path | None, mod_id: str) -> dict[str, Any] | None:
    _check_unknown_keys(raw, FEATURE_KEYS_V2["block"], prefix, errors, "block feature")
    block_name = raw.get("block_name")
    if not is_resource_name(block_name):
        errors.add(prefix + ": block_name is required and must match [a-z0-9_]+")
        return None
    display_name = raw.get("display_name", title_case(block_name))
    if not isinstance(display_name, str) or not display_name.strip() or len(display_name) > 128:
        errors.add(prefix + ": display_name must be a non-empty string (max 128 chars)")
        display_name = title_case(block_name)
    hardness = raw.get("hardness", 1.5)
    if not _is_number_in_range(hardness, 0.0, 100.0):
        errors.add(prefix + ": hardness must be a number between 0 and 100")
        hardness = 1.5
    resistance = raw.get("resistance", 6.0)
    if not _is_number_in_range(resistance, 0.0, 1200.0):
        errors.add(prefix + ": resistance must be a number between 0 and 1200")
        resistance = 6.0
    sound = raw.get("sound", "stone")
    if not isinstance(sound, str) or sound not in SOUND_TYPE_NAMES:
        errors.add(prefix + ": sound must be one of the known SoundType names (e.g. stone, wood, metal, glass)")
        sound = "stone"
    light_level = raw.get("light_level", 0)
    if not is_int(light_level) or not (0 <= light_level <= 15):
        errors.add(prefix + ": light_level must be an integer between 0 and 15")
        light_level = 0
    no_collision = raw.get("no_collision", False)
    if not is_bool(no_collision):
        errors.add(prefix + ": no_collision must be a boolean")
        no_collision = False
    no_occlusion = raw.get("no_occlusion", False)
    if not is_bool(no_occlusion):
        errors.add(prefix + ": no_occlusion must be a boolean")
        no_occlusion = False
    requires_tool = raw.get("requires_correct_tool", False)
    if not is_bool(requires_tool):
        errors.add(prefix + ": requires_correct_tool must be a boolean")
        requires_tool = False
    tool = raw.get("tool")
    if tool is not None and tool not in BLOCK_TOOLS:
        errors.add(prefix + ": tool must be one of: " + ", ".join(BLOCK_TOOLS))
        tool = None
    tool_level = raw.get("tool_level")
    if tool_level is not None and tool_level not in BLOCK_TOOL_LEVELS:
        errors.add(prefix + ": tool_level must be one of: " + ", ".join(BLOCK_TOOL_LEVELS))
        tool_level = None
    if tool_level is not None and tool is None:
        errors.add(prefix + ": tool_level requires 'tool' to be set")
        tool_level = None
    if requires_tool and tool is None:
        tool = "pickaxe"
    map_color = raw.get("map_color")
    if map_color is not None:
        if not isinstance(map_color, str) or map_color not in MAP_COLOR_NAMES:
            errors.add(prefix + ": map_color must be one of the known MapColor names (e.g. stone, metal, diamond)")
            map_color = None
    tab = _norm_creative_tab_value(raw["creative_tab"], prefix, errors) if "creative_tab" in raw else "building_blocks"
    drops = _norm_drops(raw.get("drops"), prefix, errors)
    interaction = _norm_interaction(raw.get("interaction"), prefix, errors)
    default_style = "ore" if block_name.endswith("_ore") else "block"
    texture = _norm_texture(raw.get("texture"), BLOCK_TEXTURE_STYLES, 16, default_style, prefix, errors, base_dir)
    return {
        "block_name": block_name,
        "display_name": display_name,
        "hardness": float(hardness),
        "resistance": float(resistance),
        "sound": sound,
        "light_level": light_level,
        "no_collision": no_collision,
        "no_occlusion": no_occlusion,
        "requires_correct_tool": requires_tool,
        "tool": tool,
        "tool_level": tool_level,
        "map_color": map_color,
        "drops": drops,
        "creative_tab": tab,
        "interaction": interaction,
        "texture": texture,
    }


def _norm_ingredient_entry(raw: Any, prefix: str, errors: _Errors) -> list[str] | None:
    """Ingredient as a list of one or more item/tag references."""
    if isinstance(raw, str):
        if is_valid_tag_ref_syntax(raw) or is_valid_ref_syntax(raw):
            return [raw]
        errors.add(prefix + ": ingredient must be a resource name, namespace:path or #tag")
        return None
    if isinstance(raw, list) and 1 <= len(raw) <= 9:
        refs: list[str] = []
        ok = True
        for i, item in enumerate(raw):
            if not isinstance(item, str) or not (is_valid_tag_ref_syntax(item) or is_valid_ref_syntax(item)):
                errors.add(prefix + "[" + str(i) + "]: ingredient must be a resource name, namespace:path or #tag")
                ok = False
            else:
                refs.append(item)
        return refs if ok else None
    errors.add(prefix + ": ingredient must be a reference or a list of 1 to 9 references")
    return None


COOKING_DEFAULT_TIME = {"smelting": 200, "blasting": 100, "smoking": 100, "campfire_cooking": 600}


def _norm_recipe(
    raw: dict,
    prefix: str,
    errors: _Errors,
    legacy: bool,
    default_result: str,
) -> dict[str, Any] | None:
    _check_unknown_keys(raw, FEATURE_KEYS_V2["recipe"], prefix, errors, "recipe feature")
    recipe_name = raw.get("recipe_name")
    if legacy:
        recipe_name = raw.get("recipe_name", None)
    if not is_resource_name(recipe_name):
        errors.add(prefix + ": recipe_name is required and must match [a-z0-9_]+")
        return None

    result = raw.get("result")
    if result is None:
        if legacy:
            result = default_result
        else:
            errors.add(prefix + ": result is required")
            return None
    if not is_valid_ref_syntax(result) or (isinstance(result, str) and result.startswith("#")):
        errors.add(prefix + ": result must be a resource name or namespace:path")
        return None

    if legacy:
        ingredient = raw.get("ingredient")
        if ingredient is None:
            ingredient = result
        if not isinstance(ingredient, str) or not (is_valid_ref_syntax(ingredient) or is_valid_tag_ref_syntax(ingredient)):
            errors.add(prefix + ": ingredient must be a resource name, namespace:path or #tag")
            return None
        return {
            "recipe_name": recipe_name,
            "type": "shaped",
            "result": result,
            "count": 1,
            "group": None,
            "category": None,
            "pattern": ["#"],
            "key": {"#": [ingredient]},
            "ingredients": None,
            "ingredient": None,
            "cookingtime": None,
            "experience": None,
        }

    rtype = raw.get("type")
    if rtype not in RECIPE_TYPES:
        errors.add(prefix + ": type is required and must be one of: " + ", ".join(RECIPE_TYPES))
        return None
    count = raw.get("count", 1)
    if not is_int(count) or not (1 <= count <= 64):
        errors.add(prefix + ": count must be an integer between 1 and 64")
        count = 1
    group = raw.get("group")
    if group is not None and (not isinstance(group, str) or not RECIPE_GROUP_RE.fullmatch(group) or len(group) > 32):
        errors.add(prefix + ": group must match [a-z0-9_]+ (max 32 chars)")
        group = None
    category = raw.get("category")

    out: dict[str, Any] = {
        "recipe_name": recipe_name,
        "type": rtype,
        "result": result,
        "count": count,
        "group": group,
        "category": None,
        "pattern": None,
        "key": None,
        "ingredients": None,
        "ingredient": None,
        "cookingtime": None,
        "experience": None,
    }

    if rtype in ("shaped", "shapeless"):
        if category is not None and category not in CRAFTING_CATEGORIES:
            errors.add(prefix + ": category must be one of: " + ", ".join(CRAFTING_CATEGORIES))
            category = None
        out["category"] = category
        if rtype == "shaped":
            for bad in ("ingredients", "ingredient", "cookingtime", "experience"):
                if bad in raw:
                    errors.add(prefix + ": '" + bad + "' is not valid for a shaped recipe")
            pattern = raw.get("pattern")
            key = raw.get("key")
            if not isinstance(pattern, list) or not (1 <= len(pattern) <= 3):
                errors.add(prefix + ": pattern is required for shaped recipes and must be a list of 1 to 3 rows")
                return None
            width = None
            used_chars: set[str] = set()
            for i, row in enumerate(pattern):
                if not isinstance(row, str) or not (1 <= len(row) <= 3):
                    errors.add(prefix + ".pattern[" + str(i) + "]: each row must be a string of 1 to 3 characters")
                    return None
                if width is None:
                    width = len(row)
                elif len(row) != width:
                    errors.add(prefix + ".pattern: all rows must have the same length")
                    return None
                for ch in row:
                    if ch == " ":
                        continue
                    if not PATTERN_CHAR_RE.fullmatch(ch):
                        errors.add(prefix + ".pattern[" + str(i) + "]: unsupported pattern character '" + ch + "'")
                        return None
                    used_chars.add(ch)
            if not used_chars:
                errors.add(prefix + ".pattern must contain at least one non-space key")
                return None
            if not isinstance(key, dict) or not key:
                errors.add(prefix + ": key is required for shaped recipes and must be a non-empty object")
                return None
            norm_key: dict[str, list[str]] = {}
            for ch, ing in key.items():
                if not isinstance(ch, str) or len(ch) != 1 or not PATTERN_CHAR_RE.fullmatch(ch):
                    errors.add(prefix + ".key: key characters must be a single allowed character")
                    continue
                if ch not in used_chars:
                    errors.add(prefix + ".key: key '" + ch + "' is not used in pattern")
                    continue
                entry = _norm_ingredient_entry(ing, prefix + ".key[" + repr(ch) + "]", errors)
                if entry is not None:
                    norm_key[ch] = entry
            for ch in sorted(used_chars - set(key.keys())):
                errors.add(prefix + ".key: missing ingredient for pattern character '" + ch + "'")
            out["pattern"] = list(pattern)
            out["key"] = norm_key
        else:
            for bad in ("pattern", "key", "ingredient", "cookingtime", "experience"):
                if bad in raw:
                    errors.add(prefix + ": '" + bad + "' is not valid for a shapeless recipe")
            ingredients = raw.get("ingredients")
            if not isinstance(ingredients, list) or not (1 <= len(ingredients) <= 9):
                errors.add(prefix + ": ingredients is required for shapeless recipes and must be a list of 1 to 9 ingredients")
                return None
            norm_ings: list[list[str]] = []
            for i, ing in enumerate(ingredients):
                entry = _norm_ingredient_entry(ing, prefix + ".ingredients[" + str(i) + "]", errors)
                if entry is not None:
                    norm_ings.append(entry)
            out["ingredients"] = norm_ings
    else:
        if category is not None and category not in COOKING_CATEGORIES:
            errors.add(prefix + ": category must be one of: " + ", ".join(COOKING_CATEGORIES))
            category = None
        out["category"] = category
        for bad in ("pattern", "key", "ingredients"):
            if bad in raw:
                errors.add(prefix + ": '" + bad + "' is not valid for a " + rtype + " recipe")
        if "ingredient" not in raw:
            errors.add(prefix + ": ingredient is required for " + rtype + " recipes")
            return None
        entry = _norm_ingredient_entry(raw.get("ingredient"), prefix + ".ingredient", errors)
        if entry is None:
            return None
        out["ingredient"] = entry
        if count != 1:
            errors.add(prefix + ": cooking recipes always produce exactly 1 item (count must be 1 or omitted)")
        out["count"] = 1
        cookingtime = raw.get("cookingtime", COOKING_DEFAULT_TIME[rtype])
        if not is_int(cookingtime) or not (1 <= cookingtime <= 72000):
            errors.add(prefix + ": cookingtime must be an integer between 1 and 72000 ticks")
            cookingtime = COOKING_DEFAULT_TIME[rtype]
        experience = raw.get("experience", 0.35)
        if not _is_number_in_range(experience, 0.0, 1000.0):
            errors.add(prefix + ": experience must be a number between 0 and 1000")
            experience = 0.35
        out["cookingtime"] = cookingtime
        out["experience"] = float(experience)
    return out


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def _norm_argument(raw: Any, prefix: str, errors: _Errors, seen_names: set[str]) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        errors.add(prefix + " must be an object")
        return None
    _check_unknown_keys(raw, {"name", "type", "min", "max", "optional"}, prefix, errors, "command argument")
    name = raw.get("name")
    if not isinstance(name, str) or not ARG_NAME_RE.fullmatch(name) or len(name) > 32 or name in JAVA_KEYWORDS:
        errors.add(prefix + ": name is required and must match [a-z][a-z0-9_]* (not a Java keyword)")
        return None
    if name in seen_names:
        errors.add(prefix + ": duplicate argument name '" + name + "'")
        return None
    seen_names.add(name)
    atype = raw.get("type")
    if atype not in COMMAND_ARG_TYPES:
        errors.add(prefix + ": type must be one of: " + ", ".join(COMMAND_ARG_TYPES))
        return None
    optional = raw.get("optional", False)
    if not is_bool(optional):
        errors.add(prefix + ": optional must be a boolean")
        optional = False
    amin = raw.get("min")
    amax = raw.get("max")
    if atype == "integer":
        for label, value in (("min", amin), ("max", amax)):
            if value is not None and (not is_int(value) or not (-2147483648 <= value <= 2147483647)):
                errors.add(prefix + ": " + label + " must be a 32-bit integer")
                if label == "min":
                    amin = None
                else:
                    amax = None
        if amin is not None and amax is not None and amin > amax:
            errors.add(prefix + ": min must not be greater than max")
    else:
        if amin is not None or amax is not None:
            errors.add(prefix + ": min/max are only valid for integer arguments")
            amin = amax = None
    return {"name": name, "type": atype, "min": amin, "max": amax, "optional": optional}


def _norm_command_node(
    raw: dict,
    prefix: str,
    errors: _Errors,
    depth: int,
    is_root: bool,
    inherited_permission: str,
    seen_names: set[str],
    command_name: str,
) -> dict[str, Any] | None:
    if depth > MAX_NESTING_DEPTH:
        errors.add(prefix + ": subcommand nesting is too deep (max " + str(MAX_NESTING_DEPTH) + " levels)")
        return None
    if is_root:
        allowed = FEATURE_KEYS_V2["command"]
        literal = command_name
        description = None
        default_perm = "none"
    else:
        allowed = {"name", "description", "permission", "actions", "arguments", "subcommands"}
        literal = raw.get("name")
        if not isinstance(literal, str) or not LITERAL_NAME_RE.fullmatch(literal) or len(literal) > 32:
            errors.add(prefix + ": name is required and must match [a-z0-9_.-]+ (max 32 chars)")
            return None
        description = raw.get("description")
        if description is not None and (not isinstance(description, str) or len(description) > 256):
            errors.add(prefix + ": description must be a string (max 256 chars)")
            description = None
        default_perm = inherited_permission
    _check_unknown_keys(raw, allowed, prefix, errors, "command" if is_root else "subcommand")

    permission = raw.get("permission", default_perm)
    if permission not in PERMISSIONS:
        errors.add(prefix + ": permission must be one of: " + ", ".join(PERMISSIONS))
        permission = default_perm
    # A child permission can only restrict, never loosen, its parent's permission.
    order = ["none", "moderator", "gamemaster", "admin", "owner"]
    if not is_root and order.index(permission) < order.index(inherited_permission):
        permission = inherited_permission
    effective_permission = permission

    args: list[dict[str, Any]] = []
    raw_args = raw.get("arguments", [])
    if not isinstance(raw_args, list):
        errors.add(prefix + ": arguments must be a list")
        raw_args = []
    if len(raw_args) > 8:
        errors.add(prefix + ": at most 8 arguments per command node are supported")
        raw_args = raw_args[:8]
    local_names = set(seen_names)
    optional_seen = False
    for i, raw_arg in enumerate(raw_args):
        arg = _norm_argument(raw_arg, prefix + ".arguments[" + str(i) + "]", errors, local_names)
        if arg is None:
            continue
        if arg["optional"]:
            optional_seen = True
        elif optional_seen:
            errors.add(prefix + ".arguments[" + str(i) + "]: required argument cannot follow an optional argument")
        args.append(arg)

    actions: list[dict[str, Any]] = []
    if "actions" in raw:
        actions = _norm_actions(raw["actions"], prefix + ".actions", errors)
    subcommands: list[dict[str, Any]] = []
    raw_subs = raw.get("subcommands", [])
    if not isinstance(raw_subs, list):
        errors.add(prefix + ": subcommands must be a list")
        raw_subs = []
    seen_literals: set[str] = set()
    for i, raw_sub in enumerate(raw_subs):
        sp = prefix + ".subcommands[" + str(i) + "]"
        if not isinstance(raw_sub, dict):
            errors.add(sp + " must be an object")
            continue
        sub_literal = raw_sub.get("name")
        if isinstance(sub_literal, str):
            if sub_literal in seen_literals:
                errors.add(sp + ": duplicate subcommand name '" + sub_literal + "'")
                continue
            seen_literals.add(sub_literal)
        sub = _norm_command_node(
            raw_sub, sp, errors, depth + 1, False, effective_permission, local_names, command_name
        )
        if sub is not None:
            subcommands.append(sub)

    if args and not actions:
        errors.add(prefix + ": actions are required when arguments are declared")
    if not actions and not subcommands:
        errors.add(prefix + ": must define actions or subcommands (an inert command is not allowed)")

    return {
        "name": literal,
        "description": description,
        "permission": permission,
        "explicit_permission": permission if (is_root or "permission" in raw) else None,
        "arguments": args,
        "actions": actions,
        "subcommands": subcommands,
    }


def _norm_command(raw: dict, prefix: str, errors: _Errors) -> dict[str, Any] | None:
    command_name = raw.get("command_name")
    if not is_resource_name(command_name):
        errors.add(prefix + ": command_name is required and must match [a-z0-9_]+")
        return None
    node = _norm_command_node(raw, prefix, errors, 0, True, "none", set(), command_name)
    if node is None:
        return None
    return {
        "command_name": command_name,
        "permission": node["permission"],
        "arguments": node["arguments"],
        "actions": node["actions"],
        "subcommands": node["subcommands"],
    }


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def _norm_config(raw: dict, prefix: str, errors: _Errors, mod_id: str) -> dict[str, Any] | None:
    _check_unknown_keys(raw, FEATURE_KEYS_V2["config"], prefix, errors, "config feature")
    raw_settings = raw.get("settings")
    if not isinstance(raw_settings, list) or not raw_settings:
        errors.add(prefix + ": settings is required and must be a non-empty list")
        return None
    if len(raw_settings) > 64:
        errors.add(prefix + ": at most 64 config settings are supported")
        return None
    settings: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for i, rs in enumerate(raw_settings):
        sp = prefix + ".settings[" + str(i) + "]"
        if not isinstance(rs, dict):
            errors.add(sp + " must be an object")
            continue
        _check_unknown_keys(rs, {"key", "type", "default", "description", "comment", "min", "max", "values"}, sp, errors, "config setting")
        key = rs.get("key")
        if not isinstance(key, str) or not SETTING_KEY_RE.fullmatch(key) or len(key) > 48 or key in JAVA_KEYWORDS:
            errors.add(sp + ": key is required and must match [a-z][a-z0-9_]* (max 48 chars, not a Java keyword)")
            continue
        if key in seen_keys:
            errors.add(sp + ": duplicate config setting key '" + key + "'")
            continue
        seen_keys.add(key)
        stype = rs.get("type")
        if stype not in CONFIG_TYPES:
            errors.add(sp + ": type must be one of: " + ", ".join(CONFIG_TYPES))
            continue
        description = rs.get("description", rs.get("comment", ""))
        if "description" in rs and "comment" in rs:
            errors.add(sp + ": specify only one of 'description' or 'comment'")
        if not isinstance(description, str) or len(description) > 500:
            errors.add(sp + ": description must be a string (max 500 chars)")
            description = ""
        if "default" not in rs:
            errors.add(sp + ": default is required")
            continue
        default = rs["default"]
        amin = rs.get("min")
        amax = rs.get("max")
        values = rs.get("values")
        setting: dict[str, Any] = {
            "key": key,
            "type": stype,
            "description": description,
            "min": None,
            "max": None,
            "values": None,
        }
        if stype == "bool":
            if not is_bool(default):
                errors.add(sp + ": default must be a boolean for type 'bool'")
                default = False
            if amin is not None or amax is not None or values is not None:
                errors.add(sp + ": min/max/values are not valid for type 'bool'")
        elif stype == "int":
            if not is_int(default):
                errors.add(sp + ": default must be an integer for type 'int'")
                default = 0
            if amin is not None and (not is_int(amin) or not (-2147483648 <= amin <= 2147483647)):
                errors.add(sp + ": min must be a 32-bit integer")
                amin = None
            if amax is not None and (not is_int(amax) or not (-2147483648 <= amax <= 2147483647)):
                errors.add(sp + ": max must be a 32-bit integer")
                amax = None
            if amin is not None and amax is not None and amin > amax:
                errors.add(sp + ": min must not be greater than max")
            if values is not None:
                errors.add(sp + ": values is only valid for type 'enum'")
            if is_int(default):
                if amin is not None and default < amin:
                    errors.add(sp + ": default must be >= min")
                if amax is not None and default > amax:
                    errors.add(sp + ": default must be <= max")
            setting["min"] = amin
            setting["max"] = amax
        elif stype == "float":
            if not _is_number_in_range(default, -3.4e38, 3.4e38):
                errors.add(sp + ": default must be a finite number for type 'float'")
                default = 0.0
            else:
                default = float(default)
            if amin is not None and not _is_number_in_range(amin, -3.4e38, 3.4e38):
                errors.add(sp + ": min must be a finite number")
                amin = None
            if amax is not None and not _is_number_in_range(amax, -3.4e38, 3.4e38):
                errors.add(sp + ": max must be a finite number")
                amax = None
            if amin is not None and amax is not None and float(amin) > float(amax):
                errors.add(sp + ": min must not be greater than max")
            if values is not None:
                errors.add(sp + ": values is only valid for type 'enum'")
            if is_number(default):
                if amin is not None and float(default) < float(amin):
                    errors.add(sp + ": default must be >= min")
                if amax is not None and float(default) > float(amax):
                    errors.add(sp + ": default must be <= max")
            setting["min"] = float(amin) if amin is not None else None
            setting["max"] = float(amax) if amax is not None else None
        elif stype == "string":
            if not isinstance(default, str) or len(default) > MAX_STRING_LENGTH:
                errors.add(sp + ": default must be a string (max " + str(MAX_STRING_LENGTH) + " chars) for type 'string'")
                default = ""
            if amin is not None or amax is not None or values is not None:
                errors.add(sp + ": min/max/values are not valid for type 'string'")
        elif stype == "enum":
            if amin is not None or amax is not None:
                errors.add(sp + ": min/max are not valid for type 'enum'")
            if not isinstance(values, list) or not (1 <= len(values) <= 32):
                errors.add(sp + ": values is required for type 'enum' and must be a list of 1 to 32 strings")
                values = []
            clean_values: list[str] = []
            for j, v in enumerate(values):
                if not isinstance(v, str) or not ENUM_VALUE_RE.fullmatch(v) or len(v) > 48:
                    errors.add(sp + ".values[" + str(j) + "]: enum values must match [A-Za-z0-9_.-]+ (max 48 chars)")
                elif v in clean_values:
                    errors.add(sp + ".values[" + str(j) + "]: duplicate enum value '" + v + "'")
                else:
                    clean_values.append(v)
            if not isinstance(default, str) or default not in clean_values:
                errors.add(sp + ": default must be one of the enum values")
                default = clean_values[0] if clean_values else ""
            setting["values"] = clean_values
        setting["default"] = default
        settings.append(setting)
    if not settings:
        return None
    return {"settings": settings}


# ---------------------------------------------------------------------------
# AI companion
# ---------------------------------------------------------------------------

def _norm_ai_companion(raw: dict, prefix: str, errors: _Errors) -> dict[str, Any]:
    params: dict[str, Any] = dict(AI_COMPANION_DEFAULTS)

    def _text(key: str, max_len: int, forbid_whitespace: bool = False) -> None:
        if key not in raw:
            return
        value = raw[key]
        if not isinstance(value, str) or not value.strip() or len(value) > max_len:
            errors.add(prefix + ": " + key + " must be a non-empty string (max " + str(max_len) + " chars)")
            return
        if any(ord(ch) < 32 for ch in value):
            errors.add(prefix + ": " + key + " must not contain control characters")
            return
        if forbid_whitespace and any(ch.isspace() for ch in value):
            errors.add(prefix + ": " + key + " must not contain whitespace")
            return
        params[key] = value if forbid_whitespace else value.strip()

    _text("companion_name", 32)
    _text("model", 128)
    _text("trigger", 16, forbid_whitespace=True)
    if "api_url" in raw:
        url = raw["api_url"]
        if not isinstance(url, str) or len(url) > 2048 or not (
            url.startswith("https://") or url.startswith("http://")
        ) or any(ch.isspace() or ord(ch) < 32 for ch in url):
            errors.add(prefix + ": api_url must be a http:// or https:// URL without whitespace (max 2048 chars)")
        else:
            params["api_url"] = url

    for key, (lo, hi, _default) in AI_COMPANION_INT_SETTINGS.items():
        if key not in raw:
            continue
        value = raw[key]
        if not is_int(value):
            errors.add(prefix + ": " + key + " must be an integer")
            continue
        if value < lo or value > hi:
            errors.add(prefix + ": " + key + " must be between " + str(lo) + " and " + str(hi))
            continue
        params[key] = int(value)
    return params


# ---------------------------------------------------------------------------
# Entities
# ---------------------------------------------------------------------------

def _norm_entity(raw: dict, prefix: str, errors: _Errors, base_dir: Path | None, mod_id: str) -> dict[str, Any] | None:
    _check_unknown_keys(raw, FEATURE_KEYS_V2["entity"], prefix, errors, "entity feature")
    entity_name = raw.get("entity_name")
    if not is_resource_name(entity_name):
        errors.add(prefix + ": entity_name is required and must match [a-z0-9_]+")
        return None
    display_name = raw.get("display_name", title_case(entity_name))
    if not isinstance(display_name, str) or not display_name.strip() or len(display_name) > 128:
        errors.add(prefix + ": display_name must be a non-empty string (max 128 chars)")
        display_name = title_case(entity_name)
    category = raw.get("category", "monster")
    if category not in ENTITY_CATEGORIES:
        errors.add(prefix + ": category must be one of: " + ", ".join(ENTITY_CATEGORIES))
        category = "monster"
    width = raw.get("width", 0.6)
    if not _is_number_in_range(width, 0.1, 8.0):
        errors.add(prefix + ": width must be a number between 0.1 and 8.0")
        width = 0.6
    height = raw.get("height", 1.8)
    if not _is_number_in_range(height, 0.1, 8.0):
        errors.add(prefix + ": height must be a number between 0.1 and 8.0")
        height = 1.8
    health = raw.get("health", 20.0)
    if not _is_number_in_range(health, 1.0, 2048.0):
        errors.add(prefix + ": health must be a number between 1 and 2048")
        health = 20.0
    speed = raw.get("speed", 0.25)
    if not _is_number_in_range(speed, 0.01, 2.0):
        errors.add(prefix + ": speed must be a number between 0.01 and 2.0")
        speed = 0.25
    default_damage = 2.0 if category == "monster" else 0.0
    attack_damage = raw.get("attack_damage", default_damage)
    if not _is_number_in_range(attack_damage, 0.0, 2048.0):
        errors.add(prefix + ": attack_damage must be a number between 0 and 2048")
        attack_damage = default_damage
    follow_range = raw.get("follow_range", 16.0)
    if not _is_number_in_range(follow_range, 1.0, 128.0):
        errors.add(prefix + ": follow_range must be a number between 1 and 128")
        follow_range = 16.0
    armor = raw.get("armor", 0.0)
    if not _is_number_in_range(armor, 0.0, 30.0):
        errors.add(prefix + ": armor must be a number between 0 and 30")
        armor = 0.0
    spawn_egg = raw.get("spawn_egg", True)
    if not is_bool(spawn_egg):
        errors.add(prefix + ": spawn_egg must be a boolean")
        spawn_egg = True
    colors = raw.get("spawn_egg_colors", ["#b07cff", "#2d1a66"])
    clean_colors = ["#b07cff", "#2d1a66"]
    if not isinstance(colors, list) or len(colors) != 2:
        errors.add(prefix + ": spawn_egg_colors must be a list of exactly 2 hex colours")
    else:
        ok = True
        for i, colour in enumerate(colors):
            try:
                parse_hex_color(colour)
            except ValueError as exc:
                errors.add(prefix + ".spawn_egg_colors[" + str(i) + "]: " + str(exc))
                ok = False
        if ok:
            clean_colors = [str(c) for c in colors]
    ai = raw.get("ai", "hostile" if category == "monster" else "passive")
    if ai not in ENTITY_AI_MODES:
        errors.add(prefix + ": ai must be one of: " + ", ".join(ENTITY_AI_MODES))
        ai = "hostile" if category == "monster" else "passive"
    if category == "creature" and ai == "hostile":
        errors.add(prefix + ": category 'creature' cannot use ai 'hostile' (use category 'monster')")
        ai = "passive"
    raw_spawn = raw.get("natural_spawn", False)
    natural_spawn = {"enabled": False, "weight": 20, "min": 1, "max": 2, "biome": "overworld"}
    if isinstance(raw_spawn, bool):
        natural_spawn["enabled"] = raw_spawn
    elif isinstance(raw_spawn, dict):
        _check_unknown_keys(raw_spawn, {"enabled", "weight", "min", "max", "biome"}, prefix + ".natural_spawn", errors, "natural_spawn")
        enabled = raw_spawn.get("enabled", True)
        if not is_bool(enabled):
            errors.add(prefix + ".natural_spawn.enabled must be a boolean")
            enabled = False
        weight = raw_spawn.get("weight", 20)
        if not is_int(weight) or not (1 <= weight <= 100):
            errors.add(prefix + ".natural_spawn.weight must be an integer between 1 and 100")
            weight = 20
        smin = raw_spawn.get("min", 1)
        smax = raw_spawn.get("max", 2)
        if not is_int(smin) or not (1 <= smin <= 10):
            errors.add(prefix + ".natural_spawn.min must be an integer between 1 and 10")
            smin = 1
        if not is_int(smax) or not (1 <= smax <= 10):
            errors.add(prefix + ".natural_spawn.max must be an integer between 1 and 10")
            smax = 2
        if smin > smax:
            errors.add(prefix + ".natural_spawn.min must not be greater than max")
        biome = raw_spawn.get("biome", "overworld")
        if biome != "overworld":
            errors.add(prefix + ".natural_spawn.biome: only 'overworld' is supported")
            biome = "overworld"
        natural_spawn = {"enabled": enabled, "weight": weight, "min": smin, "max": smax, "biome": biome}
    else:
        errors.add(prefix + ": natural_spawn must be a boolean or an object")
    default_texture = {"style": "entity_humanoid", "palette": clean_colors}
    if "texture" in raw:
        texture = _norm_texture(raw.get("texture"), ENTITY_TEXTURE_STYLES, 64, "entity_humanoid", prefix, errors, base_dir)
        if texture.get("palette") is None and "style" in texture:
            texture["palette"] = clean_colors
    else:
        texture = default_texture
    persistent = raw.get("persistent", False)
    if not is_bool(persistent):
        errors.add(prefix + ": persistent must be a boolean")
        persistent = False
    config_refs: dict[str, Any] = {}
    for field in ("health_config", "speed_config", "attack_damage_config", "spawn_enabled_config"):
        value = raw.get(field)
        if value is not None and (not isinstance(value, str) or not SETTING_KEY_RE.fullmatch(value)):
            errors.add(prefix + "." + field + " must be a config setting key matching [a-z][a-z0-9_]*")
            value = None
        config_refs[field] = value
    interaction = _norm_interaction(raw.get("interaction"), prefix, errors)
    client_render = raw.get("client_render", True)
    if not is_bool(client_render):
        errors.add(prefix + ": client_render must be a boolean")
        client_render = True
    return {
        "entity_name": entity_name,
        "display_name": display_name,
        "category": category,
        "width": float(width),
        "height": float(height),
        "health": float(health),
        "speed": float(speed),
        "attack_damage": float(attack_damage),
        "follow_range": float(follow_range),
        "armor": float(armor),
        "spawn_egg": spawn_egg,
        "spawn_egg_id": entity_name + "_spawn_egg",
        "spawn_egg_colors": clean_colors,
        "ai": ai,
        "natural_spawn": natural_spawn,
        "texture": texture,
        "persistent": persistent,
        "health_config": config_refs["health_config"],
        "speed_config": config_refs["speed_config"],
        "attack_damage_config": config_refs["attack_damage_config"],
        "spawn_enabled_config": config_refs["spawn_enabled_config"],
        "interaction": interaction,
        "client_render": client_render,
    }


def _norm_creative_tab(raw: dict, prefix: str, errors: _Errors) -> dict[str, Any] | None:
    _check_unknown_keys(raw, FEATURE_KEYS_V2["creative_tab"], prefix, errors, "creative_tab feature")
    tab_name = raw.get("tab_name")
    if not is_resource_name(tab_name):
        errors.add(prefix + ": tab_name is required and must match [a-z0-9_]+")
        return None
    display_name = raw.get("display_name", title_case(tab_name))
    if not isinstance(display_name, str) or not display_name.strip() or len(display_name) > 128:
        errors.add(prefix + ": display_name must be a non-empty string (max 128 chars)")
        display_name = title_case(tab_name)
    icon = raw.get("icon")
    if icon is not None and (not is_valid_ref_syntax(icon) or (isinstance(icon, str) and icon.startswith("#"))):
        errors.add(prefix + ": icon must be an item reference (resource name or namespace:path)")
        icon = None
    items = raw.get("items", [])
    clean_items: list[str] = []
    if not isinstance(items, list):
        errors.add(prefix + ": items must be a list of item references")
    else:
        for i, item in enumerate(items):
            if not is_valid_ref_syntax(item) or (isinstance(item, str) and item.startswith("#")):
                errors.add(prefix + ".items[" + str(i) + "]: must be an item reference")
            elif item in clean_items:
                errors.add(prefix + ".items[" + str(i) + "]: duplicate item '" + item + "'")
            else:
                clean_items.append(item)
    return {"tab_name": tab_name, "display_name": display_name, "icon": icon, "items": clean_items}


def _norm_tag(raw: dict, prefix: str, errors: _Errors) -> dict[str, Any] | None:
    _check_unknown_keys(raw, FEATURE_KEYS_V2["tag"], prefix, errors, "tag feature")
    tag_name = raw.get("tag_name")
    if not is_tag_path(tag_name):
        errors.add(prefix + ": tag_name is required and must match [a-z0-9_]+(/[a-z0-9_]+)*")
        return None
    kind = raw.get("kind", "item")
    if kind not in ("item", "block"):
        errors.add(prefix + ": kind must be 'item' or 'block'")
        return None
    values = raw.get("values")
    if not isinstance(values, list) or not (1 <= len(values) <= 256):
        errors.add(prefix + ": values is required and must be a list of 1 to 256 references")
        return None
    clean: list[str] = []
    for i, value in enumerate(values):
        if isinstance(value, str) and value.startswith("#"):
            if not is_valid_tag_ref_syntax(value):
                errors.add(prefix + ".values[" + str(i) + "]: invalid tag reference")
            elif value in clean:
                errors.add(prefix + ".values[" + str(i) + "]: duplicate value '" + value + "'")
            else:
                clean.append(value)
        elif is_valid_ref_syntax(value) and not (isinstance(value, str) and value.startswith("#")):
            if value in clean:
                errors.add(prefix + ".values[" + str(i) + "]: duplicate value '" + value + "'")
            else:
                clean.append(value)
        else:
            errors.add(prefix + ".values[" + str(i) + "]: must be a reference or #tag")
    return {"tag_name": tag_name, "kind": kind, "values": clean}


def _norm_tool_set(
    raw: dict,
    prefix: str,
    errors: _Errors,
    mod_id: str,
    known_item_ids: set[str],
) -> tuple[list[tuple[str, dict[str, Any]]], dict[str, Any] | None]:
    _check_unknown_keys(raw, FEATURE_KEYS_V2["tool_set"], prefix, errors, "tool_set feature")
    material = raw.get("material_name")
    if not is_resource_name(material):
        errors.add(prefix + ": material_name is required and must match [a-z0-9_]+")
        return [], None
    tier = raw.get("tier", "iron")
    if tier not in TOOL_MATERIALS:
        errors.add(prefix + ": tier must be one of: " + ", ".join(TOOL_MATERIALS))
        tier = "iron"
    display_prefix = raw.get("display_prefix", title_case(material))
    if not isinstance(display_prefix, str) or not display_prefix.strip() or len(display_prefix) > 96:
        errors.add(prefix + ": display_prefix must be a non-empty string (max 96 chars)")
        display_prefix = title_case(material)
    palette = raw.get("palette")
    clean_palette = None
    if palette is not None:
        if not isinstance(palette, list) or not (1 <= len(palette) <= 6):
            errors.add(prefix + ": palette must be a list of 1 to 6 hex colours")
        else:
            clean_palette = []
            for i, colour in enumerate(palette):
                try:
                    parse_hex_color(colour)
                except ValueError as exc:
                    errors.add(prefix + ".palette[" + str(i) + "]: " + str(exc))
                else:
                    clean_palette.append(str(colour))
    recipes_enabled = raw.get("recipes", True)
    if not is_bool(recipes_enabled):
        errors.add(prefix + ": recipes must be a boolean")
        recipes_enabled = True
    recipe_material = raw.get("recipe_material")
    if recipe_material is not None:
        if not is_valid_ref_syntax(recipe_material) or (isinstance(recipe_material, str) and recipe_material.startswith("#")):
            errors.add(prefix + ": recipe_material must be an item reference")
            recipe_material = None
    elif recipes_enabled:
        for candidate in (
            material + "_ingot",
            material + "_shard",
            material + "_gem",
            material + "_crystal",
            material,
            material + "_block",
        ):
            if candidate in known_item_ids:
                recipe_material = candidate
                break
        if recipe_material is None:
            errors.add(
                prefix + ": recipes are enabled but no recipe_material was given and no matching mod item was found "
                "(tried " + ", ".join([material + "_ingot", material + "_shard", material + "_gem", material + "_crystal", material, material + "_block"]) + ")"
            )
    tab = _norm_creative_tab_value(raw["creative_tab"], prefix, errors) if "creative_tab" in raw else "tools_and_utilities"
    rarity = raw.get("rarity", "common")
    if rarity not in RARITIES:
        errors.add(prefix + ": rarity must be one of: " + ", ".join(RARITIES))
        rarity = "common"
    fire_resistant = raw.get("fire_resistant", False)
    if not is_bool(fire_resistant):
        errors.add(prefix + ": fire_resistant must be a boolean")
        fire_resistant = False

    expanded: list[tuple[str, dict[str, Any]]] = []
    for kind in TOOL_KINDS:
        item_id = material + "_" + kind
        default_damage, default_speed = TOOL_DEFAULTS[kind]
        texture: dict[str, Any] = {"style": kind, "palette": clean_palette}
        item = {
            "item_name": item_id,
            "display_name": display_prefix + " " + title_case(kind),
            "creative_tab": tab,
            "stack_size": 1,
            "durability": TOOL_DURABILITY[tier],
            "rarity": rarity,
            "fire_resistant": fire_resistant,
            "food": None,
            "tool": {
                "kind": kind,
                "material": tier,
                "attack_damage": default_damage,
                "attack_speed": default_speed,
            },
            "texture": texture,
        }
        expanded.append(("item", item))
    if recipes_enabled and recipe_material is not None:
        for kind in TOOL_KINDS:
            recipe = {
                "recipe_name": material + "_" + kind,
                "type": "shaped",
                "result": material + "_" + kind,
                "count": 1,
                "group": None,
                "category": "equipment",
                "pattern": list(TOOL_RECIPE_PATTERNS[kind]),
                "key": {"X": [recipe_material], "#": ["minecraft:stick"]},
                "ingredients": None,
                "ingredient": None,
                "cookingtime": None,
                "experience": None,
            }
            expanded.append(("recipe", recipe))
    return expanded, {"material_name": material, "tier": tier}


# ---------------------------------------------------------------------------
# Entry points
# ---------------------------------------------------------------------------

def _parse_top_level(spec: dict, errors: _Errors) -> dict[str, Any]:
    schema_version = spec.get("schema_version")
    if "schema_version" in spec:
        if not is_int(schema_version) or schema_version not in (1, 2):
            errors.add("schema_version: unsupported schema_version '" + str(schema_version) + "' (supported: 1, 2)")
            schema_version = 1
    else:
        v2_only_top = set(spec) & (TOP_LEVEL_KEYS_V2 - TOP_LEVEL_KEYS_V1)
        v2_only_feature = False
        raw_features = spec.get("features")
        if isinstance(raw_features, list):
            for feature in raw_features:
                if isinstance(feature, dict):
                    ftype = feature.get("name")
                    if ftype in FEATURE_KEYS_V2 and ftype in FEATURE_KEYS_V1:
                        if set(feature) - FEATURE_KEYS_V1[ftype]:
                            v2_only_feature = True
                    elif ftype in FEATURE_KEYS_V2 and ftype not in FEATURE_KEYS_V1:
                        v2_only_feature = True
        schema_version = 1
        if v2_only_top or v2_only_feature:
            errors.add('schema_version: schema_version 2 is required when using v2 fields (add "schema_version": 2)')

    allowed_top = TOP_LEVEL_KEYS_V2 if schema_version == 2 else TOP_LEVEL_KEYS_V1
    for key in sorted(set(spec) - allowed_top):
        if key in UNSUPPORTED_FEATURE_KEYS:
            errors.add("top-level: key '" + key + "' is not supported: " + UNSUPPORTED_FEATURE_KEYS[key])
        elif key in TOP_LEVEL_KEYS_V2:
            errors.add("top-level: key '" + key + "' requires schema_version 2")
        else:
            errors.add("Unknown top-level key: " + key)

    mod_id = spec.get("mod_id", "")
    if not isinstance(mod_id, str) or not mod_id:
        errors.add("mod_id is required and must be non-empty")
    elif not MOD_ID_RE.fullmatch(mod_id) or len(mod_id) > 64:
        errors.add("mod_id must match [a-z][a-z0-9_]* (max 64 chars)")
    elif mod_id in JAVA_KEYWORDS:
        errors.add("mod_id must not be a Java keyword")

    mc_version = spec.get("mc_version", "")
    if not isinstance(mc_version, str) or not mc_version:
        errors.add("mc_version is required")
    else:
        profile_path = Path(__file__).resolve().parent.parent.parent / "version_profiles" / (mc_version + ".json")
        if not profile_path.is_file():
            errors.add("Unsupported mc_version '" + mc_version + "' (no version profile)")

    version = spec.get("version", "1.0.0")
    if not isinstance(version, str) or not version or any(c.isspace() for c in version) or len(version) > 64:
        errors.add("version must be a non-empty string without whitespace (max 64 chars)")

    if "mod_name" in spec:
        if not isinstance(spec["mod_name"], str) or not spec["mod_name"].strip() or len(spec["mod_name"]) > 128:
            errors.add("mod_name must be a non-empty string (max 128 chars) when provided")
    if "description" in spec:
        if not isinstance(spec["description"], str) or not spec["description"].strip():
            errors.add("description must be a non-empty string when provided")
        elif len(spec["description"]) > 2000:
            errors.add("description must be at most 2000 characters")

    mg = spec.get("maven_group")
    pkg_alias = spec.get("package")
    if mg is not None and pkg_alias is not None and mg != pkg_alias:
        errors.add("Specify only one of 'maven_group' or 'package' (they differ)")
    if mg is None:
        mg = pkg_alias if pkg_alias is not None else "com.example"
    if not is_java_package(mg):
        errors.add("maven_group/package must be a dot-separated Java package name")

    ab = spec.get("archives_base_name", mod_id if isinstance(mod_id, str) else "")
    if not isinstance(ab, str) or not ARCHIVE_RE.fullmatch(ab):
        errors.add("archives_base_name must match [A-Za-z0-9_.-]+")

    license_value = spec.get("license", "MIT")
    if not isinstance(license_value, str) or not license_value.strip() or len(license_value) > 128:
        errors.add("license must be a non-empty string")

    contact = spec.get("contact", {})
    if not isinstance(contact, dict):
        errors.add("contact must be an object")
        contact = {}
    else:
        for k, v in contact.items():
            if not isinstance(k, str) or not k:
                errors.add("contact keys must be non-empty strings")
            elif isinstance(v, list):
                if not all(isinstance(x, str) for x in v):
                    errors.add("contact." + str(k) + " list values must be strings")
            elif not isinstance(v, str):
                errors.add("contact." + str(k) + " must be a string or list of strings")

    authors = spec.get("authors", [])
    clean_authors: list[dict[str, Any]] = []
    if not isinstance(authors, list):
        errors.add("authors must be a list")
    else:
        for i, author in enumerate(authors):
            if isinstance(author, str):
                if not author.strip():
                    errors.add("authors[" + str(i) + "] must not be empty")
                else:
                    clean_authors.append({"name": author})
            elif isinstance(author, dict):
                if not isinstance(author.get("name"), str) or not author["name"].strip():
                    errors.add("authors[" + str(i) + "] object requires a non-empty 'name'")
                else:
                    clean_authors.append(dict(author))
            else:
                errors.add("authors[" + str(i) + "] must be a string or an object")

    dependencies: list[dict[str, Any]] = []
    if "dependencies" in spec:
        raw_deps = spec["dependencies"]
        if not isinstance(raw_deps, list):
            errors.add("dependencies must be a list")
        else:
            for i, dep in enumerate(raw_deps):
                dp = "dependencies[" + str(i) + "]"
                if not isinstance(dep, dict):
                    errors.add(dp + " must be an object")
                    continue
                _check_unknown_keys(dep, {"group", "name", "version", "scope"}, dp, errors, "dependency")
                group = dep.get("group")
                name = dep.get("name")
                dversion = dep.get("version")
                scope = dep.get("scope", "implementation")
                ok = True
                for label, value, regex in (("group", group, COORD_RE), ("name", name, COORD_RE), ("version", dversion, VERSION_RE)):
                    if not isinstance(value, str) or not regex.fullmatch(value):
                        errors.add(dp + ": " + label + " must match a valid Maven coordinate segment")
                        ok = False
                if scope not in DEPENDENCY_SCOPES:
                    errors.add(dp + ": scope must be one of: " + ", ".join(DEPENDENCY_SCOPES))
                    ok = False
                if ok:
                    key = group + ":" + name + ":" + dversion
                    if key not in VERIFIED_EXTERNAL_DEPENDENCIES:
                        errors.add(
                            dp + ": external dependency '" + key + "' is not in the verified dependency allowlist for "
                            + str(mc_version) + "; external dependencies are rejected"
                        )
                    else:
                        dependencies.append({"group": group, "name": name, "version": dversion, "scope": scope})

    verification = {"server": True, "gametest": True, "timeout_seconds": 180}
    if "verification" in spec:
        rv = spec["verification"]
        if not isinstance(rv, dict):
            errors.add("verification must be an object")
        else:
            _check_unknown_keys(rv, {"server", "gametest", "timeout_seconds"}, "verification", errors, "verification")
            for field in ("server", "gametest"):
                if field in rv:
                    if not is_bool(rv[field]):
                        errors.add("verification." + field + " must be a boolean")
                    else:
                        verification[field] = rv[field]
            if "timeout_seconds" in rv:
                t = rv["timeout_seconds"]
                if not is_int(t) or not (30 <= t <= 900):
                    errors.add("verification.timeout_seconds must be an integer between 30 and 900")
                else:
                    verification["timeout_seconds"] = t

    return {
        "schema_version": schema_version,
        "mod_id": mod_id,
        "mod_name": spec.get("mod_name", mod_id.replace("_", " ").title() if isinstance(mod_id, str) and mod_id else ""),
        "version": version,
        "mc_version": mc_version,
        "description": spec.get("description", (spec.get("mod_name") or (mod_id.replace("_", " ").title() if isinstance(mod_id, str) else "")) + " for Minecraft " + str(mc_version)),
        "authors": clean_authors,
        "contact": contact,
        "license": license_value,
        "maven_group": mg,
        "archives_base_name": ab,
        "dependencies": dependencies,
        "verification": verification,
    }


def _validate_v1_feature_keys(ftype: str, raw: dict, prefix: str, errors: _Errors) -> None:
    allowed = FEATURE_KEYS_V1.get(ftype, set())
    for key in sorted(set(raw) - allowed):
        if key in UNSUPPORTED_FEATURE_KEYS:
            errors.add(prefix + ": key '" + key + "' is not supported: " + UNSUPPORTED_FEATURE_KEYS[key])
        elif key in FEATURE_KEYS_V2.get(ftype, set()):
            errors.add(prefix + ": key '" + key + "' requires schema_version 2")
        else:
            errors.add(prefix + ": unknown key(s) for '" + ftype + "': " + key)


def parse_spec(spec: Any, base_dir: Path | str | None = None) -> ModIR:
    """Validate and normalise a spec (v1 or v2) into a ModIR."""
    errors = _Errors()
    if not isinstance(spec, dict):
        raise SpecValidationError(["spec must be a JSON object"])
    base = Path(base_dir) if base_dir is not None else None
    top = _parse_top_level(spec, errors)
    legacy = top["schema_version"] == 1
    mod_id = top["mod_id"] if isinstance(top["mod_id"], str) else ""

    raw_features = spec.get("features", [])
    if not isinstance(raw_features, list):
        errors.add("features must be a list")
        raw_features = []
    if len(raw_features) > MAX_FEATURES:
        errors.add("features: at most " + str(MAX_FEATURES) + " features are supported")
        raw_features = raw_features[:MAX_FEATURES]

    # Pass 1: discover item/block ids for legacy recipe defaults and tool_set.
    known_item_ids: set[str] = set()
    for raw in raw_features:
        if not isinstance(raw, dict):
            continue
        ftype = raw.get("name")
        if ftype == "item":
            name = raw.get("item_name", mod_id if legacy else None)
            if is_resource_name(name):
                known_item_ids.add(name)
        elif ftype == "block":
            name = raw.get("block_name", mod_id if legacy else None)
            if is_resource_name(name):
                known_item_ids.add(name)
    default_result = ""
    for raw in raw_features:
        if isinstance(raw, dict) and raw.get("name") == "item":
            cand = raw.get("item_name", mod_id if legacy else None)
            if is_resource_name(cand):
                default_result = cand
                break
    if not default_result:
        for raw in raw_features:
            if isinstance(raw, dict) and raw.get("name") == "block":
                cand = raw.get("block_name", mod_id if legacy else None)
                if is_resource_name(cand):
                    default_result = cand
                    break
    if not default_result:
        default_result = mod_id

    pending: list[tuple[int, str, dict[str, Any], str | None]] = []
    migration_notes: list[str] = []
    if legacy:
        migration_notes.append("Migrated from schema v1 (legacy spec without schema_version 2).")
    seen_ai_companion = False

    for i, raw in enumerate(raw_features):
        prefix = "features[" + str(i) + "]"
        if not isinstance(raw, dict):
            errors.add(prefix + " must be an object")
            continue
        ftype = raw.get("name", "")
        if ftype in UNSUPPORTED_FEATURES:
            errors.add(prefix + ": feature '" + str(ftype) + "' is not supported: " + UNSUPPORTED_FEATURES[ftype])
            continue
        if ftype not in SUPPORTED_FEATURES:
            if legacy:
                errors.add(prefix + ": unsupported feature name '" + str(ftype) + "' (supported: " + ", ".join(sorted(FEATURE_KEYS_V1)) + ")")
            else:
                errors.add(prefix + ": unsupported feature name '" + str(ftype) + "' (supported: " + ", ".join(SUPPORTED_FEATURES) + ")")
            continue

        if legacy and ftype not in FEATURE_KEYS_V1:
            errors.add(prefix + ": feature '" + ftype + "' requires schema_version 2")
            continue

        if ftype == "ai_companion":
            if seen_ai_companion:
                errors.add(prefix + ": at most one 'ai_companion' feature is supported per mod")
                continue
            seen_ai_companion = True
            if "api_key" in raw:
                errors.add(prefix + ": api_key must not be stored in the spec; configure it at runtime in config/"
                           + str(mod_id) + ".properties or with /ai config set api_key <key>")
                raw = {k: v for k, v in raw.items() if k != "api_key"}

        if legacy:
            _validate_v1_feature_keys(ftype, raw, prefix, errors)
        else:
            _check_unknown_keys(raw, FEATURE_KEYS_V2[ftype], prefix, errors, "'" + ftype + "'")

        client_flag = raw.get("client", False)
        if not is_bool(client_flag):
            errors.add(prefix + ": client must be a boolean")
        elif client_flag:
            errors.add(prefix + ": client-only features are not supported by this flag "
                               "(entity client rendering is generated automatically; set entity.client_render instead)")

        class_name = raw.get("class_name")
        if legacy:
            if not is_java_identifier(class_name):
                errors.add(prefix + ": class_name is required and must be a valid Java class name")
                class_name = None
            elif class_name in JAVA_KEYWORDS:
                errors.add(prefix + ": class_name must not be a Java keyword")
                class_name = None
        else:
            if class_name is not None:
                if not is_java_identifier(class_name):
                    errors.add(prefix + ": class_name must be a valid Java class name when provided")
                    class_name = None
                elif class_name in JAVA_KEYWORDS:
                    errors.add(prefix + ": class_name must not be a Java keyword")
                    class_name = None

        params: dict[str, Any] | None = None
        if ftype == "item":
            if legacy:
                item_name = raw.get("item_name", mod_id)
                params = _norm_item_v1(raw, prefix, errors, base, mod_id, item_name)
            else:
                params = _norm_item(raw, prefix, errors, base, mod_id)
        elif ftype == "block":
            if legacy:
                block_name = raw.get("block_name", mod_id)
                params = _norm_block_v1(raw, prefix, errors, base, mod_id, block_name)
            else:
                params = _norm_block(raw, prefix, errors, base, mod_id)
        elif ftype == "recipe":
            if legacy:
                recipe_name = raw.get("recipe_name", mod_id)
                if not is_resource_name(recipe_name):
                    errors.add(prefix + ": recipe_name must match [a-z0-9_]+")
                else:
                    raw2 = dict(raw)
                    raw2["recipe_name"] = recipe_name
                    params = _norm_recipe(raw2, prefix, errors, True, default_result)
            else:
                params = _norm_recipe(raw, prefix, errors, False, default_result)
        elif ftype == "command":
            if legacy:
                command_name = raw.get("command_name", mod_id)
                if not is_resource_name(command_name):
                    errors.add(prefix + ": command_name must match [a-z0-9_]+")
                else:
                    params = {
                        "command_name": command_name,
                        "permission": "none",
                        "arguments": [],
                        "actions": [{"type": "message", "text": top["mod_name"] + " command executed!"}],
                        "subcommands": [],
                    }
            else:
                params = _norm_command(raw, prefix, errors)
        elif ftype == "config":
            if legacy:
                params = _norm_config_v1(prefix, errors, mod_id)
            else:
                params = _norm_config(raw, prefix, errors, mod_id)
        elif ftype == "entity":
            if legacy:
                entity_name = raw.get("entity_name", mod_id)
                params = _norm_entity_v1(prefix, errors, base, mod_id, entity_name)
            else:
                params = _norm_entity(raw, prefix, errors, base, mod_id)
        elif ftype == "creative_tab":
            params = _norm_creative_tab(raw, prefix, errors)
        elif ftype == "tag":
            params = _norm_tag(raw, prefix, errors)
        elif ftype == "tool_set":
            expanded, info = _norm_tool_set(raw, prefix, errors, mod_id, known_item_ids)
            for kind, item_params in expanded:
                if kind == "item":
                    pending.append((i, "item", item_params, class_name))
                else:
                    pending.append((i, "recipe", item_params, None))
            continue
        elif ftype == "ai_companion":
            params = _norm_ai_companion(raw, prefix, errors)

        if params is not None:
            pending.append((i, ftype, params, class_name))

    if errors.items:
        raise SpecValidationError(errors.items)

    # Build FeatureIR list in source order (tool_set expanded in place).
    features: list[FeatureIR] = []
    for raw_index, ftype, params, class_name in pending:
        origin = None
        if not legacy:
            raw = raw_features[raw_index] if raw_index < len(raw_features) else {}
            if isinstance(raw, dict) and raw.get("name") == "tool_set":
                origin = "tool_set:" + str(raw.get("material_name", ""))
        features.append(FeatureIR(type=ftype, class_name=class_name, id="", params=params, index=raw_index, origin=origin))

    ir = ModIR(
        schema_version=SCHEMA_VERSION,
        source_schema_version=top["schema_version"],
        mod_id=top["mod_id"] if isinstance(top["mod_id"], str) else "",
        mod_name=top["mod_name"],
        version=top["version"],
        mc_version=top["mc_version"],
        description=top["description"],
        authors=top["authors"],
        contact=top["contact"],
        license=top["license"],
        maven_group=top["maven_group"],
        archives_base_name=top["archives_base_name"],
        features=features,
        dependencies=top["dependencies"],
        verification=top["verification"],
        migration_notes=migration_notes,
        base_dir=base,
        raw_spec=dict(spec),
    )

    # Resolve ids, defaults for class names, duplicates and references.
    from .references import finalize_ir

    finalize_ir(ir, legacy=legacy, mod_id=mod_id)
    return ir


def _norm_item_v1(raw: dict, prefix: str, errors: _Errors, base: Path | None, mod_id: str, item_name: str) -> dict[str, Any] | None:
    if not is_resource_name(item_name):
        errors.add(prefix + ": item_name must match [a-z0-9_]+")
        return None
    return {
        "item_name": item_name,
        "display_name": title_case(item_name),
        "creative_tab": "ingredients",
        "stack_size": 64,
        "durability": 0,
        "rarity": "common",
        "fire_resistant": False,
        "food": None,
        "tool": None,
        "texture": {"style": "gem", "palette": None},
    }


def _norm_block_v1(raw: dict, prefix: str, errors: _Errors, base: Path | None, mod_id: str, block_name: str) -> dict[str, Any] | None:
    if not is_resource_name(block_name):
        errors.add(prefix + ": block_name must match [a-z0-9_]+")
        return None
    return {
        "block_name": block_name,
        "display_name": title_case(block_name),
        "hardness": 1.5,
        "resistance": 6.0,
        "sound": "stone",
        "light_level": 0,
        "no_collision": False,
        "no_occlusion": False,
        "requires_correct_tool": False,
        "tool": None,
        "tool_level": None,
        "map_color": None,
        "drops": {"mode": "self", "entries": []},
        "creative_tab": "building_blocks",
        "interaction": None,
        "texture": {"style": "block", "palette": None},
    }


def _norm_config_v1(prefix: str, errors: _Errors, mod_id: str) -> dict[str, Any]:
    return {
        "settings": [
            {
                "key": "enabled",
                "type": "bool",
                "default": True,
                "description": mod_id + " configuration",
                "min": None,
                "max": None,
                "values": None,
            }
        ]
    }


def _norm_entity_v1(prefix: str, errors: _Errors, base: Path | None, mod_id: str, entity_name: str) -> dict[str, Any] | None:
    if not is_resource_name(entity_name):
        errors.add(prefix + ": entity_name must match [a-z0-9_]+")
        return None
    return {
        "entity_name": entity_name,
        "display_name": title_case(entity_name),
        "category": "monster",
        "width": 0.6,
        "height": 1.8,
        "health": 20.0,
        "speed": 0.25,
        "attack_damage": 2.0,
        "follow_range": 16.0,
        "armor": 0.0,
        "spawn_egg": True,
        "spawn_egg_id": entity_name + "_spawn_egg",
        "spawn_egg_colors": ["#b07cff", "#2d1a66"],
        "ai": "hostile",
        "natural_spawn": {"enabled": False, "weight": 20, "min": 1, "max": 2, "biome": "overworld"},
        "texture": {"style": "entity_humanoid", "palette": ["#b07cff", "#2d1a66"]},
        "persistent": False,
        "health_config": None,
        "speed_config": None,
        "attack_damage_config": None,
        "spawn_enabled_config": None,
        "interaction": None,
        "client_render": True,
    }


def validate_mod_spec(spec: Any) -> list[str]:
    """Return a list of validation errors (empty when the spec is valid)."""
    try:
        parse_spec(spec)
    except SpecValidationError as exc:
        return exc.errors
    return []


def load_spec_file(path: Path | str) -> Any:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)
