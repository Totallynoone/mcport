package com.example.companion;

import net.minecraft.util.RandomSource;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Built-in chat lines. Every key has at least five variants.
 * Placeholders: {item} and {count}.
 */
public final class CompanionPhrases {
    private static final Map<String, List<String>> PHRASES = new LinkedHashMap<>();

    static {
        put("greeting",
                "Hey there, boss!", "Hello! Good to see you.", "Hi! I was just looking around.",
                "Hey! Ready for work.", "Morning, boss. What do you need?",
                "Hello hello! What is the plan?", "Hey, I am here. What should I do?",
                "Hi! I am bored. Give me a job.");
        put("greeting_again",
                "Back again? I am still here.", "Hey, I did not go anywhere.",
                "Hi again! What now?", "You missed me, right?", "Hello again, boss.",
                "Still here. Still ready.");
        put("greeting_night",
                "It is dark out. Stay close.", "Night time. Monsters will come.",
                "Good evening. Want me to guard?", "It is late. Maybe we should find shelter.",
                "Evening, boss. Watch your step.");
        put("thanks",
                "No problem, boss.", "Happy to help.", "Anytime.",
                "That is what I am here for.", "You are welcome.", "All part of the job.",
                "Glad I could help.", "No thanks needed.");
        put("thanks_work",
                "I try my best.", "Thanks, boss. I aim to please.", "Nice to hear that.",
                "Makes the work worth it.", "Appreciate it.", "I will keep it up.");
        put("bye",
                "See you later, boss.", "Bye! I will hold the fort.",
                "Later! Do not die out there.", "Take care.", "See ya around.",
                "Goodbye. Call me if you need me.");
        put("welcome",
                "Welcome back, boss.", "Good to see you again.", "There you are. I was waiting.",
                "Back from the trip? Nice.", "Hello again. What next?");
        put("sorry",
                "My bad, boss.", "Sorry about that.", "That was on me.", "Oops. I will fix it.",
                "Sorry, I got stuck.", "My fault. I will do better.");
        put("yes",
                "Yes, boss.", "Sure thing.", "On it.", "You got it.", "Consider it done.",
                "Right away.", "Got it.", "Okay, boss.");
        put("no",
                "I cannot do that.", "Sorry, no can do.", "That will not work.",
                "I cannot do that one.", "No, boss. Not that one.", "Nope. I cannot do it.",
                "That is beyond me.", "I have to say no to that.");

        put("ack_wood",
                "On it. I will find a tree.", "Wood? I will go chop some.",
                "Trees, here I come.", "I will get logs for you.", "Chop chop. Literally.",
                "I will bring back some wood.", "Looking for a tree now.");
        put("ack_stone",
                "Stone it is. I will grab some.", "I will mine some stone.", "Rocks? On it.",
                "Going for stone now.", "I will dig up some cobble for you.",
                "Stone, coming right up.", "I will find a rock to break.");
        put("ack_ore",
                "Ore? I will keep an eye out.", "Going mining for ore.",
                "I will look for ore blocks.", "Ores, here I come.",
                "Let me find some shiny rocks.", "I will dig until I find ore.",
                "Searching for ore now, boss.");
        put("ack_food",
                "I will find something to eat.", "Going to harvest some crops.",
                "Food, got it. Let me look around.", "I will check the farms.",
                "Looking for ripe crops now.", "I will bring back some food.",
                "Time to raid the garden. Politely.");
        put("ack_mine",
                "I will look for {item}.", "Going to find {item} now.",
                "On it. I will dig up {item}.", "{item}? Let me look around.",
                "I will bring you {item}.", "Searching for {item} now.",
                "Got it. {item} is on my list.");
        put("ack_give",
                "Alright, here comes the loot.", "I will hand over what I have.",
                "Let me empty my pockets for you.", "Coming over to drop the goods.",
                "Okay, I will bring it to you.", "Your items, coming right up.",
                "Dropping my stuff for you now.");
        put("ack_come",
                "Coming!", "On my way.", "Be right there.", "Coming to you, boss.",
                "Right behind you.", "I am on the way.", "Give me a second, I am coming.");
        put("ack_follow",
                "I will follow you.", "Right behind you, boss.", "Lead the way.",
                "I will stick with you.", "Following now.", "Okay, I will stay close.",
                "Where you go, I go.");
        put("ack_stay",
                "Staying here.", "I will hold this spot.", "Fine, I will wait right here.",
                "Not moving from this spot.", "Holding position.", "I will stay put.",
                "Standing guard here then.");
        put("ack_wander",
                "I will wander around a bit.", "Free roam? Sounds good.",
                "I will take a little walk.", "Time to stretch my legs.",
                "I will explore around here.", "Wandering off for a bit.");
        put("ack_explore",
                "I will scout the area.", "Going exploring.", "I will look around and report back.",
                "Off to check the area.", "Scouting now, boss.", "I will see what is out there.");
        put("ack_guard",
                "I will guard you.", "Watching your back now.", "Nothing gets past me.",
                "Guard duty. Got it.", "I will keep the monsters away.", "I am on guard.",
                "Standing watch, boss.");
        put("ack_stop",
                "Stopping.", "Okay, stopping.", "All done. I will stop.", "Stopping now, boss.",
                "Task cancelled.", "On hold. What next?", "I quit that job.", "Stopping. I am free.");
        put("ack_wait",
                "Waiting, boss.", "I will hold on.", "Okay, I will wait.", "Waiting right here.",
                "Take your time.", "No rush. I am waiting.");
        put("ack_dance",
                "Watch this!", "Time to dance!", "You want a show? Here it is.",
                "Spinning time!", "Party trick incoming!", "I call this the compass spin.");
        put("ack_status",
                "Checking my status.", "Here is my report.", "Let me see.", "One moment, checking.",
                "Reporting in.");
        put("ack_help",
                "Here is what I can do.", "I can do a lot. Check the list.",
                "These are my commands.", "Let me tell you what I know.", "Listening for requests now.");

        put("working",
                "Working on it.", "Give me a minute.", "Still working.", "Almost there.",
                "Keep your pants on, I am doing it.", "It takes time, boss.", "Working, working.");
        put("chopping",
                "Chop chop.", "Timber!", "This tree is coming down.", "Breaking logs now.",
                "One log at a time.", "Hear that? That is me chopping.", "Down goes the tree.");
        put("digging",
                "Digging now.", "Working on the stone.", "Breaking the block.", "This rock is tough.",
                "One hit. Two hits. Done.", "Dig dig dig.", "Making a hole, as requested.");
        put("searching_wood",
                "Looking for a tree.", "I do not see wood yet.",
                "Where is a forest when you need one?", "Scanning for logs.",
                "No trees nearby so far.", "Let me find a nice tree.");
        put("searching_stone",
                "Looking for stone.", "Scanning the ground for rocks.", "I need to find some stone.",
                "No stone in sight yet.", "Let me check around.", "Hunting for cobble.");
        put("searching_ore",
                "Looking for ore.", "No ore in sight yet.", "Ore is hard to find up here.",
                "Scanning for shiny blocks.", "Ore, ore, where are you?", "Still hunting for ore.");
        put("searching_food",
                "Looking for food.", "No crops nearby.", "Where is a farm?",
                "Scanning for ripe plants.", "I hope there are berries around.",
                "Still looking for something to eat.");
        put("heading_there",
                "On my way.", "Heading over.", "Walking there now.", "Almost at the spot.",
                "Moving to it.", "Going to the block now.");
        put("found_target",
                "Found it!", "There it is.", "Got a target.", "I see it. Going in.",
                "Found what I need.", "That one looks good.", "Target spotted.");
        put("found_tree",
                "Found a tree.", "Nice tree over there.", "That tree is mine.",
                "Spotted a tree.", "Here is some wood.", "Tree located.");
        put("found_ore",
                "Found ore!", "Ore spotted.", "Hello, shiny rocks.",
                "That looks like ore.", "Got an ore block.", "Ore located.");
        put("found_crop",
                "Found crops.", "Perfect, some ripe plants.", "Food located.",
                "That looks ready to pick.", "Spotted something to harvest.");

        put("delivery",
                "Here you go.", "There you have it, boss.", "All yours.", "Delivery for you.",
                "Here is the stuff.", "Take it. {count} {item}.",
                "Freshly gathered. {count} {item}.", "Here you go: {count} {item}.",
                "Catch!", "Special delivery: {count} {item}.");
        put("delivery_partial",
                "That is all I could find.", "It is not much, but here you go.",
                "I only found some. Here.", "Here is what I got. {count} {item}.",
                "Not the full order, but it is something.",
                "Ran out of luck. Take what I found.",
                "Partial delivery: {count} {item}.");
        put("delivery_nothing",
                "Here, take my whole stash.", "Emptying my pockets now.", "All yours, boss.",
                "Here is everything I have.", "Take it all.", "Here is my backpack, basically.");
        put("got_item",
                "Got {count} {item}.", "Picked up {count} {item}.",
                "That is {count} {item} in the bag.", "Added {count} {item} to my pack.",
                "Nice, {count} {item}.", "{count} {item}, safely in my hands.",
                "I have {count} {item} now.", "One more: {count} {item}.");
        put("empty_hands",
                "My pockets are empty.", "I have nothing to give.", "Nothing in my pack.",
                "I have nothing yet, boss.", "Empty handed right now.", "No items on me.");
        put("pickup",
                "Picking it up.", "Grabbing the drops.", "Mine, mine, mine.", "Got it.",
                "Into the bag it goes.", "Thank you for the free stuff.");
        put("dropping",
                "Dropping it now.", "Here it comes.", "Tossing it over.", "Catch!",
                "Releasing the goods.", "Item drop, incoming.");

        put("no_wood",
                "I cannot find any trees nearby.", "No wood around here, boss.",
                "I looked, but there are no trees.", "There is no forest in sight.",
                "No logs here. Maybe go further out?", "I see no wood at all.",
                "No tree found. Need to go somewhere greener.");
        put("no_stone",
                "I cannot find stone here.", "No rocks around.",
                "The ground is too soft. No stone here.", "No stone in reach, boss.",
                "I found nothing solid to dig.", "No cobble around here.", "Stone? None in sight.");
        put("no_ore",
                "No ore around, boss.", "I cannot find any ore here.",
                "Not a single ore block nearby.", "No ore in sight.",
                "This area has no ore. Try deeper.", "I looked everywhere and found no ore.");
        put("no_food",
                "I found no food.", "No crops around here.", "Nothing edible in sight.",
                "There is nothing to harvest here.", "No food found, boss.",
                "No berries, no crops, no luck.");
        put("no_block",
                "I cannot find any {item} nearby.", "No {item} around here.",
                "I looked, but no {item}.", "There is no {item} in reach.",
                "I cannot see any {item}.", "No {item} found, boss.",
                "Where is a {item} when you need one?");
        put("cant_reach",
                "I can see it, but I cannot reach it.", "That block is out of reach.",
                "I am stuck. I cannot get to it.", "There is no path to that spot.",
                "I cannot get close enough.", "I see the target, but my legs say no.");
        put("owner_far",
                "You are too far away, boss.", "I cannot reach you. Come closer?",
                "Where did you go? I cannot find you.", "You are too far. Wait for me?",
                "I lost you. I will stay here.", "Come back! I have stuff for you.",
                "I cannot deliver if I cannot see you.");
        put("no_owner",
                "I do not know who my boss is.", "I have no owner. Spawn me properly.",
                "I forgot who I work for.", "No boss found. I will just stand here.",
                "Who am I working for again?", "I need a player to follow.");
        put("inventory_full",
                "My backpack is full.", "No more room in my pack.", "I cannot carry any more.",
                "My hands are full.", "That is all I can carry.",
                "Backpack at maximum. I should drop this off.");
        put("stuck",
                "I am stuck.", "Something is in my way.", "I cannot move. Let me think.",
                "I am stuck on the terrain.", "My path is blocked.", "I got wedged somewhere.");

        put("follow_yes",
                "I will follow you.", "Right behind you, boss.", "Lead the way.",
                "I am sticking with you.", "Following.", "Following you now.");
        put("stay_here",
                "Staying here.", "I will wait here.", "Holding my spot.", "Not moving an inch.",
                "Standing right here.", "I will guard this spot.", "Okay, I stay.");
        put("wait_here",
                "Waiting.", "I will wait, boss.", "Fine, I will wait.",
                "Take your time. I am here.", "Waiting on you.", "No hurry. I can wait.");
        put("come_here",
                "Coming!", "On my way to you.", "Be right there.", "Coming over.",
                "Here I come.", "I am on my way, boss.");
        put("wander_yes",
                "I will wander around.", "Time for a little walk.", "I will roam a bit.",
                "Let me stretch my legs.", "Wandering now.", "I will look around this area.");
        put("guard_start",
                "I am on guard.", "Watching your back.", "Guard mode on.", "I will protect you.",
                "Nothing gets past me, boss.", "Standing watch.");
        put("guard_none",
                "No monsters around. Good.", "All quiet here.", "Nothing to fight right now.",
                "I see no threats.", "The area looks safe.", "No enemies in sight, boss.");
        put("guard_engage",
                "Enemy spotted!", "Got one! Watch me.", "Hostile nearby. Engaging.",
                "I see a monster. Going in.", "Leaving this one to me.", "Threat found. I am on it.");
        put("guard_done",
                "Threat cleared.", "Got it, boss.", "Another one down.", "All clear.",
                "That was easy.", "Monster handled.");
        put("explore_start",
                "I will explore the area.", "Going scouting.", "Off to look around.",
                "Exploring now, boss.", "Let me check what is out there.", "Scouting ahead.");
        put("explore_return",
                "I found nothing interesting.", "I am back. Nothing much out there.",
                "Just trees and rocks, boss.", "Explored the area. All quiet.",
                "Back from my walk.", "Nothing new out there.");

        put("status_idle",
                "I am just wandering around.", "Nothing much. Just walking.", "I am idle, boss.",
                "Just keeping an eye on things.", "Wandering and waiting for orders.",
                "Idle and ready.");
        put("status_follow",
                "I am following you.", "Right behind you, boss.", "Staying close to you.",
                "Following your steps.", "On your trail.");
        put("status_stay",
                "I am staying put.", "Waiting right here, as told.", "Holding this spot.",
                "Not moving until you say so.", "Still standing here.");
        put("status_gather",
                "I am gathering {item}.", "Working on getting {item}.",
                "Collecting {item} right now.", "On the {item} job.", "Still gathering {item}.",
                "I have collected {count} so far.");
        put("status_deliver",
                "I am bringing you the items.", "On my way to deliver.",
                "Coming over with the loot.", "Heading to you to drop this off.",
                "Delivery in progress.");
        put("status_explore",
                "I am exploring.", "Scouting the area.", "Out looking around.",
                "Walking around and checking things.", "Still exploring.");
        put("status_guard",
                "I am guarding you.", "On guard duty.", "Watching for monsters.",
                "Keeping an eye out.", "Protecting you, boss.");
        put("status_inventory",
                "I am carrying {count} {item}.", "My pack has {count} {item}.",
                "{count} {item} in my backpack.", "I have {count} {item} on me.",
                "Backpack: {count} {item}.", "Currently carrying {count} {item}.");
        put("status_empty",
                "My backpack is empty.", "I have nothing on me.", "Nothing in my pack.",
                "Hands are empty.", "No items carried.");

        put("dont_understand",
                "I do not understand that.", "Huh?", "What do you want me to do?",
                "I did not get that, boss.", "Say that again?", "Not sure what that means.",
                "I only do simple jobs.", "That is not in my script.",
                "Sorry, I did not catch that.", "You lost me.", "I do not know that one.",
                "Try asking me for wood, stone, ore, or food.");
        put("dont_understand_hint",
                "Try: get me wood. Or: come here. Or: give me your items.",
                "I know jobs like get wood, mine stone, get ore, and get food.",
                "Say help to see my full list.",
                "Ask me for wood, stone, ore, food, or a block name.",
                "Keep it simple: get wood, come here, stay, follow me.",
                "I understand simple orders. Say help.");
        put("help",
                "I can get wood, stone, ore, food, or any block you name. I can come, follow, stay, wait, wander, explore, guard, give you my items, dance, or stop.",
                "Try: get me wood. Get me stone. Get me ore. Get me food. Mine sand. Come here. Follow me. Stay. Wait. Wander. Explore. Guard. Give me your items. Stop. Status.",
                "My jobs: gather things, drop them at your feet, follow you, wait, explore, guard you, and dance. Say status to check on me.",
                "Ask me to get wood, stone, ore, food, or a block. Tell me to come, follow, stay, wait, explore, guard, or stop.",
                "I can gather blocks, carry them, and drop them near you. I can also guard you, scout around, and do a little dance.",
                "Simple orders work best. Examples: get me wood, mine coal, give me your items, come here, stay, guard, status.",
                "Say what you need in plain words. I know wood, stone, ore, food, blocks, and movement orders. Say help anytime.",
                "I am a scripted helper. I do not need the internet. I gather, deliver, follow, wait, guard, explore, and dance.");
        put("spawn",
                "Reporting for duty!", "Companion online. Hello, boss!", "Here I am. What do we do first?",
                "At your service.", "Ready to work, boss.", "New helper on the job.");
        put("removed",
                "Goodbye, boss. It was fun.", "Signing off.", "Until next time.",
                "I will be around somewhere.", "Removing myself. See you!");

        put("thinking", "Hmm.", "Let me think.", "One moment.", "Where did I put my map?",
                "Thinking...", "Let me see here.");
        put("idle_hum",
                "La la la...", "Nice weather, huh?", "I wonder what is over that hill.",
                "Just walking around.", "Do not mind me.", "Hmm, pretty clouds.",
                "I could use a snack.", "This grass is nice.", "Nothing to do, so I walk.",
                "Waiting for orders...");
        put("wander_comment",
                "I will take a look over here.", "What is behind this tree?",
                "Just stretching my legs.", "Ooh, a flower.", "This looks like a nice spot.",
                "I am going for a short walk.", "Let me look around a bit.",
                "I wonder what is that way.", "Exploring a little.", "A quick stroll, boss.");
        put("night_comment",
                "It is getting dark.", "Night is coming. Stay near me.",
                "I hear zombies out there.", "Maybe light a torch, boss.",
                "It is too dark to see well.");
        put("rain_comment",
                "It is raining. I do not mind.", "Rain again.", "I am getting wet.",
                "Nice weather for crops.", "Thunder? I am staying close.");
    }

    private CompanionPhrases() {
    }

    private static void put(String key, String... variants) {
        PHRASES.put(key, List.of(variants));
    }

    public static List<String> variants(String key) {
        return PHRASES.getOrDefault(key, List.of());
    }

    public static List<String> keys() {
        return Collections.unmodifiableList(new ArrayList<>(PHRASES.keySet()));
    }

    public static int totalLines() {
        int total = 0;
        for (List<String> list : PHRASES.values()) {
            total += list.size();
        }
        return total;
    }

    public static String pick(String key, RandomSource random, int avoidIndex, Object... args) {
        List<String> list = PHRASES.get(key);
        if (list == null || list.isEmpty()) {
            return "(" + key + ")";
        }
        int index = random.nextInt(list.size());
        if (list.size() > 1 && index == avoidIndex) {
            index = (index + 1 + random.nextInt(list.size() - 1)) % list.size();
        }
        String text = list.get(index);
        if (args.length > 0 && args[0] != null) {
            text = text.replace("{item}", String.valueOf(args[0]));
        }
        if (args.length > 1 && args[1] != null) {
            text = text.replace("{count}", String.valueOf(args[1]));
        }
        return text;
    }
}
