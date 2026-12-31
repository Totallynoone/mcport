# MCPort AI Companion — Feature Audit (Stale Claims Corrected)

**Repository:** `Totallynoone/mcport`  
**Branch:** `fix/aicompanion-v5.2-verified-repairs`  
**Audited commit (exact):** `7e810b231e0f7468a803d7db9f5e49be395baae2` (`AI companion V5.2: Fix NBT memory, combat retreat, API failover, rate limiter`)  
**Audit date:** 2026-12-31  
**Audit type:** Read-only source audit (no Java/Gradle/manifest/config changes made by this audit)

This report replaces the stale `audit_report.md` content. It describes the **latest committed source at the audited commit**. It does not treat `BUILD SUCCESSFUL`, a JAR hash, or a prior report as proof of runtime functionality.

---

## 1. Scope and evidence rules

**Inspected source files (all AI Companion Java sources):**
- `generated/aicompanion/src/main/java/com/example/aicompanion/AiCompanionEntity.java` (472 lines)
- `generated/aicompanion/src/main/java/com/example/aicompanion/AiCompanionTask.java` (712 lines)
- `generated/aicompanion/src/main/java/com/example/aicompanion/AiCompanionManager.java` (516 lines)
- `generated/aicompanion/src/main/java/com/example/aicompanion/AiCompanionApiClient.java` (462 lines)
- `generated/aicompanion/src/main/java/com/example/aicompanion/AiCompanionTools.java` (306 lines)
- `generated/aicompanion/src/main/java/com/example/aicompanion/AiCompanionConfig.java` (620 lines)
- `generated/aicompanion/src/main/java/com/example/aicompanion/AiCompanionRegistry.java` (98 lines)
- `generated/aicompanion/src/main/java/com/example/aicompanion/AiCompanionCommand.java` (266 lines)
- `generated/aicompanion/src/main/java/com/example/aicompanion/AiCompanionEvents.java` (37 lines)
- `generated/aicompanion/src/main/java/com/example/aicompanion/AicompanionInitializer.java` (20 lines)
- `generated/aicompanion/src/main/java/com/example/aicompanion/AicompanionGameTests.java` (84 lines)
- `generated/aicompanion/src/main/java/com/example/aicompanion/client/AicompanionClient.java` (16 lines)
- `generated/aicompanion/src/main/java/com/example/aicompanion/client/AiCompanionEntityRenderer.java` (34 lines)

**Also inspected (metadata, not modified):** `generated/aicompanion/src/main/resources/fabric.mod.json`, `generated/aicompanion/build.gradle`.

**Status labels used:**
- **Implemented (code path present):** code exists and is wired in source.
- **Partial / incomplete:** code exists but required behavior is missing or not connected.
- **Broken / incorrect:** source shows a defect that prevents the claimed behavior.
- **Scaffolding / metadata only:** data is stored/exposed but not used by runtime behavior.
- **Not runtime-verified:** no execution evidence in this audit.

---

## 2. Actual runtime execution paths (traced)

### 2.1 Startup / registration
`AicompanionInitializer.onInitialize()` (`AicompanionInitializer.java:14-20`) loads config (`AiCompanionConfig.load()`), registers entity (`AiCompanionRegistry.register()`), registers commands (`AiCompanionCommand.register()`), registers events (`AiCompanionEvents.register()`). Client side registers model layer/renderer (`AicompanionClient.java:12-15`, `AiCompanionEntityRenderer.java`).

### 2.2 Player chat -> AI request
`AiCompanionEvents.register()` subscribes to `ServerMessageEvents.CHAT_MESSAGE` (`AiCompanionEvents.java:20-32`). It calls `AiCompanionManager.triggerPrompt(message.signedContent())`; if empty prompt after trigger it sends usage message; otherwise calls `AiCompanionManager.request(sender, prompt)`. `SERVER_STOPPED` clears manager state (`onServerStopped()`).

`AiCompanionManager.triggerPrompt()` (`AiCompanionManager.java:57-84`) matches configured trigger prefix case-insensitively and requires end/whitespace boundary.

`AiCompanionManager.request()` (`AiCompanionManager.java:86-153`) checks enabled, prompt length, URL validity, empty current key, pending-per-player lock (`PENDING`), finds companion in same dimension, builds system+history+user messages, marks pending, calls `startRound()`.

