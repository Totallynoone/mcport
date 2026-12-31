package com.example.relicsdeep.client;

import com.example.relicsdeep.DeepEntityHandler;
import com.example.relicsdeep.DeepEntityHandlerEntity;
import com.example.relicsdeep.RelicsdeepInitializer;
import net.minecraft.client.model.HumanoidModel;
import net.minecraft.client.model.geom.ModelLayerLocation;
import net.minecraft.client.model.geom.builders.CubeDeformation;
import net.minecraft.client.model.geom.builders.LayerDefinition;
import net.minecraft.client.renderer.entity.EntityRendererProvider;
import net.minecraft.client.renderer.entity.HumanoidMobRenderer;
import net.minecraft.client.renderer.entity.state.HumanoidRenderState;
import net.minecraft.resources.Identifier;

public class DeepEntityHandlerEntityRenderer extends HumanoidMobRenderer<DeepEntityHandlerEntity, HumanoidRenderState, HumanoidModel<HumanoidRenderState>> {
    public static final ModelLayerLocation LAYER_LOCATION = new ModelLayerLocation(
        Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "abyssal_monster"), "main");

    public DeepEntityHandlerEntityRenderer(EntityRendererProvider.Context context) {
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
        return Identifier.fromNamespaceAndPath(RelicsdeepInitializer.MOD_ID, "textures/entity/abyssal_monster.png");
    }
}
