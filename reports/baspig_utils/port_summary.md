# mcport report — baspig_utils

- **Status:** `NEEDS_WORK`
- **Source:** `/data/user/0/ai.antigem/files/home/projects/Baspig-Utils`
- **Target:** Minecraft 26.3
- **Time:** 95.4s

## Stages

| Stage | Status | Details |
|---|---|---|
| fetch | ok | how=archived-head |
| buildpatch | ok | changed=['gradle.properties', 'build.gradle'], secs=0.2 |
| remap | ok | secs=4.1, imports=204, class_body=274, members=166, nested_body=22, unmapped_imports=1, ambiguous_members=0, files_changed=36 |
| wideners | ok | secs=0.4, mapped=0, dropped=0, changed=0 |
| mixinfix | ok | secs=3.9, files_changed=1, method_targets=2, at_targets=0, accessors=0, shadow_renames=0, descriptor_updates=0, unresolved=0 |
| repair | NEEDS_WORK | secs=86.2, rounds=5, errors_before=840, errors_after=698, auto_fixes=52 |
| mixins | VALID | checked=1, invalid=0, cannot_verify=0, secs=0.5 |
| jar | skipped | reason=compile failed |
| worklist | ok | errors=698, clusters=7, file=reports/baspig_utils/worklist.md |

### Compile/repair rounds

| Round | Errors | Auto-fixes |
|---|---|---|
| 1 | 840 | 39 |
| 2 | 730 | 9 |
| 3 | 706 | 1 |
| 4 | 704 | 3 |
| 5 | 698 | 0 |

## Residual error clusters

| API family | Errors |
|---|---|
| events / callbacks / misc | 332 |
| entity / world | 166 |
| NBT / CompoundTag / codecs | 138 |
| render / GUI extraction | 30 |
| identifiers / registries | 14 |
| item stack / components | 10 |
| containers / screens / slots | 8 |

See `worklist.md` for grouped details and `worklist.json` for the full list.
