package com.example.astraltools;

import net.fabricmc.api.ModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class AstraltoolsInitializer implements ModInitializer {
    public static final String MOD_ID = "astraltools";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitialize() {
        StarlightIngotHandler.register();
        NovaSwordHandler.register();
        PulsePickaxeHandler.register();
        StarforgedAnvilHandler.register();
        StarSpriteHandler.register();
        AstralToolsTabHandler.register();
        LOGGER.info("Initialized {}", MOD_ID);
    }
}
