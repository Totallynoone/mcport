package com.example.aicompanion;

import net.fabricmc.api.ModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class AicompanionInitializer implements ModInitializer {
    public static final String MOD_ID = "aicompanion";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitialize() {
        AiCompanionConfig.load();
        AiCompanionRegistry.register();
        AiCompanionCommand.register();
        AiCompanionEvents.register();
        LOGGER.info("Initialized {}", MOD_ID);
    }
}
