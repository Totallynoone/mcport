# AI Companion

A fully offline, script-based companion for Minecraft 26.3 (Fabric). It walks, follows, stays, collects items, chops wood, mines blocks, fights mobs, hands items over, eats food when hurt and remembers what you told it. There is **no API key, no API URL and no network access** — every command is handled locally by the mod.

## Build

```
gradle build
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
| `/ai status` | Show health, position, mode, active task and inventory (`inventory` alias). |
| `/ai come` | Walk to you using normal pathfinding (never teleports). |
| `/ai follow` | Follow you again when idle. |
| `/ai stay` | Stop all tasks and stay where it is. |
| `/ai stop` | Cancel the current task and clear the queue. |
| `/ai collect [radius]` | Pick up dropped items nearby (default radius = `action_radius`). |
| `/ai chop [count]` | Chop nearby logs and pick up the drops. |
| `/ai mine <block> [count]` | Mine nearby blocks (ids are tab-completed, e.g. `stone`, `oak_log`). |
| `/ai attack <mob> [count]` | Fight nearby mobs (players are never valid targets). |
| `/ai give <item> [count]` | Walk to you and hand over items from its inventory. |
| `/ai sethome` | Set the companion's home at its current position. |
| `/ai home` | Walk back home (`gohome` alias). |
| `/ai remember <text>` | Store a note; the companion recalls it in conversation. |
| `/ai reset` | Clear the companion's remembered context. |
| `/ai despawn` | Remove the companion and drop its inventory. |
| `/ai config` | Show settings (`enabled`, `companion_name`, `action_radius`). |
| `/ai config set <key> <value>` | Change one setting (singleplayer owner or moderator). |
| `/ai config reload` | Reload `config/aicompanion.properties`. |

Right-clicking the companion with an empty hand also prints its health, mode, task and inventory to chat.

## Natural-language examples (`/ai ask ...`)

- `/ai ask follow me`
- `/ai ask stay here`
- `/ai ask come here`
- `/ai ask chop 6 logs`
- `/ai ask mine iron_ore 3`
- `/ai ask kill 2 zombies`
- `/ai ask give me 4 oak_log`
- `/ai ask set home` / `/ai ask go home`
- `/ai ask remember that the diamonds are in the cave`
- `/ai ask what did I say`, `hello`, `thanks`, `tell me a joke`

## Behavior notes

- **No teleporting:** the companion always walks with pathfinding, even when far away. While it exists, a non-persistent chunk ticket keeps a 5×5 chunk area around it loaded so it does not get unloaded when you walk off; the ticket is released on despawn/death.
- **Inventory:** 27 slots. Drops within 3.5 blocks are picked up automatically; `/ai status` or right-click lists contents.
- **Survival:** eats food from its inventory when hurt, equips the best tool for the block being mined and the best weapon from its inventory when fighting.
- **Persistence:** owner, inventory, home position, remembered request/last reply, owner name and settings survive world reloads via entity NBT.
- **Offline:** removing the old API settings from an existing `config/aicompanion.properties` is automatic; legacy keys (`api_url`, `api_keys`, `model`, `trigger`, ...) are ignored.

## Configuration (`config/aicompanion.properties`)

- `enabled` (true/false)
- `companion_name` (1-32 characters)
- `action_radius` (4-32 blocks)

## Limitations

- The companion uses normal pathfinding and can get stuck on complex terrain; a task times out after a while.
- A task cannot resume across a server restart.
- It cannot use water, boats, portals, crafting tables or chests.
