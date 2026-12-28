# Residual compile worklist (grouped by API family)

Total residual javac errors: **362**

## render / GUI extraction (20)

- `invalid method reference: method guiTextured() @ class RenderType` × 10
- `cannot find symbol: method getLeft() @ variable pair of type Pair<ItemStack,SlotReference>` × 4
- `TrinketFeatureRenderer is not abstract and does not override abstract method submit(PoseStack,SubmitNodeCollector,int,T,float,float) in RenderLayer` × 2
- `method does not override or implement a method from a supertype` × 2
- `cannot find symbol: method getRight() @ variable pair of type Pair<ItemStack,SlotReference>` × 2

Examples:
- `TrinketFeatureRenderer.java:21` — `public class TrinketFeatureRenderer<T extends LivingEntityRenderState, M extends EntityModel<T>> extends RenderLayer<T, `
- `TrinketFeatureRenderer.java:38` — `@Override`
- `TrinketFeatureRenderer.java:41` — `TrinketRendererRegistry.getRenderer(pair.getLeft().getItem()).ifPresent(renderer -> {`
- `TrinketFeatureRenderer.java:43` — `renderer.render(pair.getLeft(), pair.getRight(), this.getParentModel(), matrices, vertexConsumers,`
- `TrinketFeatureRenderer.java:43` — `renderer.render(pair.getLeft(), pair.getRight(), this.getParentModel(), matrices, vertexConsumers,`
- `TrinketScreenManager.java:278` — `context.blit(RenderType::guiTextured, texture,  x, y, u, v, width, height, 256, 256);`
- `HandledScreenMixin.java:74` — `context.blit(RenderType::guiTextured, slotTextureId, slot.x, slot.y, 0, 0, 16, 16, 16, 16);`
- `HandledScreenMixin.java:76` — `context.blitSprite(RenderType::guiTextured, SLOT_HIGHLIGHT_BACK_SPRITE, this.hoveredSlot.x - 4, this.hoveredSlot.y - 4, `

## matrix / pose stack (64)

- `no suitable method found for mulPose(Quaternionf)` × 40
- `incompatible types: int cannot be converted to Matrix3x2f` × 12
- `cannot find symbol: method push() @ class Matrix3x2fStack` × 6
- `cannot find symbol: method pop() @ class Matrix3x2fStack` × 6

Examples:
- `TrinketScreenManager.java:204` — `context.pose().push();`
- `TrinketScreenManager.java:205` — `context.pose().translate(0, 0, 305);`
- `TrinketScreenManager.java:273` — `context.pose().pop();`
- `TrinketRenderer.java:59` — `matrices.mulPose(Axis.YP.rotationDegrees(headYaw));`
- `TrinketRenderer.java:60` — `matrices.mulPose(Axis.XP.rotationDegrees(-45.0F));`
- `TrinketRenderer.java:66` — `matrices.mulPose(Axis.YP.rotationDegrees(headYaw));`
- `TrinketRenderer.java:67` — `matrices.mulPose(Axis.XP.rotationDegrees(headPitch));`
- `TrinketRenderer.java:80` — `matrices.mulPose(Axis.XP.rotation(model.body.xRot));`

## NBT / CompoundTag / codecs (56)

- `method getString in class CompoundTag cannot be applied to given types;` × 10
- `method getInt in class CompoundTag cannot be applied to given types;` × 8
- `method put in class CompoundTag cannot be applied to given types;` × 6
- `method get in class CompoundTag cannot be applied to given types;` × 6
- `cannot find symbol: method parse(Provider,CompoundTag) @ class ItemStack` × 4
- `cannot find symbol: method xmap(SlotGroup::read,(x)->{ Com[...]bt; }) @ variable COMPOUND_TAG of type StreamCodec<ByteBuf,CompoundTag>` × 2
- `SyncInventoryPayload is not abstract and does not override abstract method type() in CustomPacketPayload` × 2
- `cannot find symbol: method parse(RegistryAccess,CompoundTag) @ class ItemStack` × 2
- `cannot find symbol: method save(Provider) @ class ItemStack` × 2
- `cannot find symbol: method getKey() @ variable slot of type SlotType` × 2

Examples:
- `SlotType.java:114` — `String group = slotData.getString("Group", "");`
- `SlotType.java:115` — `String name = slotData.getString("Name", "");`
- `SlotType.java:116` — `int order = slotData.getInt("Order", 0);`
- `SlotType.java:117` — `int amount = slotData.getInt("Amount", 0);`
- `SlotType.java:118` — `Identifier icon = Identifier.of(slotData.getString("Icon", ""));`
- `SlotType.java:143` — `String dropRuleName = slotData.getString("DropRule", "");`
- `SlotGroup.java:57` — `String name = groupData.getString("Name", "");`
- `SlotGroup.java:58` — `int slotId = groupData.getInt("SlotId", 0);`

