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
        LOGGER.info("Initialized {} (script-based, no API)", MOD_ID);
    }
}
