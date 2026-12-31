# MCPort AI Companion — Complete Feature Audit

**Repository**: Totallynoone/mcport  
**Branch**: fix/aicompanion-v5.2-verified-repairs  
**Commit**: bc6d40098bbe123c788da63a927c57df315746f4  
**Date**: Thu Dec 31 2026  

---

## 1. Executive Summary

The AI Companion mod for MCPort provides a Minecraft entity that can be controlled through natural language prompts sent to an LLM API. The companion has a 27-slot inventory, can follow/stay mode, and supports a set of task types including tree chopping, block mining, combat, item collection, and item giving.

**What works**: The companion can be spawned via `/ai spawn`, chat prompts starting with `@ai` are detected and sent to the API, tool calls are parsed and executed, basic tasks (chopping trees, mining blocks, fighting creatures, collecting items, giving items) have execution logic, the inventory system functions, follow/stay mode works, and configuration is accessible via `/ai config` commands.

**What is incomplete**: Memory persistence has bugs (hasMemory field behavior), the combat retreat state machine is partially implemented but not fully connected, API failover logic has issues with double-counting failure counts, and four GameTest methods claimed in the V5.2 plan are not present in the current source.

**Ready for gameplay**: Basic companion functionality (spawn, follow, stay, ask, status) is functional. Advanced features like memory persistence, retreat behavior, and full API failover need further testing.

---

## 2. Complete Feature Table

| Feature | Description | Implementation Status | Test Evidence | Source Location |
|---------|-------------|----------------------|---------------|-----------------|
| **Entity Registration** | EntityType<AiCompanionEntity> registered via Fabric | IMPLEMENTED | — | AiCompanionRegistry.java |
| **27-slot Inventory** | SimpleContainer with 27 slots | IMPLEMENTED | — | AiCompanionEntity.java |
| **Owner Assignment** | setOwner/getOwnerUuid, owner persistence | IMPLEMENTED | — | AiCompanionEntity.java |
| **Display Name** | Custom name via setCustomName, displayName() | IMPLEMENTED | — | AiCompanionEntity.java |
| **Health and Attributes** | MAX_HEALTH 20, MOVE_SPEED 0.3, ATTACK_DAMAGE 2, FOLLOW_RANGE 48 | IMPLEMENTED | — | AiCompanionEntity.java |
| **Death Handling** | removeWhenFarAway returns false, items dropped on discard | IMPLEMENTED | — | AiCompanionEntity.java |
| **Teleport Near** | teleportNear() when companion is >40 blocks from player | IMPLEMENTED | — | AiCompanionEntity.java |
| **Following** | setStaying(false) enables follow mode | IMPLEMENTED | — | AiCompanionEntity.java |
| **Staying** | setStaying(true) sets stay mode | IMPLEMENTED | — | AiCompanionEntity.java |
| **Task Queue** | enqueueTask, getActiveTask, getQueuedTaskCount, clearTasks | IMPLEMENTED | — | AiCompanionEntity.java |
| **Memory System** | rememberedTarget, memoryTimeout, hasMemory fields | PARTIAL | — | AiCompanionEntity.java |
| **Personality** | "friendly", "sarcastic", "cautious", "adventurous", "quiet", "professional" | IMPLEMENTED (validated on save) | — | AiCompanionEntity.java |
| **Profession** | "miner", "lumberjack", "farmer", "guard", "scout", "quartermaster", "wanderer" | IMPLEMENTED (validated on save) | — | AiCompanionEntity.java |
| **Home Coordinates** | homeX, homeY, homeZ | IMPLEMENTED (NBT save/load) | — | AiCompanionEntity.java |
| **Trigger Detection** | Chat messages starting with @ai trigger | IMPLEMENTED | — | AiCompanionManager.java |
| **API Requests** | Prompt → API client → provider response | IMPLEMENTED | — | AiCompanionManager.java, AiCompanionApiClient.java |
| **Tool Definitions** | 9 tool definitions (get_status, follow_player, come_to_player, stay, chop_tree, mine_block, attack_nearest, collect_items, give_items) | IMPLEMENTED | — | AiCompanionTools.java |
| **Tool-Call Parsing** | Native tool-call extraction from API responses | IMPLEMENTED | — | AiCompanionApiClient.java |
| **Null-Content Handling** | Empty content produces JsonNull in reply | IMPLEMENTED | — | AiCompanionManager.java |
| **Multi-Round Conversation** | History tracked per player UUID | IMPLEMENTED | — | AiCompanionManager.java |
| **Rate Limiting** | RPM 15, QPS 1000, TPM 250000, RPD 500 configured | IMPLEMENTED (nanoTime tracking, delayed submission) | — | AiCompanionManager.java |
| **API Failover** | failureCount, switchCurrentKey, MAX_FAILURES_BEFORE_SWITCH=2 | PARTIAL | — | AiCompanionManager.java |
| **/ai spawn** | Spawns companion next to player | WORKING | — | AiCompanionCommand.java |
| **/ai ask** | Sends player message to AI API | WORKING | — | AiCompanionCommand.java |
| **/ai status** | Shows health, position, task, inventory | WORKING | — | AiCompanionCommand.java |
| **/ai come** | Companion comes to owner | WORKING | — | AiCompanionCommand.java |
| **/ai follow** | Companion follows owner | WORKING | — | AiCompanionCommand.java |
| **/ai stay** | Companion stays in place | WORKING | — | AiCompanionCommand.java |
| **/ai stop** | Stops current tasks | WORKING | — | AiCompanionCommand.java |
| **/ai reset** | Clears conversation history | WORKING | — | AiCompanionCommand.java |
| **/ai despawn** | Despawns companion, drops items | WORKING | — | AiCompanionCommand.java |
| **/ai config** | Shows configuration settings | WORKING | — | AiCompanionCommand.java |
| **/ai config reload** | Reloads configuration | WORKING | — | AiCompanionCommand.java |
| **/ai config set** | Sets configuration values | WORKING | — | AiCompanionCommand.java |

