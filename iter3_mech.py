#!/usr/bin/env python3
import os, re, sys

ROOT = "/data/user/0/ai.antigem/files/home/projects/mcport/work/trinkets/src/main/java"

total = {}

def bump(n):
    total[n] = total.get(n, 0) + 1

def transform_identifier_of(text):
    # replace Identifier.of(a, b) with balanced parens
    out = []
    i = 0
    n = len(text)
    needle = "Identifier.of("
    while True:
        j = text.find(needle, i)
        if j == -1:
            out.append(text[i:])
            break
        out.append(text[i:j])
        k = j + len(needle)
        depth = 1
        comma = -1
        while k < n and depth > 0:
            c = text[k]
            if c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0:
                    break
            elif c == ',' and depth == 1 and comma == -1:
                comma = k
            k += 1
        if k >= n:
            out.append(text[j:])
            break
        inner = text[j + len(needle):k]
        if comma != -1:
            a = inner[:comma - (j + len(needle))].strip()
            b = inner[comma + 1 - (j + len(needle)):].strip()
            out.append("Identifier.fromNamespaceAndPath(%s, %s)" % (a, b))
            bump("id_two_arg")
        else:
            out.append("Identifier.parse(%s)" % inner)
            bump("id_one_arg")
        i = k + 1
    return "".join(out)

