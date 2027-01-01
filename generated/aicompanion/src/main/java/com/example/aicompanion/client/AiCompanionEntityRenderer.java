package com.example.aicompanion.client;

import com.example.aicompanion.AiCompanionEntity;
import com.example.aicompanion.AicompanionInitializer;
import net.minecraft.client.model.HumanoidModel;
import net.minecraft.client.model.geom.ModelLayerLocation;
import net.minecraft.client.model.geom.ModelLayers;
import net.minecraft.client.model.geom.builders.CubeDeformation;
import net.minecraft.client.model.geom.builders.LayerDefinition;
import net.minecraft.client.model.player.PlayerModel;
import net.minecraft.client.renderer.entity.ArmorModelSet;
import net.minecraft.client.renderer.entity.EntityRendererProvider;
import net.minecraft.client.renderer.entity.HumanoidMobRenderer;
import net.minecraft.client.renderer.entity.layers.HumanoidArmorLayer;
import net.minecraft.client.renderer.entity.state.HumanoidRenderState;
import net.minecraft.resources.Identifier;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.entity.HumanoidArm;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.ItemUseAnimation;

/**
 * Humanoid skin renderer for the companion entity. Uses the slim (Alex) player
 * mesh so slim skins such as the bundled Rukia skin wrap correctly, and adds a
 * slim armour layer so equipped helmets/chestplates/leggings/boots are visible.
 */
public class AiCompanionEntityRenderer extends HumanoidMobRenderer<AiCompanionEntity, HumanoidRenderState, HumanoidModel<HumanoidRenderState>> {
    public static final ModelLayerLocation LAYER_LOCATION = new ModelLayerLocation(
            Identifier.fromNamespaceAndPath(AicompanionInitializer.MOD_ID, "companion"), "main");

    public AiCompanionEntityRenderer(EntityRendererProvider.Context context) {
        super(context, new HumanoidModel<>(context.bakeLayer(LAYER_LOCATION)), 0.5F);
        this.addLayer(new HumanoidArmorLayer<>(
                this,
                ArmorModelSet.bake(ModelLayers.PLAYER_SLIM_ARMOR, context.getModelSet(), HumanoidModel::new),
                context.getEquipmentRenderer()));
    }

    public static LayerDefinition createLayerDefinition() {
        return LayerDefinition.create(PlayerModel.createMesh(CubeDeformation.NONE, true), 64, 64);
    }

    @Override
    public HumanoidRenderState createRenderState() {
        return new HumanoidRenderState();
    }

    @Override
    public Identifier getTextureLocation(HumanoidRenderState state) {
        return Identifier.fromNamespaceAndPath(AicompanionInitializer.MOD_ID, "textures/entity/companion.png");
    }

    /**
     * Arm poses so drawing a bow or raising a shield looks like a player doing it.
     * Mirrors the pose selection used by the vanilla player renderer.
     */
    @Override
    protected HumanoidModel.ArmPose getArmPose(AiCompanionEntity entity, HumanoidArm arm) {
        boolean mainArm = entity.getMainArm() == arm;
        ItemStack mainHand = entity.getItemBySlot(net.minecraft.world.entity.EquipmentSlot.MAINHAND);
        ItemStack offHand = entity.getItemBySlot(net.minecraft.world.entity.EquipmentSlot.OFFHAND);
        HumanoidModel.ArmPose mainPose = poseFor(entity, mainHand, InteractionHand.MAIN_HAND);
        HumanoidModel.ArmPose offPose = poseFor(entity, offHand, InteractionHand.OFF_HAND);
        if (mainPose.isTwoHanded()) {
            offPose = offHand.isEmpty() ? HumanoidModel.ArmPose.EMPTY : HumanoidModel.ArmPose.ITEM;
        }
        return mainArm ? mainPose : offPose;
    }

    private static HumanoidModel.ArmPose poseFor(AiCompanionEntity entity, ItemStack stack, InteractionHand hand) {
        if (stack.isEmpty()) {
            return HumanoidModel.ArmPose.EMPTY;
        }
        if (entity.isUsingItem() && entity.getUsedItemHand() == hand && entity.getUseItemRemainingTicks() > 0) {
            ItemUseAnimation animation = stack.getUseAnimation();
            if (animation == ItemUseAnimation.BLOCK) {
                return HumanoidModel.ArmPose.BLOCK;
            }
            if (animation == ItemUseAnimation.BOW) {
                return HumanoidModel.ArmPose.BOW_AND_ARROW;
            }
        }
        return HumanoidModel.ArmPose.ITEM;
    }
}
