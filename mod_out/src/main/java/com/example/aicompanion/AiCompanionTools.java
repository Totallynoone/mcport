package com.example.aicompanion;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.SimpleContainer;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.Blocks;

/**
 * Tool definitions offered to the LLM and their server-side execution.
 * The tools only ever queue companion tasks or change follow/stay mode; the
 * actual world interaction happens in AiCompanionTask through the entity's tick loop.
 */
final class AiCompanionTools {
    private AiCompanionTools() {
    }

    /** Built on demand so the collect_items radius limit follows config reloads. */
    static JsonArray toolDefinitions() {
        return buildDefinitions();
    }

    private static JsonObject prop(String type, String description, Integer minimum, Integer maximum) {
        JsonObject property = new JsonObject();
        property.addProperty("type", type);
        property.addProperty("description", description);
        if (minimum != null) {
            property.addProperty("minimum", minimum);
        }
        if (maximum != null) {
            property.addProperty("maximum", maximum);
        }
        return property;
    }

    private static JsonObject addTool(JsonArray tools, String name, String description, JsonObject properties, String... required) {
        JsonObject parameters = new JsonObject();
        parameters.addProperty("type", "object");
        parameters.add("properties", properties);
        if (required.length > 0) {
            JsonArray requiredArray = new JsonArray();
            for (String key : required) {
                requiredArray.add(key);
            }
            parameters.add("required", requiredArray);
        }
        parameters.addProperty("additionalProperties", false);
        JsonObject function = new JsonObject();
        function.addProperty("name", name);
        function.addProperty("description", description);
        function.add("parameters", parameters);
        JsonObject tool = new JsonObject();
        tool.addProperty("type", "function");
        tool.add("function", function);
        return tool;
    }

    private static JsonArray buildDefinitions() {
        JsonArray tools = new JsonArray();
        tools.add(addTool(tools, "get_status",
                "Check your health, position, current task, queued tasks, follow/stay mode and inventory contents.",
                new JsonObject()));
        tools.add(addTool(tools, "follow_player",
                "Stop staying and follow your owner again.",
                new JsonObject()));
        tools.add(addTool(tools, "come_to_player",
                "Cancel current tasks and walk to your owner (teleports only if very far away).",
                new JsonObject()));
        tools.add(addTool(tools, "stay",
                "Stop all tasks and stay at your current position until told to follow or come.",
                new JsonObject()));

        JsonObject chop = new JsonObject();
        chop.add("count", prop("integer", "How many log blocks to chop (1-16). Use about 3-6 for 'some wood'.", 1, 16));
        tools.add(addTool(tools, "chop_tree",
                "Chop nearby tree logs, walk over the drops and pick them up. Best tool in the inventory is equipped automatically.",
                chop));

        JsonObject mine = new JsonObject();
        mine.add("block", prop("string", "Block id to mine, e.g. stone, cobblestone, dirt, iron_ore, coal_ore, oak_log. Vanilla namespace is assumed.", null, null));
        mine.add("count", prop("integer", "How many blocks to mine (1-16).", 1, 16));
        tools.add(addTool(tools, "mine_block",
                "Mine nearby blocks of the given type and collect the drops. Uses the best tool in the inventory; blocks that need a stronger tool may drop nothing.",
                mine, "block"));

        JsonObject attack = new JsonObject();
        attack.add("target", prop("string", "Creature id to fight, e.g. zombie, skeleton, spider, cow, sheep, chicken, pig. Players cannot be targeted.", null, null));
        attack.add("count", prop("integer", "How many creatures to defeat (1-8).", 1, 8));
        tools.add(addTool(tools, "attack_nearest",
                "Walk to and fight the nearest creatures of the given type until the requested number are defeated.",
                attack, "target"));

        JsonObject collect = new JsonObject();
        collect.add("radius", prop("integer", "Search radius in blocks (default 8, at most the configured action radius).", 1, AiCompanionConfig.action_radius));
        tools.add(addTool(tools, "collect_items",
                "Walk over and pick up dropped items lying on the ground within the given radius.",
                collect));

        JsonObject give = new JsonObject();
        give.add("item", prop("string", "Item id to hand over, e.g. oak_log, cobblestone, raw_beef. Check get_status for what you carry.", null, null));
        give.add("count", prop("integer", "How many items to give (1-64).", 1, 64));
        tools.add(addTool(tools, "give_items",
                "Walk to your owner and hand over items from your inventory.",
                give, "item", "count"));
        return tools;
    }

