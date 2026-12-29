package com.example.crystal_kit;

import net.fabricmc.fabric.api.command.v2.CommandRegistrationCallback;
import net.minecraft.commands.Commands;
import net.minecraft.network.chat.Component;

public class CrystalCommandHandler {
    public static void register() {
        CommandRegistrationCallback.EVENT.register((dispatcher, registryAccess, environment) -> {
            dispatcher.register(Commands.literal("crystal").executes(context -> {
                context.getSource().sendSuccess(() -> Component.literal("Crystal Kit command executed!"), false);
                return 1;
            }));
        });
    }
}
