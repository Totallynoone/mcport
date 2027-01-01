# AI Companion — Current Code Review

**Repository:** `Totallynoone/mcport`
**Branch:** `fix/aicompanion-v5.2-verified-repairs`
**Base commit reviewed:** `88b4c3e25208b2ab076e6afa45fb5b7e0a5335e1` ("AI companion: bows, armour, shields, waypoints, improved pathing, slim Rukia skin")
**Review date:** 2027-01-01

This file replaces the previous audit report, which described an older commit (`7e810b2`) and an API-based version that no longer exists on this branch.

## What this version is

The mod is now **script-only and offline**. The API client, tool definitions, chat-event trigger and config API settings were removed. Everything runs through `/ai` commands and the local phrase parser behind `/ai ask`.

## Checks that were run

| Check | Result |
| --- | --- |
| `gradle clean build` | **PASS** — 0 compile errors |
| `gradle runGameTest -PnativeCreationGameTests=true` | **PASS** — runner reported 6 tests passed in 3.3 s |
| JAR content | `aicompanion-1.0.0.jar` (32 entries, 64x64 companion texture) |
| In-game play (client rendering, walking, mining, bow, shield, armour visuals, respawn) | **NOT TESTED** — no Minecraft client or server was run in this review |

GameTests cover: config defaults and validation; rejection of legacy API keys; block/item/entity lookup and task creation rules; modes and resource ids; shield/arrow/armour-score helpers, waypoint encoding, waypoint task and combat flags. They do not simulate world play.

## Bugs found and fixed in this review

1. **Self-defence attacked every tick.** When a mob hit the companion and no attack task was active, it called `doHurtTarget` every tick (about 20 hits per second). Added a 20-tick attack cooldown.
2. **`/ai stay` did not pause modes.** With a mode other than `wanderer`, the companion kept creating automatic tasks and walking while staying. Autonomous mode work now pauses while the companion is staying.
3. **Home at coordinates 0,0,0 was treated as "no home".** Added a saved `HasHome` flag, with an old-save fallback to the non-zero coordinate check.
4. **Auto-eat matched non-food items.** `melon` matched the whole melon block, and `poisonous_potato` was eaten. Food matching is now limited to edible items; golden carrots get their own value.
5. **GameTests could not run.** `build.gradle` had no GameTest configuration. Added the property-guarded `fabricApi { configureTests { ... } }` block.

## Confirmed code paths (by source read)

- **NBT persistence:** owner, staying, memory (`HasMemory`, `RememberedTarget`, `MemoryTimeout`, `LastRequest`, `LastReply`, `OwnerName`, `InteractionCount`), personality, mode, mode item, notes, home, waypoints and inventory are saved and loaded. `HasMemory` uses the boolean getter, matching the boolean writer. Mode is validated through `AiCompanionMode.parse` on load.
- **Tasks:** `CHOP_TREE`, `MINE_BLOCK`, `AUTO_MINE`, `ATTACK`, `COLLECT`, `COME`, `GIVE`, `GO_HOME`, `GO_WAYPOINT` all dispatch to a tick handler. Block breaking needs reach, line of sight, tool choice and break time; drops are collected before the next block. Attack uses a 20-tick cooldown, equips the best weapon, uses a bow at range, and retreats below 30% health for up to 100 ticks.
- **GIVE:** gathers from nearby drops or mines/chops the source block, then walks to the owner and puts items in the owner's inventory; leftover items return to the companion or drop.
- **Armour and shield:** best armour is equipped every 20 ticks from the inventory; `hurtArmor` is overridden and calls `doHurtEquipment`, which `LivingEntity` calls on damage; shield blocking uses `startUsingItem(OFF_HAND)` with an item that has `BLOCKS_ATTACKS`.
- **Auto-respawn:** death drops inventory and worn gear, stores a pending respawn in overworld `SavedData`, and respawns near the online owner after 60 ticks with mode, mode item, notes, waypoints and home restored.
- **Chunk ticket:** radius-2 loading ticket is added around the companion and released on removal.
- **Pathfinding:** opens wooden doors and fence gates, jumps when blocked, sidesteps when stuck, avoids lava/fire/campfires, backs away from creepers outside combat, and never teleports.
- **Commands:** no permission requirement on play commands; `/ai config` requires moderator permission or the singleplayer world owner.

## Known limitations (not bugs, matching README)

- The companion does not craft, use boats/portals/chests or repair gear.
- Tasks do not resume across a server restart (pending auto-respawns do).
- World behaviour (walking, mining, bow aim, shield blocking, armour visuals, Rukia skin) is only checked by reading code; it was not played.
