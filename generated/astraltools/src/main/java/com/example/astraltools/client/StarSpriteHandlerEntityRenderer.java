package com.example.astraltools.client;

import com.example.astraltools.AstraltoolsInitializer;
import com.example.astraltools.StarSpriteHandler;
import com.example.astraltools.StarSpriteHandlerEntity;
import net.minecraft.client.model.HumanoidModel;
import net.minecraft.client.model.geom.ModelLayerLocation;
import net.minecraft.client.model.geom.builders.CubeDeformation;
import net.minecraft.client.model.geom.builders.LayerDefinition;
import net.minecraft.client.renderer.entity.EntityRendererProvider;
import net.minecraft.client.renderer.entity.HumanoidMobRenderer;
import net.minecraft.client.renderer.entity.state.HumanoidRenderState;
import net.minecraft.resources.Identifier;

public class StarSpriteHandlerEntityRenderer extends HumanoidMobRenderer<StarSpriteHandlerEntity, HumanoidRenderState, HumanoidModel<HumanoidRenderState>> {
    public static final ModelLayerLocation LAYER_LOCATION = new ModelLayerLocation(
        Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "star_sprite"), "main");

    public StarSpriteHandlerEntityRenderer(EntityRendererProvider.Context context) {
        super(context, new HumanoidModel<>(context.bakeLayer(LAYER_LOCATION)), 0.5F);
    }

    public static LayerDefinition createLayerDefinition() {
        return LayerDefinition.create(HumanoidModel.createMesh(CubeDeformation.NONE, 0.0F), 64, 64);
    }

    @Override
    public HumanoidRenderState createRenderState() {
        return new HumanoidRenderState();
    }

    @Override
    public Identifier getTextureLocation(HumanoidRenderState state) {
        return Identifier.fromNamespaceAndPath(AstraltoolsInitializer.MOD_ID, "textures/entity/star_sprite.png");
    }
}
