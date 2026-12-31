package com.example.voidlight;

import net.fabricmc.api.ModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class VoidlightInitializer implements ModInitializer {
    public static final String MOD_ID = "voidlight";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitialize() {
        LumineShardHandler.register();
        ResonantGearHandler.register();
        GlowingMossBlockHandler.register();
        ResonantCrystalHandler.register();
        VoidWispHandler.register();
        VoidLightTabHandler.register();
        LOGGER.info("Initialized {}", MOD_ID);
    }
}
