# AI Companion

A fully offline, script-based companion for Minecraft 26.3 (Fabric). It walks, follows, stays, collects items, chops wood, mines blocks, fights mobs with melee weapons or a bow and arrows, hands items over, wears the best armour it can find, raises a shield when threatened, eats food when hurt and remembers what you told it. There is **no API key, no API URL and no network access** — every command is handled locally by the mod.

## Build

```
gradle build
```

GameTests:

```
gradle runGameTest -PnativeCreationGameTests=true
```

## Install

1. Install Fabric Loader 0.20.1+ and Fabric API for Minecraft 26.3.
2. Drop `aicompanion-1.0.0.jar` into your `mods/` folder and start the game.
3. Run `/ai spawn`.

## Commands

Start typing `/ai ` in chat to see every command in the suggestion list; press Tab to complete literals, block/item/mob ids and counts.

| Command | Description |
| --- | --- |
| `/ai spawn` | Summon the companion next to you (or call an existing one to walk over). |
| `/ai ask <message>` | Talk to the companion in normal words (`talk`, `say`, `tell` are aliases). |
| `/ai status` | Show health, position, mode, active task, armour, gear, arrows, waypoints and inventory (`inventory` alias). |
| `/ai come` | Walk to you using normal pathfinding (never teleports). |
| `/ai follow` | Follow you again when idle. |
| `/ai stay` | Stop all tasks and stay where it is. |
| `/ai stop` | Cancel the current task and clear the queue. |
| `/ai collect [radius]` | Pick up dropped items nearby (default radius = `action_radius`). |
| `/ai collect <item> [count]` | Find/gather a resource (full or short id, e.g. `minecraft:oak_wood`) and bring it to you. |
| `/ai mode [mode\|give <item>]` | Show or set the companion's occupation (`occupation` alias). |
| `/ai chop [count]` | Chop nearby logs and pick up the drops. |
| `/ai mine <block> [count]` | Mine nearby blocks (ids are tab-completed, e.g. `stone`, `oak_log`). |
| `/ai attack <mob> [count]` | Fight nearby mobs (players are never valid targets). |
| `/ai give <item> [count]` | Get the resource (from inventory, nearby drops, or by mining/chopping its source block) and hand it to you. Accepts ids like `minecraft:oak_wood`, `minecraft:diamond`, `oak_log`. |
| `/ai sethome` | Set the companion's home at its current position. |
| `/ai home` | Walk back home (`gohome` alias). |
| `/ai waypoint add <name>` | Save a named waypoint (alias `/ai wp`) at your current position. |
| `/ai waypoint list` | List saved waypoints with coordinates. |
| `/ai waypoint remove <name>` | Delete a saved waypoint. |
| `/ai waypoint go <name>` | Walk to a saved waypoint using normal pathfinding (never teleports). |
| `/ai remember <text>` | Store a note; the companion recalls it in conversation. |
| `/ai memory` | Show stored notes and the last request. |
| `/ai reset` | Clear the companion's remembered context. |
| `/ai despawn` | Remove the companion and drop its inventory. |
| `/ai config` | Show settings (`enabled`, `companion_name`, `action_radius`, `auto_respawn`, `chatter`). |
| `/ai config set <key> <value>` | Change one setting (singleplayer owner or moderator). |
| `/ai config reload` | Reload `config/aicompanion.properties`. |

Right-clicking the companion also prints its health, armour, mode, task, worn gear, arrows and inventory to chat.

## Natural-language examples (`/ai ask ...`)

- `/ai ask follow me`
- `/ai ask stay here`
- `/ai ask come here`
- `/ai ask chop 6 logs`
- `/ai ask mine iron_ore 3`
- `/ai ask kill 2 zombies`
- `/ai ask give me 4 minecraft:oak_wood`
- `/ai ask collect 2 diamonds`
- `/ai ask set mode miner` / `/ai ask be a guard`
- `/ai ask add waypoint cave` / `/ai ask go to waypoint cave` / `/ai ask list waypoints`
- `/ai ask set home` / `/ai ask go home`
- `/ai ask remember that the diamonds are in the cave`
- `/ai ask what did I say`, `hello`, `thanks`, `tell me a joke`

## Modes / occupations

Set with `/ai mode <mode>` (or say `/ai ask set mode miner`). Modes run automatically whenever no manual task is active and the companion is not staying (`/ai stay` pauses them; `/ai follow` or `/ai come` resumes them). You can still give direct orders at any time.

