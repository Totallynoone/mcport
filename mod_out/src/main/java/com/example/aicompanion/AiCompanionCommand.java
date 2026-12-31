package com.example.aicompanion;

import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.context.CommandContext;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.server.permissions.Permissions;
import net.minecraft.world.Containers;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.item.ItemStack;

/**
 * /ai command tree. Player convenience subcommands need no permission;
 * configuration access is restricted to moderators (permission level 2).
 */
public final class AiCompanionCommand {
    private AiCompanionCommand() {
    }

    public static void register() {
        CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) -> dispatcher.register(
                Commands.literal("ai")
                        .then(Commands.literal("spawn").executes(AiCompanionCommand::spawn))
                        .then(Commands.literal("ask")
                                .then(Commands.argument("message", StringArgumentType.greedyString())
                                        .executes(AiCompanionCommand::ask)))
                        .then(Commands.literal("status").executes(AiCompanionCommand::status))
                        .then(Commands.literal("come").executes(AiCompanionCommand::come))
                        .then(Commands.literal("follow").executes(AiCompanionCommand::follow))
                        .then(Commands.literal("stay").executes(AiCompanionCommand::stay))
                        .then(Commands.literal("stop").executes(AiCompanionCommand::stop))
                        .then(Commands.literal("reset").executes(AiCompanionCommand::reset))
                        .then(Commands.literal("despawn").executes(AiCompanionCommand::despawn))
                        .then(Commands.literal("config")
                                .requires(AiCompanionCommand::canConfigure)
                                .executes(AiCompanionCommand::configShow)
                                .then(Commands.literal("reload").executes(AiCompanionCommand::configReload))
                                .then(Commands.literal("set")
                                        .then(Commands.argument("key", StringArgumentType.word())
                                                .then(Commands.argument("value", StringArgumentType.greedyString())
                                                        .executes(AiCompanionCommand::configSet)))))));
    }

    private static boolean canConfigure(CommandSourceStack source) {
        if (source.permissions().hasPermission(Permissions.COMMANDS_MODERATOR)) {
            return true;
        }
        // In singleplayer the world owner may configure the mod without enabling cheats.
        ServerPlayer player = source.getPlayer();
        MinecraftServer server = source.getServer();
        return player != null
                && server != null
                && server.isSingleplayer()
                && server.isSingleplayerOwner(player.nameAndId());
    }

    private static ServerPlayer requirePlayer(CommandSourceStack source) {
        ServerPlayer player = source.getPlayer();
        if (player == null) {
            source.sendFailure(Component.literal("This command can only be used by a player."));
        }
        return player;
    }

    private static AiCompanionEntity companionOf(ServerPlayer player, CommandSourceStack source) {
        AiCompanionEntity companion = AiCompanionRegistry.findCompanion(source.getServer(), player.getUUID());
        if (companion == null) {
            source.sendFailure(Component.literal("No companion found. Use /ai spawn first."));
        }
        return companion;
    }

    private static int spawn(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity existing = AiCompanionRegistry.findCompanion(source.getServer(), player.getUUID());
        if (existing != null && existing.level() == player.level()) {
            existing.teleportNear(player);
            existing.setStaying(false);
            source.sendSuccess(() -> Component.literal(existing.displayName() + " is already here and follows you again."), false);
            return 1;
        }
        if (existing != null) {
            existing.clearTasks();
            Containers.dropContents(existing.level(), existing.blockPosition(), existing.getCompanionInventory());
            existing.getCompanionInventory().clearContent();
            existing.discard();
        }
        AiCompanionEntity companion = AiCompanionRegistry.spawnFor(player);
        if (companion == null) {
            source.sendFailure(Component.literal("Could not find a free spot to spawn the companion."));
            return 0;
        }
        source.sendSuccess(() -> Component.literal(companion.displayName() + " joined you. Talk with /ai ask <message> or chat starting with " + AiCompanionConfig.trigger + "."), false);
        return 1;
    }

    private static int ask(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionManager.request(player, StringArgumentType.getString(context, "message"));
        return 1;
    }

    private static int status(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        StringBuilder sb = new StringBuilder();
        sb.append(companion.displayName())
                .append(": ").append(Math.round(companion.getHealth())).append("/").append(Math.round(companion.getMaxHealth())).append(" HP")
                .append(" at ").append(Math.round(companion.getX())).append(", ").append(Math.round(companion.getY())).append(", ").append(Math.round(companion.getZ()))
                .append(" | ").append(companion.isStaying() ? "staying" : "following")
                .append(" | active: ").append(companion.getActiveTask() != null ? companion.getActiveTask().describe() : "none")
                .append(" | queued: ").append(companion.getQueuedTaskCount());
        SimpleContainer inventory = companion.getCompanionInventory();
        StringBuilder items = new StringBuilder();
        for (int slot = 0; slot < inventory.getContainerSize(); slot++) {
            ItemStack stack = inventory.getItem(slot);
            if (stack.isEmpty()) {
                continue;
            }
            if (items.length() > 0) {
                items.append(", ");
            }
            Identifier key = BuiltInRegistries.ITEM.getKey(stack.getItem());
            items.append(key == null ? "unknown" : key.toString()).append(" x").append(stack.getCount());
        }
        sb.append(" | inventory: ").append(items.length() == 0 ? "empty" : items.toString());
        source.sendSuccess(() -> Component.literal(sb.toString()), false);
        return 1;
    }

    private static int come(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        companion.clearTasks();
        companion.setStaying(false);
        companion.enqueueTask(AiCompanionTask.comeToOwner());
        source.sendSuccess(() -> Component.literal(companion.displayName() + " is coming to you."), false);
        return 1;
    }

    private static int follow(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        companion.setStaying(false);
        source.sendSuccess(() -> Component.literal(companion.displayName() + " will follow you again."), false);
        return 1;
    }

    private static int stay(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        companion.clearTasks();
        companion.setStaying(true);
        source.sendSuccess(() -> Component.literal(companion.displayName() + " will stay here."), false);
        return 1;
    }

    private static int stop(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        int stopped = companion.clearTasks();
        String message = stopped > 0 ? "Stopped " + stopped + " task" + (stopped == 1 ? "" : "s") + "." : "Nothing to stop.";
        source.sendSuccess(() -> Component.literal(message), false);
        return 1;
    }

    private static int reset(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionManager.reset(player.getUUID());
        source.sendSuccess(() -> Component.literal("Conversation history cleared."), false);
        return 1;
    }

    private static int despawn(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        companion.clearTasks();
        Containers.dropContents(companion.level(), companion.blockPosition(), companion.getCompanionInventory());
        companion.getCompanionInventory().clearContent();
        String name = companion.displayName();
        companion.discard();
        source.sendSuccess(() -> Component.literal(name + " was despawned; its items were dropped."), false);
        return 1;
    }

    private static int configShow(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        source.sendSuccess(() -> Component.literal(AiCompanionConfig.describe()), false);
        for (String error : AiCompanionConfig.getLastErrors()) {
            source.sendFailure(Component.literal(error));
        }
        return 1;
    }

    private static int configReload(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        boolean ok = AiCompanionConfig.reload();
        refreshCompanionNames(source.getServer());
        if (ok) {
            source.sendSuccess(() -> Component.literal("Configuration reloaded."), false);
            return 1;
        }
        source.sendFailure(Component.literal("Configuration reloaded with errors:"));
        for (String error : AiCompanionConfig.getLastErrors()) {
            source.sendFailure(Component.literal("- " + error));
        }
        return 0;
    }

    private static int configSet(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        String key = StringArgumentType.getString(context, "key").trim().toLowerCase(java.util.Locale.ROOT);
        String value = StringArgumentType.getString(context, "value");
        boolean ok = AiCompanionConfig.set(key, value);
        if (!ok) {
            // Never echo the value here: it might be an API key or another secret.
            source.sendFailure(Component.literal("Could not set '" + key + "': unknown key or invalid value. Use /ai config to see current settings."));
            return 0;
        }
        if (key.equals("companion_name")) {
            refreshCompanionNames(source.getServer());
        }
        // Values are not echoed back, so secrets never end up in chat output.
        source.sendSuccess(() -> Component.literal("Updated " + key + ". Use /ai config to review non-secret settings."), false);
        return 1;
    }

    private static void refreshCompanionNames(MinecraftServer server) {
        if (server == null) {
            return;
        }
        for (var level : server.getAllLevels()) {
            for (Entity entity : level.getAllEntities()) {
                if (entity instanceof AiCompanionEntity companion && companion.getOwnerUuid() != null) {
                    companion.setCustomName(Component.literal(AiCompanionConfig.companion_name));
                    companion.setCustomNameVisible(true);
                }
            }
        }
    }
}
