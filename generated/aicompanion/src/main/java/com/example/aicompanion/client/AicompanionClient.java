package com.example.aicompanion.client;

import com.example.aicompanion.AiCompanionRegistry;
import com.example.aicompanion.AicompanionInitializer;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.ModelLayerRegistry;

public class AicompanionClient implements ClientModInitializer {
    @Override
    public void onInitializeClient() {
        ModelLayerRegistry.registerModelLayer(AiCompanionEntityRenderer.LAYER_LOCATION, AiCompanionEntityRenderer::createLayerDefinition);
        EntityRendererRegistry.register(AiCompanionRegistry.ENTITY, AiCompanionEntityRenderer::new);
    }
}
