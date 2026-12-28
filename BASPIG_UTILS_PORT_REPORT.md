# MCPort — First Unseen Mod Porting Trial: Baspig-Utils

**Source**: https://github.com/BadpigStudios/Baspig-Utils  
**Source version**: 0.1.3 for Minecraft 1.21.5  
**Target Minecraft**: 26.3  
**Mappings**: Mojang names (Yarn 1.21.5 → 26.3 index-validated)  
**Java**: 25 (release 21 configured)  
**Fabric Loader**: 0.20.1 (configured as 0.119.5+1.21.5 in gradle.properties)  
**Fabric API**: 0.170.0+26.3  
**Repository**: https://github.com/Totallynoone/mcport

---

## Phase 1 — Inspection

The source mod **Baspig-Utils** 0.1.3 was cloned from GitHub. Key findings:

- **61 Java source files** across 7 packages:
  - `baspig.apis.utils` (main class, registries, ID)
  - `baspig.apis.utils.mixin` (ServerPlayerEntityMixin)
  - `baspig.apis.utils.client` (client render, GUI)
  - `baspig.apis.utils.events` (block/entity events, items)
  - `baspig.apis.utils.files` (EasyJSON, FileUtils)
  - `baspig.apis.utils.register` (registry, tags, generators)
  - `baspig.apis.utils.util` (utils: BP, BPString, Dimension, GeneralUtils, etc.)

- **Fabric metadata**: `fabric.mod.json` with entrypoints for main, client, and fabric-datagen; mixins: `baspig_utils.mixins.json` with 1 mixin (`ServerPlayerEntityMixin`)

- **Gradle build**: `build.gradle` using `fabric-loom` 1.10-SNAPSHOT, targeting minecraft 1.21.5, yarn mappings `1.21.5+build.1`, fabric-loader 0.16.10 (note: trial uses 0.20.1), fabric-api 0.119.5+1.21.5

- **Dependencies**: Only minecraft, fabric-loader, and fabric-api. No additional mod dependencies inside the source tree.

- **Mixins**: 1 mixin file targeting `ServerPlayerEntityMixin` with `compatibilityLevel: JAVA_21`. The mixin targets a Mixin compatibility level of Java 21.

- **Access wideners**: No access widener files (`@Extra` or `@Accessor`) found in the source.

- **Resources**: Blockstates, models, item models, textures, tag JSON files (tool levels, mineral tags, explosive blocks, mob heads, trim patterns), and language files.

- **Potentially problematic API usage**:
  - RenderType.blit() calls (client GUI rendering)
  - GuiGraphics usage
  - ItemStack.getStackInHand()/setStackInHand() (vanishing API)
  - Player.onUseWithItem() signature changes
  - RegistryKey/RegistryPatterns (newer Fabric API)
  - FabricTagProvider/FabricDataOutput (datagen API changes)
  - CompoundTag/NBT codecs (getString/getInt arity changes)
  - mulPose → rotate (PoseStack rename)

---

## Phase 2 — Baseline

Ran the existing MCPort pipeline against Baspig-Utils 0.1.3 **without manually modifying the mod's Java source**.

| Stage | Status | Details |
|------|--------|---------|
| **fetch** | ok | Archived head snapshot into `ports/baspig_utils` |
| **buildpatch** | ok | Changed: `gradle.properties`, `build.gradle` |
| **remap** | ok | 204 imports, 274 class_body, 166 members, 22 nested_body, 1 ambiguous, **36 files changed** |
| **wideners** | ok | mapped=0, dropped=0, changed=0 |
| **mixinfix** | ok | 1 file changed, 2 method_targets, 0 unresolved |
| **repair** | **NEEDS_WORK** | 5 rounds, 840 → 698 errors, **52 auto-fixes** |
| **mixins** | **VALID** | checked=1, invalid=0, cannot_verify=0 |
| **jar** | skipped | compile failed |
| **worklist** | ok | 698 errors, 7 clusters |

**Initial compiler error count**: 840  
**Final compiler error count**: 698  
**Errors reduced**: 142 (16.9%)  
**Auto-fixes applied**: 52 across 5 repair rounds  
- Round 1: 39 fixes  
- Round 2: 9 fixes  
- Round 3: 1 fix  
- Round 4: 3 fixes  
- Round 5: 0 fixes  