### 2.3 Request -> HTTP -> tool loop
`startRound()` (`AiCompanionManager.java:231-308`) builds settings/tools/wire messages. It computes RPM spacing using `System.nanoTime()` and `lastRequestNanos`. If not enough time elapsed, it submits a worker task to `EXECUTOR` that sleeps `delayMillis` (`Thread.sleep`) then calls `AiCompanionApiClient.chat()` and marshals result back with `server.execute(...)`. If spacing is satisfied, it calls `AiCompanionApiClient.chat()` **directly in the current thread** and then marshals result via `server.execute(...)`. It updates `lastRequestNanos` after scheduling/submission.

`AiCompanionApiClient.chat()` (`AiCompanionApiClient.java:130-330`) validates URL, selects Gemini vs OpenAI-compatible request format, sends HTTP via JDK `HttpClient`, parses response. For OpenAI-compatible responses it returns a `JsonObject` containing `text` and/or `tool_calls` (`AiCompanionApiClient.java:287-304`).

`AiCompanionManager.onRoundResult()` (`AiCompanionManager.java:309-420`) handles null player, failure, assistant content/tool calls. On failure it classifies provider error by string contains (`provider`, `API key`, `401`, `403`, `429`), conditionally switches key when `failureCount >= MAX_FAILURES_BEFORE_SWITCH`, clears pending, replies error. On success it parses content/tool calls; if tool calls exist it echoes assistant message, executes each tool via `AiCompanionTools.execute(...)`, appends tool results, and schedules next round (max `AiCompanionConfig.max_tool_rounds`). If no tool calls it stores conversation history and replies.

### 2.4 Tool execution -> task queue -> entity tick
`AiCompanionTools.execute()` (`AiCompanionTools.java:220-306`) dispatches the 9 tool names. It validates args, resolves blocks/items/entities where needed, mutates companion state (`setStaying`, `clearTasks`) and enqueues `AiCompanionTask` instances.

`AiCompanionEntity.enqueueTask/getActiveTask/clearTasks` (`AiCompanionEntity.java:222-260`) manage queue. Active task is ticked from entity tick logic (`tick()`/task processing in entity; task state is driven by `AiCompanionTask.tick()` calls from entity). `AiCompanionTask.tick()` (`AiCompanionTask.java:231-248`) age-limits task (`MAX_TASK_AGE=12000`) and dispatches by type to `tickBreakBlock`, `tickAttack`, `tickCollect`, `tickCome`, `tickGive`.

---

## 3. Corrected findings for the four disputed areas

### 3.1 NBT persistence (corrected)

**What code does now:**
- Save (`AiCompanionEntity.addAdditionalSaveData`, `AiCompanionEntity.java:386-401`): saves `RememberedTarget` (String), `MemoryTimeout` (Int), `HasMemory` (Boolean), `Personality` (String), `Profession` (String), `HomeX/Y/Z` (Int), `Staying` (Boolean), inventory.
- Load (`AiCompanionEntity.readAdditionalSaveData`, `AiCompanionEntity.java:403-471`): loads owner UUID; reads `HasMemory` with `input.getString("HasMemory")` then `Boolean.parseBoolean(...)` (`AiCompanionEntity.java:414-418`); when `HasMemory` is present and true it loads `RememberedTarget` and clears memory if target is empty (`AiCompanionEntity.java:420-433`); when `HasMemory` is present and false it clears memory (`AiCompanionEntity.java:435-439`); when `HasMemory` is absent (old-save path) it activates memory only if `RememberedTarget` is present and non-empty (`AiCompanionEntity.java:440-453`); loads `Personality`/`Profession` as raw strings with no validation (`AiCompanionEntity.java:454-463`); loads home coords/staying/inventory.

**Audit judgment:**
- **Partial / incomplete.** The "empty target should not activate memory" guard exists in code paths (`isEmpty()` checks).
- **Broken / incorrect type handling.** `HasMemory` is saved with `putBoolean` but loaded via `getString` + `Boolean.parseBoolean`, while `Staying` uses `getBooleanOr`. This is inconsistent and not evidence-correct for boolean NBT reading.
- **Scaffolding / metadata only (validation claim).** Personality/profession are not validated against allowed values on save or load; values are persisted/assigned as-is.
- **Not runtime-verified.** No executed persistence round-trip test.

### 3.2 Combat retreat (corrected)

