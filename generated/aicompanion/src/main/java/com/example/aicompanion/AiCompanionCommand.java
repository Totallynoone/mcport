package com.example.aicompanion;

import com.mojang.brigadier.arguments.IntegerArgumentType;
import com.mojang.brigadier.arguments.StringArgumentType;
import com.mojang.brigadier.builder.LiteralArgumentBuilder;
import com.mojang.brigadier.context.CommandContext;
import com.mojang.brigadier.suggestion.Suggestions;
import com.mojang.brigadier.suggestion.SuggestionsBuilder;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.CompletableFuture;
import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.commands.Commands;
import net.minecraft.commands.SharedSuggestionProvider;
import net.minecraft.core.BlockPos;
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
 * /ai command tree. Every subcommand is a Brigadier literal (or has registry
 * suggestions), so typing "/ai " lists all commands in the chat suggestion
 * window and Tab cycles through them. Player convenience subcommands need no
 * permission; configuration access is restricted to moderators (or the
 * singleplayer world owner).
 */
public final class AiCompanionCommand {
    private static final List<String> CONFIG_KEYS = List.of("enabled", "companion_name", "action_radius", "auto_respawn", "chatter");

    private AiCompanionCommand() {
    }

    public static void register() {
        CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) -> dispatcher.register(
                Commands.literal("ai")
                        .executes(AiCompanionCommand::help)
                        .then(Commands.literal("help").executes(AiCompanionCommand::help))
                        .then(Commands.literal("spawn").executes(AiCompanionCommand::spawn))
                        .then(talkLiteral("ask"))
                        .then(talkLiteral("talk"))
                        .then(talkLiteral("say"))
                        .then(talkLiteral("tell"))
                        .then(Commands.literal("status").executes(AiCompanionCommand::status))
                        .then(Commands.literal("inventory").executes(AiCompanionCommand::status))
                        .then(Commands.literal("come").executes(AiCompanionCommand::come))
                        .then(Commands.literal("follow").executes(AiCompanionCommand::follow))
                        .then(Commands.literal("stay").executes(AiCompanionCommand::stay))
                        .then(Commands.literal("stop").executes(AiCompanionCommand::stop))
                        .then(modeLiteral("mode"))
                        .then(modeLiteral("occupation"))
                        .then(Commands.literal("collect")
                                .executes(context -> collectDrops(context, AiCompanionConfig.action_radius))
                                .then(Commands.argument("target", StringArgumentType.word())
                                        .suggests(AiCompanionCommand::suggestItems)
                                        .executes(context -> collectTarget(context, StringArgumentType.getString(context, "target"), 1, false))
                                        .then(Commands.argument("count", IntegerArgumentType.integer(1, 64))
                                                .executes(context -> collectTarget(context,
                                                        StringArgumentType.getString(context, "target"),
                                                        IntegerArgumentType.getInteger(context, "count"), true)))))
                        .then(Commands.literal("chop")
                                .executes(context -> chop(context, 4))
                                .then(Commands.argument("count", IntegerArgumentType.integer(1, 16))
                                        .executes(context -> chop(context, IntegerArgumentType.getInteger(context, "count")))))
                        .then(Commands.literal("mine")
                                .then(Commands.argument("block", StringArgumentType.word())
                                        .suggests(AiCompanionCommand::suggestBlocks)
                                        .executes(context -> mine(context, StringArgumentType.getString(context, "block"), 1))
                                        .then(Commands.argument("count", IntegerArgumentType.integer(1, 16))
                                                .executes(context -> mine(context,
                                                        StringArgumentType.getString(context, "block"),
                                                        IntegerArgumentType.getInteger(context, "count"))))))
                        .then(Commands.literal("attack")
                                .then(Commands.argument("target", StringArgumentType.word())
                                        .suggests(AiCompanionCommand::suggestMobs)
                                        .executes(context -> attack(context, StringArgumentType.getString(context, "target"), 1))
                                        .then(Commands.argument("count", IntegerArgumentType.integer(1, 8))
                                                .executes(context -> attack(context,
                                                        StringArgumentType.getString(context, "target"),
                                                        IntegerArgumentType.getInteger(context, "count"))))))
                        .then(Commands.literal("kill")
                                .then(Commands.argument("target", StringArgumentType.word())
                                        .suggests(AiCompanionCommand::suggestMobs)
                                        .executes(context -> attack(context, StringArgumentType.getString(context, "target"), 1))
                                        .then(Commands.argument("count", IntegerArgumentType.integer(1, 8))
                                                .executes(context -> attack(context,
                                                        StringArgumentType.getString(context, "target"),
                                                        IntegerArgumentType.getInteger(context, "count"))))))
                        .then(Commands.literal("give")
                                .then(Commands.argument("item", StringArgumentType.word())
                                        .suggests(AiCompanionCommand::suggestItems)
                                        .executes(context -> give(context, StringArgumentType.getString(context, "item"), 1))
                                        .then(Commands.argument("count", IntegerArgumentType.integer(1, 64))
                                                .executes(context -> give(context,
                                                        StringArgumentType.getString(context, "item"),
                                                        IntegerArgumentType.getInteger(context, "count"))))))
                        .then(Commands.literal("sethome").executes(AiCompanionCommand::setHome))
                        .then(Commands.literal("home").executes(AiCompanionCommand::goHome))
                        .then(Commands.literal("gohome").executes(AiCompanionCommand::goHome))
                        .then(waypointLiteral("waypoint"))
                        .then(waypointLiteral("wp"))
                        .then(Commands.literal("remember")
                                .then(Commands.argument("text", StringArgumentType.greedyString())
                                        .executes(AiCompanionCommand::remember)))
                        .then(Commands.literal("memory").executes(AiCompanionCommand::memory))
                        .then(Commands.literal("reset").executes(AiCompanionCommand::reset))
                        .then(Commands.literal("despawn").executes(AiCompanionCommand::despawn))
                        .then(Commands.literal("config")
                                .requires(AiCompanionCommand::canConfigure)
                                .executes(AiCompanionCommand::configShow)
                                .then(Commands.literal("reload").executes(AiCompanionCommand::configReload))
                                .then(Commands.literal("set")
                                        .then(Commands.argument("key", StringArgumentType.word())
                                                .suggests((context, builder) -> SharedSuggestionProvider.suggest(CONFIG_KEYS, builder))
                                                .then(Commands.argument("value", StringArgumentType.greedyString())
                                                        .suggests(AiCompanionCommand::suggestConfigValue)
                                                        .executes(AiCompanionCommand::configSet)))))));
    }

    private static LiteralArgumentBuilder<CommandSourceStack> talkLiteral(String name) {
        return Commands.literal(name)
                .then(Commands.argument("message", StringArgumentType.greedyString())
                        .executes(AiCompanionCommand::ask));
    }

    private static LiteralArgumentBuilder<CommandSourceStack> modeLiteral(String name) {
        return Commands.literal(name)
                .executes(AiCompanionCommand::showMode)
                .then(Commands.literal("give")
                        .then(Commands.argument("item", StringArgumentType.word())
                                .suggests(AiCompanionCommand::suggestItems)
                                .executes(context -> setModeItem(context, StringArgumentType.getString(context, "item")))))
                .then(Commands.argument("mode", StringArgumentType.word())
                        .suggests((context, builder) -> SharedSuggestionProvider.suggest(AiCompanionMode.ids(), builder))
                        .executes(context -> setMode(context, StringArgumentType.getString(context, "mode"))));
    }

    private static LiteralArgumentBuilder<CommandSourceStack> waypointLiteral(String name) {
        return Commands.literal(name)
                .executes(AiCompanionCommand::waypointList)
                .then(Commands.literal("list").executes(AiCompanionCommand::waypointList))
                .then(Commands.literal("add")
                        .then(Commands.argument("name", StringArgumentType.word())
                                .executes(AiCompanionCommand::waypointAdd)))
                .then(Commands.literal("remove")
                        .then(Commands.argument("name", StringArgumentType.word())
                                .suggests(AiCompanionCommand::suggestWaypoints)
                                .executes(AiCompanionCommand::waypointRemove)))
                .then(Commands.literal("go")
                        .then(Commands.argument("name", StringArgumentType.word())
                                .suggests(AiCompanionCommand::suggestWaypoints)
                                .executes(AiCompanionCommand::waypointGo)));
    }

    // ------------------------------------------------------------- suggestions

    private static String shortId(Identifier id) {
        return "minecraft".equals(id.getNamespace()) ? id.getPath() : id.toString();
    }

    private static CompletableFuture<Suggestions> suggestBlocks(CommandContext<CommandSourceStack> context, SuggestionsBuilder builder) {
        return SharedSuggestionProvider.suggest(
                BuiltInRegistries.BLOCK.keySet().stream()
                        .filter(id -> BuiltInRegistries.BLOCK.getValue(id) != net.minecraft.world.level.block.Blocks.AIR)
                        .map(AiCompanionCommand::shortId),
                builder);
    }

    private static CompletableFuture<Suggestions> suggestItems(CommandContext<CommandSourceStack> context, SuggestionsBuilder builder) {
        return SharedSuggestionProvider.suggest(
                BuiltInRegistries.ITEM.keySet().stream()
                        .filter(id -> BuiltInRegistries.ITEM.getValue(id) != net.minecraft.world.item.Items.AIR)
                        .map(AiCompanionCommand::shortId),
                builder);
    }

    private static CompletableFuture<Suggestions> suggestMobs(CommandContext<CommandSourceStack> context, SuggestionsBuilder builder) {
        return SharedSuggestionProvider.suggest(
                BuiltInRegistries.ENTITY_TYPE.keySet().stream()
                        .filter(id -> !id.toString().equals("minecraft:player"))
                        .filter(id -> !id.toString().equals("aicompanion:companion"))
                        .map(AiCompanionCommand::shortId),
                builder);
    }

    private static CompletableFuture<Suggestions> suggestWaypoints(CommandContext<CommandSourceStack> context, SuggestionsBuilder builder) {
        ServerPlayer player = context.getSource().getPlayer();
        if (player == null) {
            return builder.buildFuture();
        }
        AiCompanionEntity companion = AiCompanionRegistry.findCompanion(context.getSource().getServer(), player.getUUID());
        if (companion == null) {
            return builder.buildFuture();
        }
        return SharedSuggestionProvider.suggest(companion.getWaypoints().keySet(), builder);
    }

    private static CompletableFuture<Suggestions> suggestConfigValue(CommandContext<CommandSourceStack> context, SuggestionsBuilder builder) {
        String key = StringArgumentType.getString(context, "key").toLowerCase(Locale.ROOT);
        if (key.equals("enabled") || key.equals("auto_respawn") || key.equals("chatter")) {
            return SharedSuggestionProvider.suggest(List.of("true", "false"), builder);
        }
        return builder.buildFuture();
    }

    // ---------------------------------------------------------------- helpers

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

    // --------------------------------------------------------------- commands

    private static int help(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        source.sendSuccess(() -> Component.literal(
                "AI Companion commands (script-based, no API needed):\n"
                        + "/ai spawn | /ai status | /ai come | /ai follow | /ai stay | /ai stop\n"
                        + "/ai collect [radius | <item> [count]] | /ai chop [count] | /ai mine <block> [count] | /ai attack <mob> [count] | /ai give <item> [count]\n"
                        + "/ai mode [wanderer|miner|lumberjack|guard|farmer|scout|quartermaster] | /ai mode give <item>\n"
                        + "/ai sethome | /ai home | /ai remember <text> | /ai memory | /ai reset | /ai despawn\n"
                        + "/ai waypoint add <name> | list | remove <name> | go <name>  (alias /ai wp)\n"
                        + "/ai ask <message> (or talk/say/tell) - just talk to it in normal words\n"
                        + "/ai config [reload | set <key> <value>]"), false);
        return 1;
    }

    private static int spawn(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity existing = AiCompanionRegistry.findCompanion(source.getServer(), player.getUUID());
        if (existing != null && existing.level() == player.level()) {
            existing.clearTasks();
            existing.setStaying(false);
            existing.enqueueTask(AiCompanionTask.comeToOwner());
            source.sendSuccess(() -> Component.literal(existing.displayName() + " is already here and is walking over to you."), false);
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
        source.sendSuccess(() -> Component.literal(companion.displayName() + " joined you. Use /ai help to see commands, or talk with /ai ask <message>."), false);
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
                .append(" | mode: ").append(companion.getMode().id())
                .append(" | active: ").append(companion.getActiveTask() != null ? companion.getActiveTask().describe() : "none")
                .append(" | queued: ").append(companion.getQueuedTaskCount())
                .append(" | armor: ").append(companion.getArmorValue())
                .append(" | gear: ").append(companion.equipmentSummary())
                .append(" | arrows: ").append(companion.countArrows());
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
        Map<String, BlockPos> waypoints = companion.getWaypoints();
        if (!waypoints.isEmpty()) {
            sb.append(" | waypoints: ").append(String.join(", ", waypoints.keySet()));
        }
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
        source.sendSuccess(() -> Component.literal(companion.displayName() + " is walking to you."), false);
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
        companion.clearTasks();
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

    private static int collectDrops(CommandContext<CommandSourceStack> context, int radius) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        companion.enqueueTask(AiCompanionTask.collect(radius));
        int effective = Math.min(radius, AiCompanionConfig.action_radius);
        source.sendSuccess(() -> Component.literal(companion.displayName() + " is collecting dropped items within " + effective + " blocks."), false);
        return 1;
    }

    /**
     * /ai collect <target> [count]: a plain number is a pickup radius; anything
     * else is a Minecraft item id (e.g. minecraft:oak_wood) which the companion
     * finds, gathers and brings back to the owner.
     */
    private static int collectTarget(CommandContext<CommandSourceStack> context, String target, int count, boolean countGiven) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        if (target.chars().allMatch(Character::isDigit)) {
            if (countGiven) {
                source.sendFailure(Component.literal("A pickup radius takes no count. Use /ai collect <radius> or /ai collect <item> [count]."));
                return 0;
            }
            int radius;
            try {
                radius = Integer.parseInt(target);
            } catch (NumberFormatException exception) {
                source.sendFailure(Component.literal("Invalid radius '" + target + "'."));
                return 0;
            }
            if (radius < 1 || radius > 32) {
                source.sendFailure(Component.literal("Radius must be between 1 and 32."));
                return 0;
            }
            return collectDrops(context, radius);
        }
        if (AiCompanionTask.resolveItem(target) == null) {
            source.sendFailure(Component.literal("Unknown item '" + target + "'. Use a Minecraft id such as minecraft:oak_wood, minecraft:diamond or minecraft:cobblestone."));
            return 0;
        }
        Identifier id = AiCompanionTask.parseId(target);
        if (id == null) {
            source.sendFailure(Component.literal("Unknown item '" + target + "'."));
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        companion.enqueueTask(AiCompanionTask.give(id.toString(), count));
        String sourceBlock = AiCompanionTask.sourceBlockForItem(id.toString());
        String how = sourceBlock == null
                ? "looking around for dropped "
                : (("__chop__".equals(sourceBlock) ? "chopping trees for " : "gathering "));
        source.sendSuccess(() -> Component.literal(companion.displayName() + " is " + how + count + " " + id + " to bring to you."), false);
        return 1;
    }

    private static int chop(CommandContext<CommandSourceStack> context, int count) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        companion.enqueueTask(AiCompanionTask.chopTree(count));
        source.sendSuccess(() -> Component.literal(companion.displayName() + " will chop " + count + " log" + (count == 1 ? "" : "s") + "."), false);
        return 1;
    }

    private static int mine(CommandContext<CommandSourceStack> context, String block, int count) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        if (AiCompanionTask.resolveBlock(block) == null) {
            source.sendFailure(Component.literal("Unknown block '" + block + "'. Start typing an id such as stone or oak_log."));
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        companion.enqueueTask(AiCompanionTask.mineBlock(block, count));
        source.sendSuccess(() -> Component.literal(companion.displayName() + " will mine " + count + " " + block + "."), false);
        return 1;
    }

    private static int attack(CommandContext<CommandSourceStack> context, String target, int count) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        Identifier id = AiCompanionTask.parseId(target);
        boolean valid = id != null
                && BuiltInRegistries.ENTITY_TYPE.containsKey(id)
                && !id.toString().equals("minecraft:player")
                && !id.toString().equals("aicompanion:companion");
        if (!valid) {
            source.sendFailure(Component.literal("Unknown or forbidden target '" + target + "'. Use a mob id such as zombie, skeleton or cow."));
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        companion.enqueueTask(AiCompanionTask.attack(target, count));
        source.sendSuccess(() -> Component.literal(companion.displayName() + " will fight " + count + " " + target + "."), false);
        return 1;
    }

    private static int give(CommandContext<CommandSourceStack> context, String item, int count) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        if (AiCompanionTask.resolveItem(item) == null) {
            source.sendFailure(Component.literal("Unknown item '" + item + "'. Start typing an id such as oak_log or bread."));
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        Identifier id = AiCompanionTask.parseId(item);
        if (id == null) {
            source.sendFailure(Component.literal("Unknown item '" + item + "'."));
            return 0;
        }
        companion.enqueueTask(AiCompanionTask.give(id.toString(), count));
        source.sendSuccess(() -> Component.literal(companion.displayName() + " will get " + count + " " + id + " and hand it to you."), false);
        return 1;
    }

    private static int showMode(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        AiCompanionMode mode = companion.getMode();
        StringBuilder sb = new StringBuilder();
        sb.append(companion.displayName()).append(" mode: ").append(mode.id())
                .append(" - ").append(mode.description());
        if (mode == AiCompanionMode.QUARTERMASTER) {
            sb.append(" (resource: ").append(companion.getModeItem()).append(")");
        }
        sb.append(". Modes: ").append(String.join(", ", AiCompanionMode.ids())).append(".");
        source.sendSuccess(() -> Component.literal(sb.toString()), false);
        return 1;
    }

    private static int setMode(CommandContext<CommandSourceStack> context, String raw) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionMode mode = AiCompanionMode.parse(raw);
        if (mode == null) {
            source.sendFailure(Component.literal("Unknown mode '" + raw + "'. Valid modes: " + String.join(", ", AiCompanionMode.ids()) + "."));
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        companion.clearTasks();
        companion.setMode(mode);
        StringBuilder message = new StringBuilder();
        message.append(companion.displayName()).append(" is now a ").append(mode.id()).append(": ").append(mode.description()).append(".");
        if (mode == AiCompanionMode.QUARTERMASTER) {
            message.append(" Resource: ").append(companion.getModeItem()).append(" (change with /ai mode give <item>).");
        }
        source.sendSuccess(() -> Component.literal(message.toString()), false);
        return 1;
    }

    private static int setModeItem(CommandContext<CommandSourceStack> context, String item) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        if (AiCompanionTask.resolveItem(item) == null) {
            source.sendFailure(Component.literal("Unknown item '" + item + "'. Start typing an id such as oak_log, diamond or raw_iron."));
            return 0;
        }
        Identifier id = AiCompanionTask.parseId(item);
        if (id == null) {
            source.sendFailure(Component.literal("Unknown item '" + item + "'."));
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        companion.clearTasks();
        companion.setModeItem(id.toString());
        companion.setMode(AiCompanionMode.QUARTERMASTER);
        String sourceBlock = AiCompanionTask.sourceBlockForItem(id.toString());
        String hint = sourceBlock == null
                ? " I can only gather logs, natural blocks and ores automatically, so I may just collect dropped items for this one."
                : "";
        source.sendSuccess(() -> Component.literal(companion.displayName() + " is now a quartermaster: will find " + id + " and hand it to you." + hint), false);
        return 1;
    }

    private static int memory(CommandContext<CommandSourceStack> context) {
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
        sb.append(companion.displayName()).append(" memory | owner: ")
                .append(companion.getOwnerName().isEmpty() ? "(not set)" : companion.getOwnerName());
        List<String> notes = companion.getNotes();
        if (notes.isEmpty()) {
            sb.append(" | notes: none");
        } else {
            sb.append(" | notes: ").append(String.join(" ; ", notes));
        }
        if (!companion.getLastRequest().isEmpty()) {
            sb.append(" | last request: \"").append(companion.getLastRequest()).append("\"");
        }
        if (sb.length() > 1000) {
            sb.setLength(997);
            sb.append("...");
        }
        source.sendSuccess(() -> Component.literal(sb.toString()), false);
        return 1;
    }

    private static int setHome(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        BlockPos pos = companion.blockPosition();
        companion.setHome(pos);
        source.sendSuccess(() -> Component.literal("Home set at " + pos.getX() + ", " + pos.getY() + ", " + pos.getZ() + "."), false);
        return 1;
    }

    private static int goHome(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        if (!companion.hasHome()) {
            source.sendFailure(Component.literal(companion.displayName() + " has no home yet. Use /ai sethome first."));
            return 0;
        }
        BlockPos home = companion.getHomePos();
        companion.clearTasks();
        companion.setStaying(true);
        companion.enqueueTask(AiCompanionTask.goHome(home));
        source.sendSuccess(() -> Component.literal(companion.displayName() + " is walking home to " + home.getX() + ", " + home.getY() + ", " + home.getZ() + "."), false);
        return 1;
    }

    private static int waypointList(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        Map<String, BlockPos> waypoints = companion.getWaypoints();
        if (waypoints.isEmpty()) {
            source.sendSuccess(() -> Component.literal(companion.displayName() + " has no waypoints yet. Add one with /ai waypoint add <name>."), false);
            return 1;
        }
        StringBuilder sb = new StringBuilder(companion.displayName()).append(" waypoints:");
        waypoints.forEach((name, pos) -> sb.append(" ")
                .append(name).append(" (").append(pos.getX()).append(", ").append(pos.getY()).append(", ").append(pos.getZ()).append(");"));
        source.sendSuccess(() -> Component.literal(sb.toString()), false);
        return 1;
    }

    private static int waypointAdd(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        String key = AiCompanionEntity.cleanWaypointName(StringArgumentType.getString(context, "name"));
        if (key.isEmpty()) {
            source.sendFailure(Component.literal("Waypoint name cannot be empty."));
            return 0;
        }
        boolean existed = companion.getWaypoint(key) != null;
        BlockPos pos = player.blockPosition().immutable();
        companion.addWaypoint(key, pos);
        source.sendSuccess(() -> Component.literal("Waypoint '" + key + "' " + (existed ? "moved" : "set")
                + " to your position (" + pos.getX() + ", " + pos.getY() + ", " + pos.getZ() + ")."), false);
        return 1;
    }

    private static int waypointRemove(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        String key = AiCompanionEntity.cleanWaypointName(StringArgumentType.getString(context, "name"));
        if (!companion.removeWaypoint(key)) {
            source.sendFailure(Component.literal(companion.displayName() + " has no waypoint named '" + key + "'."));
            return 0;
        }
        source.sendSuccess(() -> Component.literal("Removed waypoint '" + key + "'."), false);
        return 1;
    }

    private static int waypointGo(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        String key = AiCompanionEntity.cleanWaypointName(StringArgumentType.getString(context, "name"));
        BlockPos pos = companion.getWaypoint(key);
        if (pos == null) {
            source.sendFailure(Component.literal(companion.displayName() + " has no waypoint named '" + key + "'. Use /ai waypoint list."));
            return 0;
        }
        companion.clearTasks();
        companion.setStaying(true);
        companion.enqueueTask(AiCompanionTask.goWaypoint(key, pos));
        source.sendSuccess(() -> Component.literal(companion.displayName() + " is walking to waypoint '" + key
                + "' at " + pos.getX() + ", " + pos.getY() + ", " + pos.getZ() + ". Use /ai follow to bring them back."), false);
        return 1;
    }

    private static int remember(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionEntity companion = companionOf(player, source);
        if (companion == null) {
            return 0;
        }
        String text = StringArgumentType.getString(context, "text").trim();
        if (text.isEmpty()) {
            source.sendFailure(Component.literal("Nothing to remember."));
            return 0;
        }
        companion.addNote(text);
        companion.rememberInteraction(text, "I'll remember that.");
        source.sendSuccess(() -> Component.literal("Okay, I'll remember that: \"" + text + "\""), false);
        return 1;
    }

    private static int reset(CommandContext<CommandSourceStack> context) {
        CommandSourceStack source = context.getSource();
        ServerPlayer player = requirePlayer(source);
        if (player == null) {
            return 0;
        }
        AiCompanionManager.reset(player);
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
        companion.returnEquipmentToInventory();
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
        String key = StringArgumentType.getString(context, "key").trim().toLowerCase(Locale.ROOT);
        String value = StringArgumentType.getString(context, "value");
        boolean ok = AiCompanionConfig.set(key, value);
        if (!ok) {
            source.sendFailure(Component.literal("Could not set '" + key + "': unknown key or invalid value. Valid keys: enabled, companion_name, action_radius, auto_respawn, chatter. Use /ai config to see current settings."));
            return 0;
        }
        if (key.equals("companion_name")) {
            refreshCompanionNames(source.getServer());
        }
        source.sendSuccess(() -> Component.literal("Updated " + key + ". Use /ai config to review settings."), false);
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
