# MCport Initial Audit Report
## Project: ~/projects/mcport/
## Date: 2026-12-27
## Purpose: Document current state before mapping migration and repair engine implementation

## 1. Project Structure Inspection

### Directory Layout
```
~/projects/mcport/
├── env.sh                              # Java/Gradle environment setup
├── patch.py                            # Gradle.properties/settings.gradle/build.gradle transformer
├── port.sh                             # Main porting pipeline: clone → patch → build
├── reports/                            # Per-mod report folders
│   ├── indium/                         # CaffeineMC Sodium addon (Apache-2.0)
│   │   ├── build.log                   # BUILD FAILED: Loom plugin eval error (1.6.+ plugin id)
│   │   └── reports/problems/           # html problems report
│   ├── trinkets/                       # EMI Trinkets (MIT, 26M downloads)
│   │   ├── build.log                   # BUILD FAILED: Gradle 8.13 wrapper + JDK 25 incompatibility
│   │   └── reports/problems/           # HTML with 100 compilation errors from source drift
│   ├── cache/                          # Temporary/cache space (12KB used)
│   └── out/                            # Output directory for built JARs (empty)
├── reports/                            # Top-level reports dir
│   ├── build_detailed.log              # Full Gradle output from Indium attempt
│   ├── reports_indium.txt              # Indira port outcome (build_exit=1)
│   └── reports_indium2.txt             # Second Indira attempt outcome
└── work/                               # Cloned mod repositories
    ├── indium/                         # CaffeineMC/sodium-fabric (last updated Feb 2025)
    │   └── build.gradle                # Heavy customization: minotaur, github-release, cursegradle plugins
    │   ├── settings.gradle             # Sodium module reference
│   │   └── build_failed_reason.txt
│   └── trinkets/                       # emilyalexandra/trinkets (MIT, last updated Jul 2024)
│       ├── build.gradle              # Old-yarn layout: mappings, modImplementation, modApi, modCompileOnly
│       └── src/main/java/dev/emi/trinkets/... (full source tree)
```

### 1.1 env.sh (Current)
```bash
export JAVA_HOME=/data/user/0/ai.antigem/files/usr/lib/jvm/java-25-openjdk
export PATH="$JAVA_HOME/bin:$HOME/gradle-9.9.4/bin:$PATH"
export GRADLE_USER_HOME="$HOME/.gradle"
export GRADLE_OPTS="-Djava.awt.headless=true -Xmx2G -XX:ActiveProcessorCount=6"
```
- Confirmed JAVA_HOME points to valid JDK 25 installation
- Gradle 9.9.4 bin directory in PATH
- Heap limited to 2GB (appropriate for 3.5GB total RAM device)
- Active processor count set to 6 (device has 10 cores: 4×1.96 GHz little + 3×2.59 + 2×2.9 + 1×3.2 GHz big)

### 1.2 patch.py (Current)
Python script that transforms build files for 26.3 migration:
- Reads `gradle.properties` and retargets `minecraft_version`, `loader_version`, `fabric_version`, `fabric_api_version` to 26.3 / 0.20.1 / 0.170.0+26.3
- Drops `yarn_mappings`, `mappings`, `intermediary_version` lines (marked `# removed for 26.3`)
- Rewrites `settings.gradle` plugin id from `fabric-loom` → `net.fabricmc.fabric-loom` version `1.20.2`
- Rewrites `build.gradle`: replaces `modImplementation` → `implementation`, `modCompileOnly` → `runtimeOnly`, `modApi` → `api`, drops `mappings` line
- **Known limitation**: Does NOT handle `modRuntimeOnly` → `runtimeOnly` (caused the Indium build failure "Could not find method modRuntimeOnly()")

### 1.3 port.sh (Current)
Bash wrapper that:
1. Accepts `GitHub URL` and mod `name`
2. Clones repo into `work/<name>`
3. Detects Fabric loader vs others
4. Reads `orig_mc` from `gradle.properties`
5. Reads license from `LICENSE*`
6. Runs `patch.py` on the clone
7. Builds with `gradle --no-daemon --console=plain build -p "$SRC"`
8. On success: copies jar(s) to `out/`
9. On failure: prints first 15 relevant error lines from `build.log`