**What code does now:**
- Fields exist: `isRetreating`, `retreatCooldown`, `retreatTarget` (`AiCompanionTask.java:70-72`). Only `isRetreating` and `retreatCooldown` are used; `retreatTarget` is declared but never referenced (`rg` shows declaration only).
- In `tickAttack()` (`AiCompanionTask.java:489-575`), when health <= 30% and not retreating with a living target, it sets `isRetreating=true`, `retreatCooldown=20` (`AiCompanionTask.java:523-527`). While retreating it decrements cooldown; when cooldown <= 0 it computes a direction away from target and calls `entity.getNavigation().moveTo(entity.getX()+rx*6, entity.getY()+ry*0, entity.getZ()+rz*6, 1.0F)`, then clears `isRetreating/retreatCooldown` and returns (`AiCompanionTask.java:529-553`). During cooldown it stops navigation and returns.

**Audit judgment:**
- **Partial / incomplete.** Retreat trigger and cooldown fields are wired into combat tick.
- **Broken / missing claimed behavior.** No BlockPos destination selection, no ground-support check, no clearance check, no navigability check, no fallback destination search, no persisted retreat destination use (`retreatTarget` unused). It does not "keep retreating" across ticks after move is issued because it resets `isRetreating=false` immediately after issuing move.
- **Not runtime-verified.** No executed combat retreat test.

### 3.3 API failover (corrected)

**What code does now:**
- `switchCurrentKey()` (`AiCompanionManager.java:155-174`) does not increment `failureCount` (comment says "removed - single source of truth"). It rotates `currentKeyIndex` modulo key count, skips empty keys only while index > 0, resets `failureCount=0`, returns true.
- `onRoundResult()` (`AiCompanionManager.java:309-340`) on error computes `isProviderError` by string matching (`provider`, `API key`, `401`, `403`, `429`) and, if provider error, checks threshold and may switch key/reset counter. It does **not increment `failureCount`** anywhere. On success it does **not reset `failureCount`**. It always replies failure and removes pending (no retry).
- `request()` pre-checks empty current key and tries `switchCurrentKey()` once (`AiCompanionManager.java:103-111`).

**Audit judgment:**
- **Broken / incorrect.** Failover is not functional as claimed: `failureCount` is never incremented on provider failures and never reset on success. Threshold check can never be reached by incrementing.
- **Broken / incomplete key selection.** Empty-key skip loop condition is `while (currentKeyIndex > 0 && empty...)`, so an empty key at index 0 is not skipped.
- **Missing claimed behavior.** No retry of original request with another key. No bounded retry logic. No classification by HTTP status object except string contains in error text.
- **Not runtime-verified.**

### 3.4 Rate limiting (corrected)

**What code does now:**
- `sleepForRateLimits()` (`AiCompanionManager.java:183-191`) only updates `lastRequestNanos = System.nanoTime()`; comment says spacing enforced by startRound.
- `startRound()` (`AiCompanionManager.java:231-308`) computes elapsed nanos vs RPM interval (`60_000_000_000L / rpm_limit`). If under interval, it sleeps on an `EXECUTOR` worker thread (`Thread.sleep(delayMillis)`) then performs HTTP chat and server callback. If interval is satisfied, it performs `AiCompanionApiClient.chat()` directly in the current thread, then posts callback with `server.execute()`. It sets `lastRequestNanos` after either path.

**Audit judgment:**
- **Partial / incomplete.** Delayed path avoids sleeping on server thread.
- **Broken / incorrect claim.** Immediate path blocks the calling thread with HTTP I/O. Because `request()` is triggered from chat event handling (server thread), the immediate path can block the server thread (including first request when `lastRequestNanos` is 0 / spacing satisfied).
- **Missing claimed behavior.** No `ScheduledExecutorService` rate scheduler, no request reservation/queue bound (`MAX_PENDING` not present), no QPS enforcement logic, no atomic reservation. Uses fixed thread pool `EXECUTOR` (`newFixedThreadPool(2)`).
- **Not runtime-verified.**

---
## 4. Player-facing commands (all `/ai` subcommands)

Source: `AiCompanionCommand.java:31-60` (registration), handlers below.

