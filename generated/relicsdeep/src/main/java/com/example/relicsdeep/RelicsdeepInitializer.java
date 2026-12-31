package com.example.relicsdeep;

import net.fabricmc.api.ModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

public class RelicsdeepInitializer implements ModInitializer {
    public static final String MOD_ID = "relicsdeep";
    public static final Logger LOGGER = LoggerFactory.getLogger(MOD_ID);

    @Override
    public void onInitialize() {
        AncientShardHandler.register();
        AbyssalIngotHandler.register();
        RelicFragmentHandler.register();
        AbyssalCrystalHandler.register();
        AbyssalSwordHandler.register();
        AbyssalPickaxeHandler.register();
        AbyssalOreBlockHandler.register();
        AncientRelicBlockHandler.register();
        AbyssalCrystalBlockHandler.register();
        DeepEntityHandler.register();
        RelicsDeepTabHandler.register();
        LOGGER.info("Initialized {}", MOD_ID);
    }
}