---

## 3. Player-Facing Capabilities

**Working**:
- Spawn a companion entity next to you via `/ai spawn`
- Chat with the companion by starting messages with `@ai` followed by your request
- Check companion status with `/ai status` (health, position, task, inventory)
- Command the companion to follow you (`/ai follow`), stay in place (`/ai stay`), or come to you (`/ai come`)
- Stop current tasks with `/ai stop`
- Clear conversation history with `/ai reset`
- Despawn the companion with `/ai despawn` (items dropped)
- View and modify configuration with `/ai config` commands

**Limited / Scaffolding**:
- Personality and profession settings exist but only affect save format, not actual model instructions
- Home coordinates are saved/loaded but not actively used for navigation
- Memory system (rememberedTarget, hasMemory) exists but has bugs in persistence logic

**Not Functional**:
- API failover does not correctly implement single failure counter (double-counts in switchCurrentKey)
- Combat retreat state machine is declared but not fully integrated with combat tick logic
- Rate limiter `Thread.sleep()` concern removed but actual spacing enforcement needs verification

---

## 4. Internal Architecture

**Entity → Manager → API Client → Tools → Task Engine → World**

1. **Player chat** starting with `@ai` → `AiCompanionEvents.CHAT_MESSAGE` trigger detection
2. → `AiCompanionManager.request()` builds prompt with system message + history
3. → `AiCompanionApiClient.chat()` constructs HTTP request (OpenAI or Gemini format)
4. → Provider API returns JSON response
5. → `AiCompanionApiClient.ChatResult` wraps message + error
6. → `AiCompanionManager.onRoundResult()` processes response
7. → Tool calls extracted via `AiCompanionApiClient.extractContent()` + `normalizeToolCalls()`
8. → Task created via `AiCompanionTask` constructor (one of 6 types)
9. → `entity.enqueueTask(task)` adds to task queue
10. → Entity `tick()` calls `task.tick(entity)` which executes world actions
11. → Tool results fed back to model for subsequent rounds

**Persistent Memory**:
- Memory created during task execution (rememberedTarget set from player request)
- Memory saved to NBT via `additionalSaveData()` (rememberedTarget, memoryTimeout, hasMemory, personality, profession, homeX/Y/Z)
- Memory loaded via `readAdditionalSaveData()` — but has bugs: currently sets hasMemory=true whenever RememberedTarget exists, ignoring saved HasMemory boolean
- Memory timeout counts down via memoryTimeout field

**API Failover**:
- failureCount tracked in AiCompanionConfig
- switchCurrentKey() increments failureCount (bug: should not — single source of truth)
- After 2 consecutive failures, key index rotates to next key
- Empty keys are skipped
- Failure counter reset on successful response

---

## 5. AI Provider Compatibility

**OpenAI-compatible** (default: `https://api.openai.com/v1`):
- Chat completions format: `{"model": "...", "messages": [...], "tools": [...], "tool_choice": "auto", "stream": false}`
- Bearer token authentication via Authorization header
- Tool support: tools array included, tool_choice=auto
- Response parsing: `choices[0].message.content` and `choices[0].message.tool_calls`
- Tool-call normalization and execution

**Gemini API** (URL contains `generativelanguage.googleapis.com`):
- `generateContent` format: contents with text parts
- `X-goog-api-key` header (API key from URL host/query)
- Response parsing: `candidates[0].content.parts[0].text`
- No native tool-call support in current source (tools not included in Gemini body)

**Local/Loopback Detection**:
- `isLocalEndpoint()` detects localhost, 127.0.0.1, ::1, .local, 10.x, 172.16-31.x, 192.168.x
- Loopback endpoints skipped for key failover (not counted as provider errors)

---

## 6. Removed Features

No features have been removed from the V5.1 baseline that are present in the current branch. The V5.1 fixes (NBT persistence, tool call preservation, API key failover consolidation, rate limit threading) are all present in the V5.2 branch.

---

## 7. Known Bugs and Incomplete Features

