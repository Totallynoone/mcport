# Residual compile worklist (grouped by API family)

Total residual javac errors: **698**

## render / GUI extraction (30)

- `no suitable method found for blit((id)->Rend[...]ture),Identifier,int,int,int,int,int,int,int,int)` × 4
- `cannot find symbol: method guiOpaqueTexturedBackground(Identifier) @ class RenderType` × 4
- `no suitable method found for blit((id)->Rend[...]ture),Identifier,short,short,int,int,short,short,int,int)` × 4
- `cannot find symbol: method guiTextured(Identifier) @ class RenderType` × 4
- `no suitable method found for blit((id)->cust[...]Layer,Identifier,short,short,int,int,short,short,int,int)` × 2
- `cannot find symbol: method drawString(Font,Component,int,int,int,boolean) @ variable context of type GuiGraphicsExtractor` × 2
- `cannot find symbol: variable DrawMode @ class VertexFormat` × 2
- `cannot find symbol: variable FLOAT @ class UniformType` × 2
- `cannot find symbol: variable MATRICES_SNIPPET @ class RenderPipelines` × 2
- `cannot find symbol: variable FOG_SNIPPET @ class RenderPipelines` × 2

Examples:
- `GuiTexture.java:35` — `context.blit((id) -> RenderType.guiOpaqueTexturedBackground(texture),`
- `GuiTexture.java:35` — `context.blit((id) -> RenderType.guiOpaqueTexturedBackground(texture),`
- `GuiTexture.java:47` — `context.blit((id) -> RenderType.guiOpaqueTexturedBackground(texture),`
- `GuiTexture.java:47` — `context.blit((id) -> RenderType.guiOpaqueTexturedBackground(texture),`
- `GuiTexture.java:66` — `context.blit((id) -> RenderType.guiTextured(texture),`
- `GuiTexture.java:66` — `context.blit((id) -> RenderType.guiTextured(texture),`
- `GuiTexture.java:82` — `context.blit((id) -> RenderType.guiTextured(texture),`
- `GuiTexture.java:82` — `context.blit((id) -> RenderType.guiTextured(texture),`

## NBT / CompoundTag / codecs (138)

- `cannot find symbol: method getOrCreateTagBuilder(TagKey<Item>) @ class ItemTagProvider` × 90
- `cannot find symbol: variable RULE_TNT_EXPLODES @ class GameRules` × 8
- `cannot find symbol: method getOrCreateTagBuilder(TagKey<Block>) @ class BlockTagProvider` × 6
- `cannot find symbol: class FabricDataOutput @ package net.fabricmc.fabric.api.datagen.v1` × 4
- `cannot find symbol: class FabricTagProvider @ package net.fabricmc.fabric.api.datagen.v1.provider` × 4
- `package FabricTagProvider does not exist` × 4
- `cannot find symbol: method getRegistryManager()` × 4
- `method does not override or implement a method from a supertype` × 4
- `cannot find symbol: class FabricDataOutput @ class BlockTagProvider` × 2
- `cannot find symbol: class FabricDataOutput @ class ItemTagProvider` × 2

Examples:
- `BlockTagProvider.java:3` — `import net.fabricmc.fabric.api.datagen.v1.FabricDataOutput;`
- `BlockTagProvider.java:4` — `import net.fabricmc.fabric.api.datagen.v1.provider.FabricTagProvider;`
- `BlockTagProvider.java:10` — `public class BlockTagProvider extends FabricTagProvider.BlockTagProvider {`
- `BlockTagProvider.java:11` — `public BlockTagProvider(FabricDataOutput output, CompletableFuture<HolderLookup.Provider> registriesFuture) {`
- `ItemTagProvider.java:3` — `import net.fabricmc.fabric.api.datagen.v1.FabricDataOutput;`
- `ItemTagProvider.java:4` — `import net.fabricmc.fabric.api.datagen.v1.provider.FabricTagProvider;`
- `ItemTagProvider.java:10` — `public class ItemTagProvider extends FabricTagProvider.ItemTagProvider{`
- `ItemTagProvider.java:11` — `public ItemTagProvider(FabricDataOutput output, CompletableFuture<HolderLookup.Provider> completableFuture) {`