| Mode | What it does |
| --- | --- |
| `wanderer` | Default. Follows you at a distance, wanders around nearby and looks around naturally. |
| `miner` | Auto-mines nearby stone, dirt, sand, gravel, netherrack and ores (never digs the block under itself). |
| `lumberjack` | Chops nearby trees and collects the logs. |
| `guard` (alias `attack`) | Attacks nearby hostile mobs automatically. |
| `farmer` | Picks up dropped items around the area. |
| `scout` | Roves a wider radius and gathers dropped items. |
| `quartermaster` (aliases `give`, `courier`) | Finds the chosen resource and hands it to you. Pick the resource with `/ai mode give <item>`, e.g. `/ai mode give minecraft:oak_wood`. |

When idle the companion no longer stares at you: it takes short strolls, glances around at random, and only faces you while actually walking over to talk or hand something over.

## Behavior notes

- **No teleporting:** the companion always walks with pathfinding, even when far away. While it exists, a non-persistent chunk ticket keeps a 5×5 chunk area around it loaded so it does not get unloaded when you walk off; the ticket is released on despawn/death.
- **Appearance:** slim (Alex) player model wearing the bundled Rukia school skin, with a slim armour layer so worn armour renders on top.
- **Inventory:** 27 slots. Drops within 3.5 blocks are picked up automatically; `/ai status` or right-click lists contents.
- **Survival:** eats food from its inventory when hurt, equips the best tool for the block being mined and the best weapon from its inventory when fighting.
- **Armour:** automatically wears the best helmet, chestplate, leggings and boots in its inventory (scored by armour + toughness), swaps them when it finds better gear, shows them on the slim Rukia skin, applies armour points/toughness and takes durability damage on hit.
- **Shield:** keeps a shield in its off hand; when a hostile mob, recent attacker or incoming arrow threatens it, it faces the threat and raises the shield so incoming damage is blocked like a player's shield. It lowers the shield when the danger passes.
- **Bow & arrows:** in combat, if it has a bow and arrows and the target is 3–18 blocks away with line of sight, it draws the bow for ~20 ticks, aims with arrow-drop compensation, fires and consumes an arrow (damaging the bow), then falls back to melee at close range. It picks its own stuck arrows back up.
- **Pathfinding:** opens wooden doors and fence gates, jumps when blocked, avoids lava/fire/cactus-style hazards, backs away from creepers when not fighting, limits cliffs to 2-block drops, and detects being stuck to jump/repath/sidestep. Used for all walking tasks.
- **Waypoints:** named waypoints are stored on the companion, survive reloads and auto-respawn, and are reached on foot with pathfinding. `/ai waypoint go` keeps the companion at the waypoint until `/ai follow`.
- **Auto-respawn:** when the companion dies it drops its inventory (including worn armour and offhand shield) and respawns next to you about 3 seconds later, keeping its mode, resource target, home, waypoints and notes. If you are offline, it waits and respawns when you log back in. Controlled by `auto_respawn`.
- **Chatter:** while idle it occasionally talks on its own (every 30-90 seconds) — random quips plus observations such as nearby mobs, dropped loot, ore, time of day, weather, your health, its mode or a stored note. Controlled by `chatter`.
- **No cheats required:** every `/ai` command is registered without an operator permission requirement; `/ai config` is also allowed for the singleplayer world owner even with cheats off.
- **Persistence:** owner, inventory, home position, waypoints, mode and mode resource, notes, remembered request/last reply, owner name and settings survive world reloads via entity NBT.
- **Offline:** removing the old API settings from an existing `config/aicompanion.properties` is automatic; legacy keys (`api_url`, `api_keys`, `model`, `trigger`, ...) are ignored.

## Configuration (`config/aicompanion.properties`)

- `enabled` (true/false) — enables script replies and chatter
- `companion_name` (1-32 characters)
- `action_radius` (4-32 blocks)
- `auto_respawn` (true/false, default true) — respawn near the owner after dying
- `chatter` (true/false, default true) — occasional idle lines and observations

## Limitations

- The companion uses improved normal pathfinding; extreme terrain (large cliffs, sealed rooms, unloaded/blocked paths) can still stop it and a task times out after a while.
- A task cannot resume across a server restart (pending auto-respawns are saved in world data and do resume).
- It cannot use boats, portals, crafting tables or chests; it can swim short water crossings but is not a boat navigator.
- It only uses a bow when arrows are in its inventory and does not craft arrows or repair gear.
- It does not craft items; resources like planks or ingots can only be handed over if they are already in its inventory or lying on the ground nearby.