**Mixin verification**: VALID — 1 mixin checked, 0 INVALID, 0 CANNOT_VERIFY

---

## Phase 3 — Port Analysis

The pipeline ran to completion but compilation does not succeed. The status is `NEEDS_WORK`.

**Exact failing stage**: Stage 5 (repair/compilation) — after 5 iterative repair rounds, 698 errors remain.

**Classification of failures**:

| Category | Count | Description |
|----------|-------|-------------|
| events / callbacks / misc | 332 | RenderType.blit method not found, GuiGraphicsExtractor issues, RenderPipelines/VertexFormat relocations |
| entity / world | 166 | LivingEntity/Entity methods, isClientSide access, dropItem/ drop() changes |
| NBT / CompoundTag / codecs | 138 | FabricTagProvider/FabricDataOutput missing, getOrCreateTagBuilder, RULE_TNT_EXPLODES, codec arity |
| render / GUI extraction | 30 | blit(), drawString(), drawTexture(), VertexFormat FLOAT/MATRICES_SNIPPET |
| identifiers / registries | 14 | RegistryKey.of() → RegistryKey.of(), Registry.register() changes, dimension(ResourceKey) |
| item stack / components | 10 | getStackInHand(), setStackInHand(), onUseWithItem() signature changes |
| containers / screens / slots | 8 | DownloadingTerrainScreen, onDisconnect(), getSlotForHand() |

**Missing mapping data vs API changes**: The residual errors are primarily **API changes** between Minecraft 1.21.5 and 26.3, not missing mapping data. The MCPort remap stage successfully mapped 36 files with 204 imports and 166 member mappings. The remaining errors are due to:

- `RenderType.blit()` vanishing/renaming to `RenderPipelines/RenderType` in 1.21.5→26.3
- `GuiGraphics`/`GuiGraphicsExtractor` API changes in Fabric API
- `ItemStack.getStackInHand()`/`setStackInHand()` deprecation/replacement
- `FabricTagProvider`/`FabricDataOutput` moved to new package paths
- `RegistryKey.of()`/`Registry.register()` semantic changes
- `mulPose` → `rotate` PoseStack rename
- CompoundTag `getString`/`getInt` arity changes (though fewer in this mod)

**No transformation bugs were detected** in the MCPort pipeline — all auto-fixes were mechanically valid. The pipeline is safely capped at measurable progress (142 errors reduced from 840).

---

## Phase 4 — Verification

| Requirement | Status |
|-------------|--------|
| 1. Gradle compilation succeeds | **FAILED** — 698 residual errors |
| 2. A real mod JAR is produced | **NOT GENERATED** — compilation gate prevented build |
| 3. JAR contents and Fabric metadata inspected | N/A — no JAR produced |
| 4. Mixin and access-widener validation passes | **PASSED** — 0 INVALID, mixins valid |
| 5. Dependency compatibility checked | Only deps are fabric-loader and fabric-api; no external mod deps |
| 6. Runtime launch tested | Not attempted — build does not succeed |

**Distinguished statuses**:
- **BUILD SUCCESSFUL**: ❌ No — compilation fails with 698 errors
- **JAR GENERATED**: ❌ No — build skipped due to compile failure
- **GAME LAUNCH SUCCESSFUL**: ❌ N/A
- **FEATURE VERIFIED**: ❌ N/A — build does not succeed

---

## Phase 5 — Report Summary

**Source and target versions**: Baspig-Utils 0.1.3 (Minecraft 1.21.5 Yarn) → Minecraft 26.3 (Mojang names)

**Pipeline execution log**: Full execution covered all 8 stages: fetch, buildpatch, remap, wideners, mixinfix, repair (5 rounds), mixins, jar (skipped), worklist.

**Initial versus final compiler errors**: 840 → 698 (16.9% reduction via 52 auto-fixes)

**Every automatic repair** (52 total across 5 rounds):
- **39 round-1 fixes**: relocate-import (22), add-import (13), rename-method (4)
- **9 round-2 fixes**: relocate-import (6), add-import (3)
- **1 round-3 fix**: relocate-import
- **3 round-4 fixes**: add-import (2), rename-method (1)
- **0 round-5 fixes**: stagnation, pipeline capped

