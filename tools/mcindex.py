#!/usr/bin/env python3
"""Build a compact symbol index of a Minecraft jar (26.3) without javap.

Output JSON:
{
  "<internal/Name>": {
    "super": "<internal/Super>|null",
    "ifaces": ["..."],
    "fields": {"name": "descriptor", ...},
    "methods": {"name": ["descriptor", ...], ...}
  }, ...
}
"""
import json
import struct
import sys
import zipfile
from pathlib import Path


def _parse_cp(data, off, count):
    """Parse constant pool; return (utf8 idx->str, class idx->name_index, tag idx->tag, end_off)."""
    utf8 = {}
    cp_class = {}
    tags = {}
    i = 1
    while i < count:
        tag = data[off]
        off += 1
        tags[i] = tag
        if tag == 1:  # Utf8
            ln = struct.unpack_from(">H", data, off)[0]
            off += 2
            utf8[i] = data[off:off + ln].decode("utf-8", "replace")
            off += ln
        elif tag in (3, 4):      # Integer, Float
            off += 4
        elif tag in (5, 6):      # Long, Double (two slots)
            off += 8
            i += 1
        elif tag == 7:           # Class
            cp_class[i] = struct.unpack_from(">H", data, off)[0]
            off += 2
        elif tag in (8, 16, 19, 20):  # String, MethodType, Module, Package
            off += 2
        elif tag in (9, 10, 11, 12, 17, 18):  # refs, NameAndType, Dynamic, InvokeDynamic
            off += 4
        elif tag == 15:          # MethodHandle
            off += 3
        else:
            raise ValueError(f"bad cp tag {tag} at index {i}")
        i += 1
    return utf8, cp_class, tags, off


def parse_class(data):
    """Return dict(super, ifaces, fields, methods) for one classfile."""
    magic, minor, major, cp_count = struct.unpack_from(">IHHH", data, 0)
    if magic != 0xCAFEBABE:
        raise ValueError("not a class file")
    utf8, cp_class, _tags, off = _parse_cp(data, 10, cp_count)

    def class_name(idx):
        if idx == 0:
            return None
        name_idx = cp_class.get(idx)
        return utf8.get(name_idx) if name_idx is not None else utf8.get(idx)

    access, this_idx, super_idx, iface_count = struct.unpack_from(">HHHH", data, off)
    off += 8
    ifaces = []
    for _ in range(iface_count):
        idx = struct.unpack_from(">H", data, off)[0]
        off += 2
        ifaces.append(class_name(idx) or "?")
    super_name = class_name(super_idx)

    def members(off):
        count = struct.unpack_from(">H", data, off)[0]
        off += 2
        out = {}
        for _ in range(count):
            acc, name_i, desc_i, attr_count = struct.unpack_from(">HHHH", data, off)
            off += 8
            name = utf8.get(name_i, "?")
            desc = utf8.get(desc_i, "?")
            out.setdefault(name, []).append(desc)
            for _ in range(attr_count):
                _attr_name, attr_len = struct.unpack_from(">HI", data, off)
                off += 6 + attr_len
        return out, off

    fields, off = members(off)
    methods, off = members(off)
    return {
        "super": super_name,
        "ifaces": ifaces,
        "fields": {k: v[0] for k, v in fields.items()},
        "methods": methods,
    }


def build(jar_path, out_path):
    index = {}
    with zipfile.ZipFile(jar_path) as z:
        for n in z.namelist():
            if not n.endswith(".class"):
                continue
            try:
                info = parse_class(z.read(n))
            except Exception as e:  # noqa: BLE001
                print(f"WARN {n}: {e}", file=sys.stderr)
                continue
            index[n[:-6]] = info
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(index, separators=(",", ":")))
    print(f"indexed {len(index)} classes -> {out} ({out.stat().st_size//1024} KiB)")


if __name__ == "__main__":
    jar = sys.argv[1] if len(sys.argv) > 1 else "database/client.jar"
    dst = sys.argv[2] if len(sys.argv) > 2 else "database/mcindex_26.3.json"
    build(jar, dst)