| Command | Permission | Implementation | Actual behavior (source) | Status |
|---|---|---|---|---|
| `/ai spawn` | any player | `spawn()` lines 88-125 | Finds existing owned companion; if same dimension teleports/stops staying; if other dimension clears tasks/drops inventory/discards old entity; spawns new via `AiCompanionRegistry.spawnFor`; sets owner; sends message. | Implemented (not runtime-verified) |
| `/ai ask <message>` | any player | `ask()` lines 127-136 | Requires player, forwards greedy message to `AiCompanionManager.request`. | Implemented (not runtime-verified) |
| `/ai status` | any player | `status()` lines 138-176 | Requires companion, prints health/pos/follow-state/active task/queue/inventory summary. | Implemented (not runtime-verified) |
| `/ai come` | any player | `come()` lines 178-192 | Clears tasks, sets not staying, enqueues `AiCompanionTask.comeToOwner()`. | Implemented (not runtime-verified) |
| `/ai follow` | any player | `follow()` lines 194-207 | Sets not staying (does not clear tasks). | Implemented (not runtime-verified) |
| `/ai stay` | any player | `stay()` lines 209-223 | Clears tasks and sets staying. | Implemented (not runtime-verified) |
| `/ai stop` | any player | `stop()` lines 225-239 | Clears tasks; reports count. | Implemented (not runtime-verified) |
| `/ai reset` | any player | `reset()` lines 241-251 | Clears conversation history for player (`AiCompanionManager.reset`). | Implemented (not runtime-verified) |
| `/ai despawn` | any player | `despawn()` lines 253-269 | Clears tasks, drops inventory contents, discards entity. | Implemented (not runtime-verified) |
| `/ai config` | moderator or singleplayer owner (`canConfigure`) | `configShow()` lines 271-279 | Shows `AiCompanionConfig.describe()` and last errors. | Implemented (not runtime-verified) |
| `/ai config reload` | moderator or singleplayer owner | `configReload()` lines 281-295 | Reloads config file, refreshes companion names. | Implemented (not runtime-verified) |
| `/ai config set <key> <value>` | moderator or singleplayer owner | `configSet()` lines 297-316 | Sets config key; does not echo secret value; refreshes names on `companion_name`. | Implemented (not runtime-verified) |

Also player-facing chat trigger: messages starting with configured trigger (`@ai` default) are intercepted (`AiCompanionEvents.java:20-32`, `AiCompanionManager.triggerPrompt`).

---

## 5. LLM tools (all 9 exposed) and implementation verification

Source: definitions in `AiCompanionTools.toolDefinitions()` (`AiCompanionTools.java:28-116`); execution in `AiCompanionTools.execute()` (`AiCompanionTools.java:220-306`).

| Tool | Schema/args | Execution path | Verified against implementation | Status |
|---|---|---|---|---|
| `get_status` | no args | returns `getStatus(companion)` JSON (health/pos/task/queue/staying/inventory) | Yes (`AiCompanionTools.java:230-231`) | Implemented |
| `follow_player` | no args | `companion.setStaying(false)` | Yes (232-234) | Implemented |
| `come_to_player` | no args | `clearTasks()`, `setStaying(false)`, enqueue `COME` task | Yes (239-243) | Implemented |
| `stay` | no args | `clearTasks()`, `setStaying(true)` | Yes (235-238) | Implemented |
| `chop_tree` | `count` int 1-16 | enqueues `CHOP_TREE` task | Yes (244-248) | Implemented |
| `mine_block` | `block` string required, `count` int 1-16 | validates block id via `AiCompanionTask.resolveBlock`; enqueues `MINE_BLOCK` | Yes (249-260) | Implemented |
| `attack_nearest` | `target` string required, `count` int 1-8 | validates entity id exists; rejects player/self companion; enqueues `ATTACK` | Yes (261-277) | Implemented |
| `collect_items` | `radius` int 1..`action_radius` default 8 | enqueues `COLLECT` task | Yes (278-282) | Implemented |
| `give_items` | `item` string required, `count` int 1-64 | validates item id, checks inventory has item, enqueues `GIVE` | Yes (283-300) | Implemented |

**Tool/result protocol notes:** tool calls are only parsed from OpenAI-compatible response shape (`choices[0].message.tool_calls` / `message.content`) in `AiCompanionApiClient.chat()` (`AiCompanionApiClient.java:262-305`). Gemini response parsing returns only text (`candidates[0].content.parts[0].text`) (`AiCompanionApiClient.java:235-261`, `333-360`) and never emits `tool_calls`.

---

## 6. Task types (all) and whether they actually execute