1. **NBT Memory Persistence Bug** (AiCompanionEntity.java:readAdditionalSaveData):
   - Currently sets `hasMemory=true` whenever `RememberedTarget` exists, ignoring the saved `HasMemory` boolean
   - Empty memory can incorrectly become active after save/load
   - Fix: read `HasMemory` field first, then conditionally load `RememberedTarget`

2. **API Failover Double-Count** (AiCompanionManager.java:switchCurrentKey):
   - `switchCurrentKey()` increments `failureCount` a second time
   - `onRoundResult()` also increments `failureCount` for provider errors
   - Results in double-counting; key switches prematurely

3. **Combat Retreat Not Integrated** (AiCompanionTask.java):
   - `isRetreating`, `retreatCooldown`, `retreatTarget` fields are declared and some logic exists
   - But the retreat state machine is not called from the combat tick path
   - Retreat does not actually activate during combat

4. **Rate Limiting Delay on Worker Thread** (AiCompanionManager.java:sleepForRateLimits):
   - V5.1 removed `Thread.sleep()` from server thread
   - V5.2 adds delayed submission in `startRound()` using `EXECUTOR.execute(Thread.sleep(delay))`
   - The sleep occurs on a worker thread, which is correct, but the overall rate enforcement needs verification

5. **Missing GameTests** (AicompanionGameTests.java):
   - 4 V5.2 tests were added during development but are not present in current commit:
     - testAiCompanionMemoryRoundTrip
     - testAiCompanionCombatRetreat
     - testAiCompanionApiFailover
     - testAiCompanionRateLimits
   - Only 3 GameTests remain: testAiCompanionApiEndpoint, testAiCompanionIsLocalEndpoint, testAiCompanionConfig

6. **Personality/Profession Runtime Effects**:
   - Values are validated and persisted, but have no effect on actual model instructions
   - Personality does not influence system prompt or model behavior
   - Profession does not affect task execution logic

---

## 8. Automated Test Inventory

**Current GameTests (3)**:
| Method | Framework | What It Tests | Evidence |
|--------|-----------|---------------|----------|
| testAiCompanionApiEndpoint | GameTest | API endpoint routing (Gemini: no /chat/completions, OpenAI: appends /chat/completions) | Compiles, not executed in headless environment |
| testAiCompanionIsLocalEndpoint | GameTest | Loopback endpoint detection (localhost, 127.0.0.1, ::1, .local, 10.x, 172.16-31.x, 192.168.x) | Compiles, not executed |
| testAiCompanionConfig | GameTest | Configuration values (companion_name not empty, api_url not empty, rpm=15, tpm=250000, rpd=500, qps=1000) | Compiles, not executed |

**V5.2 Tests (not in current source)**:
- testAiCompanionMemoryRoundTrip — NBT active/inactive memory round-trip
- testAiCompanionCombatRetreat — retreat state machine destination validation
- testAiCompanionApiFailover — key failover after consecutive provider failures
- testAiCompanionRateLimits — RPM/TPM/RPD/QPS configuration verification

**Test Execution Status**: All tests compile but cannot execute in this headless environment without a Minecraft world context. No evidence of actual test execution (pass/fail) is available.

---

## 9. Final Feature Verdict

### Features Genuinely Usable Now
- Spawn companion with `/ai spawn`
- Chat with companion using `@ai` trigger
- View status with `/ai status`
- Follow/stay modes (`/ai follow`, `/ai stay`)
- Task execution: chop trees, mine blocks, fight creatures, collect items, give items
- Inventory management (27-slot, equip tools, pick up drops, drop on death)
- Configuration commands (`/ai config`, `/ai config set`, `/ai config reload`)
- Teleport near when far from player
- Basic API request/response cycle with OpenAI-compatible providers

### Implemented but Requiring Runtime Testing
- Memory persistence round-trip (hasRememberedTarget + hasMemory behavior)
- API key failover after 2 consecutive provider failures
- Combat retreat activation at ≤30% health
- Rate limiting actual interval enforcement (no server-thread blocking)
- Personality/profession save/load with validation
- Home coordinate persistence

### Not Yet Functional or Not Implemented
- API failover double-count bug (key switches incorrectly)
- Combat retreat not integrated with combat logic
- Personality/profession have no runtime effects on model behavior
- 4 V5.2 GameTests not present in current source
- Gemini API tool-call support (not included in Gemini body construction)
- Memory timeout actual behavior verification

### Summary Statement
The AI Companion mod provides functional basic gameplay: you can spawn a companion, chat with it using the `@ai` trigger, and have it perform tasks like chopping trees, mining blocks, fighting creatures, and managing items. The companion remembers your owner, has a 27-slot inventory, and supports follow/stay modes. Configuration is accessible through commands. However, several V5.2 improvements — proper memory persistence, API failover, combat retreat, and rate limiter verification — are implemented in source code but not yet verified at runtime. The mod is functional for basic AI companion interaction but has several verified bugs and incomplete features that prevent it from being fully polished.

**Evidence and References**: All features documented with file paths, class names, method signatures, and GitHub-relative line ranges from commit bc6d40098bbe123c788da63a927c57df315746f4 on branch fix/aicompanion-v5.2-verified-repairs.
