package com.example.aicompanion;

import java.util.List;
import java.util.Locale;
import java.util.Random;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.item.ItemStack;

/**
 * Pure script-based command interpreter for the companion.
 *
 * There is no network access, no API key and no API URL anywhere in the mod.
 * Structured commands (/ai chop, /ai mine, ...) call the companion task API
 * directly. Free-form requests (/ai ask, /ai talk, /ai say, /ai tell) go through
 * the phrase parser in {@link #handleLocalScript(ServerPlayer, String)}, which
 * understands natural sentences such as "chop some wood" or "go home".
 */
final class AiCompanionManager {
    private static final int MAX_PROMPT_LENGTH = 1000;
    private static final Pattern NUMBER_PATTERN = Pattern.compile("(\\d+)");

    private AiCompanionManager() {
    }

    /** Free-form request entry point used by /ai ask, /ai talk, /ai say and /ai tell. */
    static void request(ServerPlayer player, String prompt) {
        if (player == null) {
            return;
        }
        if (!AiCompanionConfig.enabled) {
            reply(player, "I'm disabled in the config (set enabled=true and run /ai config reload).");
            return;
        }
        String text = prompt == null ? "" : prompt.trim();
        if (text.isEmpty()) {
            reply(player, "Talk to me with /ai ask <message>, for example: /ai ask chop some wood");
            return;
        }
        if (text.length() > MAX_PROMPT_LENGTH) {
            reply(player, "That message is too long (max " + MAX_PROMPT_LENGTH + " characters).");
            return;
        }
        handleLocalScript(player, text);
    }

    /** Clears the companion's remembered context. */
    static void reset(ServerPlayer player) {
        if (player == null) {
            return;
        }
        AiCompanionEntity companion = findCompanion(player);
        if (companion == null) {
            reply(player, "No companion found. Spawn one with /ai spawn first.");
            return;
        }
        companion.resetMemory();
        reply(player, "Memory cleared.");
    }

    private static AiCompanionEntity findCompanion(ServerPlayer player) {
        MinecraftServer server = player.level().getServer();
        if (server == null) {
            return null;
        }
        return AiCompanionRegistry.findCompanion(server, player.getUUID());
    }

