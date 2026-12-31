package com.example.chronowarp.client;

import com.example.chronowarp.ChronowarpInitializer;
import com.example.chronowarp.TimeRiftEntityHandler;
import com.example.chronowarp.TimeRiftEntityHandlerEntity;
import net.minecraft.client.model.HumanoidModel;
import net.minecraft.client.model.geom.ModelLayerLocation;
import net.minecraft.client.model.geom.builders.CubeDeformation;
import net.minecraft.client.model.geom.builders.LayerDefinition;
import net.minecraft.client.renderer.entity.EntityRendererProvider;
import net.minecraft.client.renderer.entity.HumanoidMobRenderer;
import net.minecraft.client.renderer.entity.state.HumanoidRenderState;
import net.minecraft.resources.Identifier;

public class TimeRiftEntityHandlerEntityRenderer extends HumanoidMobRenderer<TimeRiftEntityHandlerEntity, HumanoidRenderState, HumanoidModel<HumanoidRenderState>> {
    public static final ModelLayerLocation LAYER_LOCATION = new ModelLayerLocation(
        Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "time_rift"), "main");

    public TimeRiftEntityHandlerEntityRenderer(EntityRendererProvider.Context context) {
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
        return Identifier.fromNamespaceAndPath(ChronowarpInitializer.MOD_ID, "textures/entity/time_rift.png");
    }
}
