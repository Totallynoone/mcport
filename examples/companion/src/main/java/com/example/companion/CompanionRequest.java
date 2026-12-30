package com.example.companion;

/** One parsed player request. {@code word} holds the block word for MINE requests. */
public record CompanionRequest(Type type, String word) {
    public enum Type {
        WOOD, STONE, ORE, FOOD, MINE,
        GIVE, COME, FOLLOW, STAY, WANDER, EXPLORE, GUARD,
        STOP, WAIT, STATUS, HELP, GREETING, THANKS, BYE, DANCE,
        UNKNOWN
    }

    public CompanionRequest {
        if (word == null) {
            word = "";
        }
    }

    public static CompanionRequest of(Type type) {
        return new CompanionRequest(type, "");
    }
}
