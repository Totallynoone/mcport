package com.example.my_test_mod;

import net.fabricmc.api.ModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class MyTestModInitializer implements ModInitializer {
    public static final String MOD_ID = "my_test_mod";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitialize() {
        LOGGER.info("[my_test_mod] Initializing Test Mod v1.0.0...");
        ItemHandler.register();
        BlockHandler.register();
        LOGGER.info("[my_test_mod] Initialization complete.");
    }
}