    private static void handleLocalScript(ServerPlayer player, String prompt) {
        AiCompanionEntity companion = findCompanion(player);
        if (companion == null) {
            reply(player, "No companion found. Spawn one with /ai spawn first.");
            return;
        }
        if (companion.level() != player.level()) {
            reply(player, "Your companion is in another dimension. Use /ai despawn and /ai spawn here.");
            return;
        }
        String p = prompt.toLowerCase(Locale.ROOT).trim();
        String owner = companion.getOwnerName().isEmpty() ? player.getName().getString() : companion.getOwnerName();
        String name = companion.displayName();
        Random rng = new Random();

        // status / inventory
        if (p.equals("status") || p.contains("status") || p.contains("inventory") || p.contains("what do you have")) {
            String inv = inventorySummary(companion);
            companion.rememberInteraction(prompt, "status");
            companion.notifyOwner("HP " + Math.round(companion.getHealth()) + "/" + Math.round(companion.getMaxHealth())
                    + " | armor: " + companion.getArmorValue()
                    + " | " + (companion.isStaying() ? "staying" : "following")
                    + " | mode: " + companion.getMode().id()
                    + " | task: " + (companion.getActiveTask() != null ? companion.getActiveTask().describe() : "none")
                    + " | arrows: " + companion.countArrows()
                    + " | inv: " + inv);
            return;
        }
        // help
        if (p.equals("help") || p.contains("what can you do") || p.contains("commands")) {
            String msg = "I can follow, stay, come, collect items, chop wood, mine blocks, attack mobs (with a bow when I have arrows), give items, set home, go home, manage waypoints, and remember what you said. I wear the best armour I find, raise a shield when threatened, and path around obstacles, opening doors as I go. I also have modes: miner, lumberjack, guard, farmer, scout and quartermaster (find a resource and give it to you). Try /ai help or /ai mode, or talk to me with /ai ask <message>.";
            say(player, companion, prompt, msg);
            return;
        }
        // waypoints
        Matcher wpAdd = Pattern.compile("(?:add|set|mark|save)\\s+(?:a\\s+)?waypoint\\s+(?:called\\s+|named\\s+)?([a-z0-9_:-]+)").matcher(p);
        if (wpAdd.find()) {
            String key = AiCompanionEntity.cleanWaypointName(wpAdd.group(1));
            if (!key.isEmpty()) {
                companion.addWaypoint(key, player.blockPosition());
                String msg = "Waypoint '" + key + "' saved at your position (" + player.blockPosition().getX() + ", "
                        + player.blockPosition().getY() + ", " + player.blockPosition().getZ() + ").";
                say(player, companion, prompt, msg);
                return;
            }
        }
        Matcher wpGo = Pattern.compile("(?:go|walk|head|travel)\\s+to\\s+(?:the\\s+)?waypoint\\s+([a-z0-9_:-]+)").matcher(p);
        if (wpGo.find()) {
            String key = AiCompanionEntity.cleanWaypointName(wpGo.group(1));
            BlockPos pos = companion.getWaypoint(key);
            if (pos == null) {
                say(player, companion, prompt, "I don't have a waypoint named '" + key + "'. Use /ai waypoint list to see my waypoints.");
                return;
            }
            companion.clearTasks();
            companion.setStaying(true);
            companion.enqueueTask(AiCompanionTask.goWaypoint(key, pos));
            String msg = "Walking to waypoint '" + key + "' at " + pos.getX() + ", " + pos.getY() + ", " + pos.getZ() + ".";
            say(player, companion, prompt, msg);
            return;
        }
        if (p.equals("list waypoints") || p.equals("show waypoints") || p.contains("what waypoints")) {
            var waypoints = companion.getWaypoints();
            if (waypoints.isEmpty()) {
                say(player, companion, prompt, "I don't have any waypoints yet. Say 'add waypoint home' or use /ai waypoint add <name>.");
            } else {
                StringBuilder list = new StringBuilder("My waypoints:");
                waypoints.forEach((wpName, wpPos) -> list.append(" ").append(wpName)
                        .append(" (").append(wpPos.getX()).append(", ").append(wpPos.getY()).append(", ").append(wpPos.getZ()).append(");"));
                say(player, companion, prompt, list.toString());
            }
            return;
        }
        // home
        if (p.contains("set home") || p.contains("this is home") || p.contains("remember home") || p.equals("sethome")) {
            companion.setHome(companion.blockPosition());
            String msg = "Home set here (" + companion.blockPosition().getX() + ", " + companion.blockPosition().getY() + ", " + companion.blockPosition().getZ() + ").";
            say(player, companion, prompt, msg);
            return;
        }
        if (p.contains("go home") || p.equals("home") || p.contains("back home") || p.equals("gohome")) {
            if (!companion.hasHome()) {
                say(player, companion, prompt, "I don't have a home set yet. Say 'set home' or use /ai sethome first.");
                return;
            }
            BlockPos home = companion.getHomePos();
            companion.clearTasks();
            companion.setStaying(true);
            companion.enqueueTask(AiCompanionTask.goHome(home));
            String msg = "Heading home to " + home.getX() + ", " + home.getY() + ", " + home.getZ() + ".";
            say(player, companion, prompt, msg);
            return;
        }
        // modes / occupations
        if (p.contains("your mode") || p.contains("current mode") || p.contains("your job")
                || p.contains("your occupation") || p.contains("your profession")
                || p.equals("mode") || p.equals("occupation")) {
            AiCompanionMode current = companion.getMode();
            String msg = "I'm in " + current.id() + " mode: " + current.description() + ".";
            if (current == AiCompanionMode.QUARTERMASTER) {
                msg += " Resource: " + companion.getModeItem() + ".";
            }
            msg += " Say 'set mode miner' or use /ai mode <mode>.";
            say(player, companion, prompt, msg);
            return;
        }
        AiCompanionMode requestedMode = extractMode(p);
        if (requestedMode != null) {
            companion.clearTasks();
            companion.setMode(requestedMode);
            String msg = "Okay, I'm now in " + requestedMode.id() + " mode: " + requestedMode.description() + ".";
            if (requestedMode == AiCompanionMode.QUARTERMASTER) {
                msg += " Use /ai mode give <item> to pick what I should bring you.";
            }
            say(player, companion, prompt, msg);
            return;
        }
        // give / bring / hand
        if (hasWord(p, "give", "bring", "hand")) {
            String item = extractItemName(p);
            if (item == null) {
                say(player, companion, prompt, "What should I give? Try: /ai give minecraft:oak_wood 4 or /ai give oak_log 4");
                return;
            }
            if (AiCompanionTask.resolveItem(item) == null) {
                say(player, companion, prompt, "I don't know the item '" + item + "'. Try: /ai give minecraft:oak_wood 4 or /ai give oak_log 4");
                return;
            }
            Identifier id = AiCompanionTask.parseId(item);
            if (id == null) {
                say(player, companion, prompt, "I don't know the item '" + item + "'.");
                return;
            }
            int count = extractNumber(p, 1, 1, 64);
            companion.enqueueTask(AiCompanionTask.give(id.toString(), count));
            String msg = "Getting " + count + " " + id + " and bringing it to you.";
            say(player, companion, prompt, msg);
            return;
        }
        // chop / wood / log
        if (hasWord(p, "chop", "wood", "log", "logs", "tree", "trees", "lumber")) {
            int count = extractNumber(p, 4, 1, 16);
            companion.enqueueTask(AiCompanionTask.chopTree(count));
            String msg = pick(rng, new String[]{"Chopping " + count + " logs.", "On it - getting wood (" + count + ").", "I'll chop " + count + " logs."});
            say(player, companion, prompt, msg);
            return;
        }
        // mine
        if (hasWord(p, "mine", "mining", "dig", "digging")) {
            String block = extractBlockName(p);
            if (block == null) {
                block = "stone";
            }
            int count = extractNumber(p, 1, 1, 16);
            if (AiCompanionTask.resolveBlock(block) == null) {
                say(player, companion, prompt, "I don't know block '" + block + "'. Try: /ai mine stone or /ai mine oak_log");
                return;
            }
            companion.enqueueTask(AiCompanionTask.mineBlock(block, count));
            String msg = pick(rng, new String[]{"Mining " + count + " " + block + ".", "Digging " + count + " " + block + " now.", "On it - mining " + block + "."});
            say(player, companion, prompt, msg);
            return;
        }
        // attack / kill / fight
        if (hasWord(p, "attack", "kill", "fight", "hunt")) {
            String target = extractEntityName(p);
            if (target == null) {
                target = "zombie";
            }
            int count = extractNumber(p, 1, 1, 8);
            if (!canAttack(target)) {
                say(player, companion, prompt, "I can't attack '" + target + "'. Try a mob like zombie, skeleton or cow.");
                return;
            }
            companion.enqueueTask(AiCompanionTask.attack(target, count));
            String msg = pick(rng, new String[]{"Attacking " + count + " " + target + ".", "Engaging " + target + "!", "I'll fight " + count + " " + target + "."});
            say(player, companion, prompt, msg);
            return;
        }
        // collect / pick up
        if (hasWord(p, "collect", "pickup", "loot", "items", "gather", "fetch") || p.contains("pick up")) {
            String wanted = extractItemName(p);
            if (wanted != null) {
                String item = normalizeItemAlias(wanted);
                if (AiCompanionTask.resolveItem(item) != null) {
                    Identifier id = AiCompanionTask.parseId(item);
                    if (id != null) {
                        int count = extractNumber(p, 1, 1, 64);
                        companion.enqueueTask(AiCompanionTask.give(id.toString(), count));
                        String msg = "I'll find " + count + " " + id + " and bring it to you.";
                        say(player, companion, prompt, msg);
                        return;
                    }
                }
            }
            int radius = AiCompanionConfig.action_radius;
            companion.enqueueTask(AiCompanionTask.collect(radius));
            String msg = pick(rng, new String[]{"Collecting nearby items.", "I'll grab the loot around here.", "Picking stuff up."});
            say(player, companion, prompt, msg);
            return;
        }
        // follow / guard / defend
        if (hasWord(p, "follow", "guard", "defend", "protect")) {
            companion.clearTasks();
            companion.setStaying(false);
            String msg = pick(rng, new String[]{"Following you, " + owner + ".", "Right behind you.", "Sticking with you.", "I'll stay close."});
            say(player, companion, prompt, msg);
            return;
        }
        // stay / stop / wait
        if (hasWord(p, "stay", "stop", "wait")) {
            companion.clearTasks();
            companion.setStaying(true);
            String msg = pick(rng, new String[]{"I'll stay here.", "Holding position.", "Okay, waiting here.", "Not moving."});
            say(player, companion, prompt, msg);
            return;
        }
        // come
        if (hasWord(p, "come", "here")) {
            companion.clearTasks();
            companion.setStaying(false);
            companion.enqueueTask(AiCompanionTask.comeToOwner());
            String msg = pick(rng, new String[]{"On my way!", "Coming, " + owner + ".", "I'm coming.", "Heading to you now."});
            say(player, companion, prompt, msg);
            return;
        }
        // memory: name and notes
        if (p.contains("my name is")) {
            String newName = prompt.substring(prompt.toLowerCase(Locale.ROOT).indexOf("my name is") + 10).trim();
            newName = newName.replaceAll("[.!?]+$", "").trim();
            if (!newName.isEmpty()) {
                companion.setOwnerName(newName);
                String msg = "Got it. I'll remember you as " + newName + ".";
                say(player, companion, prompt, msg);
                return;
            }
        }
        if (p.contains("what did i say") || p.contains("what was last") || p.contains("do you remember")
                || p.contains("your memory") || p.equals("remember")) {
            String last = companion.getLastRequest();
            List<String> notes = companion.getNotes();
            StringBuilder memory = new StringBuilder();
            if (last.isEmpty() && notes.isEmpty()) {
                memory.append("I don't remember anything yet.");
            } else {
                if (!last.isEmpty()) {
                    memory.append("You last asked: \"").append(last).append("\".");
                }
                if (!notes.isEmpty()) {
                    if (memory.length() > 0) memory.append(" ");
                    memory.append("Notes: ").append(String.join(" ; ", notes)).append(".");
                }
            }
            say(player, companion, prompt, memory.toString());
            return;
        }
        if (p.startsWith("remember ")) {
            String note = prompt.trim();
            String lower = note.toLowerCase(Locale.ROOT);
            if (lower.startsWith("remember that ")) {
                note = note.substring(14).trim();
            } else if (lower.startsWith("remember ")) {
                note = note.substring(9).trim();
            }
            if (note.isEmpty()) {
                note = prompt.trim();
            }
            companion.addNote(note);
            companion.rememberInteraction(note, "I'll remember that.");
            reply(player, "Okay, I'll remember that: \"" + note + "\"");
            return;
        }
        // small talk
        if (hasWord(p, "hello", "hi", "hey", "yo")) {
            String msg = pick(rng, new String[]{
                    "Hey " + owner + "! What do you need?",
                    "Hi " + owner + ". I'm here.",
                    "Yo! Ready when you are, " + owner + ".",
                    "Hey! Tell me what to do."
            });
            say(player, companion, prompt, msg);
            return;
        }
        if (p.contains("thank")) {
            String msg = pick(rng, new String[]{"Anytime, " + owner + ".", "Got you.", "No problem!", "Of course."});
            say(player, companion, prompt, msg);
            return;
        }
        if (p.contains("your name") || p.contains("who are you")) {
            String msg = "I'm " + name + ". I'm here with you, " + owner + ".";
            say(player, companion, prompt, msg);
            return;
        }
        if (p.contains("how are you")) {
            String msg = pick(rng, new String[]{
                    "Doing good. Ready to help, " + owner + ".",
                    "I'm fine. HP " + Math.round(companion.getHealth()) + "/" + Math.round(companion.getMaxHealth()) + ".",
                    "All good here. What should we do?",
                    "Hanging in there. Got a job for me?"
            });
            say(player, companion, prompt, msg);
            return;
        }
        if (p.contains("joke")) {
            String msg = pick(rng, new String[]{
                    "Why did the creeper cross the road? To get to the other ssssside.",
                    "I tried mining with a wooden pickaxe. It was a rocky start.",
                    "I'd tell you a skeleton joke, but it doesn't have the guts.",
                    "I asked a villager for directions. He just said 'hrmm'."
            });
            say(player, companion, prompt, msg);
            return;
        }

        String last = companion.getLastRequest();
        String fallback = last.isEmpty()
                ? "I didn't catch that. Try /ai help, or say: follow, stay, come, collect, chop wood, mine stone, attack zombie, give oak_log 1, home, set mode miner."
                : "I didn't catch that. Last thing you asked: \"" + last + "\". Try /ai help or say: follow, stay, come, chop wood, mine stone, attack zombie, give oak_log 1.";
        say(player, companion, prompt, fallback);
    }

