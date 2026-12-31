package com.example.relicsdeep.client;

import com.example.relicsdeep.DeepEntityHandler;
import com.example.relicsdeep.RelicsdeepInitializer;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.ModelLayerRegistry;

public class RelicsdeepClient implements ClientModInitializer {
    @Override
    public void onInitializeClient() {
        ModelLayerRegistry.registerModelLayer(DeepEntityHandlerEntityRenderer.LAYER_LOCATION, DeepEntityHandlerEntityRenderer::createLayerDefinition);
        EntityRendererRegistry.register(DeepEntityHandler.ENTITY, DeepEntityHandlerEntityRenderer::new);
    }
}
