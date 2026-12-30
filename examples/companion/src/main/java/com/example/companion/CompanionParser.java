package com.example.companion;

import com.example.companion.CompanionRequest.Type;

import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * Turns free chat text into a scripted request. No AI model is used.
 * Add new request types here, then handle them in {@link CompanionBrain}.
 */
public final class CompanionParser {
    private static final Set<String> GREETING_WORDS = Set.of(
            "hi", "hello", "hey", "yo", "sup", "howdy", "hiya", "greetings", "morning", "evening");
    private static final Set<String> WOOD_WORDS = Set.of(
            "wood", "woods", "log", "logs", "tree", "trees", "timber", "oak", "spruce", "birch",
            "jungle", "acacia", "cherry", "mangrove", "pale_oak", "planks", "plank");
    private static final Set<String> STONE_WORDS = Set.of(
            "stone", "stones", "cobble", "cobblestone", "cobblestones", "rock", "rocks");
    private static final Set<String> ORE_WORDS = Set.of(
            "ore", "ores", "iron", "coal", "copper", "gold", "diamond", "diamonds", "redstone",
            "lapis", "emerald", "emeralds", "quartz", "mining");
    private static final Set<String> FOOD_WORDS = Set.of(
            "food", "foods", "apple", "apples", "bread", "carrot", "carrots", "potato", "potatoes",
            "wheat", "berry", "berries", "crop", "crops", "harvest", "eat", "meal", "meals");
    private static final Set<String> GATHER_VERBS = Set.of(
            "get", "fetch", "bring", "gather", "collect", "chop", "cut", "mine", "dig", "find",
            "grab", "loot", "harvest", "need", "want", "take");
    private static final Set<String> FILLER = Set.of(
            "get", "me", "us", "some", "a", "an", "the", "please", "can", "you", "could", "would",
            "i", "want", "need", "my", "for", "more", "bring", "fetch", "gather", "collect", "mine",
            "dig", "chop", "cut", "find", "grab", "go", "and", "then", "now", "quickly", "fast",
            "buddy", "companion", "hey", "ok", "okay", "of", "that", "this", "it", "up", "just",
            "also", "to", "do", "give", "hand", "over", "drop", "throw", "toss", "pass", "let",
            "have", "bit", "few", "couple", "stuff", "things", "thing", "block", "blocks");

    private CompanionParser() {
    }

    public static String normalize(String raw) {
        if (raw == null) {
            return "";
        }
        String text = raw.toLowerCase(Locale.ROOT);
        text = text.replace("c'mere", "come here").replace("c mere", "come here");
        text = text.replace("don't", "dont").replace("do not", "dont");
        text = text.replace("what's", "whats").replace("what are", "what");
        text = text.replaceAll("[^a-z0-9_ ]", " ");
        return text.replaceAll("\\s+", " ").trim();
    }