    private static AiCompanionMode extractMode(String p) {
        boolean modeContext = p.contains("mode") || p.contains("occupation") || p.contains("profession")
                || p.contains("job") || p.startsWith("be a ") || p.startsWith("be an ")
                || p.startsWith("become ") || p.startsWith("switch to ") || p.startsWith("act as ");
        if (!modeContext) {
            return null;
        }
        for (String token : p.split("[^a-z]+")) {
            if (token.isEmpty()) {
                continue;
            }
            AiCompanionMode mode = AiCompanionMode.parse(token);
            if (mode != null) {
                return mode;
            }
        }
        return null;
    }

    private static boolean hasWord(String text, String... words) {
        for (String word : words) {
            if (Pattern.compile("\\b" + Pattern.quote(word) + "\\b").matcher(text).find()) {
                return true;
            }
        }
        return false;
    }

    private static boolean canAttack(String raw) {
        Identifier id = AiCompanionTask.parseId(raw);
        if (id == null || !BuiltInRegistries.ENTITY_TYPE.containsKey(id)) {
            return false;
        }
        EntityType<?> type = BuiltInRegistries.ENTITY_TYPE.getValue(id);
        if (type == null || type == AiCompanionRegistry.ENTITY) {
            return false;
        }
        String normalized = id.toString();
        return !normalized.equals("minecraft:player");
    }

