# MCPort NC-F — Defect Ledger

Environment facts: Java 25.0.5.1; Gradle 9.9.4 at `~/gradle-9.9.4/bin/gradle` (NOT on PATH, must source `env.sh`); loom 26.3 + fabric-api 0.170.0+26.3 cached at `~/.gradle`. `build_check_dir` proves `gradle build` + `runServer` both work here.

| # | Defect | Location | Severity | Present | Required correction | Test proving fix |
|---|--------|----------|----------|---------|---------------------|------------------|
| D1 | GameTest imports malformed: `Identifier.fromNamespaceAndPath(test_mod,...)` unquoted, wrong Registry tab/tag APIs | codegen_tests.py gen_gametests | HIGH | Yes | Fix imports/APIs, generate per-mod-id names, no placeholder-only tests | Generated GameTest class compiles via gradle + meaningful assertions |
| D2 | GameTest undefined `server` var (testRecipe/testCommand reference `server`) | codegen_tests.py | HIGH | Yes | Use `helper.getLevel().getServer()` | Compile |
| D3 | `.withPermission(...)` placed after `;` -> syntax error | codegen_tests.py | HIGH | Yes | Correct fluent call ordering | Compile |
| D4 | `Registry.getTagOrEmpty` / `TabKey` API likely invalid for 26.3 | codegen_tests.py | MED | Yes | Replace with valid Fabric/tab API | Compile |
| D5 | verify.py `find_gradle_executable` misses `~/gradle-9.9.4` -> false BLOCKED | verify.py | HIGH | Yes | Check `~/gradle-9.9.4/bin/gradle` + gradle-wrapper dirs | Real gradle discovered & build runs |
| D6 | `dedicate_server_run` invokes bare `gradle runServer` (broken) | verify.py | MED | Yes | Use discovered gradle path | Server runnable |
| D7 | `cli.py verify` command only prints old summary.json (placeholder) | cli.py | HIGH | Yes | Run full verification: build + JAR + gametests | CLI verify performs real ops |
| D8 | `cli.py build` reuses `Verifier.verify_build` (build belongs in build command) | cli.py | MED | Yes | build command runs gradle build | `cli build` compiles project |
| D9 | tests hardcode `/data/user/0/ai.antigem/...` paths | tests/test_generation.py | MED | Yes | Use tempdirs everywhere | Tests pass on any host |
| D10 | test suite weak assertions (prints PASS without asserting) | tests/test_generation.py | MED | Yes | Assert actual outputs/exit codes | Integration coverage |
| D11 | No failure-injection tests for assembly rollback/stale cleanup | assembly.py | MED | Yes | Add injected-write-failure tests | Rollback restores state |
| D12 | No real compilation of generated Java against 26.3 | codegen.py / assets | HIGH | Partial | Compile generated project via gradle; fix any API errors | gradle build SUCCESS |
| D13 | assets.py recipe `result.id` consistency with codegen expectations | assets.py | MED | Partial | Align result field semantics | Generated recipe JSON valid + present in JAR |
| D14 | docs/README not updated for current pipeline | docs/ | LOW | Yes | Update README/WORKLOG | Docs accurate |
