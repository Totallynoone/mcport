package com.example.chronowarp.client;

import com.example.chronowarp.ChronowarpInitializer;
import com.example.chronowarp.TimeRiftEntityHandler;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.ModelLayerRegistry;

public class ChronowarpClient implements ClientModInitializer {
    @Override
    public void onInitializeClient() {
        ModelLayerRegistry.registerModelLayer(TimeRiftEntityHandlerEntityRenderer.LAYER_LOCATION, TimeRiftEntityHandlerEntityRenderer::createLayerDefinition);
        EntityRendererRegistry.register(TimeRiftEntityHandler.ENTITY, TimeRiftEntityHandlerEntityRenderer::new);
    }
}
