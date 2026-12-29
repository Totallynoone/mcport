# MCPort — Strategic Repositioning Architecture

## Phase 1 — Repository Baseline (Complete)

**Inspected**: Repository at commit `cc5308a`, master branch, clean working tree.
**Existing pipeline**: 8-stage mod porting system (fetch→buildpatch→remap→wideners→mixinfix→repair→mixins→report).
**Existing tools**: 8 Python files in `tools/`, databases in `database/`, reports in `reports/`.
**Previous experiments**: 4 mods trialed (Baspig-Utils: 840→698 errors; fabric-example-mod: 0 errors INVALID mixins; Hello Mod: 0 errors; Original Mod: 0 errors, 1 file remapped).
**All experiments produce NEEDS_WORK status; none produce a JAR.

---

## 2. STRATEGIC DIRECTION

Reorganize MCPort around two distinct capabilities:

### PRIMARY: Native 26.x Mod Creation (Central Product)

MCPort should primarily become a system that takes a user's mod idea or structured specification and produces a real Minecraft Fabric mod for Minecraft 26.x.

**Capabilities:**
1. Creating new 26.x Fabric mod projects
2. Understanding a user's mod specification
3. Breaking requested functionality into implementable features
4. Identifying the correct APIs for the selected Minecraft version
5. Generating Java source and required resources
6. Generating valid Fabric metadata and build files
7. Compiling the project
8. Diagnosing compiler and build errors
9. Applying controlled repairs
10. Testing the generated mod
11. Producing a real distributable JAR

**Key distinction**: This is NOT a generic mod template generator. It's an extensible, AI-assisted idea-to-working-mod pipeline.

### SECONDARY: Existing Mod Porting (Preserved but Isolated)

Keep the existing porting system as a separate workflow, but it must not dictate the architecture of the entire project.

**Preserved components:**
- Mapping databases (mcindex_26.3.json, yarn_to_mojang_*, port_ledger.json)
- Source analysis infrastructure
- Diagnostics and error classification
- Build orchestration (buildpatch.py, portnext.py)
- Report-generation system (port_summary.md, port_summary.json)
- Repair infrastructure (mcrepair.py, repair loop)

**Requirements:**
- Porting must not dictate the architecture of the entire project
- Keep it as a separate workflow
- Eventually benefit from the same version intelligence, API catalogue, code validation, build engine, and testing infrastructure as native mod creation
- Do not blindly merge the old porting pipeline into the new generator
- Reuse components only after determining that they are reliable

---

## 3. TARGET ENVIRONMENT AND VERSION INTELLIGENCE

**Intended baseline**: Minecraft 26.3, Java 25, Fabric Loader 0.20.1, Fabric API 0.170.0+26.3.

**Verification status**: Must verify actual availability and compatibility of every dependency, plugin, mapping artifact, and build-tool version using authoritative metadata and the repository's real configuration.

**Critical**: Do not silently substitute Java 21, an older Fabric API, a different Loader, or another Minecraft version because it makes an experiment easier.

**Version-specific knowledge is essential**: Do not treat Minecraft 26.x as one interchangeable API.

**26.x version profiles must identify:**
- Exact Minecraft version
- Java requirement
- Loader version
- Fabric API version
- Mappings
- Build plugin
- Other required dependencies

**If support for a particular version has not been verified, mark it unsupported rather than pretending it is supported.**

---

## 4. DESIGN THE NEW CORE ARCHITECTURE

### A. Project Generator

Responsible for creating valid Minecraft 26.x Fabric projects.

**Must generate:**
- Project directories
- Gradle build configuration
- Wrapper configuration where appropriate
- Correct mod metadata
- Entry points
- Java source directories
- Resource directories
- Asset directories
- Required configuration files
- A usable default project structure

**Constraint**: Every generated file must have a reason to exist. Do not create empty placeholder classes just to make the project appear complete.

### B. Mod Specification Engine

Accept a user's mod idea and turn it into an explicit specification.

**Specification should identify:**
- Mod name and mod ID
- Target Minecraft version
- Required mod loader
- Requested features
- Client-side and server-side requirements
- Dependencies
- Resources and assets
- Compatibility requirements
- Features that are not yet supported

**System capability**: Detect ambiguous or contradictory requirements. Do not silently invent behaviour that the user never requested. When a requirement cannot be implemented, explain why and mark it unsupported.

### C. Versioned API Intelligence Engine

**One of the most important parts of the project.**

**Must build an API knowledge system from real evidence, including available:**
- Minecraft source or decompiled artifacts
- Fabric API source and Javadocs
- Official Fabric documentation
- Mapping files
- Dependency metadata
- Method and class descriptors
- Existing working examples
- Compiler and runtime observations

**For each API entry, record:**
- Minecraft version
- Artifact or source
- Namespace
- Signature where available
- Verification status
- Provenance

