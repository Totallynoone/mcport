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
  - `ProjectAssembly()`: safe file commitment with manifest, collision detection, overwrite, stale cleanup, rollback
  - CLI: `validate`, `generate`, `build`, `verify`, `report` commands (all real operations)
  - `verify.py`: real Gradle build + JAR inspection + GameTest log parsing; PASS/FAIL/NOT TESTED/BLOCKED

## Step 6 — Final pipeline verification for three real mods

- `toolmod`, `dungeonmod`, `world_mod` specs written under `examples/` (v2 schema) — all validate.
- Each generated via CLI (`generate` calls `build_assets()`), then compiled with Gradle 9.9.4 (dynamic discovery via `env.sh`) against real Minecraft 26.3 loom merged jar + fabric-api 0.170.0+26.3 — **all compile clean** (only deprecation warnings).
- `cli verify` ran real build + JAR inspection + GameTests for each: **total=3 pass=3 fail=0 blocked=0** per mod.
- Crystal Kit probe: `gradle build` SUCCESS + `runGameTest` **8 GAME TESTS COMPLETE / All 8 required tests passed** against real Minecraft 26.3 runtime.

## Defects fixed (NC-F defect ledger)
- D1/D2/D3/D4: GameTest imports/APIs rewritten — real APIs verified via javap; no placeholder tests.
- D5/D6: `find_gradle_executable` checks `~/gradle-9.9.4/bin/gradle`; `verify` uses discovered path.
- D7/D8: `cli verify` runs real build + JAR + GameTests; `cli build` runs `gradle build`.
- D9/D10: tests use tempdirs and assert actual outputs (20/20 pass).

## Step 7 — Unseen acceptance spec (amber_kit)

Previously unseen spec `examples/amber_kit/spec.json` (item, block, smelting recipe, command, config, creature entity) driven through all 5 CLI commands:
- `validate`: PASS
- `generate`: 32 files written
- `build`: BUILD SUCCESSFUL (PASS)
- `verify`: total=3 pass=3 fail=0 blocked=0 (gradle_build PASS, jar_resources PASS: 11 classes / 50 entries, runGameTest PASS: total=8 passed=8 failed=0 complete=True)
- `report`: prints PASS statuses

Status: FINAL — full pipeline (validate → generate → build → verify → report) works end-to-end for real Minecraft 26.3 Fabric mods that compile and run GameTests on real runtime.
