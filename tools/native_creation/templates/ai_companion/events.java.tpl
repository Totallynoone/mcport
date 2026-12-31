package @@PKG@@;

import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.message.v1.ServerMessageEvents;
import net.minecraft.network.chat.Component;

/** Hooks chat messages that start with the trigger and server shutdown. */
public final class @@P@@Events {
    private static boolean registered;

    private @@P@@Events() {
    }

    public static void register() {
        if (registered) {
            return;
        }
        registered = true;
        ServerMessageEvents.CHAT_MESSAGE.register((message, sender, params) -> {
            String prompt = @@P@@Manager.triggerPrompt(message.signedContent());
            if (prompt == null) {
                return;
            }
            if (prompt.isEmpty()) {
                sender.sendSystemMessage(Component.literal(@@P@@Config.companion_name + ": Ask me something after "
                        + @@P@@Config.trigger + ", for example: " + @@P@@Config.trigger + " chop some wood"));
                return;
            }
            @@P@@Manager.request(sender, prompt);
        });
        ServerLifecycleEvents.SERVER_STOPPED.register(server -> @@P@@Manager.onServerStopped());
    }
}