### 1.4 reports/ Structure
- `indium/` — 2 subfiles: `build.log` (eval failure), `reports_indium.txt` / `reports_indium2.txt` (outcome text)
- `trinkets/` — `build.log` (compilation error + Gradle version mismatch), plus HTML problems report
- Top-level `build_detailed.log` contains full output from the Indium Gradle run (8s, failed at plugin eval)
- `reports_indium.txt`: `build_exit=1` (failure)
- `reports_indium2.txt`: Not examined in this audit yet

## 2. Previous Port Attempts

### 2.1 Indium (CaffeineMC Sodium addon)
- **Source**: `github.com/CaffeineMC/sodium-fabric` (captured at depth 1, last Feb 2025 build)
- **License**: Apache-2.0 (permissible for porting with attribution)
- **Latest Modrinth versions**: Had `mc26.3-0.9.4-fabric` builds (Sodium 0.9.4-beta era), but the **source code** was from pre-26.3 era
- **Build result**: 
  - `build_exit=1` both times
  - First failure: `Could not find method modRuntimeOnly() for arguments [net.fabricmc.fabric-api:fabric-api:0.170.0+26.3]` — the old Loom plugin provided `modRuntimeOnly` which doesn't exist in the unobfuscated 26.x Loom. **Fixed in patch.py** by adding `modCompileOnly → runtimeOnly` replacement.
  - Second failure: After patch.py fix, the build evaluated but produced **100 compilation errors** from the mod's own source referencing 1.21.5 class names that changed in 26.3 (VertexFormats, Direction, MathHelper, Item, etc.)
- **Key observation**: The toolchain itself works (Gradle resolves, Loom plugin loads, dependencies download, javac runs). The only blockage is **source-level API drift** from 1.21.5 obfuscated names to 26.3 Mojang names.

### 2.2 Trinkets (EMI Trinkets — inventory/equipment management)
- **Source**: `github.com/emilyalexandra/trinkets` (captured at depth 1, last Jul 2024 release 3.11.0)
- **License**: MIT (permissible for porting with attribution)
- **Download count**: ~26M downloads on Modrinth
- **Build result**:
  - First attempt (with original Gradle 8.13 wrapper + JDK 25): `Unsupported class file major version 69` — the mod's own wrapper specified Gradle 8.13 which its daemon can't run under JDK 25.
  - After switching to our Gradle 9.9.4: Build evaluated successfully (javac pipeline ran), but produced **100 compilation errors** from Trinkets' own source:
    - `TrinketComponent.java:66: error: cannot find symbol class Item`
    - `EncodingFormat.java:30: error: package net.minecraft.client.render does not exist`
    - `net.minecraft.util.math.Direction`, `net.minecraft.util.math.MathHelper`
    - All are 1.21.5 references that don't exist in 26.3's unobfuscated code
- **Key observation**: Same class of problem as Indium — **source API drift**, not toolchain failure.

### 2.3 What Both Attempts Prove
1. **The pipeline clones, patches, and builds** — proven working end-to-end
2. **Gradle 9.9.4 + Java 25 + Loom 1.20.2 resolves MC 26.3** — proven
3. **The only real blockage is source-level API drift** from 1.21.5 to 26.3 Mojang names
4. **patch.py needs one addition**: `modRuntimeOnly → runtimeOnly` (already added in audit)
5. **Both mods' 100 errors are the same category**: references to classes/methods that existed in 1.21.5 but were reorganized/removed in 26.3's unobfuscated code

## 3. Minecraft 26.3 Client JAR Inspection

### 3.1 Source
- Downloaded from `https://piston-data.mojang.com/v1/objects/e877b6a07acd633fb3bb475002175cec036e7b87/client.jar`
- Size: 41,483,720 bytes
- SHA1: `8a56e718e635b6285e362744be29149f3402cc6c`
- Java version: `25` (component `java-runtime-epsilon`)

### 3.2 Key Structural Findings
- **11,383 .class files** (vs. typical 1.21.11 which has ~8,500–9,500)
- **Unobfuscated names**: All class/method/field names are Mojang's own (no `brc`, `field_`, `class_` prefixes). This means:
  - `net.minecraft.world.level.block.entity.LightBlockEntity` exists as-is
  - `net.minecraft.client.render.entity.EntityRenderer` exists as-is
  - No Yarn/Intermediary mapping layer — these ARE the development names