**Constraint**: Do not treat a method name found in an old mapping file as proof that the method exists in the target version. Do not use a regex match as a substitute for type resolution. Do not generate calls to methods merely because an AI model believes they probably exist. When evidence is incomplete, the generator must say so.

### D. Feature Generation Engine

Modular system for creating individual mod features.

**Potential feature categories:**
- Items and blocks
- Recipes
- Commands
- Entities
- Status effects
- Components and data
- Client-side rendering
- GUIs and screens
- Networking
- World generation
- Configuration
- Events and callbacks
- Mixins, when genuinely necessary

**For every implemented feature category, define:**
1. Its required inputs
2. Its generated Java files
3. Its generated resources
4. Its required dependencies
5. Its relevant API evidence
6. Its build validation
7. Its applicable tests
8. Its limitations

**Priority**: A small number of genuinely working features rather than generating dozens of incomplete templates.

### E. Build Engine

**Must:**
- Use the selected version profile
- Invoke the actual configured build system
- Capture real output and exit codes
- Distinguish dependency-resolution failures from source errors
- Distinguish configuration failures from Java compilation failures
- Identify whether a JAR was actually produced
- Verify that the output artifact exists and is readable

**Critical**: A Gradle configuration failure must never be reported as zero Java errors. A successful build command must not automatically be reported as a successful mod.

### F. Repair Engine

**Preserve useful existing repair functionality where reliable. Improve its correctness.**

**Must:**
- Diagnose the actual error
- Identify the affected source and symbol
- Establish the likely cause using evidence
- Apply the smallest reasonable change
- Preserve unrelated functionality
- Show the patch or diff
- Rebuild after changing source
- Re-run relevant tests
- Stop when evidence is insufficient

**Critical constraints:**
- Do not use broad regex replacements for semantic code changes
- Do not delete functionality just to reduce compiler errors
- Do not add dummy methods, fake implementations, empty classes, no-op callbacks, or placeholder return values to force compilation
- Do not remove mixins, registrations, networking, or other requested features simply because they are difficult to implement
- Do not claim a repair succeeded until the relevant validation has actually run
- Use a bounded repair loop. If the system cannot resolve an error safely, mark it BLOCKED and provide the evidence needed for further work

### G. Verification Engine

**Build verification into the product from the beginning.**

**Must distinguish these statuses:**
- PROJECT_GENERATED
- SOURCE_GENERATED
- BUILD_CONFIG_VALID
- DEPENDENCIES_RESOLVED
- JAVA_COMPILED
- JAR_CREATED
- STATIC_VALIDATION_PASSED
- RUNTIME_SMOKE_TEST_PASSED
- FULLY_VERIFIED
- BLOCKED

**Critical**: Only assign a status when its actual requirements have been satisfied.

**Zero compiler errors does not establish runtime correctness.**
**A valid mixin name does not establish a valid injection target.**
**A generated JAR does not establish that Minecraft can load the mod.**

**Where runtime testing is available, launch the relevant Minecraft environment and inspect actual startup logs and mod loading.**
**When runtime testing is not available, clearly say so.**

---

## 5. THE FIRST REAL MILESTONE: END-TO-END MOD

**Do not spend the entire task designing architecture. Implement a small but real working vertical slice.**

**Required execution (12 steps):**
1. Start with a clean generated project directory
2. Define the mod specification
3. Resolve the exact target version profile
4. Generate the build configuration
5. Generate the Java source
6. Generate the required resources
7. Compile using the intended Java 25 environment
8. Diagnose and repair genuine failures
9. Produce an actual JAR
10. Inspect the resulting artifact
11. Run a Minecraft smoke test if the environment permits
12. Produce an evidence-based report

**Output requirements:**
- A real mod project and a real JAR
- Do not count a template-only project as success
- Do not replace a failed feature with an empty placeholder implementation
- If the environment prevents a runtime test, report the limitation and do not claim runtime verification

---

## 6. BUILD FOR EXPANSION WITHOUT OVERENGINEERING

**The first working milestone should establish a reusable foundation.**

**Should make it possible to add:**
- More feature generators
- Additional 26.x version profiles
- More API knowledge
- More sophisticated mod specifications
- Better diagnostics
- Runtime verification
- Optional AI model providers

**Constraints:**
- Keep AI provider integration separate from the deterministic build and verification core
- The AI can help interpret requirements and author code, but it must not be the authority on whether that code is valid
- The actual compiler, dependency metadata, API evidence, tests, and Minecraft runtime are the authorities
- Do not introduce a mandatory external cloud service or paid API
- Do not introduce large frameworks or new dependencies without demonstrating why they are necessary
- Preserve compatibility with the existing Android ARM64 and terminal-based development environment where practical
- Do not make Ubuntu, PRoot, Docker, or a separate server mandatory without proving that the current environment cannot support the required functionality
- Avoid uploading project files or source code to external services unless explicitly authorized

---

## 7. SECURITY AND REPRODUCIBILITY