Source: `AiCompanionTask.Type` (`AiCompanionTask.java:38`) = `CHOP_TREE, MINE_BLOCK, ATTACK, COLLECT, COME, GIVE`.

| Task type | Factory/constructor | Queued by | Tick execution path | Actually executes logic? | Notes |
|---|---|---|---|---|---|
| `CHOP_TREE` | `chopTree()` line 137 | `chop_tree` tool | `tick()` -> `tickBreakBlock()` (241) | Yes, code path exists | Breaks blocks tagged logs; collects drops. Not runtime-verified. |
| `MINE_BLOCK` | `mineBlock()` line 141 | `mine_block` tool | `tick()` -> `tickBreakBlock()` (241) | Yes | Validates block; mines matching block type. Not runtime-verified. |
| `ATTACK` | `attack()` line 146 | `attack_nearest` tool | `tick()` -> `tickAttack()` (242) | Yes | Targets nearest matching entity type within radius; has low-health retreat block (partial/broken as described). Not runtime-verified. |
| `COLLECT` | `collect()` line 151 | `collect_items` tool | `tick()` -> `tickCollect()` (243) | Yes | Finds nearest item entity and absorbs into inventory. Not runtime-verified. |
| `COME` | `comeToOwner()` line 155 | `come_to_player` tool / `/ai come` | `tick()` -> `tickCome()` (244) | Yes | Navigates to owner; teleports when very far (`OWNER_TELEPORT_SQR`). Not runtime-verified. |
| `GIVE` | `give()` line 159 | `give_items` tool | `tick()` -> `tickGive()` (245) | Yes | Moves items to owner inventory when near. Not runtime-verified. |

No other task types exist in source. No crafting/fishing/farming/building/sleeping/eating task types are present.

---

## 7. AI provider protocol and tool-call compatibility (actual)

Source: `AiCompanionApiClient.java`.

| Provider/path | Detection | Request format actually sent | Auth/header | Response parsing | Tool-call compatibility |
|---|---|---|---|---|---|
| OpenAI-compatible chat completions | default (non-Gemini URL) | JSON body with `model`, `messages`, `tools`, `tool_choice:auto`, `stream:false` (`AiCompanionApiClient.java:175-190`) | `Authorization: Bearer <key>` when key present (`206-214`) | Reads `choices[0].message`; extracts `content` and `tool_calls` (`262-305`) | **Implemented for OpenAI-compatible response shape** (not runtime-verified) |
| Gemini generateContent (Google endpoint) | URL contains `generativelanguage.googleapis.com` (`139`, `77`) | Body with `contents:[{parts:[{text:userText}]}]` only; no tools/messages/tool_calls (`142-173`) | `X-goog-api-key: <key>` (`208-210`) | Reads `candidates[0].content.parts[].text` (`235-261`, `333-360`) | **No tool-call support in source** (tools not sent; tool calls not parsed) |
| Local/loopback endpoints | `isLocalEndpoint()` (`95-128`) detects localhost/127/::1/.local/private ranges | Same as above based on URL | same | same | No special tool behavior; only endpoint classification exists |

**Important mismatch:** the manager always sends tools (`AiCompanionTools.toolDefinitions()`) into `AiCompanionApiClient.chat()`, but Gemini branch ignores `tools` and returns only text. Therefore Gemini cannot execute MCPort tool calls with current code.

---

## 8. Configuration (actual)

Source: `AiCompanionConfig.java`.

Selected keys/defaults (from fields): `enabled=true`, `api_url=https://api.openai.com/v1`, `api_keys` empty array length 4, `currentKeyIndex=0`, `failureCount=0`, `MAX_FAILURES_BEFORE_SWITCH=2`, `model=gpt-4o-mini`, `trigger=@ai`, `companion_name=Companion`, `extra_instructions=""`, `request_timeout_seconds=45`, `rpm_limit=15`, `tpm_limit=250000`, `rpd_limit=500`, `qps_limit=1000`, `action_radius=16`, `max_tool_rounds=8`, `max_history_turns=6`.

Validation exists in setters/load (`isValidUrl`, endpoint checks, numeric clamps etc.). Config is loaded from `config/aicompanion.properties`; `reload()` reads file. `describe()` intentionally redacts secrets. Runtime usage is mixed: some values are actively used (trigger, api_url/model/key/timeout/radius/rounds/history), rate limit values are partially used (RPM in `startRound`; TPM/RPD/QPS not enforced by logic).

