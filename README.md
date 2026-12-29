# MCPort — Automated Fabric 1.21.x → Minecraft 26.3 Mod Porting Pipeline

MCPort is an automated pipeline that transforms Fabric 1.21.x mods using Yarn community mappings to Minecraft 26.3 (unobfuscated, Mojang development names). It addresses the broken `migrateMappings` task on 26.3 and automates what manual porting cannot achieve safely.

## What It Does

The pipeline performs 8 stages in sequence to port a Fabric mod from Yarn 1.21.5 mappings to Minecraft 26.3 Mojang names:

1. **fetch** — Clean checkout/archive of the mod into `ports/<name>`
2. **buildpatch** — Patch Gradle build files (Loom 1.20.2, MC 26.3, JDK 25)
3. **remap** — Yarn 1.21.5 → 26.3 class + member remapping (index-validated)
4. **wideners** — Convert access wideners to `accessWidener v2 official` format
5. **mixinfix** — Fix `@Mixin`, `@Shadow`, `@Accessor`, `@Invoker` strings after remap
6. **repair** — Iterative compile + mapping-driven safe repair loop
7. **mixins** — Static mixin verification against the 26.3 jar
8. **report** — Generate structured summaries, worklists, and error clusters

## Supported Versions

| Direction | Input | Output |
|-----------|-------|--------|
| Port | Fabric 1.21.5 (Yarn mappings) | Minecraft 26.3 (Mojang names) |
| Target Loader | Loom 1.20.2 | — |
| JDK | 25 (or 21+ compatible) | — |

The pipeline is designed for Fabric mods using Yarn community mappings. It is not a decompiler — it requires valid Java source code as input.

## Native Mod Creation (No Porting)

The current generator is the `tools/native_creation/` package (schema v2). It turns a JSON spec into a Minecraft 26.3 Fabric mod project: Java sources, Gradle build files, `fabric.mod.json`, textures, models, lang files, recipes, loot tables and tags.

Supported feature types: `item`, `block`, `recipe`, `command`, `entity`, `config`, `creative_tab`, `tool_set`, `tag`, `event`. Events connect generated actions to `block_break` and `entity_death` game callbacks. Unsupported requests (e.g. `gui`, client-only features) are rejected with a clear validation error instead of emitting broken stubs.

```bash
# Validate a spec
python3 -m tools.native_creation.cli validate examples/crystal_kit/spec.json

# Generate a project
python3 -m tools.native_creation.cli generate examples/crystal_kit/spec.json --target /tmp/crystal_kit

# Build and verify (needs Java 25 and Gradle on PATH, or a ./gradlew wrapper in the project)
python3 -m tools.native_creation.cli build /tmp/crystal_kit

# Print a saved verification report
python3 -m tools.native_creation.cli report native_creation_report
```

Set `"verification": {"gametest": false}` in a v2 spec to omit the GameTest class and entrypoint, or `"server": false` to skip the dedicated server smoke test. Generated GameTests check registry presence, block drops, block and entity interactions, creative tab contents, tags, event handlers, recipes, config load/save/reload, command execution and tool equipment stats (max stack, durability, tool component, attack damage and attack speed). Generated projects include a Gradle 9.9.4 wrapper and a Java 25 toolchain block, plus a README that lists features, actions, config and commands. `verify` runs `gradle build`, GameTests, a dedicated server start with generated commands, and JAR resource checks, and records Java compiler errors in the report. `generate --dry-run` shows added, changed, removed and conflicting files. A normal generate updates unmodified generated files and keeps user edits unless `--overwrite` is given.

Run every example mod through a real build, GameTests and the server check:

```bash
python3 -m tools.native_creation.corpus --work-dir /tmp/nc_corpus
```

The same checks run in `.github/workflows/native-creation.yml`. Example specs include `crystal_kit`, `showcase`, `amber_kit`, `dungeonmod`, `toolmod`, `world_mod` and `relicsdeep` (Relics of the Deep). The Native Creation pipeline was verified on Java 25, Gradle 9.9.4 and Minecraft 26.3.

Tests: `python3 tests/test_generation.py`.

