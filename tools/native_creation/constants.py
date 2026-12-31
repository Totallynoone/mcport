"""Shared constants for the Native Creation generator (Minecraft 26.3 / Fabric)."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = PACKAGE_DIR / "data"
REPO_ROOT = PACKAGE_DIR.parent.parent

SCHEMA_VERSION = 2
GENERATOR_VERSION = "2.0.0"

SUPPORTED_FEATURES = (
    "item",
    "block",
    "recipe",
    "command",
    "config",
    "entity",
    "creative_tab",
    "tool_set",
    "tag",
    "ai_companion",
)
# Features that are purely data driven and therefore never emit a Java handler class.
DATA_ONLY_FEATURES = ("recipe", "tag")
# Features expanded into other features during normalisation.
COMPOSITE_FEATURES = ("tool_set",)

# Well known feature names that are intentionally not implemented. They are
# rejected explicitly instead of silently generating inert placeholders.
UNSUPPORTED_FEATURES = {
    "gui": "custom GUI screens are not implemented",
    "screen": "custom GUI screens are not implemented",
    "inventory": "custom inventories/menus are not implemented",
    "hud": "HUD overlays are not implemented",
    "keybind": "client keybinds are not implemented",
    "particle": "custom particles are not implemented",
    "sound": "custom sound events are not implemented",
    "animation": "custom entity animations are not implemented",
    "biome": "custom biomes/worldgen are not implemented",
    "dimension": "custom dimensions are not implemented",
    "worldgen": "custom worldgen features are not implemented",
    "ore": "custom worldgen ore features are not implemented (use a block + loot drops instead)",
    "structure": "custom structures are not implemented",
    "networking": "custom networking/packets are not implemented",
    "packet": "custom networking/packets are not implemented",
    "data_attachment": "data attachments are not implemented",
    "status_effect": "custom status effects are not implemented",
    "enchantment": "custom enchantments are not implemented",
    "armor": "custom armor sets are not implemented",
    "block_entity": "custom block entities are not implemented",
    "block_entity_type": "custom block entities are not implemented",
    "loot_table": "standalone loot tables are not implemented (use block.drops)",
}

# Keys that are recognised as belonging to features that are explicitly not
# implemented. Used to produce a helpful error instead of a generic unknown key.
UNSUPPORTED_FEATURE_KEYS = {
    "block_entity": "block entities are not implemented",
    "inventory": "custom block inventories are not implemented",
    "gui": "custom GUI screens are not implemented",
    "screen": "custom GUI screens are not implemented",
    "keybind": "client keybinds are not implemented",
    "hud": "HUD overlays are not implemented",
    "renderer": "custom client renderers are only generated automatically for entity features",
    "particle": "custom particles are not implemented",
    "sound": "custom sound events are not implemented",
    "animation": "custom animations are not implemented",
    "biome": "biome placement is only supported through entity natural spawning",
    "network": "custom networking is not implemented",
    "status_effect": "custom status effects are not implemented",
    "enchantment": "custom enchantments are not implemented",
    "lore": "custom lore tooltips are not implemented",
    "attributes": "arbitrary attribute maps are not implemented (use item.tool or entity attributes)",
}

JAVA_KEYWORDS = {
    "abstract", "assert", "boolean", "break", "byte", "case", "catch", "char",
    "class", "const", "continue", "default", "do", "double", "else", "enum",
    "extends", "final", "finally", "float", "for", "goto", "if", "implements",
    "import", "instanceof", "int", "interface", "long", "native", "new",
    "package", "private", "protected", "public", "return", "short", "static",
    "strictfp", "super", "switch", "synchronized", "this", "throw", "throws",
    "transient", "try", "void", "volatile", "while", "true", "false", "null",
    "var", "record", "sealed", "permits", "yield", "non-sealed",
}

TOP_LEVEL_KEYS_V1 = {
    "mod_id", "mod_name", "version", "mc_version", "description", "authors",
    "contact", "license", "maven_group", "package", "archives_base_name", "features",
}
TOP_LEVEL_KEYS_V2 = TOP_LEVEL_KEYS_V1 | {
    "schema_version", "dependencies", "verification",
}

COMMON_FEATURE_KEYS = {"name", "class_name", "client"}

FEATURE_KEYS_V1 = {
    "item": COMMON_FEATURE_KEYS | {"item_name"},
    "block": COMMON_FEATURE_KEYS | {"block_name"},
    "recipe": COMMON_FEATURE_KEYS | {"recipe_name", "result", "ingredient"},
    "command": COMMON_FEATURE_KEYS | {"command_name"},
    "entity": COMMON_FEATURE_KEYS | {"entity_name"},
    "config": COMMON_FEATURE_KEYS,
}

FEATURE_KEYS_V2 = {
    "item": COMMON_FEATURE_KEYS | {
        "item_name", "display_name", "creative_tab", "stack_size", "durability",
        "rarity", "fire_resistant", "food", "tool", "texture",
    },
    "block": COMMON_FEATURE_KEYS | {
        "block_name", "display_name", "hardness", "resistance", "sound",
        "light_level", "no_collision", "no_occlusion", "requires_correct_tool",
        "tool", "tool_level", "map_color", "drops", "creative_tab",
        "interaction", "texture",
    },
    "recipe": COMMON_FEATURE_KEYS | {
        "recipe_name", "type", "result", "count", "group", "category",
        "pattern", "key", "ingredients", "ingredient", "cookingtime",
        "experience",
    },
    "command": COMMON_FEATURE_KEYS | {
        "command_name", "permission", "actions", "subcommands",
    },
    "config": COMMON_FEATURE_KEYS | {"settings"},
    "entity": COMMON_FEATURE_KEYS | {
        "entity_name", "display_name", "category", "width", "height", "health",
        "speed", "attack_damage", "follow_range", "armor", "spawn_egg",
        "spawn_egg_colors", "ai", "natural_spawn", "texture", "persistent",
        "health_config", "speed_config", "attack_damage_config",
        "spawn_enabled_config", "interaction", "client_render",
    },
    "creative_tab": COMMON_FEATURE_KEYS | {
        "tab_name", "display_name", "icon", "items",
    },
    "tool_set": COMMON_FEATURE_KEYS | {
        "material_name", "tier", "display_prefix", "palette", "recipes",
        "recipe_material", "creative_tab", "rarity", "fire_resistant",
    },
    "tag": COMMON_FEATURE_KEYS | {"tag_name", "kind", "values"},
    "ai_companion": COMMON_FEATURE_KEYS | {
        "companion_name", "api_url", "model", "trigger",
        "request_timeout_seconds", "action_radius", "max_tool_rounds",
        "max_history_turns",
    },
}

# AI companion configurable integer settings: (min, max, default).
AI_COMPANION_INT_SETTINGS = {
    "request_timeout_seconds": (5, 180, 45),
    "action_radius": (4, 32, 16),
    "max_tool_rounds": (1, 20, 8),
    "max_history_turns": (0, 20, 6),
}

AI_COMPANION_DEFAULTS = {
    "companion_name": "Companion",
    "api_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini",
    "trigger": "@ai",
    "request_timeout_seconds": 45,
    "action_radius": 16,
    "max_tool_rounds": 8,
    "max_history_turns": 6,
}

VANILLA_CREATIVE_TABS = (
    "building_blocks", "colored_blocks", "natural_blocks", "functional_blocks",
    "redstone_blocks", "hotbar", "search", "tools_and_utilities", "combat",
    "food_and_drinks", "ingredients", "spawn_eggs", "op_blocks", "inventory",
)

RARITIES = ("common", "uncommon", "rare", "epic")

TOOL_KINDS = ("sword", "pickaxe", "axe", "shovel", "hoe")
TOOL_MATERIALS = ("wood", "stone", "copper", "iron", "diamond", "gold", "netherite")

# Default vanilla-style attack modifier values passed to Item.Properties.<kind>(material, damage, speed)
TOOL_DEFAULTS = {
    "sword": (3.0, -2.4),
    "pickaxe": (1.0, -2.8),
    "axe": (5.0, -3.0),
    "shovel": (1.5, -3.0),
    "hoe": (-2.0, -3.0),
}

# Default recipe patterns for tool_set expansion (X = material, # = stick).
TOOL_RECIPE_PATTERNS = {
    "sword": ["X", "X", "#"],
    "pickaxe": ["XXX", " # ", " # "],
    "axe": ["XX", "X#", " #"],
    "shovel": ["X", "#", "#"],
    "hoe": ["XX", " #", " #"],
}

SOUND_TYPES = (
    "EMPTY", "WOOD", "GRAVEL", "GRASS", "LILY_PAD", "STONE", "METAL", "GLASS",
    "WOOL", "SAND", "SNOW", "POWDER_SNOW", "LADDER", "ANVIL", "SLIME_BLOCK",
    "HONEY_BLOCK", "WET_GRASS", "CORAL_BLOCK", "BAMBOO", "BAMBOO_SAPLING",
    "SCAFFOLDING", "SWEET_BERRY_BUSH", "CROP", "HARD_CROP", "VINE", "NETHER_WART",
    "LANTERN", "STEM", "NYLIUM", "FUNGUS", "ROOTS", "SHROOMLIGHT",
    "WEEPING_VINES", "TWISTING_VINES", "SOUL_SAND", "SOUL_SOIL", "BASALT",
    "WART_BLOCK", "NETHERRACK", "NETHER_BRICKS", "NETHER_SPROUTS", "NETHER_ORE",
    "BONE_BLOCK", "NETHERITE_BLOCK", "ANCIENT_DEBRIS", "LODESTONE", "CHAIN",
    "NETHER_GOLD_ORE", "GILDED_BLACKSTONE", "CANDLE", "AMETHYST",
    "AMETHYST_CLUSTER", "SMALL_AMETHYST_BUD", "MEDIUM_AMETHYST_BUD",
    "LARGE_AMETHYST_BUD", "TUFF", "TUFF_BRICKS", "POLISHED_TUFF", "CALCITE",
    "DRIPSTONE_BLOCK", "POINTED_DRIPSTONE", "COPPER", "COPPER_BULB",
    "COPPER_GRATE", "COPPER_GOLEM_STATUE", "CAVE_VINES", "SPORE_BLOSSOM",
    "CACTUS_FLOWER", "AZALEA", "FLOWERING_AZALEA", "MOSS_CARPET", "PINK_PETALS",
    "LEAF_LITTER", "MOSS", "BIG_DRIPLEAF", "SMALL_DRIPLEAF", "ROOTED_DIRT",
    "HANGING_ROOTS", "AZALEA_LEAVES", "SCULK_SENSOR", "SCULK_CATALYST", "SCULK",
    "SCULK_VEIN", "SCULK_SHRIEKER", "GLOW_LICHEN", "DEEPSLATE", "DEEPSLATE_BRICKS",
    "DEEPSLATE_TILES", "POLISHED_DEEPSLATE", "FROGLIGHT", "FROGSPAWN",
    "MANGROVE_ROOTS", "MUDDY_MANGROVE_ROOTS", "MUD", "MUD_BRICKS", "PACKED_MUD",
    "HANGING_SIGN", "NETHER_WOOD_HANGING_SIGN", "BAMBOO_WOOD_HANGING_SIGN",
    "BAMBOO_WOOD", "NETHER_WOOD", "CHERRY_WOOD", "CHERRY_SAPLING", "CHERRY_LEAVES",
    "CHERRY_WOOD_HANGING_SIGN", "CHISELED_BOOKSHELF", "SHELF", "SUSPICIOUS_SAND",
    "SUSPICIOUS_GRAVEL", "DECORATED_POT", "DECORATED_POT_CRACKED", "TRIAL_SPAWNER",
    "SPONGE", "WET_SPONGE", "VAULT", "CREAKING_HEART", "HEAVY_CORE", "COBWEB",
    "SPAWNER", "RESIN", "RESIN_BRICKS", "IRON", "DRIED_GHAST", "SULFUR",
    "POTENT_SULFUR", "SULFUR_SPIKE", "CINNABAR", "SHELF_MUSHROOM", "POPLAR_LEAVES",
    "STRAW_BED", "RED_SHRUB",
)
SOUND_TYPE_NAMES = {name.lower(): name for name in SOUND_TYPES}

MAP_COLORS = (
    "NONE", "GRASS", "SAND", "WOOL", "FIRE", "ICE", "METAL", "PLANT", "SNOW",
    "CLAY", "DIRT", "STONE", "WATER", "WOOD", "QUARTZ", "COLOR_ORANGE",
    "COLOR_MAGENTA", "COLOR_LIGHT_BLUE", "COLOR_YELLOW", "COLOR_LIGHT_GREEN",
    "COLOR_PINK", "COLOR_GRAY", "COLOR_LIGHT_GRAY", "COLOR_CYAN", "COLOR_PURPLE",
    "COLOR_BLUE", "COLOR_BROWN", "COLOR_GREEN", "COLOR_RED", "COLOR_BLACK", "GOLD",
    "DIAMOND", "LAPIS", "EMERALD", "PODZOL", "NETHER", "TERRACOTTA_WHITE",
    "TERRACOTTA_ORANGE", "TERRACOTTA_MAGENTA", "TERRACOTTA_LIGHT_BLUE",
    "TERRACOTTA_YELLOW", "TERRACOTTA_LIGHT_GREEN", "TERRACOTTA_PINK",
    "TERRACOTTA_GRAY", "TERRACOTTA_LIGHT_GRAY", "TERRACOTTA_CYAN",
    "TERRACOTTA_PURPLE", "TERRACOTTA_BLUE", "TERRACOTTA_BROWN", "TERRACOTTA_GREEN",
    "TERRACOTTA_RED", "TERRACOTTA_BLACK", "CRIMSON_NYLIUM", "CRIMSON_STEM",
    "CRIMSON_HYPHAE", "WARPED_NYLIUM", "WARPED_STEM", "WARPED_HYPHAE",
    "WARPED_WART_BLOCK", "DEEPSLATE", "RAW_IRON", "GLOW_LICHEN",
)
MAP_COLOR_NAMES = {name.lower(): name for name in MAP_COLORS}

RECIPE_TYPES = (
    "shaped", "shapeless", "smelting", "blasting", "smoking", "campfire_cooking",
)
COOKING_RECIPE_TYPES = ("smelting", "blasting", "smoking", "campfire_cooking")
CRAFTING_CATEGORIES = ("building", "redstone", "equipment", "misc")
COOKING_CATEGORIES = ("food", "blocks", "misc")

MOB_EFFECTS = {
    "speed": "SPEED",
    "slowness": "SLOWNESS",
    "haste": "HASTE",
    "mining_fatigue": "MINING_FATIGUE",
    "strength": "STRENGTH",
    "instant_health": "INSTANT_HEALTH",
    "instant_damage": "INSTANT_DAMAGE",
    "jump_boost": "JUMP_BOOST",
    "nausea": "NAUSEA",
    "regeneration": "REGENERATION",
    "resistance": "RESISTANCE",
    "fire_resistance": "FIRE_RESISTANCE",
    "water_breathing": "WATER_BREATHING",
    "invisibility": "INVISIBILITY",
    "blindness": "BLINDNESS",
    "night_vision": "NIGHT_VISION",
    "hunger": "HUNGER",
    "weakness": "WEAKNESS",
    "poison": "POISON",
    "wither": "WITHER",
    "health_boost": "HEALTH_BOOST",
    "absorption": "ABSORPTION",
    "saturation": "SATURATION",
    "glowing": "GLOWING",
    "levitation": "LEVITATION",
    "luck": "LUCK",
    "unluck": "UNLUCK",
    "slow_falling": "SLOW_FALLING",
    "conduit_power": "CONDUIT_POWER",
    "dolphins_grace": "DOLPHINS_GRACE",
    "darkness": "DARKNESS",
}

PERMISSIONS = {
    "none": None,
    "moderator": "COMMANDS_MODERATOR",
    "gamemaster": "COMMANDS_GAMEMASTER",
    "admin": "COMMANDS_ADMIN",
    "owner": "COMMANDS_OWNER",
}

COMMAND_ARG_TYPES = ("string", "integer", "bool", "player", "entity")
COMMAND_ACTION_TYPES = (
    "message", "give_item", "effect", "spawn_entity", "heal", "config_reload",
    "config_set",
)

CONFIG_TYPES = ("bool", "int", "float", "string", "enum")

ENTITY_CATEGORIES = ("monster", "creature")
ENTITY_AI_MODES = ("hostile", "passive", "none")

DEPENDENCY_SCOPES = ("implementation", "api", "compileOnly", "runtimeOnly")
# External Maven dependencies are intentionally not allowed until a real
# artifact can be resolved and verified against the target profile.
VERIFIED_EXTERNAL_DEPENDENCIES = {}

TEXTURE_STYLES = (
    "generic", "gem", "crystal", "ingot", "food", "sword", "pickaxe", "axe",
    "shovel", "hoe", "block", "ore", "spawn_egg", "entity_humanoid",
)
ITEM_TEXTURE_STYLES = (
    "generic", "gem", "crystal", "ingot", "food", "sword", "pickaxe", "axe",
    "shovel", "hoe",
)
BLOCK_TEXTURE_STYLES = ("block", "ore", "crystal", "generic")
ENTITY_TEXTURE_STYLES = ("entity_humanoid",)

# Vanilla creative tabs that mods may add entries to. "search", "hotbar" and
# "inventory" are special tabs and are intentionally not modifiable.
MODIFIABLE_VANILLA_TABS = (
    "building_blocks", "colored_blocks", "natural_blocks", "functional_blocks",
    "redstone_blocks", "tools_and_utilities", "combat", "food_and_drinks",
    "ingredients", "spawn_eggs", "op_blocks",
)

TOOL_DURABILITY = {
    "wood": 59,
    "stone": 131,
    "copper": 190,
    "iron": 250,
    "diamond": 1561,
    "gold": 32,
    "netherite": 2031,
}

BLOCK_TOOLS = ("pickaxe", "axe", "shovel", "hoe")
BLOCK_TOOL_LEVELS = ("wood", "stone", "iron", "diamond")
MAX_NESTING_DEPTH = 3

# Limits used to keep generated code and data sane.
MAX_FEATURES = 256
MAX_STRING_LENGTH = 1024
MAX_MESSAGE_LENGTH = 1000
