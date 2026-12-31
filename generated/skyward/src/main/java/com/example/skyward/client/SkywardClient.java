package com.example.skyward.client;

import com.example.skyward.SkyWhaleHandler;
import com.example.skyward.SkywardInitializer;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.ModelLayerRegistry;

public class SkywardClient implements ClientModInitializer {
    @Override
    public void onInitializeClient() {
        ModelLayerRegistry.registerModelLayer(SkyWhaleHandlerEntityRenderer.LAYER_LOCATION, SkyWhaleHandlerEntityRenderer::createLayerDefinition);
        EntityRendererRegistry.register(SkyWhaleHandler.ENTITY, SkyWhaleHandlerEntityRenderer::new);
    }
}