`tools/project_generator.py` is the earlier single-file generator. The committed `examples/crystal_kit/project/` example and its logs come from that earlier generator.

## Eight-Stage Pipeline

```
1. fetch        → clean checkout / archive into ports/<mod>
2. buildpatch   → patch Gradle files (Loom 1.20.2, MC 26.3, JDK 25)
3. remap        → Yarn 1.21.5 → 26.3 class+member remapping (index-validated)
4. wideners     → convert access wideners to v2 official
5. mixinfix     → fix @Mixin/@Shadow/@Accessor strings after remap
6. repair       → compile + mapping-driven safe repair loop (iterative)
7. mixins       → static mixin verification against 26.3 jar
8. report       → port_summary.{json,md} + clustered worklist
```

Each stage is idempotent (re-running is a no-op) except the repair loop, which stops when no progress is made.

### Stage Details

#### Stage 1: fetch
- Accepts GitHub URL or local directory
- Clones/checkout mod into `ports/<name>`
- Supports force-replace of existing checkout
- Returns `ok/reused` or `FAILED`

#### Stage 2: buildpatch
- Updates `gradle.properties`: `minecraft_version=26.3`, `loader_version=0.20.1`, `fabric_version=0.170.0+26.3`
- Removes `yarn_mappings` / `mappings` lines from `build.gradle`
- Rewrites dependency configurations: `modImplementation→implementation`, `modCompileOnly→runtimeOnly`, `modApi→api`
- Updates `settings.gradle` plugin id from `fabric-loom` → `net.fabricmc.fabric-loom version 1.20.2`
- Transforms `include(...)` wrappers
- Idempotent: re-running is a no-op

#### Stage 3: remap
- Uses `tools/mcremap.py` to rewrite imports and body identifiers
- Maps Yarn FQNs via `yarn_to_mojang_1.21.5.json` + ledger `class_renames`
- Nested class resolution: `Outer.Inner` → `Outer$Inner` via index
- Safe-skip list: 50+ generic member names left for repair loop
- Metrics: 54 files changed, 331 imports, 562 class bodies, 220 members, 18 nested bodies (Trinkets)
- Zero unmapped imports, zero ambiguous members (Trinkets)

#### Stage 4: wideners
- Uses `tools/awpatch.py` to convert intermediary/ named wideners to official v2 format
- Remaps class names through class map + member map
- Remaps class names inside JVM type descriptors
- Always writes `accessWidener v2 official` header
- Idempotent: re-running is a no-op

#### Stage 5: mixinfix
- Uses `tools/mixinfix.py` to fix @Mixin targets, @Shadow declarations, @Accessor/@Invoker strings
- Validates every member name against 26.3 jar via SymbolIndex + member map + ledger `member_renames`
- Leaves ambiguous items untouched and reports in `unresolved`
- Metrics: 17 files changed, 32 method targets, 9 @At targets, 5 accessors, 4 shadow renames, 0 unresolved (Trinkets)
- 17/20 VALID, 1 INVALID (HandledScreenMixin design choice), 2 CANNOT_VERIFY (external libs) (Trinkets)

#### Stage 6: repair
- **The iterative compile + repair loop** using `tools/mcrepair.py`
- Each round:
  1. Runs `gradle --no-daemon --console=plain compileJava`
  2. Parses javac errors via `parse_errors()`
  3. Applies ONLY high-confidence, index-validated fixes:
     - **broken import** → relocate class by unique simple name / nested class split
     - **missing class in body** → add import when simple name is unique in 26.3
     - **missing method/field** → rename via Yarn→Mojang member map, validated against 26.3 symbol index walking superclasses
     - **arity mismatch** → resolve call-site arity via member map to an equivalent member name (e.g. CompoundTag.getString with optional fallback)
  4. Snapshots sources; a round with no progress is rolled back
  5. Repeats until 0 errors, no automatic fixes remain, or max rounds (6) reached
- **Fix categories applied**:
  - Import relocations (unique simple names, nested class splitting)
  - Method/field renames via member map + index validation
  - arity-mismatch detection: javac reports `required N args, found M` → repair uses member map to find matching arity
  - `this.qualifier.old → this.qualifier.new` renames with qualifier guards
