# mcport report — trinkets

- **Status:** `NEEDS_WORK`
- **Source:** `work/trinkets`
- **Target:** Minecraft 26.3
- **Time:** 47.2s

## Stages

| Stage | Status | Details |
|---|---|---|
| fetch | ok | how=archived-head |
| buildpatch | ok | changed=['gradle.properties', 'build.gradle'], secs=0.1 |
| remap | ok | secs=3.9, imports=331, class_body=562, members=220, nested_body=18, unmapped_imports=0, ambiguous_members=0, files_changed=54 |
| wideners | ok | secs=0.4, mapped=0, dropped=0, changed=1 |
| mixinfix | ok | secs=3.4, files_changed=17, method_targets=32, at_targets=9, accessors=5, shadow_renames=4, descriptor_updates=1, unresolved=0 |
| repair | NEEDS_WORK | secs=38.8, rounds=3, errors_before=456, errors_after=362, auto_fixes=83 |
| mixins | INVALID | checked=20, invalid=1, cannot_verify=2, secs=0.3 |
| jar | skipped | reason=compile failed |
| worklist | ok | errors=362, clusters=9, file=reports/trinkets/worklist.md |

### Compile/repair rounds

| Round | Errors | Auto-fixes |
|---|---|---|
| 1 | 456 | 71 |
| 2 | 364 | 12 |
| 3 | 362 | 0 |

## Residual error clusters

| API family | Errors |
|---|---|
| containers / screens / slots | 84 |
| matrix / pose stack | 64 |
| NBT / CompoundTag / codecs | 56 |
| entity / world | 46 |
| events / callbacks / misc | 34 |
| item stack / components | 22 |
| network payloads | 20 |
| render / GUI extraction | 20 |
| identifiers / registries | 16 |

See `worklist.md` for grouped details and `worklist.json` for the full list.