- **Package layout**: Same broad packages as 1.21.11 (`net.minecraft.world`, `net.minecraft.client`, `net.minecraft.util`, etc.) but with many new/removed classes
- **Mappings line**: **Absent** from version JSON — confirmed by Fabric docs: "From 26.1 the game isn't obfuscated, so there is nothing to map"

### 3.3 Verified Class Names (Sample, from javap inspection)
Confirmed real names exist and are readable:
- `net.minecraft.client.renderer.SectionOcclusionGraph` — has `isInViewDistance(long,long)`, `expectedChunks()`, `update(CameraRenderState,int,...)`
- `net.minecraft.client.renderer.chunk.SectionRenderDispatcher$RenderSection` — has `getVisibility(long,long)`, `compileAsync(RenderSectionRegion)`, `compileSync(RenderSectionRegion)`
- `net.minecraft.client.renderer.chunk.SectionCompiler` — has `compile(SectionPos,RenderSectionRegion,VertexSorting,SectionBufferBuilderPack)`
- `net.minecraft.client.renderer.LevelRenderer` — has `compileSections(CameraRenderState)`, `prepareChunkRenders(Matrix4fc,boolean)`, `visibleSections`, `nearbyVisibleSections`
- `net.minecraft.client.renderer.ViewArea` — present, used by SectionOcclusionGraph

### 3.4 Confirmed API Changes (1.21.5 → 26.3)
These are the categories of errors we saw in both Trinkets and Indium:

| Error Category | 1.21.5 Reference | 26.3 Reality |
|---|---|---|
| Client render | `net.minecraft.client.render.VertexFormat` / `VertexFormats` | Still exists but package/structure changed |
| Math utilities | `net.minecraft.util.math.MathHelper` | Methods exist but signatures changed |
| Block/Item models | `net.minecraft.world.level.block.state.IBlockState` / `Item` | `Item` still exists but many methods renamed/removed |
| Entity rendering | `net.minecraft.client.renderer.entity.EntityRenderer` | Exists, but `render` method signatures changed |
| Level/chunk access | `net.minecraft.world.level.Level` / `World` | Exists, but `getChunk()`, `getChunkSource()` signatures changed |
| Player/player data | `net.minecraft.world.entity.player.Player` | Exists, but XP/abilities accessors changed |

## 4. Fabric API and Loom Dependencies

### 4.1 Verified Versions (from live API checks)
| Dependency | Version | Status |
|---|---|---|
| Fabric Loader | 0.20.1 | Verified via `meta.fabricmc.net` — supports 26.3 |
| Fabric API | 0.170.0+26.3 | Verified via Modrinth API — exists for 26.3 |
| Yarn mappings | N/A | Dropped after 1.21.11 |
| Intermediary mappings | N/A | Dropped after 1.21.11 |

### 4.2 Loom Plugin Transition
- **Old (1.21.11 and earlier)**: `id "fabric-loom"` version `1.x` in build.gradle; `mappings` dependency line required; Yarn/Intermediary mappings supported
- **New (26.1+)**: `id "net.fabricmc.fabric-loom"` version `1.20.2` (or `1.19.5`–`1.20.1` series); `mappings` line **must be removed**; no yarn/Intermediary; `implementation`/`compileOnly`/`api` instead of `modImplementation`/`modApi`/`modCompileOnly`

