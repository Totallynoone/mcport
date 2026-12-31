"""Asset and data-pack generation (textures, models, lang, recipes, loot, tags)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .ir import FeatureIR, ModIR
from .png import procedural_texture
from .util import json_bytes


def _seed(mod_id: str, kind: str, name: str) -> int:
    digest = hashlib.sha256((mod_id + ":" + kind + ":" + name).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def _texture_bytes(mod_id: str, kind: str, name: str, texture: dict[str, Any]) -> bytes:
    if texture.get("file"):
        return Path(texture["path"]).read_bytes()
    style = texture.get("style", "generic")
    palette = texture.get("palette")
    return procedural_texture(style, palette, _seed(mod_id, kind, name))


def _ref_or_list(refs: list[str]) -> Any:
    return refs[0] if len(refs) == 1 else list(refs)


def recipe_json(recipe: FeatureIR) -> dict[str, Any]:
    p = recipe.params
    rtype = p["type"]
    result = {"id": p["result_id"], "count": p["count"]}
    if rtype == "shaped":
        data: dict[str, Any] = {"type": "minecraft:crafting_shaped"}
        if p.get("category"):
            data["category"] = p["category"]
        if p.get("group"):
            data["group"] = p["group"]
        data["key"] = {ch: _ref_or_list(refs) for ch, refs in sorted(p["key"].items())}
        data["pattern"] = list(p["pattern"])
        data["result"] = result
        return data
    if rtype == "shapeless":
        data = {"type": "minecraft:crafting_shapeless"}
        if p.get("category"):
            data["category"] = p["category"]
        if p.get("group"):
            data["group"] = p["group"]
        data["ingredients"] = [_ref_or_list(refs) for refs in p["ingredients"]]
        data["result"] = result
        return data
    data = {"type": "minecraft:" + rtype}
    if p.get("category"):
        data["category"] = p["category"]
    data["cookingtime"] = p["cookingtime"]
    data["experience"] = p["experience"]
    if p.get("group"):
        data["group"] = p["group"]
    data["ingredient"] = _ref_or_list(p["ingredient"])
    data["result"] = {"id": p["result_id"]}
    return data


def _loot_table(mod_id: str, block: FeatureIR) -> dict[str, Any]:
    p = block.params
    drops = p["drops"]
    pools: list[dict[str, Any]] = []
    if drops["mode"] == "self":
        pools.append({
            "rolls": 1,
            "condition": {"type": "minecraft:survives_explosion"},
            "entries": [{"type": "minecraft:item", "name": mod_id + ":" + p["block_name"]}],
        })
    elif drops["mode"] == "list":
        for entry in drops["entries"]:
            item_entry: dict[str, Any] = {"type": "minecraft:item", "name": entry["item_id"]}
            if entry["chance"] < 1.0:
                item_entry["condition"] = {"type": "minecraft:random_chance", "chance": entry["chance"]}
            if entry["min"] != 1 or entry["max"] != 1:
                if entry["min"] == entry["max"]:
                    count: Any = entry["min"]
                else:
                    count = {"type": "minecraft:uniform", "min": entry["min"], "max": entry["max"]}
                item_entry["modifier"] = {"type": "minecraft:set_count", "count": count}
            pools.append({"rolls": 1, "entries": [item_entry]})
    return {
        "type": "minecraft:block",
        "pools": pools,
        "random_sequence": mod_id + ":blocks/" + p["block_name"],
    }


def build_assets(ir: ModIR) -> dict[str, bytes]:
    """Return a mapping of project-relative path -> file bytes."""
    mod_id = ir.mod_id
    files: dict[str, bytes] = {}
    res = "src/main/resources"
    assets = res + "/assets/" + mod_id
    data = res + "/data/" + mod_id
    lang: dict[str, str] = {}

    def put_json(path: str, obj: Any) -> None:
        files[path] = json_bytes(obj)

    # ------------------------------------------------------------------ items
    for feature in ir.items():
        p = feature.params
        name = p["item_name"]
        put_json(assets + "/items/" + name + ".json",
                 {"model": {"type": "minecraft:model", "model": mod_id + ":item/" + name}})
        put_json(assets + "/models/item/" + name + ".json",
                 {"parent": "minecraft:item/generated", "textures": {"layer0": mod_id + ":item/" + name}})
        files[assets + "/textures/item/" + name + ".png"] = _texture_bytes(mod_id, "item", name, p["texture"])
        lang["item." + mod_id + "." + name] = p["display_name"]

    # ----------------------------------------------------------------- blocks
    for feature in ir.blocks():
        p = feature.params
        name = p["block_name"]
        put_json(assets + "/items/" + name + ".json",
                 {"model": {"type": "minecraft:model", "model": mod_id + ":block/" + name}})
        put_json(assets + "/blockstates/" + name + ".json",
                 {"variants": {"": {"model": mod_id + ":block/" + name}}})
        put_json(assets + "/models/block/" + name + ".json",
                 {"parent": "minecraft:block/cube_all", "textures": {"all": mod_id + ":block/" + name}})
        files[assets + "/textures/block/" + name + ".png"] = _texture_bytes(mod_id, "block", name, p["texture"])
        put_json(data + "/loot_table/blocks/" + name + ".json", _loot_table(mod_id, feature))
        lang["block." + mod_id + "." + name] = p["display_name"]

    # ------------------------------------------------- block tool tag data
    # 26.3 determines tool effectiveness and "requires correct tool" drops
    # through vanilla block tags, so blocks with a tool / tool level must be
    # added to the matching minecraft namespace tag files.
    block_tags: dict[str, list[str]] = {}

    def add_block_tag(tag_path: str, block_id: str) -> None:
        block_tags.setdefault(tag_path, [])
        if block_id not in block_tags[tag_path]:
            block_tags[tag_path].append(block_id)

    for feature in ir.blocks():
        p = feature.params
        block_ref = mod_id + ":" + p["block_name"]
        if p.get("tool"):
            add_block_tag("mineable/" + p["tool"], block_ref)
        if p.get("tool_level") and p["tool_level"] != "wood":
            add_block_tag("needs_" + p["tool_level"] + "_tool", block_ref)
    for tag_path, values in block_tags.items():
        put_json(res + "/data/minecraft/tags/block/" + tag_path + ".json",
                 {"replace": False, "values": values})

    # ---------------------------------------------------------------- entities
    for feature in ir.entities():
        p = feature.params
        name = p["entity_name"]
        files[assets + "/textures/entity/" + name + ".png"] = _texture_bytes(mod_id, "entity", name, p["texture"])
        lang["entity." + mod_id + "." + name] = p["display_name"]
        if p["spawn_egg"]:
            egg_id = p["spawn_egg_id"]
            put_json(assets + "/items/" + egg_id + ".json",
                     {"model": {"type": "minecraft:model", "model": mod_id + ":item/" + egg_id}})
            put_json(assets + "/models/item/" + egg_id + ".json",
                     {"parent": "minecraft:item/generated", "textures": {"layer0": mod_id + ":item/" + egg_id}})
            egg_texture = {"style": "spawn_egg", "palette": p["spawn_egg_colors"], "file": None}
            files[assets + "/textures/item/" + egg_id + ".png"] = _texture_bytes(mod_id, "egg", egg_id, egg_texture)
            lang["item." + mod_id + "." + egg_id] = p["display_name"] + " Spawn Egg"

    # ---------------------------------------------------------- ai companion
    companion = ir.ai_companion_feature()
    if companion is not None:
        files[assets + "/textures/entity/companion.png"] = _texture_bytes(
            mod_id, "entity", "companion", {"style": "entity_humanoid", "palette": None, "file": None})
        lang["entity." + mod_id + ".companion"] = companion.params["companion_name"]

    # ------------------------------------------------------------ creative tabs
    for feature in ir.creative_tabs():
        p = feature.params
        lang["itemGroup." + mod_id + "." + p["tab_name"]] = p["display_name"]

    # ---------------------------------------------------------------- recipes
    for feature in ir.recipes():
        put_json(data + "/recipe/" + feature.params["recipe_name"] + ".json", recipe_json(feature))

    # ------------------------------------------------------------------- tags
    for feature in ir.tags():
        p = feature.params
        put_json(data + "/tags/" + p["kind"] + "/" + p["tag_name"] + ".json",
                 {"replace": False, "values": list(p["resolved_values"])})

    files[assets + "/lang/en_us.json"] = json_bytes(lang)
    return files
