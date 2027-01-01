package com.example.aicompanion;

import java.util.Arrays;
import java.util.List;
import java.util.Locale;

/**
 * Occupations / modes the companion can run autonomously when it has no manual task.
 * Stored on the entity as a lowercase id in the Profession NBT field.
 */
enum AiCompanionMode {
    WANDERER("wanderer", "follows loosely, wanders around and explores like a player"),
    MINER("miner", "automatically mines nearby stone, natural blocks and ores"),
    LUMBERJACK("lumberjack", "automatically chops nearby trees and collects the logs"),
    GUARD("guard", "automatically attacks nearby hostile mobs"),
    FARMER("farmer", "collects nearby dropped items and keeps the area tidy"),
    SCOUT("scout", "roams a wider area and gathers dropped items"),
    QUARTERMASTER("quartermaster", "finds the chosen resource and hands it to you");

    private final String id;
    private final String description;

    AiCompanionMode(String id, String description) {
        this.id = id;
        this.description = description;
    }

    String id() {
        return this.id;
    }

    String description() {
        return this.description;
    }

    static List<String> ids() {
        return Arrays.stream(values()).map(AiCompanionMode::id).toList();
    }

    /** Parses a mode id or a friendly alias; returns null when unknown. */
    static AiCompanionMode parse(String raw) {
        if (raw == null) {
            return null;
        }
        String value = raw.trim().toLowerCase(Locale.ROOT);
        if (value.isEmpty()) {
            return null;
        }
        return switch (value) {
            case "wanderer", "wander", "none", "idle", "normal", "player", "free" -> WANDERER;
            case "miner", "mine", "mining", "digger" -> MINER;
            case "lumberjack", "lumber", "woodcutter", "chopper", "chop", "wood" -> LUMBERJACK;
            case "guard", "attack", "fighter", "warrior", "defend", "defender", "protector", "soldier" -> GUARD;
            case "farmer", "farm", "harvester" -> FARMER;
            case "scout", "explorer", "roamer" -> SCOUT;
            case "quartermaster", "give", "giver", "deliver", "deliverer", "courier", "supplier", "collector" -> QUARTERMASTER;
            default -> null;
        };
    }
}
