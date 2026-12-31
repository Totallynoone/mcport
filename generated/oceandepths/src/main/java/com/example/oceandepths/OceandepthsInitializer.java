package com.example.oceandepths;

import net.fabricmc.api.ModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class OceandepthsInitializer implements ModInitializer {
    public static final String MOD_ID = "oceandepths";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitialize() {
        MarineShardHandler.register();
        OxygenMaskHandler.register();
        CoralReefBlockHandler.register();
        AbyssalDwellerHandler.register();
        OceanDepthsTabHandler.register();
        LOGGER.info("Initialized {}", MOD_ID);
    }
}