# Ordered (pattern, repl, label) using regex; applied per file
REGEX_RULES = [
    (r"Identifier::of\b", "Identifier::parse", "id_ref"),
    (r"import net\.minecraft\.util\.Pair;", "import com.mojang.datafixers.util.Pair;", "pair_import"),
    (r"\.currentScreen\b", ".screen", "currentScreen"),
    (r"\bclient\.world\b", "client.level", "client_world"),
    (r"\.playerScreenHandler\b", ".inventoryMenu", "playerScreenHandler"),
    (r"\.getWorld\(\)", ".level()", "getWorld"),
    (r"\.isClient\b(?!\()", ".isClientSide", "isClient_field"),
    (r"\.isClient\(\)", ".isClientSide()", "isClient_method"),
    (r"\bEntityType\.PLAYER\b", "EntityTypes.PLAYER", "EntityType.PLAYER"),
    (r"\bgetStackInHand\(", "getItemInHand(", "getStackInHand"),
    (r"NonNullList\.ofSize\(", "NonNullList.withSize(", "NonNullList.ofSize"),
    (r"NonNullList\.of\(\)", "NonNullList.create()", "NonNullList.of()"),
    (r"ContainerHelper\.splitStack\(", "ContainerHelper.removeItem(", "splitStack"),
    (r"ContainerHelper\.removeStack\(", "ContainerHelper.takeItem(", "removeStack"),
    (r"\.put\((\"(?:PersistentModifiers|CachedModifiers|Modifiers)\"),\s*ENTITY_ATTRIBUTE_MODIFIERS_CODEC,", r".store(\1, ENTITY_ATTRIBUTE_MODIFIERS_CODEC,", "compound_store"),
    (r"\.get\((\"(?:PersistentModifiers|CachedModifiers|Modifiers)\"),\s*ENTITY_ATTRIBUTE_MODIFIERS_CODEC\)", r".read(\1, ENTITY_ATTRIBUTE_MODIFIERS_CODEC)", "compound_read"),
    (r"\.getKeys\(\)", ".keySet()", "getKeys"),
    (r"\.(getString|getInt|getBoolean)\((\s*\"[^\"]*\"\s*,)", r".\1Or(\2", "compound_getOr"),
    (r"\bStringTag\.of\(", "StringTag.valueOf(", "StringTag.of"),
    (r"\bmod\.value\(\)", "mod.amount()", "mod.value"),
    (r"\bmodifier\.value\(\)", "modifier.amount()", "modifier.value"),
    (r"\beam\.value\(\)", "eam.amount()", "eam.value"),
    (r"\.hasKeyAndValue\(\)", ".isBound()", "hasKeyAndValue"),
    (r"\.getCustomInstance\(", ".getInstance(", "getCustomInstance"),
    (r"\.addTemporaryModifier\(", ".addTransientModifier(", "addTemporaryModifier"),
    (r"ItemAttributeModifiers\.DECIMAL_FORMAT", "ItemAttributeModifiers.ATTRIBUTE_MODIFIER_FORMAT", "DECIMAL_FORMAT"),
    (r"\.operation\(\)\.getId\(\)", ".operation().id()", "operation.getId"),
    (r"\.getTranslationKey\(\)", ".getDescriptionId()", "getTranslationKey"),
    (r"\bstack\.contains\(", "stack.has(", "stack.contains"),
    (r"\.formatted\(", ".withStyle(", "formatted"),
    (r"\.sendError\(", ".sendFailure(", "sendError"),
    (r"PayloadTypeRegistry\.playS2C\(\)", "PayloadTypeRegistry.clientboundPlay()", "playS2C"),
    (r"CustomPacketPayload\.Id<", "CustomPacketPayload.Type<", "payload_Id"),
    (r"new CustomPacketPayload\.Id<>", "new CustomPacketPayload.Type<>", "new_payload_Id"),
    (r"public Id<\? extends CustomPacketPayload> getId\(\)", "public Type<? extends CustomPacketPayload> type()", "getId_type"),
    (r"ByteBufCodecs\.STRING\b", "ByteBufCodecs.STRING_UTF8", "STRING_UTF8"),
    (r"ByteBufCodecs\.NBT_COMPOUND\b", "ByteBufCodecs.COMPOUND_TAG", "COMPOUND_TAG"),
    (r"ByteBufCodecs\.BOOLEAN\b", "ByteBufCodecs.BOOL", "BOOL"),
    (r"\.collect\(ByteBufCodecs\.toList\(\)\)", ".apply(ByteBufCodecs.list())", "toList"),
    (r"ByteBufCodecs\.registryValue\(", "ByteBufCodecs.registry(", "registryValue"),
    (r"ByteBufCodecs\.registryEntry\(", "ByteBufCodecs.holderRegistry(", "registryEntry"),
    (r"ItemStack\.OPTIONAL_PACKET_CODEC", "ItemStack.OPTIONAL_STREAM_CODEC", "OPTIONAL_STREAM_CODEC"),
    (r"AttributeModifier\.PACKET_CODEC", "AttributeModifier.STREAM_CODEC", "AM_STREAM_CODEC"),
    (r"ItemEnchantments\.DEFAULT", "ItemEnchantments.EMPTY", "ItemEnchantments.DEFAULT"),
    (r"\.getEnchantmentEntries\(\)", ".entrySet()", "getEnchantmentEntries"),
    (r"Enchantment\.Definition", "Enchantment.EnchantmentDefinition", "Enchantment.Definition"),
    (r"\bItem\.Settings\b", "Item.Properties", "Item.Settings"),
    (r"SoundEvents\.INTENTIONALLY_EMPTY", "SoundEvents.EMPTY", "SoundEvents"),
    (r"\.isIn\(", ".is(", "isIn"),
    (r"\.isInventoryTabSelected\(\)", ".isInventoryOpen()", "isInventoryTabSelected"),
    (r"\bHolder\.of\(", "Holder.direct(", "Holder.of"),
    (r"displayComponent\.shouldDisplay\(", "displayComponent.shows(", "shouldDisplay"),
    (r"getRecipeBook\(\)\.isOpen\(\)", "getRecipeBook().isVisible()", "recipeBook.isOpen"),
    (r"GsonHelper\.deserialize\(", "GsonHelper.fromJson(", "GsonHelper.deserialize"),
    (r"GsonHelper\.getInt\(", "GsonHelper.getAsInt(", "GsonHelper.getInt"),
    (r"GsonHelper\.getBoolean\(", "GsonHelper.getAsBoolean(", "GsonHelper.getBoolean"),
    (r"GsonHelper\.getString\(", "GsonHelper.getAsString(", "GsonHelper.getString"),
    (r"GsonHelper\.getArray\(", "GsonHelper.getAsJsonArray(", "GsonHelper.getArray"),
    (r"\.getPlayerManager\(\)", ".getPlayerList()", "getPlayerManager"),
    (r"ItemArgument\.itemStack\(", "ItemArgument.item(", "ItemArgument.itemStack"),
    (r"\.createStack\(amount,\s*true\)", ".createItemStack(amount)", "createStack"),
]

for dirpath, _, files in os.walk(ROOT):
    for fn in files:
        if not fn.endswith(".java"):
            continue
        p = os.path.join(dirpath, fn)
        with open(p, "r", encoding="utf-8") as f:
            orig = f.read()
        text = transform_identifier_of(orig)
        for pat, repl, label in REGEX_RULES:
            new, cnt = re.subn(pat, repl, text)
            if cnt:
                bump(label + " x" + str(cnt))
                text = new
        # add EntityTypes import if needed
        if "EntityTypes.PLAYER" in text and "import net.minecraft.world.entity.EntityTypes;" not in text:
            text = text.replace("import net.minecraft.world.entity.EntityType;",
                                "import net.minecraft.world.entity.EntityType;\nimport net.minecraft.world.entity.EntityTypes;")
            if "import net.minecraft.world.entity.EntityTypes;" not in text:
                # insert after package line
                text = re.sub(r"(package [^\n]+\n)", r"\1\nimport net.minecraft.world.entity.EntityTypes;\n", text, count=1)
            bump("EntityTypes_import")
        if text != orig:
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)

for k in sorted(total):
    print(k, "=>", total[k])
