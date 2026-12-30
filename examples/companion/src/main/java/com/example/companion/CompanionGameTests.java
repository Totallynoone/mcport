package com.example.companion;

import com.example.companion.CompanionBrain.Task;
import com.example.companion.CompanionRequest.Type;
import net.fabricmc.fabric.api.gametest.v1.GameTest;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.gametest.framework.GameTestHelper;
import net.minecraft.resources.Identifier;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.item.ItemEntity;
import net.minecraft.world.entity.monster.zombie.Zombie;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.block.Blocks;
import net.minecraft.world.phys.AABB;
import org.jetbrains.annotations.Nullable;

import java.util.List;
import java.util.Set;
import java.util.HashSet;

/** Real server GameTests for the scripted companion. */
public class CompanionGameTests {

    // ---- Static checks: parser ----

    @GameTest
    public void testParserBasics(GameTestHelper helper) {
        check("Get me wood", Type.WOOD, "");
        check("chop a tree", Type.WOOD, "");
        check("bring me some logs", Type.WOOD, "");
        check("companion get me wood", Type.WOOD, "");
        check("get me stone", Type.STONE, "");
        check("I need cobblestone", Type.STONE, "");
        check("get me ore", Type.ORE, "");
        check("go mining", Type.ORE, "");
        check("bring me diamonds", Type.ORE, "");
        check("get me food", Type.FOOD, "");
        check("harvest some crops", Type.FOOD, "");
        check("I want apples", Type.FOOD, "");
        check("come here", Type.COME, "");
        check("come to me", Type.COME, "");
        check("follow me", Type.FOLLOW, "");
        check("stay close", Type.FOLLOW, "");
        check("stay", Type.STAY, "");
        check("wait here", Type.STAY, "");
        check("don't move", Type.STAY, "");
        check("wait", Type.WAIT, "");
        check("hold on", Type.WAIT, "");
        check("stop", Type.STOP, "");
        check("cancel that", Type.STOP, "");
        check("wander", Type.WANDER, "");
        check("explore", Type.EXPLORE, "");
        check("scout the area", Type.EXPLORE, "");
        check("guard me", Type.GUARD, "");
        check("protect me", Type.GUARD, "");
        check("status", Type.STATUS, "");
        check("what are you doing", Type.STATUS, "");
        check("help", Type.HELP, "");
        check("what can you do", Type.HELP, "");
        check("hello", Type.GREETING, "");
        check("hi there", Type.GREETING, "");
        check("thanks", Type.THANKS, "");
        check("good job", Type.THANKS, "");
        check("bye", Type.BYE, "");
        check("dance", Type.DANCE, "");
        check("give me your items", Type.GIVE, "");
        check("drop your stuff", Type.GIVE, "");
        check("mine sand", Type.MINE, "sand");
        check("get me dirt", Type.MINE, "dirt");
        check("get me sand block", Type.MINE, "sand");
        check("flibberflabber", Type.UNKNOWN, "");
        helper.succeed();
    }

    private static void check(String input, Type type, String word) {
        CompanionRequest request = CompanionParser.parse(input);
        if (request.type() != type || !request.word().equals(word)) {
            throw new AssertionError("Parse of '" + input + "' gave " + request.type() + "/'" + request.word()
                    + "', expected " + type + "/'" + word + "'");
        }
    }

    @GameTest
    public void testPhraseLibrary(GameTestHelper helper) {
        List<String> keys = CompanionPhrases.keys();
        helper.assertTrue(keys.size() >= 60, "Too few phrase keys: " + keys.size());
        helper.assertTrue(CompanionPhrases.totalLines() >= 300, "Too few phrase lines: " + CompanionPhrases.totalLines());
        for (String key : keys) {
            List<String> variants = CompanionPhrases.variants(key);
            helper.assertTrue(variants.size() >= 5, "Key " + key + " has only " + variants.size() + " variants");
            Set<String> seen = new HashSet<>();
            for (String line : variants) {
                helper.assertTrue(line != null && !line.isBlank(), "Blank phrase in " + key);
                helper.assertTrue(seen.add(line), "Duplicate phrase in " + key + ": " + line);
                String stripped = line.replace("{item}", "").replace("{count}", "");
                helper.assertFalse(stripped.contains("{") || stripped.contains("}"),
                        "Unknown placeholder in " + key + ": " + line);
                helper.assertTrue(line.length() <= 220, "Phrase too long in " + key);
            }
        }
        helper.succeed();
    }

    // ---- Entity behavior ----

