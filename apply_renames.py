#!/usr/bin/env python3
"""Iteration engine: apply yarn->26.3 class renames to Trinkets source, grounded in
the actual 26.3 class inventory (classlist_full.txt). Import renames + body identifier
renames scoped per file to the renamed imports only.

Manual overrides are verified by javap against database/client.jar."""
import json, re, subprocess, sys
from pathlib import Path

ROOT = Path("/data/user/0/ai.antigem/files/home/projects/mcport")
SRC  = ROOT / "work/trinkets/src/main/java"
HAVE = set(l.strip()[:-6].replace('/','.') for l in open(ROOT/"database/classlist_full.txt") if l.strip().endswith('.class'))
HAVE |= {x.replace('$','.') for x in HAVE}

y2m = json.load(open(ROOT/"database/mappings/yarn_to_mojang_1.21.5.json"))

# Verified overrides (class exists in 26.3 client.jar; checked by javap)
MANUAL = {
    "net.minecraft.util.Identifier":            "net.minecraft.resources.Identifier",
    "net.minecraft.util.Pair":                  "com.mojang.datafixers.util.Pair",
    "net.minecraft.client.gui.DrawContext":     "net.minecraft.client.gui.GuiGraphicsExtractor",
    "net.minecraft.client.render.VertexConsumerProvider": "net.minecraft.client.renderer.SubmitNodeCollector",
    "net.minecraft.client.render.RenderLayer":  "net.minecraft.client.renderer.rendertype.RenderType",
    "net.minecraft.client.render.entity.model.PlayerEntityModel": "net.minecraft.client.model.player.PlayerModel",
    "net.minecraft.client.render.entity.model.BipedEntityModel": "net.minecraft.client.model.HumanoidModel",
    "net.minecraft.client.render.entity.model.EntityModel": "net.minecraft.client.model.EntityModel",
    "net.minecraft.client.render.entity.model.ModelWithHead": "net.minecraft.client.model.HeadedModel",
    "net.minecraft.client.render.entity.feature.FeatureRenderer": "net.minecraft.client.renderer.entity.layers.RenderLayer",
    "net.minecraft.client.render.entity.feature.FeatureRendererContext": "net.minecraft.client.renderer.entity.RenderLayerParent",
    "net.minecraft.client.render.entity.EntityRendererFactory": "net.minecraft.client.renderer.entity.EntityRendererProvider",
    "net.minecraft.client.util.math.MatrixStack": "com.mojang.blaze3d.vertex.PoseStack",
    "net.minecraft.util.math.RotationAxis": "com.mojang.math.Axis",
    "net.minecraft.entity.EntityPose": "net.minecraft.world.entity.Pose",
    "net.minecraft.client.render.entity.state.BipedEntityRenderState": "net.minecraft.client.renderer.entity.state.HumanoidRenderState",
}
# fix typo key in previous line
MANUAL.pop("net.minecraft.client.render.entity.state.BipedEntityRenderState", None)
MANUAL["net.minecraft.client.render.entity.state.BipedEntityRenderState"] = "net.minecraft.client.renderer.entity.state.HumanoidRenderState"
MANUAL["net.minecraft.client.render.entity.state.LivingEntityRenderState"] = "net.minecraft.client.renderer.entity.state.LivingEntityRenderState"
MANUAL["net.minecraft.client.render.entity.state.EntityRenderState"] = "net.minecraft.client.renderer.entity.state.EntityRenderState"
MANUAL["net.minecraft.client.render.entity.LivingEntityRenderer"] = "net.minecraft.client.renderer.entity.LivingEntityRenderer"
MANUAL["net.minecraft.client.render.entity.EntityRenderer"] = "net.minecraft.client.renderer.entity.EntityRenderer"
MANUAL["net.minecraft.client.render.entity.EntityRenderDispatcher"] = "net.minecraft.client.renderer.entity.EntityRenderDispatcher"
MANUAL["net.minecraft.client.gui.screen.ingame.CreativeInventoryScreen"] = "net.minecraft.client.gui.screens.inventory.CreativeModeInventoryScreen"
MANUAL["net.minecraft.client.gui.screen.ingame.InventoryScreen"] = "net.minecraft.client.gui.screens.inventory.InventoryScreen"
MANUAL["net.minecraft.client.gui.screen.ingame.RecipeBookScreen"] = "net.minecraft.client.gui.screens.inventory.AbstractRecipeBookScreen"
MANUAL["net.minecraft.client.gui.screen.ingame.HandledScreen"] = "net.minecraft.client.gui.screens.inventory.AbstractContainerScreen"
MANUAL["net.minecraft.client.gui.screen.ingame.Screen"] = "net.minecraft.client.gui.screens.Screen"
MANUAL["net.minecraft.client.gui.screen.Screen"] = "net.minecraft.client.gui.screens.Screen"
MANUAL["net.minecraft.client.gui.screen.ingame.RecipeBookWidget"] = "net.minecraft.client.gui.screens.recipebook.RecipeBookComponent"
MANUAL["net.minecraft.client.gui.widget.ClickableWidget"] = "net.minecraft.client.gui.components.AbstractWidget"
MANUAL["net.minecraft.client.gui.widget.ButtonWidget"] = "net.minecraft.client.gui.components.Button"
MANUAL["net.minecraft.client.gui.widget.TextFieldWidget"] = "net.minecraft.client.gui.components.EditBox"

RENAMES = {**y2m, **MANUAL}

# Validate all MANUAL targets exist in 26.3
bad = [(k,v) for k,v in MANUAL.items() if v not in HAVE]
if bad:
    print("MANUAL targets NOT in 26.3:", bad)

def lstrip_imports(text):
    return [l for l in text.split('\n') if l.lstrip().startswith('import ')]

def apply_file(fp: Path):
    text = fp.read_text()
    lines = text.split('\n')
    import_map = {}  # old short -> new short  (only where short differs)
    fq_map = {}      # old fq -> new fq (only where different)
    for i, l in enumerate(lines):
        m = re.match(r'(\s*import\s+(?:static\s+)?)([\w.]+)(\s*;)', l)
        if not m: continue
        fq = m.group(2)
        # resolve: direct, or nested (split on last dot repeatedly)
        new_fq = None
        base = fq
        suffix = ''
        while True:
            if base in RENAMES:
                new_fq = RENAMES[base] + suffix
                break
            if '.' not in base: break
            b, seg = base.rsplit('.', 1)
            suffix = '.' + seg + suffix
            base = b
        if not new_fq or new_fq == fq: continue
        if new_fq not in HAVE and new_fq.replace('$','.') not in HAVE:
            continue  # don't write imports for classes that don't exist
        lines[i] = m.group(1) + new_fq + m.group(3)
        fq_map[fq] = new_fq
        old_short, new_short = fq.rsplit('.',1)[-1], new_fq.rsplit('.',1)[-1]
        if old_short != new_short:
            import_map.setdefault(old_short, new_short)
    # body rewrites (skip import lines)
    for i, l in enumerate(lines):
        if l.lstrip().startswith('import '): continue
        for old, new in import_map.items():
            l = re.sub(r'(?<![\w$.])' + re.escape(old) + r'(?![\w])', new, l)
        lines[i] = l
    new_text = '\n'.join(lines)
    if new_text != text:
        fp.write_text(new_text)
        return True, import_map
    return False, {}

if __name__ == '__main__':
    total=0
    for fp in sorted(SRC.rglob('*.java')):
        ch, m = apply_file(fp)
        if ch:
            total += 1
            print(fp.relative_to(SRC), {k:v for k,v in m.items()})
    print("files changed:", total)
