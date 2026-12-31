package @@PKG@@.client;

import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.rendering.v1.EntityRendererRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.ModelLayerRegistry;
import @@PKG@@.@@P@@Registry;

/** Registers the humanoid companion renderer on the client. */
public class @@CLIENT_INIT@@ implements ClientModInitializer {
    @Override
    public void onInitializeClient() {
        ModelLayerRegistry.registerModelLayer(@@P@@EntityRenderer.LAYER_LOCATION, @@P@@EntityRenderer::createLayerDefinition);
        EntityRendererRegistry.register(@@P@@Registry.ENTITY, @@P@@EntityRenderer::new);
    }
}