**Address from the previous audit:**
- Shell argument injection
- Unsafe path construction
- Path traversal
- Untrusted Gradle scripts
- Unsafe automated patching
- Incomplete rollback
- Missing build artifacts
- Unverified mapping files
- Hidden environment-specific paths
- Dependencies that cannot be reproduced

**Must:**
- Never execute untrusted mod build scripts without an explicit trust boundary
- Not assume a file is valid simply because it exists
- Verify downloaded artifacts and their provenance
- For required external artifacts, provide a reproducible acquisition process and checksums where appropriate
- A fresh clone must be able to follow documented setup instructions and reproduce the supported workflow without depending on invisible local files

---

## 8. TESTING REQUIREMENTS

**Do not create tests that merely confirm the presence of files or the existence of a class.**

**Test actual behaviour wherever possible.**

**Tests for:**
- Project generation
- Mod ID and metadata validation
- Version profile selection
- API evidence lookup
- Source generation
- Resource generation
- Build execution
- Error classification
- Repair behaviour
- Artifact creation
- Unsupported feature reporting

**Must use**: Fixtures and real compilation tests. Keep generated test projects isolated so that one test cannot accidentally use another test's build outputs. Add a clean-clone or reproducible-bootstrap validation. When a test cannot run, say exactly why. Do not substitute an unexecuted test plan for a test result.

---

## 9. IMPORTANT DESIGN RULES (Non-negotiable)

1. **No hallucinated Minecraft APIs**
2. **No fake compatibility**
3. **No hardcoded success reports**
4. **No empty implementations disguised as completed features**
5. **No removing features to make compilation easier**
6. **No silently downgrading the Minecraft or Java target**
7. **No pretending that 26.x versions share identical APIs**
8. **No regex-based semantic code rewriting**
9. **No claiming a mod works without evidence**
10. **No overwriting user work**
11. **No endless repair loops**
12. **No giant speculative rewrite before understanding the existing code**

**If an API cannot be verified, do not invent it.**
**If a feature cannot be implemented, report it as unsupported.**
**If a build fails, report the real failure.**
**If a test is not performed, say it was not performed.**
**A truthful BLOCKED result is better than a fabricated SUCCESS result.**

---

## 10. EXECUTION PLAN

### PHASE 0 — REPOSITORY BASELINE
- Inspect the repository and existing reports
- Produce a concise inventory of the actual architecture, what can be reused, what is broken, and what must be isolated
- Record the initial Git state
- Do not modify source code during this initial inspection

### PHASE 1 — TARGET ARCHITECTURE
- Design the smallest architecture that supports the primary mod-creation workflow
- Show: Existing modules to retain, repair, or isolate; new modules actually required; data flow from user specification to JAR; the verification process
- Do not redesign unrelated parts of the project

### PHASE 2 — IMPLEMENT THE CORE
- Implement the project generator, version profile, specification handling, and build orchestration needed for the first vertical slice
- Do not build a large feature catalogue before the first feature works

### PHASE 3 — FIRST REAL FEATURE
- Implement and test the first real mod-generation workflow
- Produce an actual Minecraft 26.3 Fabric JAR if the verified toolchain permits

### PHASE 4 — VALIDATION AND REPAIR
- Test the generated project, verify the build results, inspect the JAR, and perform runtime validation where possible
- Fix genuine failures
- Do not hide limitations

### PHASE 5 — DOCUMENTATION AND NEXT FEATURES
- Document the actual supported workflow
- Document unsupported capabilities
- Create a prioritized roadmap based on the working implementation, not imaginary future functionality
- Keep the existing mod-porting workflow accessible and separate

---

## 11. DELIVERABLES

At the end of this work, provide:

1. Actual repository architecture after the changes
2. Files created, modified, retained, and removed, with reasons
3. The exact target version profile and evidence for its dependencies
4. The implemented mod-creation workflow
5. The first generated test mod's source directory
6. The actual JAR path, if successfully produced
7. Build logs and exit codes
8. Tests run and their real results
9. Runtime verification status
10. Known limitations
11. Remaining blockers
12. A prioritized next-stage roadmap

**Clearly distinguish implemented capabilities from planned capabilities.**
**Do not claim the entire mod-making machine is complete after the first vertical slice.**

---

## 12. EXECUTION COMMAND

**Start with Phase 0.** Then proceed through the implementation phases.

**Do not stop after writing an architecture document or a roadmap. Implement the first working end-to-end mod-generation workflow in the existing repository.**

**Do not ask me to approve every small implementation decision. Make reversible, evidence-based choices and document them.**

**However, do not perform destructive operations, overwrite existing work, change the target platform, or introduce external uploads without authorization.**

**Your goal is to turn MCPort into a genuinely useful Minecraft 26.x mod creation machine—not a collection of impressive-sounding modules, empty templates, guessed APIs, or misleading success reports.**

**Prioritize one real, verified, generated mod over twenty incomplete features.**