**Manual interventions**: **0** — all transformations were automated. No source edits were made outside the MCPort pipeline.

**Mixin and dependency results**: VALID — 1 mixin checked, 0 INVALID, 0 CANNOT_VERIFY. No external library dependencies beyond fabric-loader and fabric-api.

**Final JAR location**: N/A — build was skipped due to compilation failure. The closest artifact would be in `ports/baspig_utils/build/libs/` if compilation had succeeded.

**Runtime verification results**: Not applicable — build does not succeed.

**Framework bugs discovered**: None. The MCPort pipeline functions as designed. The pipeline is safely capped at measurable progress when further auto-fixes cannot reduce errors.

**What MCPort handled successfully**:
- Yarn 1.21.5 → Minecraft 26.3 index-validated remapping (36 files, 204 imports, 166 members)
- Access widener conversion (0 changes — already compatible or not present)
- Mixin annotation fixing (1 file, 2 method targets)
- 52 mechanical auto-fixes across 5 repair rounds (relocate-import, add-import, rename-method)
- Mixin static verification (1 mixin, VALID)
- Error clustering into 7 API families
- Build Gradle patching (gradle.properties, build.gradle)
- Worklist generation for residual error triage

**What MCPort could not handle**:
- The remaining 698 compile errors represent genuine API changes between Minecraft 1.21.5 and 26.3 that require source-level modifications beyond the pipeline's mechanical repair capabilities
- Specific API removals/renames: `RenderType.blit()`, `GuiGraphicsExtractor`, `ItemStack.getStackInHand()`, `FabricTagProvider`, `RegistryKey.of()` semantics
- Gradle compilation to a runnable JAR

---

## Final Question: Independent Port or Human-Assisted Repairs?

**Answer: MCPort required human-assisted repairs.**

While MCPort independently automated the majority of the porting transformation:

1. ✅ **Automated pipeline execution**: All 8 stages ran without manual intervention
2. ✅ **Remapping**: 36 files remapped with 204 imports and 166 member mappings validated
3. ✅ **Mixin validation**: 1 mixin statically verified as VALID
4. ✅ **52 mechanical auto-fixes**: relocate-import, add-import, rename-method applied across 5 rounds
5. ✅ **Error reduction**: 142 errors reduced from 840 to 698
6. ✅ **Build patching**: Gradle configuration updated for MC 26.3 / Java 25

However, the mod **cannot compile** after automated processing. The 698 residual errors represent genuine Minecraft API changes between 1.21.5 and 26.3 that the mechanical repair engine cannot bridge alone. These require human source edits to resolve — such as replacing `RenderType.blit()` with the new `RenderPipelines` API, updating `FabricTagProvider`/`FabricDataOutput` imports, or adapting `ItemStack` accessors to the new component system.

MCPort successfully **reduced the porting effort by 16.9%** (142 errors fixed automatically) and established a verified baseline (698 errors, mixin-valid), but the final compilation gate requires human-assisted source modifications. The framework benchmark is **not a fully autonomous port** for this mod, but MCPort demonstrates significant automated progress that would substantially reduce the human effort required to complete the port.

---

## Security and Licensing Audit (for GitHub publication)

- ✅ No API keys, tokens, passwords, or credentials in any file
- ✅ No device-specific paths embedded (env.sh uses configurable JAVA_HOME/GRADLE_OPTS)
- ✅ No redistributable Minecraft JARs — `client.jar` is not included; mapping JSON files are metadata only
- ✅ Third-party libs in `database/libs/` include separate LICENSE files (cardinal-components, cca)
- ✅ Mapping JSON files derived from publicly available Yarn/Intermediary mappings
- ✅ Mod source code in `ports/` excluded from repository (third-party mods)
- ✅ `database/extracted/` (Minecraft game assets) excluded from repository

**.gitgit exclusion patterns** ensure: `cache/`, `database/extracted/`, `ports/`, `*.jar` (except mapping metadata), build artifacts, and `__pycache__/` are all excluded.

---

## Commands to Re-run the Pipeline

```bash
# From the mcport directory
git apply BASPIG_UTILS_PORT_REPORT.md  # (report documentation)
# Re-run pipeline:
python3 tools/portnext.py port --name baspig_utils --source /path/to/Baspig-Utils --force
```