## identifiers / registries (14)

- `cannot find symbol: class RegistryKey @ class ArmorTrimPatternEntry` × 2
- `cannot find symbol: method dimension(ResourceKey<Item>) @ class Properties` × 2
- `method getKey in interface Registry<T> cannot be applied to given types;` × 2
- `cannot find symbol: class RegistryKey @ class TrimPattern` × 2
- `cannot find symbol: variable RegistryKeys @ class TrimPattern` × 2
- `cannot find symbol: variable Registries @ class ItemRegistry` × 2
- `cannot find symbol: variable Registry @ class ItemRegistry` × 2

Examples:
- `TrimPattern.java:40` — `private record ArmorTrimPatternEntry(Identifier id, RegistryKey<TrimPattern> key, Item templateItem) {}`
- `ItemEvents.java:36` — `new Item.Properties().dimension(RegistryKeyOf.item(identifier))`
- `GroupTabRegister.java:38` — `BuiltInRegistries.CREATIVE_MODE_TAB.getKey(),`
- `TrimPattern.java:36` — `RegistryKey<TrimPattern> key = RegistryKey.of(RegistryKeys.TRIM_PATTERN, identifier);`
- `TrimPattern.java:36` — `RegistryKey<TrimPattern> key = RegistryKey.of(RegistryKeys.TRIM_PATTERN, identifier);`
- `TrimPattern.java:55` — `return Registry.register(Registries.ITEM, identifier,`
- `TrimPattern.java:55` — `return Registry.register(Registries.ITEM, identifier,`
- `TrimPattern.java:40` — `private record ArmorTrimPatternEntry(Identifier id, RegistryKey<TrimPattern> key, Item templateItem) {}`

## containers / screens / slots (8)

- `package net.minecraft.client.gui.screen does not exist` × 2
- `package DownloadingTerrainScreen does not exist` × 2
- `cannot find symbol: method onDisconnect(setScreen [...]true)) @ variable client of type Minecraft` × 2
- `cannot find symbol: method getSlotForHand(InteractionHand) @ class LivingEntity` × 2

Examples:
- `ClientInfo.java:4` — `import net.minecraft.client.gui.screen.DownloadingTerrainScreen;`
- `ClientInfo.java:61` — `public void joinWorld(ClientLevel worldToEnter, DownloadingTerrainScreen.WorldEntryReason worldEntryReason){`
- `ClientInfo.java:58` — `client.onDisconnect(setScreen != null ? setScreen : new PauseScreen(true));`
- `TntBlockPreset.java:106` — `stack.hurtServer(1, player, LivingEntity.getSlotForHand(hand));`
- `ClientInfo.java:4` — `import net.minecraft.client.gui.screen.DownloadingTerrainScreen;`
- `ClientInfo.java:61` — `public void joinWorld(ClientLevel worldToEnter, DownloadingTerrainScreen.WorldEntryReason worldEntryReason){`
- `ClientInfo.java:58` — `client.onDisconnect(setScreen != null ? setScreen : new PauseScreen(true));`
- `TntBlockPreset.java:106` — `stack.hurtServer(1, player, LivingEntity.getSlotForHand(hand));`

## item stack / components (10)

- `cannot find symbol: method getStackInHand(InteractionHand) @ variable player of type Player` × 4
- `cannot find symbol: method setStackInHand(InteractionHand,ItemStack) @ variable player of type Player` × 4
- `cannot find symbol: method onUseWithItem(ItemStack,BlockState,Level,BlockPos,Player,InteractionHand,BlockHitResult)` × 2