    private static void say(ServerPlayer player, AiCompanionEntity companion, String request, String text) {
        companion.rememberInteraction(request, text);
        reply(player, text);
    }

    private static void reply(ServerPlayer player, String text) {
        if (player == null || text == null) {
            return;
        }
        String clean = text.replaceAll("[\\p{Cntrl}\\s]+", " ").trim();
        if (clean.isEmpty()) {
            return;
        }
        MinecraftServer server = player.level().getServer();
        String name = AiCompanionConfig.companion_name;
        if (server != null) {
            AiCompanionEntity companion = AiCompanionRegistry.findCompanion(server, player.getUUID());
            if (companion != null) {
                name = companion.displayName();
            }
        }
        player.sendSystemMessage(Component.literal(name + ": " + clean));
    }

    private static String pick(Random rng, String[] options) {
        return options[rng.nextInt(options.length)];
    }

    private static String inventorySummary(AiCompanionEntity companion) {
        SimpleContainer inv = companion.getCompanionInventory();
        StringBuilder items = new StringBuilder();
        int nonEmpty = 0;
        for (int slot = 0; slot < inv.getContainerSize(); slot++) {
            ItemStack stack = inv.getItem(slot);
            if (stack.isEmpty()) {
                continue;
            }
            nonEmpty++;
            if (items.length() > 0) {
                items.append(", ");
            }
            Identifier key = BuiltInRegistries.ITEM.getKey(stack.getItem());
            items.append(key == null ? "unknown" : key.toString()).append(" x").append(stack.getCount());
            if (items.length() > 200) {
                items.append(", ...");
                break;
            }
        }
        return nonEmpty == 0 ? "empty" : items.toString();
    }

