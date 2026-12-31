package com.example.chronowarp;

import net.fabricmc.api.ModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class ChronowarpInitializer implements ModInitializer {
    public static final String MOD_ID = "chronowarp";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitialize() {
        TemporalShardHandler.register();
        VelocityGlovesHandler.register();
        TimeDistortionBlockHandler.register();
        TimeRiftEntityHandler.register();
        ChronoWarpTabHandler.register();
        LOGGER.info("Initialized {}", MOD_ID);
    }
}