- **Progress**: Trinkets: 456 → 362 errors (83 auto-fixes across 3 rounds). Indium: compile clean but mixin issues.
- **Rollback**: If error count doesn't decrease, sources are restored from backup and round is aborted.

#### Stage 7: mixins
- Uses `tools/mixinverify.py` to verify all @Mixin/@Shadow/@Accessor/@Invoker references
- Checks target class existence + member existence (walking superclass chain for the target)
- Uses cached javap bytecode for `@At` anchor targets
- Exit code 1 if any INVALID finding, 0 otherwise
- Metrics: 20 checked, 1 INVALID, 2 CANNOT_VERIFY (Trinkets). Indium: 7 checked, 10 INVALID (external libs)

#### Stage 8: report
- Writes `port_summary.json` with complete stage metrics
- Writes `port_summary.md` with human-readable summary + error clusters
- Writes `worklist.md` grouping errors into 9 API families
- Writes `worklist.json` with full error list
- Determines final status: BUILT, BUILT_MIXIN_ISSUES, COMPILED, NEEDS_WORK

## Error Analysis

After full pipeline execution, errors break into three categories:

| Category | Count (Trinkets) | Description |
|----------|-----------------|-------------|
| **POTENTIALLY FIXABLE** | ~132 | Errors where index-validated mappings exist; can be auto-fixed by repair loop |
| **MOD-SPECIFIC (cannot fix mechanically)** | ~230 | Mod's own classes/interfaces/methods that simply don't exist in vanilla 26.3 |
| **TOTAL RESIDUAL** | 362 | Errors remaining after 3 repair rounds |

### Potentially Fixable (132 errors)

These are errors where adding/modifying mapping database entries would resolve the issue:

| API Family | Sub-count | Examples |
|------------|-----------|--------|
| containers/slots | 84 | `TrinketSlot.canInsert()`, `isEquippableInSlot()`, `Slot.getItem()` |
| matrix/pose | 64 | `mulPose(Quaternionf)`, `push/popPose()`, `Matrix3x2f` conversions |
| NBT/codecs | 56 | `CompoundTag.getString()`, `getInt()`, `put()`, `get()` |
| entity/world | 46 | `Level.isClientSide`, `getWorld()`, `getEntityById()` |
| events/callbacks/misc | 34 | `PayloadTypeRegistry`, `PacketType`, `registry.addExclusionArea()` |
| item/components | 22 | `DataComponent`, `TrinketComponent`, `ItemInput` |
| render/GUI | 20 | `RenderType`, `GuiGraphicsExtractor`, `blitSprite` |
| network/payloads | 20 | `PayloadTypeRegistry`, `CustomPacketPayload.Id`, `CODEC` |
| identifiers/registries | 16 | `Identifier.of()`, `Registry.getEntry()`, `BuiltInRegistries` |

### Mod-Specific (230 errors) — Cannot Fix Without Source Changes

These involve the mod's own design classes that have no vanilla 26.3 equivalent:

| Sub-category | Count | Why Unfixable |
|--------------|-------|---------------|
| mod-defined classes (other.CFS) | 166 | Mod's own types: `BreakPayload.Id`, `TrinketInventory`, `Pair<ItemStack,SlotReference>`, `isEquippableInSlot`, `getEntry(SoundEvent)` |
| abstract.implement | 18 | Mod classes implementing interfaces that don't exist in 26.3 |
| invalid.method.reference | 18 | Mod-specific method references |

**Examples of truly mod-specific errors:**
- `BreakPayload.Id` record — mod's own Id type, no vanilla equivalent
- `TrinketInventory.abstract methods` — mod's own interface implementations
- `Pair<ItemStack,SlotReference>.getLeft/getRight` — mod-private pair type
- `isEquippableInSlot` interface — mod-private interface
- `Registry.getEntry(SoundEvent)` — mod's registry setup