    private static int extractNumber(String text, int def, int min, int max) {
        try {
            Matcher m = NUMBER_PATTERN.matcher(text);
            if (m.find()) {
                int v = Integer.parseInt(m.group(1));
                return Math.max(min, Math.min(max, v));
            }
        } catch (RuntimeException ignored) {
            // fall through to default
        }
        return def;
    }

    private static String extractBlockName(String text) {
        String[] known = {"stone", "cobblestone", "dirt", "sand", "oak_log", "birch_log", "spruce_log",
                "iron_ore", "coal_ore", "gold_ore", "diamond_ore", "copper_ore", "deepslate",
                "granite", "diorite", "andesite", "netherrack", "oak_planks"};
        String spaced = text.replace(' ', '_');
        for (String k : known) {
            if (spaced.contains(k)) {
                return k;
            }
        }
        Matcher m = Pattern.compile("(?:mine|mining|dig|digging)\\s+([a-z_]+)").matcher(text);
        if (m.find()) {
            return normalizeItemAlias(m.group(1));
        }
        return null;
    }

    private static String extractEntityName(String text) {
        String[] known = {"zombie", "skeleton", "spider", "creeper", "cow", "sheep", "pig", "chicken",
                "wolf", "enderman", "slime", "witch"};
        for (String k : known) {
            if (text.contains(k)) {
                return k;
            }
        }
        Matcher m = Pattern.compile("(?:attack|kill|fight|hunt)\\s+([a-z_]+)").matcher(text);
        if (m.find()) {
            return m.group(1);
        }
        return null;
    }

