"""Reference resolution, duplicate checks and class-name assignment for the IR."""

from __future__ import annotations

import re
from typing import Any

from .constants import (
    JAVA_KEYWORDS,
    MODIFIABLE_VANILLA_TABS,
    UNSUPPORTED_FEATURES,
)
from .ir import FeatureIR, ModIR
from .schema import PLACEHOLDER_RE, SpecValidationError
from .util import (
    is_bool,
    is_int,
    is_java_identifier,
    is_number,
    is_valid_ref_syntax,
    is_valid_tag_ref_syntax,
    pascal_case,
    vanilla_block_ids,
    vanilla_item_ids,
    vanilla_tags,
)


def _split_ref(ref: str) -> tuple[str | None, str]:
    if ":" in ref:
        ns, path = ref.split(":", 1)
        return ns, path
    return None, ref


def _canonical(ref: str, ns: str) -> str:
    return ns + ":" + ref


def finalize_ir(ir: ModIR, *, legacy: bool, mod_id: str) -> None:
    errors: list[str] = []

    def add(msg: str) -> None:
        errors.append(msg)

    # ------------------------------------------------------------ feature ids
    for feature in ir.features:
        p = feature.params
        if feature.type == "item":
            feature.id = p["item_name"]
        elif feature.type == "block":
            feature.id = p["block_name"]
        elif feature.type == "recipe":
            feature.id = p["recipe_name"]
        elif feature.type == "command":
            feature.id = p["command_name"]
        elif feature.type == "config":
            feature.id = "config"
        elif feature.type == "entity":
            feature.id = p["entity_name"]
        elif feature.type == "creative_tab":
            feature.id = p["tab_name"]
        elif feature.type == "tag":
            feature.id = p["tag_name"]
        elif feature.type == "ai_companion":
            feature.id = "companion"

    # ------------------------------------------------------- duplicate ids
    mod_items: set[str] = set()
    mod_blocks: set[str] = set()
    mod_entities: set[str] = set()
    mod_tabs: set[str] = set()
    mod_commands: set[str] = set()
    mod_recipes: set[str] = set()
    mod_tags: set[tuple[str, str]] = set()

    for feature in ir.features:
        prefix = "features[" + str(feature.index) + "]"
        p = feature.params
        if feature.type == "item":
            if p["item_name"] in mod_items:
                add(prefix + ": duplicate item id '" + p["item_name"] + "'")
            mod_items.add(p["item_name"])
        elif feature.type == "block":
            if p["block_name"] in mod_blocks:
                add(prefix + ": duplicate block id '" + p["block_name"] + "'")
            if p["block_name"] in mod_items:
                add(prefix + ": item id '" + p["block_name"] + "' already used by an item feature")
            mod_blocks.add(p["block_name"])
            mod_items.add(p["block_name"])
        elif feature.type == "entity":
            if p["entity_name"] in mod_entities:
                add(prefix + ": duplicate entity id '" + p["entity_name"] + "'")
            mod_entities.add(p["entity_name"])
        elif feature.type == "creative_tab":
            if p["tab_name"] in mod_tabs:
                add(prefix + ": duplicate creative_tab id '" + p["tab_name"] + "'")
            mod_tabs.add(p["tab_name"])
        elif feature.type == "command":
            if p["command_name"] in mod_commands:
                add(prefix + ": duplicate command name '" + p["command_name"] + "'")
            if p["command_name"] == "ai" and ir.has_ai_companion():
                add(prefix + ": command name 'ai' collides with the ai_companion /ai command")
            mod_commands.add(p["command_name"])
        elif feature.type == "recipe":
            if p["recipe_name"] in mod_recipes:
                add(prefix + ": duplicate recipe name '" + p["recipe_name"] + "'")
            mod_recipes.add(p["recipe_name"])
        elif feature.type == "tag":
            key = (p["kind"], p["tag_name"])
            if key in mod_tags:
                add(prefix + ": duplicate " + p["kind"] + " tag '" + p["tag_name"] + "'")
            mod_tags.add(key)
        elif feature.type == "config":
            pass
        elif feature.type == "ai_companion":
            if "companion" in mod_entities:
                add(prefix + ": ai_companion companion entity id 'companion' collides with another entity id")
            mod_entities.add("companion")

    # Spawn egg item ids share the item registry namespace.
    for feature in ir.features:
        if feature.type == "entity" and feature.params["spawn_egg"]:
            prefix = "features[" + str(feature.index) + "]"
            egg_id = feature.params["spawn_egg_id"]
            if egg_id in mod_items or egg_id in mod_blocks:
                add(prefix + ": spawn egg item id '" + egg_id + "' collides with another item or block id")
            mod_items.add(egg_id)

    configs = ir.configs()
    if len(configs) > 1:
        for extra in configs[1:]:
            add("features[" + str(extra.index) + "]: at most one config feature is supported per mod")
    settings: dict[str, dict[str, Any]] = {}
    if configs:
        for setting in configs[0].params["settings"]:
            settings[setting["key"]] = setting

    # ------------------------------------------------- class names / collisions
    for feature in ir.features:
        if feature.class_name is None and feature.type not in ("recipe", "tag"):
            p = feature.params
            if feature.type == "item":
                feature.class_name = pascal_case(p["item_name"]) + "Item"
            elif feature.type == "block":
                feature.class_name = pascal_case(p["block_name"]) + "Block"
            elif feature.type == "command":
                feature.class_name = pascal_case(p["command_name"]) + "Command"
            elif feature.type == "config":
                feature.class_name = pascal_case(mod_id) + "Config"
            elif feature.type == "entity":
                feature.class_name = pascal_case(p["entity_name"]) + "EntityHandler"
            elif feature.type == "creative_tab":
                feature.class_name = pascal_case(p["tab_name"]) + "Tab"
            elif feature.type == "ai_companion":
                feature.class_name = "AiCompanion"

    reserved = {
        ir.initializer_class: "mod initializer",
        ir.client_initializer_class: "client initializer",
        ir.gametest_class: "GameTest class",
        pascal_case(mod_id) + "Actions": "action helper class",
    }
    seen_classes: dict[str, str] = dict(reserved)
    for feature in ir.features:
        prefix = "features[" + str(feature.index) + "]"
        if feature.class_name is not None:
            if not is_java_identifier(feature.class_name) or feature.class_name in JAVA_KEYWORDS:
                add(prefix + ": class_name '" + str(feature.class_name) + "' is not a valid Java class name")
                feature.class_name = None
                continue
            if feature.class_name in seen_classes:
                add(prefix + ": duplicate class_name '" + feature.class_name + "'")
            else:
                seen_classes[feature.class_name] = feature.type + " handler"
            if feature.type == "entity":
                impl_name = feature.class_name + "Entity"
                if impl_name in seen_classes:
                    add(prefix + ": generated entity class '" + impl_name + "' collides with another class")
                else:
                    seen_classes[impl_name] = "entity implementation"
            if feature.type == "ai_companion":
                for suffix in ("Config", "ApiClient", "Task", "Entity", "Tools", "Manager", "Command", "Registry", "Events"):
                    generated = feature.class_name + suffix
                    if generated in seen_classes:
                        add(prefix + ": ai_companion class prefix '" + feature.class_name
                            + "' makes generated class '" + generated + "' collide with another class")
                    else:
                        seen_classes[generated] = "ai_companion generated class"

    # ------------------------------------------------------ reference helpers
    vanilla_items = vanilla_item_ids()
    vanilla_blocks = vanilla_block_ids()
    vtags = vanilla_tags()

    def resolve_item(ref: Any, prefix: str, field: str) -> str | None:
        if not is_valid_ref_syntax(ref) or (isinstance(ref, str) and ref.startswith("#")):
            add(prefix + ": " + field + " must be a resource name or namespace:path")
            return None
        ns, path = _split_ref(ref)
        if ns is None or ns == mod_id:
            if path in mod_items:
                return _canonical(path, mod_id)
            add(prefix + ": " + field + " references unknown item '" + ref + "'")
            return None
        if ns == "minecraft":
            if path in vanilla_items:
                return "minecraft:" + path
            add(prefix + ": " + field + " references unknown vanilla item '" + ref + "'")
            return None
        add(prefix + ": " + field + " uses unknown namespace '" + ns + "' (only '" + mod_id + "' and 'minecraft' are supported)")
        return None

    def resolve_block(ref: Any, prefix: str, field: str) -> str | None:
        if not is_valid_ref_syntax(ref) or (isinstance(ref, str) and ref.startswith("#")):
            add(prefix + ": " + field + " must be a resource name or namespace:path")
            return None
        ns, path = _split_ref(ref)
        if ns is None or ns == mod_id:
            if path in mod_blocks:
                return _canonical(path, mod_id)
            add(prefix + ": " + field + " references unknown block '" + ref + "'")
            return None
        if ns == "minecraft":
            if path in vanilla_blocks:
                return "minecraft:" + path
            add(prefix + ": " + field + " references unknown vanilla block '" + ref + "'")
            return None
        add(prefix + ": " + field + " uses unknown namespace '" + ns + "' (only '" + mod_id + "' and 'minecraft' are supported)")
        return None

    def resolve_entity(ref: Any, prefix: str, field: str) -> str | None:
        if not is_valid_ref_syntax(ref) or (isinstance(ref, str) and ref.startswith("#")):
            add(prefix + ": " + field + " must be a resource name or namespace:path")
            return None
        ns, path = _split_ref(ref)
        if ns is not None and ns != mod_id:
            add(prefix + ": " + field + " only supports entities defined in this mod (got '" + str(ref) + "')")
            return None
        if path in mod_entities:
            return _canonical(path, mod_id)
        add(prefix + ": " + field + " references unknown mod entity '" + str(ref) + "'")
        return None

    def resolve_tag_ref(ref: str, kind: str, prefix: str, field: str, self_tag: str | None = None) -> str | None:
        assert ref.startswith("#")
        body = ref[1:]
        if not is_valid_ref_syntax(body):
            add(prefix + ": " + field + " has invalid tag reference '" + ref + "'")
            return None
        ns, path = _split_ref(body)
        if ns is None or ns == mod_id:
            if self_tag is not None and kind == "item" and path == self_tag:
                add(prefix + ": " + field + " tag cannot include itself")
                return None
            if self_tag is not None and kind == "block" and path == self_tag:
                add(prefix + ": " + field + " tag cannot include itself")
                return None
            if (kind, path) in mod_tags:
                return "#" + _canonical(path, mod_id)
            add(prefix + ": " + field + " references unknown mod " + kind + " tag '" + ref + "'")
            return None
        if ns == "minecraft":
            if path in vtags.get(kind, frozenset()):
                return "#minecraft:" + path
            add(prefix + ": " + field + " references unknown vanilla " + kind + " tag '" + ref + "'")
            return None
        add(prefix + ": " + field + " uses unknown namespace '" + ns + "' in tag reference")
        return None

    def resolve_ingredient_entry(refs: list[str], prefix: str, field: str) -> list[str] | None:
        out: list[str] = []
        ok = True
        for i, ref in enumerate(refs):
            fp = field + ("" if len(refs) == 1 else "[" + str(i) + "]")
            if ref.startswith("#"):
                resolved = resolve_tag_ref(ref, "item", prefix, fp)
            else:
                resolved = resolve_item(ref, prefix, fp)
            if resolved is None:
                ok = False
            else:
                out.append(resolved)
        return out if ok else None

    def resolve_actions(actions: list[dict[str, Any]], prefix: str, field: str, scope: dict[str, str]) -> None:
        for i, action in enumerate(actions):
            ap = prefix + ":" + field + "[" + str(i) + "]"
            atype = action["type"]
            if atype == "message":
                for match in PLACEHOLDER_RE.finditer(action["text"]):
                    name = match.group(1)
                    if name not in scope:
                        available = ", ".join(sorted(scope)) if scope else "none"
                        add(ap + ": unknown placeholder '{" + name + "}' (available arguments: " + available + ")")
            elif atype == "give_item":
                resolved = resolve_item(action["item"], ap, "item")
                if resolved is not None:
                    action["item_id"] = resolved
            elif atype == "spawn_entity":
                resolved = resolve_entity(action["entity"], ap, "entity")
                if resolved is not None:
                    action["entity_id"] = resolved
            elif atype in ("effect", "heal"):
                target = action["target"]
                if target != "self":
                    if target not in scope:
                        add(ap + ": target argument '" + target + "' is not defined in this command scope")
                    elif scope[target] not in ("player", "entity"):
                        add(ap + ": target argument '" + target + "' must be of type player or entity")
            elif atype == "config_reload":
                if not settings:
                    add(ap + ": config_reload requires a config feature")
            elif atype == "config_set":
                key = action["key"]
                setting = settings.get(key)
                if setting is None:
                    add(ap + ": config_set references unknown config setting '" + key + "'")
                    continue
                value = action["value"]
                stype = setting["type"]
                if stype == "bool":
                    if not is_bool(value):
                        add(ap + ": value for bool setting '" + key + "' must be a boolean")
                    else:
                        action["value"] = bool(value)
                elif stype == "int":
                    if not is_int(value):
                        add(ap + ": value for int setting '" + key + "' must be an integer")
                    else:
                        if setting["min"] is not None and value < setting["min"]:
                            add(ap + ": value for setting '" + key + "' is below min " + str(setting["min"]))
                        if setting["max"] is not None and value > setting["max"]:
                            add(ap + ": value for setting '" + key + "'' is above max " + str(setting["max"]))
                        action["value"] = int(value)
                elif stype == "float":
                    if not is_number(value):
                        add(ap + ": value for float setting '" + key + "' must be a number")
                    else:
                        fvalue = float(value)
                        if setting["min"] is not None and fvalue < setting["min"]:
                            add(ap + ": value for setting '" + key + "' is below min " + str(setting["min"]))
                        if setting["max"] is not None and fvalue > setting["max"]:
                            add(ap + ": value for setting '" + key + "' is above max " + str(setting["max"]))
                        action["value"] = fvalue
                elif stype == "string":
                    if not isinstance(value, str):
                        add(ap + ": value for string setting '" + key + "' must be a string")
                elif stype == "enum":
                    if not isinstance(value, str) or value not in (setting["values"] or []):
                        add(ap + ": value for enum setting '" + key + "' must be one of: " + ", ".join(setting["values"] or []))
                    else:
                        action["value"] = value

    def resolve_tab(value: Any, prefix: str, field: str) -> Any:
        if value is None:
            return None
        if value in mod_tabs:
            return value
        if value in MODIFIABLE_VANILLA_TABS:
            return value
        if value in ("search", "hotbar", "inventory"):
            add(prefix + ": " + field + " cannot target special vanilla tab '" + value + "'")
            return None
        add(prefix + ": " + field + " references unknown creative tab '" + value + "' (vanilla tabs: "
            + ", ".join(MODIFIABLE_VANILLA_TABS) + "; mod tabs: " + (", ".join(sorted(mod_tabs)) or "none") + ")")
        return None

    def resolve_config_key(key: Any, prefix: str, field: str, expected: tuple[str, ...]) -> None:
        if key is None:
            return
        setting = settings.get(key)
        if setting is None:
            add(prefix + ": " + field + " references unknown config setting '" + key + "'")
            return
        if setting["type"] not in expected:
            add(prefix + ": " + field + " must reference a " + "/".join(expected) + " config setting (got '" + setting["type"] + "')")

    # ---------------------------------------------- per-feature resolution
    for feature in ir.features:
        prefix = "features[" + str(feature.index) + "]"
        p = feature.params
        ftype = feature.type

        if ftype == "item":
            p["creative_tab"] = resolve_tab(p.get("creative_tab"), prefix, "creative_tab")

        elif ftype == "block":
            p["creative_tab"] = resolve_tab(p.get("creative_tab"), prefix, "creative_tab")
            drops = p["drops"]
            if drops["mode"] == "list":
                for i, entry in enumerate(drops["entries"]):
                    resolved = resolve_item(entry["item"], prefix, "drops[" + str(i) + "].item")
                    if resolved is not None:
                        entry["item_id"] = resolved
            if p.get("interaction") is not None:
                resolve_actions(p["interaction"]["actions"], prefix, "interaction.actions", {})

        elif ftype == "recipe":
            rtype = p["type"]
            resolved_result = resolve_item(p["result"], prefix, "result")
            if resolved_result is not None:
                p["result_id"] = resolved_result
            if rtype == "shaped":
                new_key: dict[str, list[str]] = {}
                for ch, refs in (p.get("key") or {}).items():
                    resolved = resolve_ingredient_entry(refs, prefix, "key[" + repr(ch) + "]")
                    if resolved is not None:
                        new_key[ch] = resolved
                p["key"] = new_key
            elif rtype == "shapeless":
                new_ings: list[list[str]] = []
                for i, refs in enumerate(p.get("ingredients") or []):
                    resolved = resolve_ingredient_entry(refs, prefix, "ingredients[" + str(i) + "]")
                    if resolved is not None:
                        new_ings.append(resolved)
                p["ingredients"] = new_ings
            else:
                if p.get("ingredient") is not None:
                    resolved = resolve_ingredient_entry(p["ingredient"], prefix, "ingredient")
                    if resolved is not None:
                        p["ingredient"] = resolved

        elif ftype == "command":
            def walk(node: dict[str, Any], node_prefix: str, scope: dict[str, str]) -> None:
                local_scope = dict(scope)
                for arg in node.get("arguments", []):
                    local_scope[arg["name"]] = arg["type"]
                resolve_actions(node.get("actions", []), node_prefix, "actions", local_scope)
                for i, sub in enumerate(node.get("subcommands", [])):
                    walk(sub, node_prefix + ".subcommands[" + str(i) + "]", local_scope)

            walk(p, prefix, {})

        elif ftype == "entity":
            resolve_config_key(p.get("health_config"), prefix, "health_config", ("float", "int"))
            resolve_config_key(p.get("speed_config"), prefix, "speed_config", ("float", "int"))
            resolve_config_key(p.get("attack_damage_config"), prefix, "attack_damage_config", ("float", "int"))
            resolve_config_key(p.get("spawn_enabled_config"), prefix, "spawn_enabled_config", ("bool",))
            if p.get("interaction") is not None:
                resolve_actions(p["interaction"]["actions"], prefix, "interaction.actions", {})

        elif ftype == "creative_tab":
            icon = p.get("icon")
            if icon is None:
                if ir.items():
                    p["icon_id"] = _canonical(ir.items()[0].params["item_name"], mod_id)
                elif ir.blocks():
                    p["icon_id"] = _canonical(ir.blocks()[0].params["block_name"], mod_id)
                else:
                    add(prefix + ": creative_tab requires an explicit icon because the mod has no items or blocks")
                    p["icon_id"] = None
            else:
                p["icon_id"] = resolve_item(icon, prefix, "icon")
            resolved_items: list[str] = []
            for i, item in enumerate(p.get("items", [])):
                resolved = resolve_item(item, prefix, "items[" + str(i) + "]")
                if resolved is not None:
                    resolved_items.append(resolved)
            p["item_ids"] = resolved_items

        elif ftype == "tag":
            kind = p["kind"]
            resolved_values: list[str] = []
            for i, value in enumerate(p.get("values", [])):
                if value.startswith("#"):
                    resolved = resolve_tag_ref(value, kind, prefix, "values[" + str(i) + "]", self_tag=p["tag_name"])
                elif kind == "item":
                    resolved = resolve_item(value, prefix, "values[" + str(i) + "]")
                else:
                    resolved = resolve_block(value, prefix, "values[" + str(i) + "]")
                if resolved is not None:
                    resolved_values.append(resolved)
            p["resolved_values"] = resolved_values

    if errors:
        raise SpecValidationError(errors)

    # Make sure the IR exposes canonical ids where generators expect them.
    for feature in ir.features:
        if feature.type == "recipe" and "result_id" not in feature.params:
            feature.params["result_id"] = _canonical(feature.params["result"], mod_id) if ":" not in feature.params["result"] else feature.params["result"]