    private static JsonObject ok(String key, String value) {
        JsonObject out = new JsonObject();
        out.addProperty("ok", true);
        out.addProperty(key, value);
        return out;
    }

    private static JsonObject error(String message) {
        JsonObject out = new JsonObject();
        out.addProperty("ok", false);
        out.addProperty("error", message);
        return out;
    }

    private static JsonObject parseArgs(String argumentsJson) {
        if (argumentsJson == null || argumentsJson.isBlank()) {
            return new JsonObject();
        }
        try {
            JsonElement parsed = JsonParser.parseString(argumentsJson);
            if (parsed.isJsonObject()) {
                return parsed.getAsJsonObject();
            }
        } catch (RuntimeException ignored) {
            // Treated as empty arguments; required fields then produce a clear error.
        }
        return new JsonObject();
    }

    private static String stringArg(JsonObject args, String key, String fallback) {
        JsonElement element = args.get(key);
        if (element == null || element.isJsonNull() || !element.isJsonPrimitive()) {
            return fallback;
        }
        String value = element.getAsString().trim();
        if (value.isEmpty() || value.length() > 128) {
            return fallback;
        }
        return value;
    }

    private static int intArg(JsonObject args, String key, int fallback, int min, int max) {
        JsonElement element = args.get(key);
        if (element == null || element.isJsonNull() || !element.isJsonPrimitive()) {
            return fallback;
        }
        try {
            int value = element.getAsJsonPrimitive().isNumber()
                    ? element.getAsInt()
                    : Integer.parseInt(element.getAsString().trim());
            return Math.max(min, Math.min(max, value));
        } catch (RuntimeException ignored) {
            return fallback;
        }
    }

    private static double round2(double value) {
        return Math.round(value * 100.0D) / 100.0D;
    }

    private static JsonObject getStatus(AiCompanionEntity companion) {
        JsonObject out = new JsonObject();
        out.addProperty("ok", true);
        out.addProperty("name", companion.displayName());
        out.addProperty("health", round2(companion.getHealth()));
        out.addProperty("max_health", round2(companion.getMaxHealth()));
        JsonArray position = new JsonArray();
        position.add(round2(companion.getX()));
        position.add(round2(companion.getY()));
        position.add(round2(companion.getZ()));
        out.add("position", position);
        out.addProperty("staying", companion.isStaying());
        ServerPlayer owner = companion.ownerPlayer();
        if (owner != null && owner.level() == companion.level()) {
            out.addProperty("owner_distance", round2(Math.sqrt(companion.distanceToSqr(owner))));
        } else {
            out.addProperty("owner_distance", -1.0D);
        }
        AiCompanionTask active = companion.getActiveTask();
        out.addProperty("active_task", active == null ? "none" : active.describe());
        out.addProperty("queued_tasks", companion.getQueuedTaskCount());
        SimpleContainer container = companion.getCompanionInventory();
        JsonArray inventory = new JsonArray();
        for (int slot = 0; slot < container.getContainerSize(); slot++) {
            ItemStack stack = container.getItem(slot);
            if (stack.isEmpty()) {
                continue;
            }
            JsonObject entry = new JsonObject();
            Identifier key = BuiltInRegistries.ITEM.getKey(stack.getItem());
            entry.addProperty("item", key == null ? "unknown" : key.toString());
            entry.addProperty("count", stack.getCount());
            inventory.add(entry);
        }
        out.add("inventory", inventory);
        out.addProperty("action_radius", AiCompanionConfig.action_radius);
        return out;
    }