Examples:
- `TntBlockPreset.java:100` — `return super.onUseWithItem(stack, state, world, pos, player, hand, hit);`
- `ItemEvents.java:82` — `ItemStack stack = player.getStackInHand(hand);`
- `ItemEvents.java:85` — `player.setStackInHand(hand, stack);`
- `ItemEvents.java:97` — `ItemStack stack = player.getStackInHand(hand);`
- `ItemEvents.java:100` — `player.setStackInHand(hand, stack);`
- `TntBlockPreset.java:100` — `return super.onUseWithItem(stack, state, world, pos, player, hand, hit);`
- `ItemEvents.java:82` — `ItemStack stack = player.getStackInHand(hand);`
- `ItemEvents.java:85` — `player.setStackInHand(hand, stack);`

## entity / world (166)

- `method does not override or implement a method from a supertype` × 20
- `cannot find symbol: method getDimension() @ variable world of type Level` × 10
- `cannot find symbol: variable dataTracker` × 8
- `random has protected access in Level` × 6
- `cannot find symbol: method getFlow()` × 6
- `cannot find symbol: method isSkyVisible(BlockPos) @ variable world of type ServerLevel` × 4
- `cannot find symbol: method isReceivingRedstonePower(BlockPos) @ variable world of type Level` × 4
- `cannot find symbol: variable TNT @ class EntityType` × 4
- `cannot find symbol: method setPosition(double,double,double)` × 4
- `cannot find symbol: method setVelocity(double,float,double)` × 4

Examples:
- `TntEntityPreset.java:34` — `public class TntEntityPreset extends Entity implements Ownable {`
- `TntEntityPreset.java:55` — `public TntEntityPreset(EntityType<? extends TntEntity> entityType, Level world) {`
- `TntEntityPreset.java:92` — `protected Entity.MoveEffect getMoveEffect() {`
- `TntEntityPreset.java:6` — `import net.minecraft.entity.*;`
- `BlockEvents.java:1132` — `world.isSkyVisible(pos) == skyVisible &&`
- `BlockEvents.java:1143` — `&& world.isSkyVisible(pos)`
- `TntBlockPreset.java:49` — `if (world.isReceivingRedstonePower(pos) && primeTnt(world, pos)) {`
- `TntBlockPreset.java:57` — `if (world.isReceivingRedstonePower(pos) && primeTnt(world, pos)) {`

## events / callbacks / misc (332)

- `cannot find symbol: class ObjectMapper @ class EasyJSON` × 26
- `cannot find symbol: class ObjectMapper @ class EasyJSONInstance` × 26
- `cannot find symbol: class JSONObject @ class EasyJSON` × 20
- `cannot find symbol: class JSONObject @ class EasyJSONInstance` × 20
- `cannot find symbol: class TypeReference @ class EasyJSON` × 18
- `cannot find symbol: class TypeReference @ class EasyJSONInstance` × 18
- `method does not override or implement a method from a supertype` × 14
- `cannot find symbol: method getDefaultState() @ variable AIR of type Block` × 10
- `cannot find symbol: class JSONParser @ class EasyJSON` × 10
- `cannot find symbol: class ParseException @ class EasyJSON` × 10

Examples:
- `SoundSource.java:4` — `import net.minecraft.sounds.SoundSource;`
- `TntBlockPreset.java:40` — `public TntBlockPreset(Settings settings, ExtraBlockSettings blockSettings) {`
- `EasyJSON.java:3` — `import com.fasterxml.jackson.core.type.TypeReference;`
- `EasyJSON.java:4` — `import com.fasterxml.jackson.databind.ObjectMapper;`
- `EasyJSON.java:5` — `import com.fasterxml.jackson.databind.SerializationFeature;`
- `EasyJSON.java:6` — `import net.minidev.json.JSONArray;`
- `EasyJSON.java:7` — `import net.minidev.json.JSONObject;`
- `EasyJSON.java:8` — `import net.minidev.json.parser.JSONParser;`
