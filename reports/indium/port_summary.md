# mcport report — indium

- **Status:** `NEEDS_WORK`
- **Source:** `work/indium`
- **Target:** Minecraft 26.3
- **Time:** 27.8s

## Stages

| Stage | Status | Details |
|---|---|---|
| fetch | ok | how=archived-head |
| buildpatch | ok | changed=['gradle.properties', 'build.gradle'], secs=0.1 |
| remap | ok | secs=1.2, imports=125, class_body=94, members=72, nested_body=3, unmapped_imports=8, ambiguous_members=0, files_changed=28 |
| wideners | ok | secs=0.4, mapped=0, dropped=0, changed=0 |
| mixinfix | ok | secs=3.3, files_changed=1, method_targets=0, at_targets=0, accessors=0, shadow_renames=0, descriptor_updates=0, unresolved=13 |
| repair | NEEDS_WORK | secs=22.3, rounds=1, errors_before=0, errors_after=0, auto_fixes=0 |
| mixins | INVALID | checked=7, invalid=10, cannot_verify=0, secs=0.4 |
| jar | skipped | reason=compile failed |
| worklist | ok | errors=0, clusters=0, file=reports/indium/worklist.md |

### Compile/repair rounds

| Round | Errors | Auto-fixes |
|---|---|---|
| 1 | 0 | 0 |
