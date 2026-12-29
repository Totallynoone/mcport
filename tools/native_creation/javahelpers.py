"""Shared helpers for emitting Java source code from the IR."""

from __future__ import annotations

import re
from typing import Any

from .constants import MOB_EFFECTS, PERMISSIONS
from .ir import ModIR
from .schema import PLACEHOLDER_RE
from .util import java_float, java_string, pascal_case, split_resource_id


def pkg_dir(pkg: str) -> str:
    return "src/main/java/" + pkg.replace(".", "/")


def mod_pascal(ir: ModIR) -> str:
    return pascal_case(ir.mod_id)


def actions_class(ir: ModIR) -> str:
    return mod_pascal(ir) + "Actions"


def sanitize_ident(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", value)
    if not cleaned or cleaned[0].isdigit():
        cleaned = "_" + cleaned
    return cleaned.lower()


def _handler_import(ir: ModIR, handler: str) -> str:
    return handler


def java_item_expr(ir: ModIR, ref: str) -> str:
    """Java expression of type Item for a resolved ``namespace:path`` item/block-item ref."""
    ns, path = split_resource_id(ref, ir.mod_id)
    if ns == ir.mod_id:
        provider = ir.item_provider(path)
        if provider is None:
            raise ValueError("no mod item or block for resolved reference " + ref)
        handler, field = provider
        return handler + "." + field
    if ns == "minecraft":
        return "BuiltInRegistries.ITEM.getValue(Identifier.fromNamespaceAndPath(\"minecraft\", " + java_string(path) + "))"
    raise ValueError("unsupported item namespace in " + ref)


def java_entity_expr(ir: ModIR, ref: str) -> str:
    ns, path = split_resource_id(ref, ir.mod_id)
    provider = ir.entity_handler(path) if ns == ir.mod_id else None
    if provider is None:
        raise ValueError("no mod entity for resolved reference " + ref)
    handler, field = provider
    return handler + "." + field


def java_entity_impl(ir: ModIR, entity_name: str) -> str:
    for feature in ir.entities():
        if feature.params["entity_name"] == entity_name:
            return (feature.class_name or "") + "Entity"
    raise ValueError("no entity " + entity_name)


def java_effect_expr(effect_key: str) -> str:
    return "MobEffects." + MOB_EFFECTS[effect_key]


def java_tool_material(material: str) -> str:
    return "ToolMaterial." + material.upper()


def java_rarity(rarity: str) -> str:
    return "Rarity." + rarity.upper()


def java_sound_type(sound: str) -> str:
    from .constants import SOUND_TYPE_NAMES
    return "SoundType." + SOUND_TYPE_NAMES[sound]


def java_map_color(map_color: str) -> str:
    from .constants import MAP_COLOR_NAMES
    return "MapColor." + MAP_COLOR_NAMES[map_color]


def java_permission_requires(permission: str) -> str | None:
    if permission == "none":
        return None
    return "source -> source.permissions().hasPermission(Permissions." + PERMISSIONS[permission] + ")"


def placeholder_expr(text: str, scope: dict[str, dict[str, str]]) -> str:
    """Build a Java String expression substituting ``{arg}`` placeholders."""
    parts: list[str] = []
    pos = 0
    for match in PLACEHOLDER_RE.finditer(text):
        if match.start() > pos:
            parts.append(java_string(text[pos:match.start()]))
        name = match.group(1)
        arg = scope[name]
        var = arg["var"]
        atype = arg["type"]
        if atype in ("string", "integer", "bool"):
            parts.append("String.valueOf(" + var + ")")
        else:
            parts.append("(" + var + " != null ? " + var + ".getName().getString() : \"\")")
        pos = match.end()
    if pos < len(text):
        parts.append(java_string(text[pos:]))
    if not parts:
        return '""'
    return " + ".join(parts)


def _target_expr(target: str, scope: dict[str, dict[str, str]]) -> str:
    if target == "self":
        return "source.getPlayer()"
    arg = scope[target]
    if arg["type"] == "player":
        return arg["var"]
    return "(" + arg["var"] + " instanceof LivingEntity living ? living : null)"


def config_value_raw(setting: dict[str, Any], value: Any) -> str:
    stype = setting["type"]
    if stype == "bool":
        return "true" if value else "false"
    if stype == "int":
        return str(int(value))
    if stype == "float":
        return repr(float(value))
    return str(value)


def emit_actions(
    actions: list[dict[str, Any]],
    ir: ModIR,
    source_expr: str,
    scope: dict[str, dict[str, str]],
    indent: str,
) -> list[str]:
    """Emit Java statements executing a list of DSL actions."""
    helper = actions_class(ir)
    lines: list[str] = []
    config = ir.config_feature()
    for action in actions:
        atype = action["type"]
        if atype == "message":
            expr = placeholder_expr(action["text"], scope)
            lines.append(indent + helper + ".message(" + source_expr + ", " + expr + ");")
        elif atype == "give_item":
            item_expr = java_item_expr(ir, action["item_id"])
            lines.append(indent + helper + ".giveItem(" + source_expr + ", " + item_expr + ", " + str(action["count"]) + ");")
        elif atype == "effect":
            effect_expr = java_effect_expr(action["effect"])
            target = _target_expr(action["target"], scope)
            lines.append(
                indent + helper + ".applyEffect(" + source_expr + ", " + target + ", " + effect_expr + ", "
                + str(action["duration"]) + ", " + str(action["amplifier"]) + ");"
            )
        elif atype == "heal":
            target = _target_expr(action["target"], scope)
            lines.append(indent + helper + ".heal(" + source_expr + ", " + target + ", " + java_float(action["amount"]) + ");")
        elif atype == "spawn_entity":
            entity_expr = java_entity_expr(ir, action["entity_id"])
            lines.append(indent + helper + ".spawnEntity(" + source_expr + ", " + entity_expr + ");")
        elif atype == "config_reload":
            lines.append(indent + helper + ".configReload(" + source_expr + ");")
        elif atype == "config_set":
            assert config is not None
            setting = ir.config_setting(action["key"])
            assert setting is not None
            raw = config_value_raw(setting, action["value"])
            lines.append(
                indent + helper + ".configSet(" + source_expr + ", " + java_string(action["key"]) + ", " + java_string(raw) + ");"
            )
        else:
            raise ValueError("unsupported action type " + atype)
    return lines


def has_actions(ir: ModIR) -> bool:
    for feature in ir.commands():
        def walk(node: dict[str, Any]) -> bool:
            if node.get("actions"):
                return True
            return any(walk(sub) for sub in node.get("subcommands", []))
        if walk(feature.params):
            return True
    for feature in ir.blocks() + ir.entities():
        if feature.params.get("interaction") is not None:
            return True
    for feature in ir.events():
        if feature.params.get("actions"):
            return True
    return False


def flatten_actions_for_feature(feature_params: dict[str, Any]) -> list[dict[str, Any]]:
    """Collect interaction actions from a block/entity feature."""
    interaction = feature_params.get("interaction")
    if not interaction:
        return []
    return list(interaction.get("actions", []))
