"""Intermediate representation for Native Creation mod specifications."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator


@dataclass
class FeatureIR:
    """A single normalised feature.

    ``type`` is one of the supported feature types, ``id`` is the primary
    resource identifier (item_name, block_name, ...) and ``params`` holds the
    normalised fields with defaults applied.
    """

    type: str
    class_name: str | None
    id: str
    params: dict[str, Any]
    index: int = 0
    origin: str | None = None


@dataclass
class ModIR:
    schema_version: int
    source_schema_version: int
    mod_id: str
    mod_name: str
    version: str
    mc_version: str
    description: str
    authors: list[dict[str, Any]]
    contact: dict[str, Any]
    license: str
    maven_group: str
    archives_base_name: str
    features: list[FeatureIR] = field(default_factory=list)
    dependencies: list[dict[str, Any]] = field(default_factory=list)
    verification: dict[str, Any] = field(default_factory=dict)
    migration_notes: list[str] = field(default_factory=list)
    base_dir: Path | None = None
    raw_spec: dict[str, Any] = field(default_factory=dict)

    @property
    def package(self) -> str:
        return self.maven_group + "." + self.mod_id

    @property
    def initializer_class(self) -> str:
        return "".join(part[:1].upper() + part[1:] for part in self.mod_id.split("_") if part) + "Initializer"

    @property
    def client_initializer_class(self) -> str:
        return "".join(part[:1].upper() + part[1:] for part in self.mod_id.split("_") if part) + "Client"

    @property
    def gametest_class(self) -> str:
        return "".join(part[:1].upper() + part[1:] for part in self.mod_id.split("_") if part) + "GameTests"

    def by_type(self, feature_type: str) -> list[FeatureIR]:
        return [f for f in self.features if f.type == feature_type]

    def items(self) -> list[FeatureIR]:
        return self.by_type("item")

    def blocks(self) -> list[FeatureIR]:
        return self.by_type("block")

    def entities(self) -> list[FeatureIR]:
        return self.by_type("entity")

    def recipes(self) -> list[FeatureIR]:
        return self.by_type("recipe")

    def commands(self) -> list[FeatureIR]:
        return self.by_type("command")

    def configs(self) -> list[FeatureIR]:
        return self.by_type("config")

    def creative_tabs(self) -> list[FeatureIR]:
        return self.by_type("creative_tab")

    def tags(self) -> list[FeatureIR]:
        return self.by_type("tag")

    def ai_companion_feature(self) -> FeatureIR | None:
        features = self.by_type("ai_companion")
        return features[0] if features else None

    def has_ai_companion(self) -> bool:
        return bool(self.ai_companion_feature())

    def iter_features(self) -> Iterator[FeatureIR]:
        return iter(self.features)

    def config_feature(self) -> FeatureIR | None:
        configs = self.configs()
        return configs[0] if configs else None

    def config_settings(self) -> list[dict[str, Any]]:
        cfg = self.config_feature()
        return list(cfg.params.get("settings", [])) if cfg else []

    def config_setting(self, key: str) -> dict[str, Any] | None:
        for setting in self.config_settings():
            if setting["key"] == key:
                return setting
        return None

    def item_provider(self, item_id: str) -> tuple[str, str] | None:
        """Return (handler_class, field_name) for a mod item or block item id."""
        for feature in self.items():
            if feature.params["item_name"] == item_id:
                return feature.class_name or "", "ITEM"
        for feature in self.blocks():
            if feature.params["block_name"] == item_id:
                return feature.class_name or "", "BLOCK_ITEM"
        return None

    def block_handler(self, block_id: str) -> tuple[str, str] | None:
        for feature in self.blocks():
            if feature.params["block_name"] == block_id:
                return feature.class_name or "", "BLOCK"
        return None

    def entity_handler(self, entity_id: str) -> tuple[str, str] | None:
        for feature in self.entities():
            if feature.params["entity_name"] == entity_id:
                return feature.class_name or "", "ENTITY"
        return None

    def tab_handler(self, tab_name: str) -> str | None:
        for feature in self.creative_tabs():
            if feature.params["tab_name"] == tab_name:
                return feature.class_name or ""
        return None
