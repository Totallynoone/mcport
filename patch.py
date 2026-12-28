import re, pathlib
src = pathlib.Path(sys.argv[1]) if 'sys' in dir() else pathlib.Path(".")
# We'll patch the directory that invoked this script later; just write a template
def patch_dir(d):
    for name in ("gradle.properties", "settings.gradle", "build.gradle", "build.gradle.kts"):
        fp = d / name
        if not fp.exists(): continue
        t = fp.read_text(errors="ignore")
        # gradle.properties
        if name.endswith("gradle.properties"):
            t = re.sub(r'(?m)^minecraft_version\s*=.*$', 'minecraft_version=26.3', t)
            t = re.sub(r'(?m)^loader_version\s*=.*$', 'loader_version=0.20.1', t)
            t = re.sub(r'(?m)^fabric_version\s*=.*$', 'fabric_version=0.170.0+26.3', t)
            t = re.sub(r'(?m)^fabric_api_version\s*=.*$', 'fabric_api_version=0.170.0+26.3', t)
            # drop yarn/mappings
            t = re.sub(r'(?m)^(yarn_mappings|mappings|intermediary_version)\s*=.*$', '# removed for 26.3', t)
        # settings.gradle: loom plugin
        if name in ("settings.gradle", "settings.gradle.kts"):
            t = re.sub(r'(?i)id\s*\(\s*["\x27]fabric-loom["\x27]\s*\)\s*version\s*["\x27][^"\x27]+["\x27]',
                       r'id "net.fabricmc.fabric-loom" version "1.20.2"', t)
            t = t.replace('net.fabricmc.fabric-loom" version "1.', 'net.fabricmc.fabric-loom" version "1.')
            t = t.replace('net.fabricmc.fabric-loom-remap', '')
        # build.gradle / kts
        if name in ("build.gradle", "build.gradle.kts"):
            t = re.sub(r'(?i)id\s*\(\s*["\x27]fabric-loom["\x27]\s*\)\s*version\s*["\x27][^"\x27]+["\x27]',
                       r'id "net.fabricmc.fabric-loom" version "1.20.2"', t)
            t = re.sub(r'(?m)^\s*mappings\s+["\x27].*$','',t)
            t = t.replace('modImplementation', 'implementation')
            t = t.replace('modCompileOnly', 'runtimeOnly')   # NEW: also promote this
            t = t.replace('modApi', 'api')
        fp.write_text(t)
import sys
# run now on the Indium dir
patch_dir(pathlib.Path("/data/user/0/ai.antigem/files/home/projects/mcport/work/indium"))
print("patches applied")