## network payloads (20)

- `cannot find symbol: method playS2C() @ interface PayloadTypeRegistry` × 6
- `cannot find symbol: method getEntityById(int) @ variable level of type ClientLevel` × 4
- `cannot find symbol: class Id @ class BreakPayload` × 2
- `cannot find symbol: class Id @ class SyncInventoryPayload` × 2
- `cannot find symbol: class Id @ class SyncSlotsPayload` × 2
- `SyncSlotsPayload is not abstract and does not override abstract method type() in CustomPacketPayload` × 2
- `BreakPayload is not abstract and does not override abstract method type() in CustomPacketPayload` × 2

Examples:
- `BreakPayload.java:24` — `public Id<? extends CustomPacketPayload> getId() {`
- `SyncInventoryPayload.java:24` — `public Id<? extends CustomPacketPayload> getId() {`
- `SyncSlotsPayload.java:28` — `public Id<? extends CustomPacketPayload> getId() {`
- `TrinketsClient.java:34` — `Entity entity = client.level.getEntityById(payload.entityId());`
- `TrinketsClient.java:93` — `Entity e = client.level.getEntityById(payload.entityId());`
- `TrinketsMain.java:68` — `PayloadTypeRegistry.playS2C().register(TrinketsNetwork.BREAK, BreakPayload.CODEC);`
- `TrinketsMain.java:69` — `PayloadTypeRegistry.playS2C().register(TrinketsNetwork.SYNC_INVENTORY, SyncInventoryPayload.CODEC);`
- `TrinketsMain.java:70` — `PayloadTypeRegistry.playS2C().register(TrinketsNetwork.SYNC_SLOTS, SyncSlotsPayload.CODEC);`

## identifiers / registries (16)

- `invalid method reference: method of() @ class Identifier` × 6
- `cannot find symbol: method getEntry(SoundEvent) @ variable SOUND_EVENT of type Registry<SoundEvent>` × 2
- `invalid method reference: method of(K) @ class Identifier` × 2
- `cannot access class_2960` × 2
- `method addExclusionArea in interface EmiRegistry cannot be applied to given types;` × 2
- `cannot find symbol: method getOptionalValue(Identifier) @ variable ENTITY_TYPE of type DefaultedRegistry<EntityType<?>>` × 2

Examples:
- `Trinket.java:110` — `return BuiltInRegistries.SOUND_EVENT.getEntry(SoundEvents.EMPTY);`
- `SlotAttributes.java:28` — `return CACHED_IDS.computeIfAbsent(key, Identifier::of);`
- `TrinketsApi.java:44` — `.getOrCreate(Identifier.of(TrinketsMain.MOD_ID, "trinkets"), TrinketComponent.class);`
- `TrinketsEmiPlugin.java:20` — `registry.addExclusionArea(CreativeModeInventoryScreen.class, (screen, consumer) -> {`
- `SlotLoader.java:141` — `Set<Identifier> finalValidatorPredicates = validatorPredicates.stream().map(Identifier::of).collect(Collectors.toSet());`
- `SlotLoader.java:142` — `Set<Identifier> finalQuickMovePredicates = quickMovePredicates.stream().map(Identifier::of).collect(Collectors.toSet());`
- `SlotLoader.java:143` — `Set<Identifier> finalTooltipPredicates = tooltipPredicates.stream().map(Identifier::of).collect(Collectors.toSet());`
- `EntitySlotLoader.java:148` — `types.add(BuiltInRegistries.ENTITY_TYPE.getOptionalValue(Identifier.parse(entityName))`

## containers / screens / slots (84)

- `method does not override or implement a method from a supertype` × 8
- `isClientSide has private access in Level` × 6
- `cannot find symbol: variable screen @ variable client of type Minecraft` × 4
- `cannot find symbol: variable PLAYER @ class EntityType` × 4
- `cannot find symbol: method deserialize(Gson,InputStreamReader,Class<JsonObject>) @ class GsonHelper` × 4
- `cannot find symbol: variable playerScreenHandler @ variable player of type LocalPlayer` × 4
- `cannot find symbol: variable x` × 4
- `cannot find symbol: variable y` × 4
- `cannot find symbol: variable playerScreenHandler @ variable player of type ServerPlayer` × 4
- `cannot find symbol: method getWorld() @ variable player of type Player` × 4

Examples:
- `TrinketSlot.java:23` — `return TrinketsApi.getTrinket(stack.getItem()).isEquippableInSlot(stack, slotRef, entity);`
- `SurvivalTrinketSlot.java:38` — `@Override`
- `SurvivalTrinketSlot.java:43` — `@Override`
- `SurvivalTrinketSlot.java:50` — `@Override`
- `SurvivalTrinketSlot.java:54` — `Level world = trinketInventory.getComponent().getEntity().getWorld();`
- `SurvivalTrinketSlot.java:55` — `if (world.isClientSide) {`
- `SurvivalTrinketSlot.java:57` — `Screen s = client.screen;`
- `TrinketScreenManager.java:344` — `if (currentScreen == null || Minecraft.getInstance().screen != currentScreen) {`

