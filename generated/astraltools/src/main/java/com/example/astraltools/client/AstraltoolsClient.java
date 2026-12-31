package com.example.astraltools.client;

import com.example.astraltools.AstraltoolsInitializer;
import com.example.astraltools.StarSpriteHandler;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.ModelLayerRegistry;

public class AstraltoolsClient implements ClientModInitializer {
    @Override
    public void onInitializeClient() {
        ModelLayerRegistry.registerModelLayer(StarSpriteHandlerEntityRenderer.LAYER_LOCATION, StarSpriteHandlerEntityRenderer::createLayerDefinition);
        EntityRendererRegistry.register(StarSpriteHandler.ENTITY, StarSpriteHandlerEntityRenderer::new);
    }
}