    @GameTest(maxTicks = 200)
    public void testSpawnAndSocialPhrases(GameTestHelper helper) {
        buildFloor(helper, 1, 1, 5, 5, Blocks.STONE_BRICKS);
        ServerLevel level = helper.getLevel();
        CompanionEntity companion = helper.spawn(CompanionMod.COMPANION, new BlockPos(2, 1, 2));
        Player owner = helper.makeMockPlayer(GameType.SURVIVAL);
        place(helper, owner, new BlockPos(2, 1, 3));
        companion.setOwner(owner);

        int before = companion.getSpeechCount();
        for (String text : List.of("hello", "help", "status", "wander", "stay", "wait", "stop", "thanks", "bye", "flibberflabber")) {
            companion.getCompanionBrain().handleRequest(level, CompanionParser.parse(text));
        }
        helper.assertTrue(companion.getSpeechCount() >= before + 8, "Expected many spoken phases, got " + companion.getSpeechCount());
        helper.assertTrue(companion.getLastSpeech() != null && !companion.getLastSpeech().isBlank(), "No last speech");
        helper.succeed();
    }

    @GameTest(maxTicks = 400)
    public void testGatherStoneAndDeliver(GameTestHelper helper) {
        buildFloor(helper, 1, 1, 6, 6, Blocks.DIRT);
        BlockPos targetLocal = new BlockPos(4, 1, 4);
        helper.setBlock(targetLocal, Blocks.STONE);
        ServerLevel level = helper.getLevel();
        CompanionEntity companion = helper.spawn(CompanionMod.COMPANION, new BlockPos(3, 1, 4));
        Player owner = helper.makeMockPlayer(GameType.SURVIVAL);
        place(helper, owner, new BlockPos(3, 1, 3));
        companion.setOwner(owner);

        companion.getCompanionBrain().handleRequest(level, CompanionParser.parse("get me stone"));
        helper.assertTrue(companion.getCompanionBrain().getTask() == Task.GATHER, "Expected GATHER task");

        helper.succeedWhen(() -> {
            helper.assertTrue(helper.getBlockState(targetLocal).isAir(), "Stone block was not mined");
            helper.assertTrue(companion.getCompanionBrain().getTask() == Task.WANDER,
                    "Task not finished, still " + companion.getCompanionBrain().taskName());
            helper.assertTrue(companion.getBackpack().isEmpty(), "Backpack not empty after delivery");
            List<ItemEntity> drops = itemEntities(level, owner);
            int cobble = 0;
            for (ItemEntity item : drops) {
                if (item.getItem().is(Items.COBBLESTONE)) {
                    cobble += item.getItem().getCount();
                }
            }
            helper.assertTrue(cobble >= 1, "No cobblestone dropped near the owner");
        });
    }

    @GameTest(maxTicks = 500)
    public void testGatherWoodChainAndDeliver(GameTestHelper helper) {
        buildFloor(helper, 1, 1, 6, 6, Blocks.STONE_BRICKS);
        BlockPos log1 = new BlockPos(4, 1, 4);
        BlockPos log2 = new BlockPos(4, 2, 4);
        BlockPos log3 = new BlockPos(4, 3, 4);
        helper.setBlock(log1, Blocks.OAK_LOG);
        helper.setBlock(log2, Blocks.OAK_LOG);
        helper.setBlock(log3, Blocks.OAK_LOG);
        ServerLevel level = helper.getLevel();
        CompanionEntity companion = helper.spawn(CompanionMod.COMPANION, new BlockPos(3, 1, 4));
        Player owner = helper.makeMockPlayer(GameType.SURVIVAL);
        place(helper, owner, new BlockPos(3, 1, 3));
        companion.setOwner(owner);

        companion.getCompanionBrain().handleRequest(level, CompanionParser.parse("chop a tree"));
        helper.assertTrue(companion.getCompanionBrain().getTask() == Task.GATHER, "Expected GATHER task");

        helper.succeedWhen(() -> {
            helper.assertTrue(helper.getBlockState(log1).isAir(), "Bottom log was not mined");
            helper.assertTrue(helper.getBlockState(log2).isAir(), "Middle log was not mined");
            helper.assertTrue(helper.getBlockState(log3).isAir(), "Top log was not mined");
            helper.assertTrue(companion.getCompanionBrain().getTask() == Task.WANDER,
                    "Task not finished, still " + companion.getCompanionBrain().taskName());
            helper.assertTrue(companion.getBackpack().isEmpty(), "Backpack not empty after delivery");
            int logs = 0;
            for (ItemEntity item : itemEntities(level, owner)) {
                if (item.getItem().is(Items.OAK_LOG)) {
                    logs += item.getItem().getCount();
                }
            }
            helper.assertTrue(logs == 3, "Expected 3 oak logs at the owner, got " + logs);
        });
    }

