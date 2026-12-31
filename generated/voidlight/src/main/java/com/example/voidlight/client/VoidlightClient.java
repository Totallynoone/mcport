package com.example.voidlight.client;

import com.example.voidlight.VoidWispHandler;
import com.example.voidlight.VoidlightInitializer;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.ModelLayerRegistry;

public class VoidlightClient implements ClientModInitializer {
    @Override
    public void onInitializeClient() {
        ModelLayerRegistry.registerModelLayer(VoidWispHandlerEntityRenderer.LAYER_LOCATION, VoidWispHandlerEntityRenderer::createLayerDefinition);
        EntityRendererRegistry.register(VoidWispHandler.ENTITY, VoidWispHandlerEntityRenderer::new);
    }
}
