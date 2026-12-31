package com.example.aicompanion;

import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.message.v1.ServerMessageEvents;
import net.minecraft.network.chat.Component;

/** Hooks chat messages that start with the trigger and server shutdown. */
public final class AiCompanionEvents {
    private static boolean registered;

    private AiCompanionEvents() {
    }

    public static void register() {
        if (registered) {
            return;
        }
        registered = true;
        ServerMessageEvents.CHAT_MESSAGE.register((message, sender, params) -> {
            String prompt = AiCompanionManager.triggerPrompt(message.signedContent());
            if (prompt == null) {
                return;
            }
            if (prompt.isEmpty()) {
                sender.sendSystemMessage(Component.literal(AiCompanionConfig.companion_name + ": Ask me something after "
                        + AiCompanionConfig.trigger + ", for example: " + AiCompanionConfig.trigger + " chop some wood"));
                return;
            }
            AiCompanionManager.request(sender, prompt);
        });
        ServerLifecycleEvents.SERVER_STOPPED.register(server -> AiCompanionManager.onServerStopped());
    }
}