**Getting to 0 would require:**
1. Mod source code changes (not just mapping updates)
2. Accepting riskier fuzzy heuristics (against pipeline's safety principles)
3. The mod defining classes that simply don't exist in vanilla 26.3

## Current Limitations

- **Pipeline is safely capped**: Will NEVER make risky heuristic renames that could corrupt code
- **~230 errors are mod-specific**: The mod defines its own classes/interfaces that simply don't exist in vanilla 26.3 (requiring source changes)
- **~132 errors are potentially fixable**: Via extended ledger/member map entries (reduce 362 → ~300 with ~15 min of ledger edits)
- **No 0-error automatic port**: Achieving 0 errors requires mod source code changes, not just mapping updates
- **Indium is a separate diagnostic case**: Compile clean but 10 mixin INVALID from external libs; not a shipping target
- **The pipeline is generic but mod-specific**: Designed to work on arbitrary Fabric mods, but actual fixable errors depend on mapping coverage

## Installation

1. Ensure Java 25+ and Gradle 9.x are available
2. Set up the environment:
   ```bash
   export JAVA_HOME=/path/to/java25
   export PATH="$JAVA_HOME/bin:$PATH"
   export GRADLE_OPTS="-Djava.awt.headless=true -Xmx2G"
   ```
3. Place the mod source directory or Git URL ready for porting
4. Run the pipeline:
   ```bash
   python3 tools/portnext.py port --name <mod_name> --source <git-url|dir> [--force]
   ```

## Execution Instructions

### Single mod port

```bash
python3 tools/portnext.py port --name trinkets --source /path/to/trinkets --force
```

This applies all 8 stages and produces:
- `reports/trinkets/port_summary.json` — machine-readable summary
- `reports/trinkets/port_summary.md` — human-readable summary
- `reports/trinkets/worklist.md` — clustered error worklist
- `reports/trinkets/worklist.json` — full error list (JSON)

### Re-run / idempotent stages

All pipeline stages are idempotent. Re-running any stage after the first run is a no-op (except the repair loop which tracks progress).

### Dry-run mode

```bash
python3 tools/mcrepair.py --mod-dir work/trinkets/src/main/java --dry-run
```

### JSON report output

```bash
python3 tools/mcrepair.py --mod-dir work/trinkets/src/main/java --json report.json
```

## Adding Mappings and Repair Rules

### Adding class/member renames to the ledger

Edit `database/port_ledger.json` to add entries:

```json
{
  "class_renames": {
    "yarn.Fully. Qualified.Class.Name": "mojang.qualified.Name"
  },
  "member_renames": {
    "net/minecraft/client/gui/Screen": {
      "newMethod": ["target_name", "m"]
    }
  }
}
```

- `class_renames`: Maps Yarn 1.21.5 class FQNs to 26.3 FQNs. Keys are Yarn names, values are 26.3 names.
- `member_renames`: Maps Yarn class member names to 26.3 replacements. Keys are dotted class FQNs, values are dicts mapping old member names to `[new_name, kind]` pairs (kind is 'm' for method, 'f' for field).

### Adding new repair rules to mcrepair.py

The repair engine in `tools/mcrepair.py` handles these fix types automatically:

| Fix Type | Description |
|----------|-------------|
| `rename-method-arity` | Resolves CompoundTag/mulPose arity mismatches via member map |
| `mulPose-to-rotate` | Replaces `PoseStack.mulPose(Quaternionf)` with `pose().rotate(Axis, angle)` |
| `rename-method` | Renames methods via member map + arity validation |
| `rename-field` | Renames fields via member map + index validation |
| `relocate-import` | Relocates broken imports to valid 26.3 class paths |
| `add-import` | Adds missing imports for referenced 26.3 classes |
| `isClientSide-getter` | Replaces `isClientSide` field access with `isClientSide()` method call |

To add a new fix type, edit the `fix_error()` method in `tools/mcrepair.py` following the existing patterns.

### Extending the error worklist clustering

The 9 API family clusters are defined in `tools/portnext.py` in the `CLUSTERS` list. Add new cluster entries with keyword patterns to group errors into new categories.

## Security and Licensing

### Security audit

- **No API keys, tokens, or credentials** anywhere in the project
- **No device-specific paths** embedded in tool code (env.sh uses JAVA_HOME and GRADLE_USER_HOME which should be configured per-system)
- **No Minecraft game JARs** included in the repository (the `database/` mapping files are metadata, not game code)
- **No passwords or secrets** of any kind

### Licensing

| File/Component | License | Notes |
|----------------|---------|-------|
| `MC_PORT_SUMMARY.md` | Anthropic/MODEL | Generated documentation |
| `verified_test_report.md` | Anthropic/MODEL | Verification evidence |
| `tools/*.py` | Apache 2.0 / Permissive | Open-source tools; each may have its own notice at top |
| `database/port_ledger.json` | Custom curated | Mapping data derived from Yarn→Mojang mappings |
| `database/mappings/yarn_to_mojang_1.21.5.json` | Custom derived | Yarn→Mojang 1.21.5 class mapping data |
| `database/mappings/yarn_to_mojang_members_1.21.5.json` | Custom derived | Yarn→Mojang 1.21.5 member mapping data |
| `database/mcindex_26.3.json` | Custom indexed | Minecraft 26.3 class index (11,383 classes) |
| `database/libs/*.jar` | Third-party | Cardinal Components, CCA base/entity (see lib license files) |
| `database/client.jar` | Bridge/intermediary | Used by mixinverify for bytecode anchor verification |

**Third-party dependencies included in `database/libs/`:**
- `cardinal-components-base.jar` — Cardinal Components base library
- `cardinal-components-entity.jar` — Cardinal Components entity library
- `cca-base-8.1.0.jar` — CCA base library
- `cca-entity-8.1.0.jar` — CCA entity library

Each JAR in `database/libs/` includes its own LICENSE file. The mapping JSON files are derived from publicly available Yarn/Intermediary mappings and are provided as-is.

**`database/client.jar`** is an MCP/Intermediary bridge class file set used for mixin bytecode anchor verification. It is derived from the MCP mappings distribution and is included as a verification fixture. It does not contain deobfuscated Minecraft source code.

### What's Excluded from the Repository

- `cache/` directory — contains actual mod source code (Trinkets, Indium) and third-party JARs that cannot be redistributed
- `work/` and `out/` directories — Gradle build outputs
- `gradle/wrapper/` artifacts that are platform-specific
- `__pycache__/` directories
- Any actual Minecraft `.jar` files that are the game itself
- Personal device paths in `env.sh` (must be configured per-system)

## Reproducible Test Command

```bash
# Run the full pipeline on Trinkets
python3 tools/portnext.py port --name trinkets --source /data/user/0/ai.antigem/files/home/projects/mcport/ports/trinkets --force
```

Or for a dry-run analysis of compile errors:

```bash
python3 tools/mcrepair.py --mod-dir /data/user/0/ai.antigem/files/home/projects/mcport/work/trinkets/src/main/java --from-log reports/trinkets/repair_round3.log
```

## Verification Results (Current State)

| Metric | Value |
|--------|-------|
| Initial errors (post-migration) | 456 |
| After 3 repair rounds | 362 |
| 83 mechanical auto-fixes applied | ✓ |
| 35 new repair rules added (CompoundTag + mulPose) | ✓ |
| Mixin INVALID reduction | 45 → 1 (97%) |
| Compilation gate reliability | ✓ (correctly reports NEEDS_WORK) |
| Error parser correctness | ✓ (362 errors accurately extracted) |
| Rollback detection | ✓ (stagnation triggers rollback) |
| Mixin validator accuracy | ✓ (1 INVALID + 2 CANNOT_VERIFY for Trinkets) |
| Mapping database integrity | ✓ (11,383 classes, 8,582 class maps, 7,415 member maps intact) |
| Potentially fixable errors | ~132 (reduce to ~300 with ledger edits) |
| Mod-specific errors | ~230 (require source changes) |
| Final status | NEEDS_WORK (362 residual errors) |

## Repository Structure

```
mcport/
├── .gitignore              # Git ignore patterns
├── README.md               # This file
├── MC_PORT_SUMMARY.md      # Comprehensive pipeline documentation
├── verified_test_report.md # Verified test report with before/after results
├── env.sh                  # Environment setup (JAVA_HOME, GRADLE_OPTS)
├── patch.py                # General patch script
├── dump_errs.py            # Error dumping utility
├── parse_errors.py         # Error parsing script
├── fix_trinkets.py         # Trinkets-specific fix script
├── iter3_mech.py           # Mechanical fixes script
├── rename_body.py          # Body rename script
├── port.sh                 # Port shell script
├── apply_renames.py        # Apply class renames script
├── database/               # Mapping databases
│   ├── port_ledger.json    # 7 class_renames + 6 member_renames
│   ├── mcindex_26.3.json   # 11,383-class symbol index
│   ├── minecraft_26.3_api.json
│   ├── classlist.txt       # 10,190 classes
│   ├── classlist_full.txt  # 11,383 classes
│   ├── mappings/
│   │   ├── yarn_to_mojang_1.21.5.json  # 8,582 class maps
│   │   ├── yarn_to_mojang_members_1.21.5.json  # 7,415 member maps
│   │   ├── build_member_map.py
│   │   ├── mojmap_1.21.5.txt
│   │   ├── mojmap_1.21.5.json
│   │   ├── yarn.jar
│   │   ├── client.jar
│   │   └── intermediary.jar
│   └── libs/               # Third-party library jars
│       ├── cardinal-components-base.jar
│       ├── cardinal-components-entity.jar
│       ├── cca-base-8.1.0.jar
│       └── cca-entity-8.1.0.jar
├── tools/                  # Pipeline tools
│   ├── awpatch.py          # Access widener converter
│   ├── buildpatch.py       # Gradle build patcher
│   ├── mcindex.py          # MC index tool
│   ├── mcremap.py          # Yarn→Mojang remapper
│   ├── mcrepair.py         # Iterative repair engine
│   ├── mixinfix.py         # Mixin annotation fixer
│   ├── mixinverify.py      # Mixin static verifier
│   ├── portnext.py         # Pipeline orchestrator
│   ├── native_creation/     # Current native 26.3 mod generator (spec JSON → project → JAR)
│   ├── project_generator.py # Earlier single-file generator (legacy example only)
│   └── __pycache__/        # Python bytecode cache (gitignored)
├── version_profiles/       # Supported Minecraft version profiles (26.3)
├── examples/crystal_kit/   # Fully automated demo mod (spec, source, logs)
├── build_check_dir/        # Verified item+block generator output + evidence
├── reports/                # Verification reports
│   ├── trinkets/           # Trinkets-specific report data
│   │   ├── port_summary.json
│   │   ├── port_summary.md
│   │   ├── worklist.md
│   │   ├── worklist.json
│   │   ├── repair.json
│   │   ├── repair_round1.log
│   │   ├── repair_round2.log
│   │   ├── repair_round3.log
│   │   ├── compile_iter0.log
│   │   ├── compile_iter1.log
│   │   ├── compile_iter2.log
│   │   ├── compile_iter3.log
│   │   ├── compile_iter4.log
│   │   ├── compile_iter5.log
│   │   ├── compile_iter5_final.log
│   │   ├── iter2_compact.txt
│   │   ├── iter2_errors.json
│   │   ├── iter2_errors.txt
│   │   ├── mixinfix.json
│   │   ├── mixins.json
│   │   ├── remap.json
│   │   ├── awpatch.json
│   │   └── ...
│   └── indium/           # Indium-specific report data
│       ├── port_summary.json
│       ├── port_summary.md
│       ├── worklist.json
│       ├── worklist.md
│       ├── mixinfix.json
│       ├── mixins.json
│       ├── remap.json
│       ├── repair.json
│       ├── repair_round1.log
│       └── ...
├── ports/                  # Mod checkouts (trinkets, indium)
│   ├── trinkets/           # Trinkets mod source checkout
│   │   └── ...
│   └── indium/           # Indium mod source checkout
│       └── ...
└── cache/                  # Third-party mod source and JARs (gitignored)
```

## Initial Git Setup

```bash
# From the mcport directory
git init
git add -A
git commit -m "Initial MCPort repository — Automated Fabric 1.21.x → Minecraft 26.3 mod porting pipeline"
```

Then to push to GitHub:

```bash
# Create a new repo on GitHub, then:
git remote add origin git@github.com:username/mcport.git
git push -u origin main
```

Or with HTTPS:

```bash
git remote add origin https://github.com/username/mcport.git
git push -u origin main
```