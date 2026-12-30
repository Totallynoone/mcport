# Scripted Companion (Minecraft 26.3, Fabric)

A working helper mob that takes plain chat orders. It needs **no AI model, no API key and no internet**. All behavior is server-side Java.

This folder is a complete, compiled and GameTest-verified reference. Another AI or mod can copy the code.

## Where to find it

- Repo: <https://github.com/Totallynoone/mcport>
- Branch: `native-creation-fixes-gametests`
- Folder: `examples/companion`

```bash
git clone --branch native-creation-fixes-gametests https://github.com/Totallynoone/mcport.git
cd mcport/examples/companion
```

It is a normal Gradle project. You need JDK 25 and internet access for the first build.

```bash
./gradlew build                                   # makes build/libs/companion-1.0.0.jar
./gradlew runGameTest -PnativeCreationGameTests=true
```

The Gradle wrapper uses Gradle 9.9.4. If you use your own Gradle, run `gradle build` and `gradle runGameTest -PnativeCreationGameTests=true`.

## Verified results

- Build: `gradle build` -> `BUILD SUCCESSFUL`, JAR `companion-1.0.0.jar`.
- GameTests: `gradle runGameTest -PnativeCreationGameTests=true` -> **9/9 passed** in ~5 s.
  - Parser: 46 input checks.
  - Phrase library: 86 keys, 554 lines, every key has 5 or more variants, no duplicates.
  - Spawn + chat phrases on request.
  - "get me stone" -> walks to stone, breaks it, drops cobblestone at the owner.
  - "chop a tree" -> breaks 3 stacked oak logs, drops 3 oak logs at the owner.
  - "follow me" -> walks to the owner.
  - "give me your items" -> drops the backpack at the owner.
  - "guard me" -> finds a zombie, walks to it and kills it.
- Dedicated server boot with only Fabric API + this JAR: mod loads, `/companion` commands register, clean stop.

**Not tested:** anything in a graphical client. The renderer compiles (vanilla zombie model), but nobody has looked at it on screen. Chat typing from a real player was not tested; `/companion say <text>` uses the same parser path.

## Files

| File | Role |
| --- | --- |
| `src/main/java/com/example/companion/CompanionMod.java` | Mod init: entity type, attributes, `/companion` commands, chat listener. |
| `src/main/java/com/example/companion/CompanionEntity.java` | `PathfinderMob` body: owner, backpack, speech, save data. No vanilla goals. |
| `src/main/java/com/example/companion/CompanionBrain.java` | Task state machine: wander, follow, stay, come, gather, deliver, explore, guard, dance. |
| `src/main/java/com/example/companion/CompanionParser.java` | Turns chat text into a `CompanionRequest`. Add new requests here. |
| `src/main/java/com/example/companion/CompanionRequest.java` | Request record and type enum. |
| `src/main/java/com/example/companion/CompanionPhrases.java` | 86 phrase keys, 554 lines, `{item}` / `{count}` placeholders. |
| `src/main/java/com/example/companion/CompanionClient.java` | Client entry point: registers the renderer. |
| `src/main/java/com/example/companion/CompanionRenderer.java` | Renders with the vanilla zombie model and texture. |
| `src/main/java/com/example/companion/CompanionGameTests.java` | 9 real server GameTests. |
| `src/main/resources/fabric.mod.json` | Mod metadata and entry points. |
| `src/main/resources/assets/companion/lang/en_us.json` | Entity name. |
| `phrases.txt` | All 554 phrase lines in plain text, for editing or reuse. |
| `build.gradle`, `settings.gradle`, `gradlew` | Loom build for Minecraft 26.3 and Fabric API 0.170.0+26.3. |

## Requests the parser understands

| Say this (examples) | Task |
| --- | --- |
| get me wood, chop a tree, bring logs | Walk to nearest log tag block, break upward in reach, drop logs at owner. |
| get me stone, I need cobblestone | Break base-stone blocks (8), drop cobblestone at owner. |
| get me ore, go mining, bring diamonds | Break ore-tag blocks (4), drop at owner. |
| get me food, harvest crops, I want apples | Break mature crop-tag blocks (6), drop at owner. |
| mine sand, get me dirt, mine sandstone | Look up the block in the registry, break 6, drop at owner. |
| give me your items, drop your stuff | Drop the whole backpack at the owner. |
| come here, over here | Walk to the owner, then wander. |
| follow me, stay close | Stay within ~4 blocks and make small wander trips. |
| stay, wait here, don't move | Hold position. |
| wait, hold on | Hold position (different phrase). |
| wander, roam | Walk around the owner at 2.5-8 blocks, pause 60-180 ticks. |
| explore, scout the area | Walk 8-22 blocks from current spot, return after 45 s or 34 blocks. |
| guard me, protect me | Follow owner, attack monsters within 10 blocks of the owner. |
| status, what are you doing | Report task, carried items and speech count. |
| help, what can you do | List abilities. |
| hello, thanks, bye, dance | Social lines and a 45-tick spin. |
| stop, cancel | Cancel current task, go back to wandering. |

