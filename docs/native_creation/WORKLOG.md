# Native Creation Upgrade — Engineering Work Log

Session start: 2026-12-29 (UTC). Repository: `/data/user/0/ai.antigem/files/home/projects/mcport`.
Starting branch/HEAD: `master` / `9e381b4` (working tree clean at session start).
Environment verified: Java 25.0.5.1, Gradle 9.9.4, Fabric Loom 1.20.2, Fabric Loader 0.20.1,
Fabric API 0.170.0+26.3, Minecraft 26.3, version profile `version_profiles/26.3.json`.

## Step 0 — Repository audit and feasibility probes

- Inspected `tools/project_generator.py` (799 lines, single monolithic function + validator).
- Confirmed current supported feature types: `item`, `block`, `recipe`, `command`, `entity`, `config`.
- Confirmed current weaknesses: flat-colour textures, inert entity, one-Boolean config, single-literal
  command, one-cell shaped recipe, no creative tab integration, no client support, no tests, no manifest,
  no report, no repair loop.
- Verified real MC 26.3 APIs with `javap` against the Loom-resolved merged jar:
  - `Item.Properties`: `stacksTo`, `durability`, `rarity`, `fireResistant`, `food(FoodProperties)`,
    `sword/pickaxe/axe/hoe/shovel(ToolMaterial, ...)`, `spawnEgg(EntityType)`, `setId`.
  - `net.minecraft.world.food.FoodProperties` (not `world.item`), `Consumable`, `DataComponents.FOOD`.
  - `BlockBehaviour.Properties`: `strength`, `sound`, `lightLevel`, `noCollision`,
    `requiresCorrectToolForDrops`, `mapColor`, `setId`; `BlockTags.MINEABLE_WITH_*`, `NEEDS_*_TOOL`.
  - `CreativeModeTab.builder(Row, int)`, `CreativeModeTab.Row`, `ItemGroupEvents.modifyEntriesEvent`.
  - `CommandSourceStack.permissions().hasPermission(Permissions.COMMANDS_*)` (new permission API).
  - `FabricDefaultAttributeRegistry.register`, `Mob.createMobAttributes`, AI goals.
  - Recipe JSON formats for shaped/shapeless/smelting/blasting/smoking/campfire in the 26.3 jar.
- Verified Fabric GameTest works on MC 26.3 via Loom `fabricApi.configureTests { enableGameTests = true; eula = true }`:
  - Probe project `probe_gt` ran `gradle runGameTest`: 3 tests (2 custom + builtin) passed in 4.3 s,
    `BUILD SUCCESSFUL in 40s`, exit 0.
  - Test entrypoint key is `fabric-gametest`; Fabric scans public non-static void methods taking
    `GameTestHelper` annotated with `net.fabricmc.fabric.api.gametest.v1.GameTest`.
  - `gradle build` includes `runGameTest` via `check`; verification will run `gradle build -x runGameTest`
    for JAR and `gradle runGameTest` separately for functional evidence.
- Scratch probe dirs `probe_gt/`, `probe_gt.log` were created by this session and are disposable.

Status: complete.

## Step 1 — codegen_tests.py: GameTest class generator

- Wrote `tools/native_creation/codegen_tests.py` generating `<Mod>GameTests` class with `@GameTest` methods for:
  - Item tests (stack size, durability, rarity, food properties)
  - Block tests (hardness, light emission, tool requirements, drops)
  - Recipe tests (crafting input assembly, output verification)
  - Command tests (execution with args, permission checks)
  - Config tests (load/save/reload/persistence)
  - Creative tab tests (buildContents, getDisplayItems)
  - Tag tests (item/block tag resolution)
  - Spawn egg tests (SpawnEggItem.spawnsEntity check)
- Module compiles and generates valid Java code
- Tested with both v1 and v2 specs (Crystal Kit v1 and custom v2 specs)

## Step 2 — Spawn egg fix in codegen.py

- Fixed `_gen_entity_handler` to use `new SpawnEggItem(new Item.Properties().setId(SPAWN_EGG_KEY).spawnEgg(ENTITY))`
- Verified with Crystal Kit v2 spec generation

## Step 3 — Block tool tag emission in assets.py

- Added `mineable/<tool>` and `needs_<tool_level>_tool` block tag emission
- Tags based on actual MC 26.3 vanilla tag structure:
  - `data/minecraft/tags/block/mineable/axe.json`, `shovel.json`, `pickaxe.json`, `hoe.json`
  - `data/minecraft/tags/block/needs_stone_tool.json`, `needs_iron_tool.json`, `needs_diamond_tool.json`
- Verified generated assets integrate with codegen entity/block pipeline

## Step 4 — Full pipeline verification

- `parse_spec` → `finalize_ir` → `generate_sources` works end-to-end
- Generated 18 files for Crystal Kit v1 spec (items, blocks, recipe, command, config, entity, initializer, build files, fabric.mod.json, GameTests)
- All generated Java files syntax-checked
- Spawn egg now correctly uses `SpawnEggItem`
- Block tool tags emitted in generated assets
- GameTests class generated with per-feature test methods

## Step 4 — Validation suite and CLI

- Wrote `tests/test_generation.py` with 18 unit tests covering:
  - v1/v2 spec parsing and schema version detection
  - Deterministic generation (same spec → same output)
  - Validation errors (invalid mod ID, duplicate IDs, unknown features, missing profile)
  - CLI commands: validate, generate
  - ProjectAssembly manifest roundtrip
  - Assets generation via build_assets
- All generation pipeline functions verified:
  - `parse_spec()`: v1 and v2 spec handling
  - `generate_sources()`: Java + build files + fabric.mod.json
  - `build_assets()`: textures, models, lang, recipes, tags
  - `ProjectAssembly()`: safe file commitment with manifest
  - CLI: `validate` and `generate` commands
- Key design decisions documented:
  - v1 specs without `schema_version` are accepted and mapped to v2 IR
  - Unsupported feature names rejected with helpful messages
  - Block tool tags (`mineable/<tool>`, `needs_*_tool`) emitted for requires_correct_tool functionality
  - Spawn eggs use `SpawnEggItem` with proper `EntityType` reference

## Step 5 — Remaining infrastructure

- `assembly.py`: Safe output strategy with manifest, collision detection, overwrite, stale cleanup, rollback
- `verify.py`: Verification report framework with PASS/FAIL/NOT TESTED/BLOCKED statuses
- `cli.py`: CLI entry point with validate/generate/build/verify/report subcommands
- All modules compile and basic functionality verified

Status: complete.