    /**
     * Executes one tool call on the server thread and returns a JSON string
     * describing the result. Never throws; failures become {"ok":false,...}.
     */
    static String execute(AiCompanionEntity companion, ServerPlayer player, String name, String argumentsJson) {
        try {
            if (name == null || name.isBlank()) {
                return error("missing tool name").toString();
            }
            if (companion == null) {
                return error("companion not found").toString();
            }
            JsonObject args = parseArgs(argumentsJson);
            switch (name) {
                case "get_status":
                    return getStatus(companion).toString();
                case "follow_player":
                    companion.setStaying(false);
                    return ok("message", "Following you again.").toString();
                case "stay":
                    companion.clearTasks();
                    companion.setStaying(true);
                    return ok("message", "Staying here.").toString();
                case "come_to_player":
                    companion.clearTasks();
                    companion.setStaying(false);
                    companion.enqueueTask(AiCompanionTask.comeToOwner());
                    return ok("message", "Coming to you.").toString();
                case "chop_tree": {
                    int count = intArg(args, "count", 1, 1, 16);
                    companion.enqueueTask(AiCompanionTask.chopTree(count));
                    return ok("message", "Queued chop_tree x" + count).toString();
                }
                case "mine_block": {
                    String block = stringArg(args, "block", "");
                    if (block.isEmpty()) {
                        return error("'block' is required, for example stone or oak_log").toString();
                    }
                    if (AiCompanionTask.resolveBlock(block) == null) {
                        return error("unknown block '" + block + "'").toString();
                    }
                    int count = intArg(args, "count", 1, 1, 16);
                    companion.enqueueTask(AiCompanionTask.mineBlock(block, count));
                    return ok("message", "Queued mine_block " + block + " x" + count).toString();
                }
                case "attack_nearest": {
                    String target = stringArg(args, "target", "");
                    if (target.isEmpty()) {
                        return error("'target' is required, for example zombie or cow").toString();
                    }
                    Identifier id = AiCompanionTask.parseId(target);
                    if (id == null || !BuiltInRegistries.ENTITY_TYPE.containsKey(id)) {
                        return error("unknown creature '" + target + "'").toString();
                    }
                    EntityType<?> type = BuiltInRegistries.ENTITY_TYPE.getValue(id);
                    if (type == null || type == AiCompanionRegistry.ENTITY || target.equalsIgnoreCase("player") || target.toLowerCase(java.util.Locale.ROOT).endsWith(":player")) {
                        return error("I cannot attack '" + target + "'").toString();
                    }
                    int count = intArg(args, "count", 1, 1, 8);
                    companion.enqueueTask(AiCompanionTask.attack(target, count));
                    return ok("message", "Queued attack_nearest " + target + " x" + count).toString();
                }
                case "collect_items": {
                    int radius = intArg(args, "radius", 8, 1, AiCompanionConfig.action_radius);
                    companion.enqueueTask(AiCompanionTask.collect(radius));
                    return ok("message", "Queued collect_items within " + radius + " blocks").toString();
                }
                case "give_items": {
                    String item = stringArg(args, "item", "");
                    if (item.isEmpty()) {
                        return error("'item' is required, for example oak_log").toString();
                    }
                    Item resolved = AiCompanionTask.resolveItem(item);
                    if (resolved == null) {
                        return error("unknown item '" + item + "'").toString();
                    }
                    int count = intArg(args, "count", 1, 1, 64);
                    if (companion.getCompanionInventory().countItem(resolved) <= 0) {
                        return error("I don't have any " + new ItemStack(resolved).getHoverName().getString() + " in my inventory.").toString();
                    }
                    companion.enqueueTask(AiCompanionTask.give(item, count));
                    return ok("message", "Queued give_items " + item + " x" + count).toString();
                }
                default:
                    return error("unknown tool '" + name + "'").toString();
            }
        } catch (RuntimeException e) {
            return error("tool failed: " + e.getClass().getSimpleName()).toString();
        }
    }
}
