#!/usr/bin/env python3
"""Patch a Fabric Loom mod's Gradle build files for Minecraft 26.3.

Usage:
  python3 tools/buildpatch.py --mod-dir work/<mod>

Transformations (idempotent):
  gradle.properties : minecraft_version / loader_version / fabric_version updated,
                      yarn_mappings / mappings removed, mod_version gets +26.3 suffix
  build.gradle[.kts]: Loom plugin -> net.fabricmc.fabric-loom 1.20.2,
                      `mappings ...` line removed,
                      modImplementation/modCompileOnly/modApi/... -> un-modded configs,
                      include(...) wrappers stripped,
                      Java release/compatibility -> 25,
                      -Xmaxerrs 2000 added to JavaCompile
  settings.gradle[.kts]: Loom plugin version/name updated if declared there
"""
import argparse
import json
import re
import sys
from pathlib import Path

TARGET_MC = "26.3"
TARGET_LOADER = "0.20.1"
TARGET_FABRIC = "0.170.0+26.3"
TARGET_LOOM = "1.20.2"


def patch_gradle_properties(text, bump_mod_version=True):
    def set_prop(t, key, value):
        pat = re.compile(r'(?m)^[ \t]*' + re.escape(key) + r'[ \t]*=.*$')
        if pat.search(t):
            return pat.sub(f'{key}={value}', t)
        return t.rstrip('\n') + f'\n{key}={value}\n'

    if re.search(r'(?m)^[ \t]*minecraft_version[ \t]*=', text):
        text = set_prop(text, 'minecraft_version', TARGET_MC)
    if re.search(r'(?m)^[ \t]*loader_version[ \t]*=', text):
        text = set_prop(text, 'loader_version', TARGET_LOADER)
    if re.search(r'(?m)^[ \t]*fabric_version[ \t]*=', text):
        text = set_prop(text, 'fabric_version', TARGET_FABRIC)
    if re.search(r'(?m)^[ \t]*fabric_api_version[ \t]*=', text):
        text = set_prop(text, 'fabric_api_version', TARGET_FABRIC)
    for key in ('yarn_mappings', 'mappings', 'intermediary_version', 'parchment_mappings'):
        text = re.sub(r'(?m)^[ \t]*' + key + r'[ \t]*=.*$', f'# removed for {TARGET_MC}: {key}', text)
    if bump_mod_version:
        # append +26.3 to mod_version if not already mentioning the target
        def bump(m):
            v = m.group(2).strip()
            if TARGET_MC in v:
                return m.group(0)
            base = v.split('+', 1)[0]
            return f'{m.group(1)}{base}+{TARGET_MC}'
        text = re.sub(r'(?m)^([ \t]*mod_version[ \t]*=[ \t]*)(\S+)[ \t]*$', bump, text)
    return text


def patch_gradle(text):
    # plugin id + version (groovy and kts forms)
    text = re.sub(
        r"""(?i)id\s*\(?\s*["'](?:net\.fabricmc\.)?fabric-loom["']\s*\)?\s*version\s*["'][^"']+["']""",
        f"""id 'net.fabricmc.fabric-loom' version '{TARGET_LOOM}'""",
        text,
    )
    # remove mappings lines: groovy `mappings "..."`, kts `mappings("...")`, `mappings loom...`
    text = re.sub(r'(?m)^[ \t]*mappings\b.*$', f'// removed for {TARGET_MC}', text)
    # dependency configurations (word-boundary so testmodImplementation is untouched)
    for old, new in (
        ('modImplementation', 'implementation'),
        ('modCompileOnly', 'compileOnly'),
        ('modApi', 'api'),
        ('modRuntimeOnly', 'runtimeOnly'),
        ('modLocalRuntime', 'runtimeOnly'),
    ):
        text = re.sub(r'\b' + old + r'\b', new, text)
    # unwrap `include(...)` used for jar-in-jar (unsupported / unneeded without remap)
    text = re.sub(r'\binclude\s*\(([^()]*)\)', r'\1', text)
    # Java 25
    text = re.sub(r'(?m)^(\s*it\.options\.release\s*=\s*)\d+\s*$', r'\g<1>25', text)
    text = re.sub(r'JavaVersion\.VERSION_\d+', 'JavaVersion.VERSION_25', text)
    # richer javac diagnostics
    if 'Xmaxerrs' not in text and 'tasks.withType(JavaCompile)' in text:
        text = re.sub(
            r'(?m)^([ \t]*it\.options\.encoding\s*=\s*["\']UTF-8["\'][ \t]*)$',
            r"\1\n    it.options.compilerArgs += ['-Xmaxerrs', '2000']",
            text,
        )
    return text


def patch_settings(text):
    text = re.sub(
        r"""(?i)id\s*\(?\s*["'](?:net\.fabricmc\.)?fabric-loom["']\s*\)?\s*version\s*["'][^"']+["']""",
        f"""id 'net.fabricmc.fabric-loom' version '{TARGET_LOOM}'""",
        text,
    )
    return text


def patch_mod_dir(mod_dir, bump_mod_version=True):
    mod_dir = Path(mod_dir)
    changed = []
    props = mod_dir / 'gradle.properties'
    if props.exists():
        old = props.read_text(errors='ignore')
        new = patch_gradle_properties(old, bump_mod_version=bump_mod_version)
        if new != old:
            props.write_text(new)
            changed.append(props.name)
    for name in ('build.gradle', 'build.gradle.kts'):
        fp = mod_dir / name
        if fp.exists():
            old = fp.read_text(errors='ignore')
            new = patch_gradle(old)
            if new != old:
                fp.write_text(new)
                changed.append(name)
    for name in ('settings.gradle', 'settings.gradle.kts'):
        fp = mod_dir / name
        if fp.exists():
            old = fp.read_text(errors='ignore')
            new = patch_settings(old)
            if new != old:
                fp.write_text(new)
                changed.append(name)
    return changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mod-dir', required=True)
    ap.add_argument('--no-bump-version', action='store_true')
    args = ap.parse_args()
    changed = patch_mod_dir(args.mod_dir, bump_mod_version=not args.no_bump_version)
    print(json.dumps({'mod_dir': args.mod_dir, 'changed': changed}))


if __name__ == '__main__':
    main()