## item stack / components (22)

- `cannot find symbol: method dropStack(ServerLevel,ItemStack) @ variable entity of type LivingEntity` × 6
- `cannot find symbol: method contains(DataComponentType<TrinketsAttributeModifiersComponent>) @ variable stack of type ItemStack` × 4
- `cannot find symbol: method getId() @ class Operation` × 4
- `method createItemStack in record ItemInput cannot be applied to given types;` × 2
- `cannot find symbol: method offerOrDrop(ItemStack) @ class Inventory` × 2
- `method of in class NonNullList<E#2> cannot be applied to given types;` × 2
- `cannot find symbol: method dropStack(ServerLevel,ItemStack) @ class LivingEntityMixin` × 2

Examples:
- `TrinketInventory.java:185` — `entity.dropStack(serverWorld, stack);`
- `TrinketModifiers.java:21` — `if (stack.contains(TrinketsAttributeModifiersComponent.TYPE)) {`
- `TrinketModifiers.java:32` — `if (stack.contains(TrinketsAttributeModifiersComponent.TYPE)) {`
- `TrinketsMain.java:146` — `comp.getInventory().get(group).get(slot).setStack(offset, stack.createItemStack(amount, true));`
- `LivingEntityTrinketComponent.java:90` — `player.getInventory().offerOrDrop(stack);`
- `LivingEntityTrinketComponent.java:92` — `this.entity.dropStack(serverWorld, stack);`
- `LivingEntityTrinketComponent.java:197` — `NonNullList<ItemStack> dropped = NonNullList.of();`
- `LivingEntityTrinketComponent.java:237` — `this.entity.dropStack(serverWorld, itemStack);`

## entity / world (46)

- `method does not override or implement a method from a supertype` × 8
- `cannot find symbol: method getWorld() @ variable entity of type LivingEntity` × 6
- `isClientSide has private access in Level` × 6
- `cannot find symbol: variable clientLevel @ variable player of type LocalPlayer` × 2
- `cannot find symbol: method hasPermissionLevel(int) @ variable source of type CommandSourceStack` × 2
- `cannot access class_1297` × 2
- `cannot access class_1657` × 2
- `LivingEntityTrinketComponent is not abstract and does not override abstract method writeToNbt(class_2487,class_7874) in Component` × 2
- `cannot find symbol: method emitGameEvent(Reference<GameEvent>) @ variable user of type LivingEntity` × 2
- `method makeSound in class LivingEntity cannot be applied to given types;` × 2

Examples:
- `TrinketInventory.java:184` — `if (entity.getWorld() instanceof ServerLevel serverWorld) {`
- `TrinketsClient.java:84` — `for (AbstractClientPlayer clientWorldPlayer : player.clientLevel.getPlayers()) {`
- `TrinketsMain.java:73` — `.requires(source -> source.hasPermissionLevel(2))`
- `TrinketsMain.java:166` — `registry.registerFor(LivingEntity.class, TrinketsApi.TRINKET_COMPONENT, LivingEntityTrinketComponent::new);`
- `TrinketsMain.java:167` — `registry.registerForPlayers(TrinketsApi.TRINKET_COMPONENT, LivingEntityTrinketComponent::new, RespawnCopyStrategy.ALWAYS`
- `LivingEntityTrinketComponent.java:38` — `public class LivingEntityTrinketComponent implements TrinketComponent, AutoSyncedComponent, RespawnableComponent {`
- `LivingEntityTrinketComponent.java:91` — `} else if (this.entity.getWorld() instanceof ServerLevel serverWorld) {`
- `LivingEntityTrinketComponent.java:195` — `@Override`

## events / callbacks / misc (34)

- `method does not override or implement a method from a supertype` × 20
- `cannot find symbol: method minecraft() @ variable context of type Context` × 6
- `TrinketInventory is not abstract and does not override abstract method stillValid(Player) in Container` × 2
- `cannot find symbol: method merge(TrinketInventory) @ variable currentInv of type TrinketInventory` × 2
- `cannot find symbol: method copyPropertiesTo(HumanoidModel) @ variable bipedModel of type HumanoidModel<?>` × 2
- `cannot find symbol: variable roll @ class ModelPart` × 2

Examples:
- `TrinketInventory.java:21` — `public class TrinketInventory implements Container {`
- `TrinketInventory.java:52` — `@Override`
- `TrinketInventory.java:59` — `@Override`
- `TrinketInventory.java:75` — `@Override`
- `TrinketInventory.java:81` — `@Override`
- `TrinketInventory.java:86` — `@Override`
- `TrinketInventory.java:91` — `@Override`
- `TrinketInventory.java:97` — `@Override`
