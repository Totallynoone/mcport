package com.example.crystal_kit;

import net.fabricmc.api.ModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class CrystalKitInitializer implements ModInitializer {
    public static final String MOD_ID = "crystal_kit";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitialize() {
        LOGGER.info("[crystal_kit] Initializing Crystal Kit v1.0.0...");
        CrystalShardHandler.register();
        CrystalBlockHandler.register();
        CrystalBlockRecipeHandler.register();
        CrystalCommandHandler.register();
        CrystalConfigHandler.register();
        CrystalSpriteHandler.register();
        LOGGER.info("[crystal_kit] Initialization complete.");
    }
}
