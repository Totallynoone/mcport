# MCPort NC-F — Final Production Readiness

## Key environment facts (established)
- HEAD 8d2f238, clean tree, remote origin/master OK
- Java 25.0.5.1, JAVA_HOME=/data/data/ai.antigem/files/usr/lib/jvm/java-25-openjdk
- Gradle 9.9.4 at /data/user/0/ai.antigem/files/home/gradle-9.9.4/bin/gradle (NOT on PATH)
- `.gradle` cache 1.2G with loom 26.3 merged jar + fabric-api 0.170.0+26.3 modules
- build_check_dir proves: `gradle build` SUCCESS + dedicated server runs my_test_mod on 26.3
- 20/20 unit tests pass but many are weak / placeholders

## Defect ledger (ongoing)
1. [HIGH] codegen_tests.py: broken placeholders (`fromNamespaceAndPath(test_mod,...)` unquoted), undefined `server` var, `.withPermission` after `;` syntax error, wrong tab/tag APIs, `Registry.getTagOrEmpty`, fake placeholder tests always generated
2. [HIGH] verify.py: find_gradle_executable misses ~/gradle-9.9.4 (not on PATH) -> false BLOCKED; dedicate_server_run broken; check_jar_resources wrong mod_id
3. [HIGH] cli.py: `verify` command only prints old summary.json (placeholder) instead of running verification
4. [MED] codegen.py + test_gametest imports / APIs must be validated by real compile
5. [MED] assets.py: recipe "result.id" uses result_id but codegen may expect something else; tag/recipe data paths
6. [MED] tests hardcode /data/user/0/ai.antigem/... paths (Part 9 requires tmp dirs)
7. [LOW] test_generation.py does not assert real outputs (some do, some don't)

## Plan
- [ ] Part 1: full state report + defect ledger (FILE: NC-F_defect_ledger.md)
- [ ] Part 2-5: repair java/tests/assets pipeline; compile against real 26.3 to validate every API
- [ ] Part 6: fix all 5 CLI commands (verify must actually verify)
- [ ] Part 7: verify.py gradle/jar/gametest correctness
- [ ] Part 8: assembly failure-injection tests
- [ ] Part 9: full test suite with std discovery, tmp dirs, integration
- [ ] Part 10: 26.3 API compatibility via javap + compile
- [ ] Part 11: toolmod / dungeonmod / world_mod three real mods via CLI
- [ ] Part 12: document NL flow / supported spec format
- [ ] Part 13: docs + cleanup
- [ ] Part 14: FINAL ACCEPTANCE new unseen spec, full pipeline, real build + server
- [ ] Part 15: final report A-E