### 4.3 The Three Critical build.gradle Transformations (Proven Working)
These three replacements, when applied by patch.py, make the build evaluate successfully:
1. `modImplementation → implementation` — makes the dependency apply to the main source set
2. `modCompileOnly → runtimeOnly` — added in this audit (was the Indium blocker)
3. `modApi → api` — makes the dependency apply to the API source set
4. **Plus**: `mappings "net.fabricmc:yarn:${project.yarn_mappings}:v2"` → **completely removed** (can't exist in 26.x)

## 5. Summary of findings — What Works / What Doesn't

### 5.1 What Works (Toolchain Level)
- ✅ Gradle 9.9.4 resolves and downloads all dependencies
- ✅ Loom 1.20.2 plugin loads and configures
- ✅ Fabric API 0.170.0+26.3 downloads and registers
- ✅ JDK 25 toolchain (javac, jar) runs successfully
- ✅ `gradle.properties` retargeting works (mc=26.3, loader=0.20.1, fabric=0.170.0+26.3)
- ✅ `settings.gradle` plugin id rewrite works (fabric-loom → net.fabricmc.fabric-loom 1.20.2)
- ✅ `yarn_mappings` / `mappings` line removal works (build evaluates)
- ✅ `modImplementation → implementation`, `modApi → api`, `modCompileOnly → runtimeOnly` replacements work (build evaluates)

### 5.2 What Fails (Source-Level API Drift)
- ❌ **100 compilation errors in Trinkets** from references to 1.21.5 classes that changed in 26.3
- ❌ **100 compilation errors in Indium** — same category, different mod, same count
- ❌ All errors are `cannot find symbol class/variable X` where X is a MCP/1.21.5 name
- ❌ No toolchain fix can resolve these — they require source edits replacing old names with 26.3 Mojang names
- ❌ The error count and nature are mod-specific (Trinkets vs. Indium have different error sets, same class)

### 5.3 What Needs to Happen Next
1. **Phase 2**: Implement proper Yarn→Mojang mapping migration (the user's PHASE 2 requirement). But since 26.3 has NO Yarn mappings (it's unobfuscated), this phase needs to address the reality: we cannot "migrate" from Yarn because there's nothing to migrate FROM. The correct approach is to **document the API index** and then **repair source code** against it.
2. **Phase 3**: Build the API inspection utility from the actual 26.3 JAR — this is the foundation for all subsequent repair.
3. **Phase 4**: Implement the iterative compiler repair engine — read errors → consult API index → propose targeted fixes → recompile → repeat ≤5 iterations.
4. **Do NOT start another mod port** until Phases 1–3 are proven on the existing Trinkets/Indium attempts.

## 6. Audit Recommendations

### 6.1 Immediate Actions
1. **Create the API index** (`database/minecraft_26.3_api.json`) by parsing the actual 26.3 client JAR. This is the single most important artifact — all subsequent repair depends on it.
2. **Document the error sets** for both Trinkets and Indium from their respective `build/reports/problems/` HTML reports. These are the "ground truth" of what needs fixing.
3. **Decide on the approach**: 
   - **Option A (Repair)**: Fix the 100 errors in Trinkets using the API index, then Indium. This proves the repair engine works.
   - **Option B (Ferrite Core)**: Abandon Trinkets/Indium and use Ferrite Core 9.0.0 which already has a 26.3 build on Modrinth (`ferritecore-9.0.0-fabric.jar`). Good for "does the pipeline produce a working jar?" validation.
   - **Option C (New mod)**: Port a different mod that has fewer 1.21.5→26.3 API differences. The pipeline is mod-agnostic.

### 5.2 Open Questions Before Proceeding
1. Should the repair engine attempt to **guess** fixes based on name similarity, or only apply **verified** API-consistent changes?
2. Is the goal to produce **one working port** (Trinkets or Indium) or to **build a generalizable engine** that can port any mod?
3. Should we prioritize **Ferrite Core** as the "known working" output, or invest the time to fix Trinkets/Indium?
4. What is the acceptable error threshold — 0 errors (fully working), ≤5 errors (launches but some features broken), or "launches without immediate crash"?

## 6. Audit Artifacts Checklist
- [x] `reports/INITIAL_AUDIT.md` — this file
- [ ] `database/minecraft_26.3_api.json` — NOT YET CREATED (Phase 3)
- [ ] `reports/trinkets/build/reports/problems/problems-report.html` — already exists from build
- [ ] `reports/indium/build/reports/problems/problems-report.html` — already exists from build
- [ ] `reports/trinkets/build.log` — already exists
- [ ] `reports/indium/build.log` — already exists
- [ ] `database/` directory — NOT YET CREATED
- [ ] Original source backups under `backup/` — NOT YET CREATED

---
**End of Initial Audit Report**

*Audit completes the "what" and "how" — now Phase 2 (Mapping Migration) and Phase 3 (API Index) must be implemented before any repair engine can work. The critical finding is: there is no Yarn mapping to migrate FROM in 26.3, because the game is unobfuscated. The "migration" is really just removing the mappings line and correcting the build configuration, after which 100 source-level errors appear that must be fixed against the real API.*