Gather logic in one paragraph: scan a box around the companion (radius 16-20) for the nearest matching block that has a standable neighbor; walk to the neighbor; if the block is within reach (eye to block center <= 5.47), count down break ticks and call `Block.getDrops(...)` + `level.destroyBlock(pos, false, mob, 512)`; add drops to the backpack; logs chain upward while in reach. When the count is reached, the backpack is full, or no more blocks exist, walk to the owner, spawn `ItemEntity` stacks at the owner with 0 pickup delay, say a delivery line, clear the backpack.

## Exact 26.3 API notes (learned by compiling and running)

- Item/block IDs: `Identifier.fromNamespaceAndPath(ns, path)`. Registries use `ResourceKey` and `Registry.register`.
- Entity type: `EntityType.Builder.of(CompanionEntity::new, MobCategory.CREATURE).sized(0.6F, 1.85F).clientTrackingRange(10).build(COMPANION_KEY)`.
- **Attributes:** use `Mob.createMobAttributes()` as the base. An empty `AttributeSupplier.builder()` crashes at spawn with `Can't find attribute minecraft:waypoint_transmit_range`. Register with `FabricDefaultAttributeRegistry.register(type, CompanionEntity.createAttributes())`.
- **Do not name a method `getBrain()`** on a `LivingEntity`: it clashes with vanilla `getBrain()` returning `Brain<?>`. Use `getCompanionBrain()`.
- **Swing:** `mob.swing(InteractionHand.MAIN_HAND, SwingAnimation.DEFAULT)` for work; `mob.swingForAttack(InteractionHand.MAIN_HAND)` for combat. The 1-argument `swing(hand)` does not exist.
- **Look:** `mob.getLookControl().setLookAt(entityOrXyz, yaw, pitch)`; `mob.lookAt(entity, yaw, pitch)` also exists. There is no `LookControl.lookAt`.
- **Move entity:** `entity.snapTo(x, y, z, yaw, pitch)` (or `setPos`). The old `moveTo(x, y, z, yaw, pitch)` is gone.
- **Chat event:** `ServerMessageEvents.CHAT_MESSAGE.register((message, sender, params) -> ...)`, text = `message.signedContent()`.
- **Commands:** `CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) -> ...)`; `source.sendSuccess(() -> Component.literal(...), false)`.
- **Drops without item entities:** compute `Block.getDrops(state, serverLevel, pos, null, entity, ItemStack.EMPTY)` first, then `serverLevel.destroyBlock(pos, false, entity, 512)`.
- **Save data:** `ValueOutput.store("key", ItemStack.CODEC.listOf(), list)`, `ValueInput.read("key", ItemStack.CODEC.listOf())`, `putString` / `getString`.
- **ItemEntity:** `new ItemEntity(level, x, y, z, stack)`, `setPickUpDelay(0)`, `setThrower(mob)`, `level.addFreshEntity(item)`.
- **GameTest:** annotation is `net.fabricmc.fabric.api.gametest.v1.GameTest`; it uses `maxTicks`, not `timeoutTicks`. `helper.makeMockPlayer(GameType.SURVIVAL)` gives a player; set its position with `snapTo`. `helper.succeedWhen(() -> helper.assertTrue(cond, msg))` retries until the assertion passes.
- **`EntityType.ZOMBIE` does not exist.** Look up types with `BuiltInRegistries.ENTITY_TYPE.getValue(Identifier.fromNamespaceAndPath("minecraft", "zombie"))`.
- **Giving items:** spawning `ItemEntity` at the owner's feet lets a real player pick them up. Mock players in GameTests do not pick items up, so tests check the item entities.

## How to add more requests

1. Add a value to `CompanionRequest.Type`.
2. Add matching words or phrases in `CompanionParser.parse` (order matters: check specific phrases before generic words).
3. Handle the type in `CompanionBrain.handleRequest`.
4. Add 5+ phrase variants in `CompanionPhrases` for every new key.
5. Add parser checks and, when useful, a GameTest in `CompanionGameTests`.

## Known limits

- The body uses the vanilla zombie model. A player model needs a custom renderer or skin code that was not verified here.
- Tall trees: only logs within reach (eye to block center <= 5.47 blocks) are taken. The companion does not pillar up or jump.
- It does not craft, place blocks, build shelters, open chests, trade, use tools for speed, or fight with weapons. Melee damage uses its attack attribute (4.0).
- It breaks blocks with bare hands (break time is a fixed formula on block hardness), and it does not use a tool slot.
- Crops are broken as blocks; only blocks in `#minecraft:crops` match.
- Block matching for `mine <word>` uses registry ID or a suffix match (for example `oak_log` or `log`). Unknown words get the "I do not understand" reply.
- Chat is parsed for every message from a player who owns a companion within 32 blocks. In multiplayer that could catch normal chat; add a prefix check if needed.
- The companion does not pick up items from the ground and does not store a home position.
