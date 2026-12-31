package com.example.oceandepths.client;

import com.example.oceandepths.AbyssalDwellerHandler;
import com.example.oceandepths.OceandepthsInitializer;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.ModelLayerRegistry;

public class OceandepthsClient implements ClientModInitializer {
    @Override
    public void onInitializeClient() {
        ModelLayerRegistry.registerModelLayer(AbyssalDwellerHandlerEntityRenderer.LAYER_LOCATION, AbyssalDwellerHandlerEntityRenderer::createLayerDefinition);
        EntityRendererRegistry.register(AbyssalDwellerHandler.ENTITY, AbyssalDwellerHandlerEntityRenderer::new);
    }
}
