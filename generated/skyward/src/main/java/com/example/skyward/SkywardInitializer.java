package com.example.skyward;

import net.fabricmc.api.ModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class SkywardInitializer implements ModInitializer {
    public static final String MOD_ID = "skyward";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitialize() {
        AerialCompassHandler.register();
        WindriderBootsHandler.register();
        SkyCloudBlockHandler.register();
        SkyWhaleHandler.register();
        SkywardTabHandler.register();
        LOGGER.info("Initialized {}", MOD_ID);
    }
}
