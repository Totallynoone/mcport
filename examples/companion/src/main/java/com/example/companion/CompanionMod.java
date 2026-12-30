package com.example.companion;

import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.exceptions.CommandSyntaxException;
import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.fabricmc.fabric.api.message.v1.ServerMessageEvents;
import net.fabricmc.fabric.api.object.builder.v1.entity.FabricDefaultAttributeRegistry;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import org.jetbrains.annotations.Nullable;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.util.Comparator;
import java.util.List;

public class CompanionMod implements ModInitializer {
    public static final String MOD_ID = "companion";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    public static final ResourceKey<EntityType<?>> COMPANION_KEY = ResourceKey.create(
            Registries.ENTITY_TYPE, Identifier.fromNamespaceAndPath(MOD_ID, "companion"));

    public static final EntityType<CompanionEntity> COMPANION = Registry.register(
            BuiltInRegistries.ENTITY_TYPE, COMPANION_KEY,
            EntityType.Builder.of(CompanionEntity::new, MobCategory.CREATURE)
                    .sized(0.6F, 1.85F)
                    .clientTrackingRange(10)
                    .build(COMPANION_KEY));

    @Override
    public void onInitialize() {
        FabricDefaultAttributeRegistry.register(COMPANION, CompanionEntity.createAttributes());

        CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) ->
                dispatcher.register(Commands.literal("companion")
                        .then(Commands.literal("spawn").executes(CompanionMod::spawnCommand))
                        .then(Commands.literal("say")
                                .then(Commands.argument("message", StringArgumentType.greedyString())
                                        .executes(CompanionMod::sayCommand)))
                        .then(Commands.literal("status").executes(CompanionMod::statusCommand))
                        .then(Commands.literal("remove").executes(CompanionMod::removeCommand))));

        ServerMessageEvents.CHAT_MESSAGE.register((message, sender, params) -> {
            String text = message.signedContent();
            if (text == null || text.isBlank()) {
                return;
            }
            ServerLevel level = sender.level();
            CompanionEntity companion = findOwned(level, sender, 32.0);
            if (companion != null) {
                companion.getCompanionBrain().handleRequest(level, CompanionParser.parse(text));
            }
        });
    }

    @Nullable
    public static CompanionEntity findOwned(ServerLevel level, Player player, double radius) {
        List<CompanionEntity> list = level.getEntitiesOfClass(CompanionEntity.class,
                player.getBoundingBox().inflate(radius), c -> player.getUUID().equals(c.getOwnerUuid()));
        list.sort(Comparator.comparingDouble(c -> c.distanceToSqr(player)));
        return list.isEmpty() ? null : list.get(0);
    }

    private static int spawnCommand(CommandContext<CommandSourceStack> context) throws CommandSyntaxException {
        ServerPlayer player = context.getSource().getPlayerOrException();
        ServerLevel level = player.level();
        for (CompanionEntity old : level.getEntitiesOfClass(CompanionEntity.class,
                player.getBoundingBox().inflate(64.0), c -> player.getUUID().equals(c.getOwnerUuid()))) {
            old.discard();
        }
        CompanionEntity companion = new CompanionEntity(COMPANION, level);
        companion.setOwner(player);
        companion.snapTo(player.getX() + 1.5, player.getY(), player.getZ() + 1.5, player.getYRot(), 0.0F);
        level.addFreshEntity(companion);
        companion.speak(level, "spawn");
        context.getSource().sendSuccess(() -> Component.literal("Companion spawned. Talk to it in chat or use /companion say <text>."), false);
        return 1;
    }

    private static int sayCommand(CommandContext<CommandSourceStack> context) throws CommandSyntaxException {
        ServerPlayer player = context.getSource().getPlayerOrException();
        ServerLevel level = player.level();
        CompanionEntity companion = findOwned(level, player, 32.0);
        if (companion == null) {
            context.getSource().sendFailure(Component.literal("No companion nearby. Run /companion spawn first."));
            return 0;
        }
        String text = StringArgumentType.getString(context, "message");
        companion.getCompanionBrain().handleRequest(level, CompanionParser.parse(text));
        return 1;
    }

    private static int statusCommand(CommandContext<CommandSourceStack> context) throws CommandSyntaxException {
        ServerPlayer player = context.getSource().getPlayerOrException();
        ServerLevel level = player.level();
        CompanionEntity companion = findOwned(level, player, 64.0);
        if (companion == null) {
            context.getSource().sendFailure(Component.literal("No companion found near you."));
            return 0;
        }
        StringBuilder items = new StringBuilder();
        for (ItemStack stack : companion.getBackpack()) {
            if (stack.isEmpty()) {
                continue;
            }
            if (!items.isEmpty()) {
                items.append(", ");
            }
            items.append(stack.getCount()).append(" ").append(stack.getHoverName().getString());
        }
        String line = "Companion: task=" + companion.getCompanionBrain().taskName()
                + ", carrying=" + companion.getBackpack().size() + " stacks (" + companion.backpackTotal() + " items)"
                + (items.isEmpty() ? "" : " [" + items + "]")
                + ", speech=" + companion.getSpeechCount();
        context.getSource().sendSuccess(() -> Component.literal(line), false);
        return 1;
    }

    private static int removeCommand(CommandContext<CommandSourceStack> context) throws CommandSyntaxException {
        ServerPlayer player = context.getSource().getPlayerOrException();
        ServerLevel level = player.level();
        int removed = 0;
        for (CompanionEntity companion : level.getEntitiesOfClass(CompanionEntity.class,
                player.getBoundingBox().inflate(64.0), c -> player.getUUID().equals(c.getOwnerUuid()))) {
            companion.speak(level, "removed");
            companion.discard();
            removed++;
        }
        if (removed == 0) {
            context.getSource().sendFailure(Component.literal("No companion found near you."));
            return 0;
        }
        final int count = removed;
        context.getSource().sendSuccess(() -> Component.literal("Removed " + count + " companion(s)."), false);
        return 1;
    }
}