    private static final java.util.Set<String> ITEM_STOPWORDS = java.util.Set.of(
            "me", "some", "the", "a", "an", "to", "for", "from", "of", "please", "items", "item",
            "stuff", "things", "it", "them", "and", "my", "your", "that", "this", "any", "all");

    private static String extractItemName(String text) {
        // 1. Explicit namespaced ids, e.g. minecraft:oak_wood.
        Matcher ns = Pattern.compile("([a-z0-9_.-]+:[a-z0-9_./-]+)").matcher(text);
        while (ns.find()) {
            String candidate = ns.group(1);
            if (AiCompanionTask.resolveItem(candidate) != null || AiCompanionTask.resolveBlock(candidate) != null) {
                return candidate;
            }
        }
        String spaced = text.replace(' ', '_');
        // 2. Common shorthand anywhere in the sentence.
        String[] known = {"oak_log", "birch_log", "spruce_log", "oak_wood", "cobblestone", "stone", "dirt", "stick",
                "coal", "raw_iron", "raw_gold", "raw_copper", "iron_ingot", "diamond", "emerald", "redstone",
                "lapis_lazuli", "clay_ball", "flint", "apple", "bread", "beef", "porkchop", "wheat"};
        for (String k : known) {
            if (spaced.contains(k)) {
                return k;
            }
        }
        // 3. Tokens right after a request verb, including two-word names like "oak wood".
        Matcher m = Pattern.compile("(?:give|bring|hand|collect|gather|fetch|find|get|mine|chop|pick\\s+up)\\s+(?:me\\s+)?(?:some\\s+)?(?:a\\s+)?(?:an\\s+)?(?:the\\s+)?([a-z_]+)(?:\\s+([a-z_]+))?").matcher(text);
        if (m.find()) {
            String first = m.group(1);
            String second = m.group(2);
            if (!ITEM_STOPWORDS.contains(first)) {
                if (second != null && !ITEM_STOPWORDS.contains(second)) {
                    String pair = first + "_" + second;
                    if (AiCompanionTask.resolveItem(pair) != null || AiCompanionTask.resolveBlock(pair) != null) {
                        return pair;
                    }
                }
                String single = normalizeItemAlias(first);
                if (AiCompanionTask.resolveItem(single) != null || AiCompanionTask.resolveBlock(single) != null) {
                    return single;
                }
            }
        }
        // 4. Any known item/block word, checking adjacent pairs first ("oak wood").
        String[] tokens = text.split("[^a-z0-9_]+");
        for (int i = 0; i + 1 < tokens.length; i++) {
            if (tokens[i].isEmpty() || tokens[i + 1].isEmpty()) {
                continue;
            }
            String pair = tokens[i] + "_" + tokens[i + 1];
            if (AiCompanionTask.resolveItem(pair) != null || AiCompanionTask.resolveBlock(pair) != null) {
                return pair;
            }
        }
        for (String token : tokens) {
            if (token.length() < 3 || ITEM_STOPWORDS.contains(token)) {
                continue;
            }
            String normalized = normalizeItemAlias(token);
            if (AiCompanionTask.resolveItem(normalized) != null) {
                return normalized;
            }
        }
        return null;
    }

    private static String normalizeItemAlias(String raw) {
        String value = raw == null ? "" : raw.trim().toLowerCase(Locale.ROOT);
        switch (value) {
            case "wood", "log", "logs", "tree" -> {
                return "oak_log";
            }
            case "cobble" -> {
                return "cobblestone";
            }
            case "planks", "plank" -> {
                return "oak_planks";
            }
            case "ingot", "iron" -> {
                return "iron_ingot";
            }
            default -> {
            }
        }
        if (value.endsWith("s") && value.length() > 3) {
            boolean rawKnown = AiCompanionTask.resolveItem(value) != null || AiCompanionTask.resolveBlock(value) != null;
            String singular = value.substring(0, value.length() - 1);
            boolean singularKnown = AiCompanionTask.resolveItem(singular) != null || AiCompanionTask.resolveBlock(singular) != null;
            if (!rawKnown && singularKnown) {
                return singular;
            }
        }
        return value;
    }
}
