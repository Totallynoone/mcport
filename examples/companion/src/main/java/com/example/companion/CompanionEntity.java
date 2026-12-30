package com.example.companion;

import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.util.RandomSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.PathfinderMob;
import net.minecraft.world.entity.ai.attributes.AttributeSupplier;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import org.jetbrains.annotations.Nullable;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * A scripted helper mob. It has no vanilla goals; {@link CompanionBrain} drives
 * movement, work and chat on the server. No network or AI service is used.
 */
public class CompanionEntity extends PathfinderMob {
    public static final int MAX_BACKPACK_SLOTS = 36;
    private static final int MAX_BACKPACK_ITEMS = 2304;

    private final CompanionBrain brain = new CompanionBrain(this);
    private final List<ItemStack> backpack = new ArrayList<>();
    private final Map<String, Integer> lastPhraseIndex = new HashMap<>();

    @Nullable private UUID ownerUuid;
    @Nullable private transient Entity cachedOwner;

    @Nullable private String lastSpeech;
    private int speechCount;
    private int tickCount;

    public CompanionEntity(EntityType<? extends CompanionEntity> type, Level level) {
        super(type, level);
        this.setPersistenceRequired();
    }

    public static AttributeSupplier.Builder createAttributes() {
        return net.minecraft.world.entity.Mob.createMobAttributes()
                .add(Attributes.MAX_HEALTH, 80.0)
                .add(Attributes.MOVEMENT_SPEED, 0.33)
                .add(Attributes.ATTACK_DAMAGE, 4.0)
                .add(Attributes.FOLLOW_RANGE, 32.0);
    }

    @Override
    protected void registerGoals() {
        // The brain drives everything. Vanilla goals stay empty.
    }

    @Override
    public void tick() {
        super.tick();
        this.tickCount++;
        if (this.level() instanceof ServerLevel serverLevel && !this.isRemoved()) {
            this.brain.tick(serverLevel);
        }
    }

    @Override
    protected void customServerAiStep(ServerLevel level) {
        // No vanilla AI step. The brain runs from tick().
    }

    @Override
    public boolean removeWhenFarAway(double distance) {
        return false;
    }

    @Override
    public boolean causeFallDamage(double fallDistance, float damageMultiplier, net.minecraft.world.damagesource.DamageSource source) {
        return false;
    }

    public CompanionBrain getCompanionBrain() {
        return this.brain;
    }

    public int getAgeTicks() {
        return this.tickCount;
    }

    // ---- Owner ----

    public void setOwner(@Nullable Entity owner) {
        if (owner == null) {
            this.ownerUuid = null;
            this.cachedOwner = null;
        } else {
            this.ownerUuid = owner.getUUID();
            this.cachedOwner = owner;
        }
    }

    @Nullable
    public UUID getOwnerUuid() {
        return this.ownerUuid;
    }

    public boolean isOwnedBy(@Nullable Entity entity) {
        return entity != null && this.ownerUuid != null && this.ownerUuid.equals(entity.getUUID());
    }

    @Nullable
    public Entity getOwnerEntity(ServerLevel level) {
        if (this.cachedOwner != null && !this.cachedOwner.isRemoved() && this.cachedOwner.level() == level) {
            return this.cachedOwner;
        }
        this.cachedOwner = null;
        if (this.ownerUuid == null) {
            return null;
        }
        for (ServerPlayer player : level.players()) {
            if (player.getUUID().equals(this.ownerUuid)) {
                this.cachedOwner = player;
                return player;
            }
        }
        return null;
    }

    // ---- Backpack ----

    public List<ItemStack> getBackpack() {
        return this.backpack;
    }

    public boolean backpackIsEmpty() {
        for (ItemStack stack : this.backpack) {
            if (!stack.isEmpty()) {
                return false;
            }
        }
        return true;
    }

    public int backpackTotal() {
        int total = 0;
        for (ItemStack stack : this.backpack) {
            total += stack.getCount();
        }
        return total;
    }

    public boolean hasBackpackRoom() {
        return this.backpackTotal() < MAX_BACKPACK_ITEMS && this.backpack.size() < MAX_BACKPACK_SLOTS;
    }

    public void addToBackpack(ItemStack stack) {
        if (stack == null || stack.isEmpty()) {
            return;
        }
        ItemStack rest = stack.copy();
        for (ItemStack existing : this.backpack) {
            if (ItemStack.isSameItemSameComponents(existing, rest)) {
                int room = Math.min(rest.getCount(), existing.getMaxStackSize() - existing.getCount());
                if (room > 0) {
                    existing.grow(room);
                    rest.shrink(room);
                }
                if (rest.isEmpty()) {
                    return;
                }
            }
        }
        if (this.backpack.size() < MAX_BACKPACK_SLOTS) {
            this.backpack.add(rest);
        }
    }

    public void clearBackpack() {
        this.backpack.clear();
    }

    // ---- Speech ----

    public void speak(ServerLevel level, String key, Object... args) {
        Entity owner = this.getOwnerEntity(level);
        RandomSource random = this.getRandom();
        List<String> variants = CompanionPhrases.variants(key);
        int avoid = this.lastPhraseIndex.getOrDefault(key, -1);
        String text = CompanionPhrases.pick(key, random, avoid, args);
        int index = variants.indexOf(text);
        if (index >= 0) {
            this.lastPhraseIndex.put(key, index);
        }
        this.lastSpeech = text;
        this.speechCount++;
        if (owner instanceof Player player) {
            player.sendSystemMessage(Component.literal("Companion: " + text));
        }
        CompanionMod.LOGGER.info("[companion/{}] {}", key, text);
    }

    @Nullable
    public String getLastSpeech() {
        return this.lastSpeech;
    }

    public int getSpeechCount() {
        return this.speechCount;
    }

    // ---- Save data ----

    @Override
    public void addAdditionalSaveData(ValueOutput output) {
        super.addAdditionalSaveData(output);
        if (this.ownerUuid != null) {
            output.putString("CompanionOwner", this.ownerUuid.toString());
        }
        output.store("CompanionBackpack", ItemStack.CODEC.listOf(), new ArrayList<>(this.backpack));
    }

    @Override
    public void readAdditionalSaveData(ValueInput input) {
        super.readAdditionalSaveData(input);
        input.getString("CompanionOwner").ifPresent(raw -> {
            try {
                this.ownerUuid = UUID.fromString(raw);
            } catch (IllegalArgumentException ignored) {
                this.ownerUuid = null;
            }
        });
        this.backpack.clear();
        input.read("CompanionBackpack", ItemStack.CODEC.listOf()).ifPresent(list -> {
            for (ItemStack stack : list) {
                if (stack != null && !stack.isEmpty()) {
                    this.backpack.add(stack.copy());
                }
            }
        });
    }

}
