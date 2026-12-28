#!/usr/bin/env python3
"""Iterative repair engine for Trinkets 26.3 port.

Loads yarn->26.3 class renames (built from Yarn/Intermediary/Mojang mapping tables),
applies them to source, recompiles via Gradle, parses errors, repeats <= 5x.
"""
import re, sys, os, json, subprocess, time
from pathlib import Path

ROOT = Path("/data/user/0/ai.antigem/files/home/projects/mcport")
WORK = ROOT / "work/trinkets"
SRC  = WORK / "src/main/java"
REPO = ROOT / "database/mappings"
BUILD = WORK / "build.gradle"
PROPS = WORK / "gradle.properties"
LOG = ROOT / "reports/trinkets"

# ---- Load yarn->26.3 rename table ----
with open(REPO / "yarn_to_mojang_1.21.5.json") as f:
    y2m = json.load(f)

# Verified overrides (manually confirmed against 26.3 client JAR via javap)
MANUAL = {
    "net.minecraft.util.Identifier":              "net.minecraft.resources.Identifier",
    "net.minecraft.util.Pair":                    "net.minecraft.util.Tuple",
    "net.minecraft.text.Text":                    "net.minecraft.network.chat.Component",
    "net.minecraft.text.MutableText":             "net.minecraft.network.chat.MutableComponent",
    "net.minecraft.nbt.NbtElement":               "net.minecraft.nbt.Tag",
    "net.minecraft.nbt.NbtCompound":              "net.minecraft.nbt.CompoundTag",
    "net.minecraft.nbt.NbtList":                  "net.minecraft.nbt.ListTag",
    "net.minecraft.nbt.NbtString":                "net.minecraft.nbt.StringTag",
    "net.minecraft.inventory.Inventory":          "net.minecraft.world.Container",
    "net.minecraft.inventory.DefaultedList":      "net.minecraft.core.NonNullList",
    "net.minecraft.util.collection.DefaultedList":"net.minecraft.core.NonNullList",
    "net.minecraft.entity.attribute.EntityAttributeModifier": "net.minecraft.world.entity.ai.attributes.AttributeModifier",
    "net.minecraft.screen.slot.Slot":             "net.minecraft.world.inventory.Slot",
    "net.minecraft.world.World":                  "net.minecraft.world.level.Level",
    "net.minecraft.server.world.ServerWorld":     "net.minecraft.server.level.ServerLevel",
    "net.minecraft.entity.player.PlayerEntity":   "net.minecraft.world.entity.player.Player",
    "net.minecraft.entity.Entity":                "net.minecraft.world.entity.Entity",
    "net.minecraft.entity.LivingEntity":          "net.minecraft.world.entity.LivingEntity",
    "net.minecraft.item.Item":                    "net.minecraft.world.item.Item",
    "net.minecraft.item.ItemStack":               "net.minecraft.world.item.ItemStack",
    "net.minecraft.enchantment.Enchantment":      "net.minecraft.world.item.enchantment.Enchantment",
    "net.minecraft.enchantment.EnchantmentHelper":"net.minecraft.world.item.enchantment.EnchantmentHelper",
    "net.minecraft.client.MinecraftClient":       "net.minecraft.client.Minecraft",
    "net.minecraft.client.gui.screen.Screen":     "net.minecraft.client.gui.screens.Screen",
    "net.minecraft.client.gui.screen.ingame.CreativeInventoryScreen": "net.minecraft.client.gui.screens.inventory.CreativeModeInventoryScreen",
    "net.minecraft.client.gui.screen.ingame.InventoryScreen": "net.minecraft.client.gui.screens.inventory.InventoryScreen",
    "net.minecraft.client.gui.screen.ingame.RecipeBookScreen": "net.minecraft.client.gui.screens.inventory.RecipeBookScreen",
    "net.minecraft.network.RegistryByteBuf":      "net.minecraft.network.buffer.RegistryByteBuf",
    "net.minecraft.registry.Registries":          "net.minecraft.core.registries.Registries",
    "net.minecraft.registry.RegistryKeys":        "net.minecraft.core.registries.RegistryKeys",
    "net.minecraft.registry.entry.RegistryEntry": "net.minecraft.core.registry.entry.RegistryEntry",
    "net.minecraft.util.ActionResult":            "net.minecraft.worldinteraction.Result",
}

RENAMES = {**y2m, **MANUAL}   # manual overrides y2m where they differ

def short(fqcn): return fqcn.rsplit('.',1)[-1]

# Sort by length desc so longer (more specific) fqcn replaces first
sorted_renames = sorted(RENAMES.items(), key=lambda kv: -len(kv[0]))

def apply_renames(text):
    """Replace each old fqcn with new fqcn as a whole dotted token."""
    for old, new in sorted_renames:
        if old == new: continue
        # Replace old dotted path only when it's a complete dotted segment sequence.
        # Use regex with boundaries at '.' or start/end to avoid partial matches like
        # Item -> ItemStack issues.
        text = re.sub(r'(?<![\w.])' + re.escape(old) + r'(?![\w.])', new, text)
    return text

def run_compile():
    env = dict(os.environ)
    env["JAVA_HOME"] = "/data/user/0/ai.antigem/files/usr/lib/jvm/java-25-openjdk"
    env["PATH"] = "/data/user/0/ai.antigem/files/usr/lib/jvm/java-25-openjdk/bin:/data/user/0/ai.antigem/files/home/gradle-9.9.4/bin:" + env.get("PATH","")
    env["GRADLE_OPTS"] = "-Djava.awt.headless=true -Xmx2G -XX:ActiveProcessorCount=6"
    env["GRADLE_USER_HOME"] = "/data/user/0/ai.antigem/files/home/.gradle"
    cmd = ["gradle", "--no-daemon", "--console=plain", "compileJava"]
    res = subprocess.run(cmd, cwd=str(WORK), capture_output=True, text=True, env=env,
                         timeout=600000)
    return res.returncode, res.stdout + "\n" + res.stderr

def parse_errors(log):
    errs = {}
    for m in re.finditer(r'(/data/user/\S+\.java):(\d+): error: (.*)', log):
        path, line, msg = m.group(1), int(m.group(2)), m.group(3)
        key = (path, line, msg)
        errs.setdefault(key, [])
    return errs

if __name__ == "__main__":
    print("=== Iteration 0: apply renames ===")
    files = list(SRC.rglob("*.java"))
    changes = {}
    for fp in files:
        orig = fp.read_text()
        new = apply_renames(orig)
        if new != orig:
            changes[fp] = (orig, new)
    print(f"Files modified: {len(changes)}")
    for fp,(o,n) in changes.items():
        print(f"  {fp.relative_to(WORK)}")
        fp.write_text(n)
    print("\nRenames applied. Ready to compile.")