---

## 9. Automated test inventory (actual source)

Source: `AicompanionGameTests.java` (84 lines). **Total `@GameTest` methods: 3**.

| Test method | What it checks | Execution evidence in this audit |
|---|---|---|
| `testAiCompanionApiEndpoint` (lines 20-41) | `AiCompanionApiClient.endpoint()` for Gemini URL unchanged and OpenAI base URL gets `/chat/completions` appended | No runtime execution evidence. Not run here. |
| `testAiCompanionIsLocalEndpoint` (lines 42-57) | `AiCompanionApiClient.isLocalEndpoint()` true for loopback/local and false for public OpenAI URL | No runtime execution evidence. Not run here. |
| `testAiCompanionConfig` (lines 58-83) | Defaults/config values (`companion_name`, `api_url`, rpm/tpm/rpd/qps limits) | No runtime execution evidence. Not run here. |

**Not present in source (despite prior claims):** `testAiCompanionMemoryRoundTrip`, `testAiCompanionCombatRetreat`, `testAiCompanionApiFailover`, `testAiCompanionRateLimits`. No mock-HTTP failover/retry tests, no persistence round-trip tests, no retreat behavior tests were found.

`fabric.mod.json` declares `fabric-gametest` entrypoint (`AicompanionGameTests`), but `build.gradle` has no gametest run task configured in this file. This audit does not claim tests passed.

---

## 10. Functioning gameplay vs metadata/scaffolding/broken

**Implemented gameplay paths (code present, not runtime-verified):** spawn/despawn/status/follow/stay/come/stop/reset commands; chat trigger -> AI request; OpenAI-compatible API request/response parsing; 9 tools dispatch; 6 task types tick and mutate world/inventory/navigation; inventory pickup/drop/give; owner follow/teleport support.

**Metadata/scaffolding or not used as claimed:** `personality`, `profession`, `homeX/Y/Z`, `rememberedTarget/memoryTimeout/hasMemory` are stored in entity fields/NBT but not used by AI planning/behavior decisions; `profession`/`personality` not validated; `retreatTarget` unused.

**Broken/incomplete (verified by source):** NBT boolean/string mismatch for `HasMemory`; failover counter never increments and no success reset/no retry; retreat missing destination validation/ground-clearance/navigability/persistent target use; rate limiter immediate path can block server thread; Gemini tool-calling unsupported.

---

## 11. Remaining implementation defects (current HEAD)

1. `AiCompanionEntity.readAdditionalSaveData()` reads `HasMemory` via `getString` while save uses `putBoolean` (`AiCompanionEntity.java:389`, `414-418`) — boolean read/write mismatch.
2. Personality/profession are not validated on load/save (`AiCompanionEntity.java:390-393`, `454-463`).
3. `retreatTarget` is never used; retreat has no validated destination search/ground/clearance/navigability checks (`AiCompanionTask.java:72`, `523-556`).
4. Retreat resets `isRetreating=false` immediately after issuing move, so retreat is not a persistent state machine (`AiCompanionTask.java:549-553`).
5. `switchCurrentKey()` does not increment failure count; `onRoundResult()` never increments `failureCount` and never resets it on success (`AiCompanionManager.java:159-174`, `320-339`).
6. Failover has no request retry with next key; it only replies failure (`AiCompanionManager.java:335-338`).
7. Empty-key skip loop ignores index 0 (`AiCompanionManager.java:164-168`).
8. `startRound()` executes HTTP chat directly on calling thread when spacing is satisfied (`AiCompanionManager.java:296-308`), which can block server thread.
9. Rate limiting has no ScheduledExecutorService/no bounded pending queue/no QPS enforcement (`AiCompanionManager.java:35-39`, `231-308`).
10. Gemini path does not send tools and does not parse tool calls (`AiCompanionApiClient.java:142-173`, `235-261`).
11. Only 3 GameTests exist; no runtime execution evidence; claimed V5.2 tests absent (`AicompanionGameTests.java`).

---

## 12. Documentation update / publication notes

- This file (`audit_report.md`) was updated to match audited commit `7e810b231e0f7468a803d7db9f5e49be395baae2`.
- The audit is documentation-only; no Java/Gradle/manifest/config source files were modified by this audit.
- A companion JAR may exist in Downloads for convenience, but JAR hash/build success is not used as proof of runtime behavior in this report.