    public static CompanionRequest parse(String raw) {
        String text = normalize(raw);
        if (text.isEmpty()) {
            return CompanionRequest.of(Type.UNKNOWN);
        }
        String[] tokens = text.split(" ");
        List<String> words = List.of(tokens);
        Set<String> wordSet = Set.copyOf(words);
        String padded = " " + text + " ";

        // Strip an optional name at the start: "companion get me wood".
        if (tokens.length > 1 && (tokens[0].equals("companion") || tokens[0].equals("buddy")
                || tokens[0].equals("bot") || tokens[0].equals("friend"))) {
            return parse(text.substring(tokens[0].length() + 1));
        }

        if (containsAny(wordSet, "thanks", "thank", "thx", "ty", "cheers")
                || padded.contains(" thank you ") || padded.contains(" good job ")
                || padded.contains(" well done ") || padded.contains(" nice work ")
                || padded.contains(" good work ")) {
            return CompanionRequest.of(Type.THANKS);
        }
        if (containsAny(wordSet, "bye", "goodbye", "cya", "farewell")
                || padded.contains(" see ya ") || padded.contains(" see you ")
                || padded.contains(" later alligator ")) {
            return CompanionRequest.of(Type.BYE);
        }
        if (GREETING_WORDS.contains(tokens[0]) && tokens.length <= 4) {
            return CompanionRequest.of(Type.GREETING);
        }
        if (containsAny(wordSet, "help", "commands", "abilities")
                || padded.contains(" what can you do ") || padded.contains(" how do i use ")
                || padded.contains(" what do you do ")) {
            return CompanionRequest.of(Type.HELP);
        }
        if (containsAny(wordSet, "status", "report", "progress", "inventory")
                || padded.contains(" what are you doing ") || padded.contains(" whats up ")
                || padded.contains(" what you doing ") || padded.contains(" what are u doing ")
                || padded.contains(" where are you ") || padded.contains(" what do you have ")
                || padded.contains(" how is it going ") || padded.contains(" what you got ")) {
            return CompanionRequest.of(Type.STATUS);
        }
        if (containsAny(wordSet, "stop", "cancel", "halt", "abort", "enough", "quit")
                || padded.contains(" stand down ") || padded.contains(" cut it out ")
                || padded.contains(" knock it off ")) {
            return CompanionRequest.of(Type.STOP);
        }
        if (padded.contains(" dont follow ") || padded.contains(" dont come ")
                || padded.contains(" no follow ")) {
            return CompanionRequest.of(Type.STAY);
        }
        if (wordSet.contains("follow")
                || padded.contains(" come with me ") || padded.contains(" stick with me ")
                || padded.contains(" stay close ") || padded.contains(" come along ")
                || padded.contains(" follow me ")) {
            return CompanionRequest.of(Type.FOLLOW);
        }
        if (wordSet.contains("stay") || wordSet.contains("freeze")
                || padded.contains(" wait here ") || padded.contains(" dont move ")
                || padded.contains(" hold position ") || padded.contains(" stand still ")) {
            return CompanionRequest.of(Type.STAY);
        }
        if (wordSet.contains("wait")
                || padded.contains(" hold on ") || padded.contains(" one sec ")
                || padded.contains(" hold up ") || padded.contains(" wait a bit ")) {
            return CompanionRequest.of(Type.WAIT);
        }
        if (wordSet.contains("dance") || wordSet.contains("spin")
                || padded.contains(" party trick ") || padded.contains(" do a trick ")) {
            return CompanionRequest.of(Type.DANCE);
        }
        if (wordSet.contains("come") || padded.contains(" come here ")
                || padded.contains(" over here ") || padded.contains(" to me ")
                || padded.contains(" get over here ")) {
            return CompanionRequest.of(Type.COME);
        }
        if (wordSet.contains("wander") || wordSet.contains("roam")
                || padded.contains(" free roam ") || padded.contains(" walk around ")) {
            return CompanionRequest.of(Type.WANDER);
        }
        if (wordSet.contains("explore") || wordSet.contains("scout")
                || padded.contains(" look around ") || padded.contains(" check the area ")
                || padded.contains(" go explore ")) {
            return CompanionRequest.of(Type.EXPLORE);
        }
        if (wordSet.contains("guard") || wordSet.contains("protect") || wordSet.contains("defend")
                || padded.contains(" watch over ") || padded.contains(" watch my back ")
                || wordSet.contains("kill") || wordSet.contains("fight") || wordSet.contains("attack")) {
            return CompanionRequest.of(Type.GUARD);
        }

        // Dropping the whole backpack is different from "give me wood".
        if (padded.contains(" give me your ") || padded.contains(" give me everything ")
                || padded.contains(" give me all ") || padded.contains(" drop your ")
                || padded.contains(" drop your items ") || padded.contains(" drop it all ")
                || padded.contains(" hand it over ") || padded.contains(" hand over your ")
                || padded.contains(" drop the items ") || padded.contains(" drop everything ")
                || padded.contains(" give it to me ") || padded.contains(" give it here ")
                || padded.contains(" empty your pockets ") || padded.contains(" what do you have for me ")) {
            return CompanionRequest.of(Type.GIVE);
        }
        if (tokens.length <= 2 && (wordSet.contains("give") || wordSet.contains("drop"))
                && !hasGatherVerb(wordSet)) {
            return CompanionRequest.of(Type.GIVE);
        }

        Type category = categoryOf(wordSet);
        if (category != null) {
            return CompanionRequest.of(category);
        }

        boolean gatherVerb = hasGatherVerb(wordSet);
        if (gatherVerb || padded.contains(" give me ")) {
            if (padded.contains(" mining ") || padded.contains(" go mine ")
                    || text.equals("mine") || text.equals("dig")) {
                return CompanionRequest.of(Type.ORE);
            }
            if (padded.contains(" go chop ") || padded.contains(" go cut ")) {
                return CompanionRequest.of(Type.WOOD);
            }
            // "give me <word>" / "get me <word>" / "mine <word>" -> specific block
            String word = firstMeaningfulWord(words);
            if (!word.isEmpty()) {
                return new CompanionRequest(Type.MINE, word);
            }
            if (wordSet.contains("something") || wordSet.contains("anything")
                    || wordSet.contains("stuff") || wordSet.contains("things")) {
                return CompanionRequest.of(Type.UNKNOWN);
            }
            return CompanionRequest.of(Type.UNKNOWN);
        }
        if (wordSet.contains("wood") || wordSet.contains("tree") || wordSet.contains("log")) {
            return CompanionRequest.of(Type.WOOD);
        }
        if (wordSet.contains("mine") || wordSet.contains("mining") || wordSet.contains("dig")) {
            return CompanionRequest.of(Type.ORE);
        }
        return CompanionRequest.of(Type.UNKNOWN);
    }

    private static boolean hasGatherVerb(Set<String> words) {
        for (String w : words) {
            if (GATHER_VERBS.contains(w)) {
                return true;
            }
        }
        return false;
    }

    private static Type categoryOf(Set<String> words) {
        for (String w : words) {
            if (WOOD_WORDS.contains(w)) {
                return Type.WOOD;
            }
            if (STONE_WORDS.contains(w)) {
                return Type.STONE;
            }
            if (ORE_WORDS.contains(w)) {
                return Type.ORE;
            }
            if (FOOD_WORDS.contains(w)) {
                return Type.FOOD;
            }
        }
        return null;
    }

    private static String firstMeaningfulWord(List<String> words) {
        for (String w : words) {
            if (!FILLER.contains(w)) {
                return w;
            }
        }
        return "";
    }

    private static boolean containsAny(Set<String> words, String... candidates) {
        for (String c : candidates) {
            if (words.contains(c)) {
                return true;
            }
        }
        return false;
    }
}