    @GameTest(maxTicks = 200)
    public void testFollowAndStay(GameTestHelper helper) {
        buildFloor(helper, 1, 1, 7, 7, Blocks.STONE_BRICKS);
        ServerLevel level = helper.getLevel();
        CompanionEntity companion = helper.spawn(CompanionMod.COMPANION, new BlockPos(6, 1, 4));
        Player owner = helper.makeMockPlayer(GameType.SURVIVAL);
        place(helper, owner, new BlockPos(1, 1, 4));
        companion.setOwner(owner);

        companion.getCompanionBrain().handleRequest(level, CompanionParser.parse("follow me"));
        helper.assertTrue(companion.getCompanionBrain().getTask() == Task.FOLLOW, "Expected FOLLOW task");

        helper.succeedWhen(() -> {
            helper.assertTrue(companion.distanceTo(owner) <= 4.5,
                    "Companion did not follow, dist=" + companion.distanceTo(owner));
        });
    }

    @GameTest(maxTicks = 200)
    public void testGiveBackpack(GameTestHelper helper) {
        buildFloor(helper, 1, 1, 6, 6, Blocks.STONE_BRICKS);
        ServerLevel level = helper.getLevel();
        CompanionEntity companion = helper.spawn(CompanionMod.COMPANION, new BlockPos(4, 1, 4));
        Player owner = helper.makeMockPlayer(GameType.SURVIVAL);
        place(helper, owner, new BlockPos(3, 1, 4));
        companion.setOwner(owner);
        companion.addToBackpack(new ItemStack(Items.OAK_LOG, 5));
        companion.addToBackpack(new ItemStack(Items.COBBLESTONE, 2));

        companion.getCompanionBrain().handleRequest(level, CompanionParser.parse("give me your items"));
        helper.assertTrue(companion.getCompanionBrain().getTask() == Task.DELIVER, "Expected DELIVER task");

        helper.succeedWhen(() -> {
            helper.assertTrue(companion.getBackpack().isEmpty(), "Backpack not emptied");
            helper.assertTrue(companion.getCompanionBrain().getTask() == Task.WANDER,
                    "Task not finished, still " + companion.getCompanionBrain().taskName());
            int logs = 0;
            int cobble = 0;
            for (ItemEntity item : itemEntities(level, owner)) {
                if (item.getItem().is(Items.OAK_LOG)) {
                    logs += item.getItem().getCount();
                }
                if (item.getItem().is(Items.COBBLESTONE)) {
                    cobble += item.getItem().getCount();
                }
            }
            helper.assertTrue(logs == 5, "Expected 5 oak logs, got " + logs);
            helper.assertTrue(cobble == 2, "Expected 2 cobblestone, got " + cobble);
        });
    }

    @GameTest(maxTicks = 500)
    public void testGuardAttacksMonster(GameTestHelper helper) {
        buildFloor(helper, 1, 1, 7, 7, Blocks.STONE_BRICKS);
        ServerLevel level = helper.getLevel();
        CompanionEntity companion = helper.spawn(CompanionMod.COMPANION, new BlockPos(3, 1, 2));
        Player owner = helper.makeMockPlayer(GameType.SURVIVAL);
        place(helper, owner, new BlockPos(2, 1, 2));
        companion.setOwner(owner);
        @SuppressWarnings("unchecked")
        EntityType<Zombie> zombieType = (EntityType<Zombie>) (EntityType<?>) BuiltInRegistries.ENTITY_TYPE.getValue(
                Identifier.fromNamespaceAndPath("minecraft", "zombie"));
        Zombie zombie = helper.spawn(zombieType, new BlockPos(6, 1, 5));

        companion.getCompanionBrain().handleRequest(level, CompanionParser.parse("guard me"));
        helper.assertTrue(companion.getCompanionBrain().getTask() == Task.GUARD, "Expected GUARD task");

        helper.succeedWhen(() -> {
            helper.assertTrue(!zombie.isAlive(), "Zombie is still alive, hp=" + zombie.getHealth());
        });
    }

    // ---- Helpers ----

    private static void buildFloor(GameTestHelper helper, int x1, int z1, int x2, int z2, net.minecraft.world.level.block.Block block) {
        for (int x = x1; x <= x2; x++) {
            for (int z = z1; z <= z2; z++) {
                helper.setBlock(new BlockPos(x, 0, z), block);
            }
        }
    }

    private static void place(GameTestHelper helper, Player player, BlockPos localPos) {
        BlockPos world = helper.absolutePos(localPos);
        player.snapTo(world.getX() + 0.5, world.getY(), world.getZ() + 0.5, 0.0F, 0.0F);
    }

    private static List<ItemEntity> itemEntities(ServerLevel level, Player owner) {
        AABB box = new AABB(owner.getX() - 8.0, owner.getY() - 4.0, owner.getZ() - 8.0,
                owner.getX() + 8.0, owner.getY() + 5.0, owner.getZ() + 8.0);
        return level.getEntitiesOfClass(ItemEntity.class, box, ItemEntity::isAlive);
    }
}
