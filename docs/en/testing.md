# Test register and acceptance criteria

Living register; stable IDs shared with Russian version. Every PR adds new feature and regression checks. Default OPEN; PASS requires date, commit, OS/device, dependency versions, command and result. A unit check does not close hardware/integration acceptance. BLOCKED records blocker; FAIL records defect. Synthetic fixtures only in public repo. No GitHub Actions without approval. P0 blocks feature readiness, P1 extended acceptance, P2 future adapters.

| ID | Priority | Status | Check |
|---|---|---|---|
| CORE-01 | P0 | OPEN | Inventory / graph / ignored paths, symlinks, malformed input, deterministic output |
| GRADLE-01 | P0 | OPEN | Groovy/Kotlin DSL, custom mappings, composite/dynamic dependencies, cycles; compare with evaluated Gradle |
| JVM-01 | P0 | OPEN | Java/Kotlin mixed project, overloads, generics, DI, callbacks, suspend, dispatch, caller/callee, source lines |
| BIN-01 | P0 | OPEN | Real APK/AAB/DEX, multi-DEX, split, invalid offsets, large ZIP, obfuscation, mapping, invoke offsets, JADX cross-check |
| BIN-02 | P1 | OPEN | Authorized installed package pull, denied access, cleanup, build identity |
| REMOTE-01 | P0 | OPEN | Public/private GitHub/GitLab, nested groups, ref pinning, pagination, lazy reads, partial coverage, API limits |
| REMOTE-02 | P1 | OPEN | Generic HTTPS/SSH partial clone, unsupported filter, no hidden fallback, worker without source transfer |
| AUTH-01 | P0 | OPEN | Read-only tokens, OAuth/SSO, expired/revoked/403, account switch, keychain lock, logout, no secret leakage |
| AUTH-02 | P0 | OPEN | SSH key/agent, wrong host key, custom CA, VPN/proxy, redirect rejection, no plaintext fallback |
| CMP-01 | P0 | OPEN | Source/binary and same-kind comparisons, duplicate symbols, overloads, R8, unmatched vs missing coverage, edge evidence |
| CMP-02 | P1 | OPEN | Side-by-side sync toggle, pan/zoom/selection, resize/swap, code links, mobile tabs, sanitized exports |
| METHOD-01 | P0 | OPEN | Typed values, null/default, lists/maps/DTO, overloads, receivers, fixtures/mocks, invalid input |
| METHOD-02 | P0 | OPEN | JVM and device harness, return/exception/assertions, async trace, DI/context, timeout/cancel, repeatability |
| METHOD-03 | P0 | OPEN | Consent, isolation, forbidden release/arbitrary invocation, network disabled, side effects, cleanup and no secret export |
| NET-01 | P0 | OPEN | Mock HTTP, headers/User-Agent, auth references, query/body, status/timing, assertions, replay and diff |
| NET-02 | P0 | OPEN | Approved live request, redirects, TLS, private destinations, mutating requests, large/streaming bodies, redaction |
| ADB-01 | P0 | OPEN | Desktop and mobile TCP/USB, Android TV API24, modern phone, denial, detach, cancellation, rotation |
| ADB-02 | P1 | OPEN | Wireless pairing, TLS, distinct ports, wrong code, revocation, VPN and reconnect |
| RUN-01 | P0 | OPEN | Debug-only ASM/ART, no release SDK, async spans, instance/PID/thread, exceptions, dropped events, overhead |
| INSPECT-01 | P0 | OPEN | Scoped logs/network/metrics, trace correlation, native VLC distinction, retention and redaction |
| UI-01 | P1 | OPEN | scrcpy desktop/mobile, UI tree, code links, DPAD, screenshot diff, secure surface, disconnect |
| UX-01 | P0 | OPEN | Keyboard/screen reader, WCAG AA checks, contrast, zoom, reduced motion, themes, EN/RU |
| UX-02 | P0 | OPEN | Desktop/mobile adaptive, 48dp, portrait/landscape, tablet, HiDPI, multi-monitor, large graph performance |
| AGENT-01 | P0 | OPEN | CLI/MCP/Skills, bounded evidence, least privilege, denial, prompt injection in repo/logs, no secrets |
| PLATFORM-01 | P0 | OPEN | Linux/Windows/macOS install, package, update/uninstall, x64/arm64, offline startup; Android APK build |
| LANG-01 | P2 | OPEN | Python, TS/JS, C/C++, Dart, C#, Go, Rust, Swift, PHP adapters; static and runtime separately |
| SEC-01 | P0 | OPEN | Hostile artifacts, network budgets, untrusted plugins/source, isolation, credentials and log redaction |
| PERF-01 | P1 | OPEN | Large repositories/DEX, indexing, incremental diff, UI responsiveness, mobile battery/RAM/thermal, weak TV |
| I18N-01 | P0 | OPEN | EN/RU parity, new partial uk, selected fallback, invalid/duplicate/oversized JSON, persistence, language switch/reload, packaging, Android import, no UI clipping |
| WS-01 | P0 | OPEN | Three projects, namespace, coordinates/versions, cycles, subset filtering, no false edges, local/remote/binary |
| SESSION-01 | P0 | OPEN | Save/Save As, default/custom folder, offline reopen, filters/focus/layout, invalid format, overwrite, recovery, privacy |
| TOOL-01 | P0 | OPEN | Multiple JDK/Gradle/SDK, C++/C# ABI, language/target versions, missing tools, drivers, OS/arch, no global changes |
| CLI-01 | P0 | OPEN | All groups/help, legacy aliases, command/flag typos, exit codes, JSON/stdout, localization, install/PATH, PowerShell/CMD/Fish/Bash/Zsh, Unicode paths, Tab completion |
| LOG-01 | P0 | OPEN | Log import, multiple errors, threads, frames, overloads, R8/native, unknown symbols, edges, graph filters, multiselect, persistence, localization, secrets and untrusted data |
| GUI-01 | P0 | OPEN | All CLI/GUI operations, forms, help, confirmation, results, paths, cancellation, accessibility, OS and mobile parity |

## Previously recorded partial checks
Prior stage docs record foundation 7 unit, Gradle 5 unit, Binary 4 synthetic, Remote 4 mock and mobile JVM 22 assertions. Historical records, not a fresh run on current HEAD. Real APIs, APKs, hardware, full UI, Windows/macOS and Android build remain OPEN.

## Run log
Append a row per run; keep evidence sanitized.

| Date | Commit | ID | Environment/command | Result |
|---|---|---|---|---|

| 2026-12-12 | 7ee586e (verified blobs c91910e / 11df84a) | CMP-01 | Linux x86_64, Python 3.13.5, `python -m unittest discover -s tests -v` (isolated new files) | 8/8 unit; full acceptance OPEN |

## Automation strategy
Unit, integration, contract, regression and UI tests where technically feasible. No live API/ADB or unknown code execution in the default suite; hardware/corporate checks explicitly opt-in. Mocks do not close hardware acceptance. Russian module/class and non-obvious invariant comments, not redundant line-by-line comments. Keep EN/RU docs in sync.

Default suite: `python scripts/check.py` (optional `--require-kotlin`). Runs Python and pure JVM contracts, reports SKIP without Kotlin. No live ADB/network/GUI. CLI/asset wiring checks added; full suite not yet run at current HEAD.

### Partial I18N-01 validation (2026-12-12)
- `d48cfd6`: Python 3.13.5/Linux x86_64, `python -m unittest discover -s tests -v` (isolated i18n.py/test_i18n.py): 7/7 PASS; verified blobs 913af57 / 2f2ef3b.
- `2ec9015`: JVM `kotlinc LocaleLookup.kt LocaleLookupTest.kt -include-runtime -d locale.jar; java -jar locale.jar`: 6/6 PASS; verified blobs 96ac09b / 3d09823.
- New offline renderer: `python -m unittest discover -s tests -v` (isolated i18n/report tests): 9/9 PASS (7 + 2). Full I18N-01 remains OPEN; CLI end-to-end, full suite, APK, UI, import and packaging unverified.

Added automated CLI end-to-end checks (isolated temp config, partial uk, persisted fallback, localized help and HTML, stable JSON), catalog parity and report keys. Full checkout is unavailable in the current environment due to DNS; these integration tests are added but not executed against the full repository yet. Verified isolated report.py/test_report_locale.py blobs at b190f5b: 60e4ab0 / 9dc2f61. Tree inspection confirms exactly two built-in JSON files and 65 matching keys.

### JVM-01 / partial validation
2026-12-12, Linux x86_64, Python 3.13.5, OpenJDK 21.0.12.1: `python -m unittest discover -s tests -v` for five new isolated files, 8/8 PASS (4 Java, 4 hierarchy). Mixed-project and Android acceptance remain OPEN. Full checkout/CLI not tested yet (GitHub DNS unavailable in environment).

### Partial Studio / JVM-01 validation
2026-12-12, Linux x86_64, Python 3.13.5, JDK 21: isolated suite rerun `python -m unittest discover -s tests -v`: 11/11 PASS (8 Java/hierarchy + 2 Studio unit + 1 Chromium/Playwright navigation, viewport 390×844). Initial file:// test blocked by environment policy; switched to set_content without network. Search, navigation, back/forward, escaping and dangling edges tested. Full checkout, CLI, file:// on user PC, accessibility and other platforms unverified. Browser test skips if local Playwright/Chromium unavailable, no downloads. Full acceptance OPEN.

### WS-01 / SESSION-01 / TOOL-01 — partial validation
Linux x86_64, Python 3.13.5: 9/9 isolated unit tests (`python -m unittest discover -s tests -v`), actual Java/Javac/Kotlin/clang++/g++/Node/Git probes succeeded; dotnet/ADB/scrcpy/NVIDIA missing. Namespaces, filters, roundtrip after deleting input graph, no overwrite, custom path, no execution during inventory tested. Full checkout, CLI, GUI, Windows/macOS, FAT/exFAT and multiple SDK installs unverified. Atomic new file publication uses os.link and requires hardlink support; other filesystems OPEN.

Added WS-01 browser regression for project toggles, hidden intermediate dependency, empty view, restore and view state export. Test not executed at commit time; OPEN.

### CLI-01 — partial validation
2026-12-12, Linux x86_64 Python 3.13.5: `python -m unittest discover -s tests -v` (isolated cli_commands.py/test_cli_commands.py), 9/9 PASS. Group/action help, legacy commands, tree aliases, group/action/flag typos, no abbreviations and Windows path with spaces tested. Full CLI, actual install, other shells/OS and Tab completion remain OPEN; direct git clone unavailable due to DNS.

CLI-01: isolated suite rerun on Linux x86_64/Python 3.13.5 — 12/12 PASS (9 CLI parser + 3 output); UTF-8, Cyrillic paths, empty stdout on output, no overwrite, legacy/grouped output argument. Added three main integration tests (actual scan/build and no execution on typos); not yet run, full checkout unavailable. Acceptance OPEN.

### LOG-01 — partial validation
2026-12-12, Linux x86_64, Python 3.13.5: 7/7 synthetic logs.py tests (`python -m unittest discover -s tests -v` in isolated directory). Three categories, frames, existing edge, overloads, no simple-name match, interleaved threads, omitted messages and limit, malformed graph tested. Full acceptance, real logs, CLI, UI, native and obfuscation remain open.

LOG-01: added browser regression for single/all error selection, clearing highlights and safe excerpt display. Not executed at publication; acceptance open.

### LOG-01 — batch import and reopening
Six of six isolated unit tests in test_log_batch.py passed on Linux with mocked parser calls: independent sources, legacy single-log ID, limit, filters, reordered-edge rejection and JSON key order. Actual multi-log parsing, CLI, browser, session selection persistence and other OS acceptance remain open. Direct clone blocked by DNS.

### AGENT-01 — local MCP server
2026-12-12, Linux, Python 3.13.5: `python -m unittest discover -s tests -v` (isolated mcp_server.py/test_mcp_server.py), 7/7 unit tests passed. Handshake, tool listing/calls, pagination, cycles/evidence, exclusion of arbitrary fields/raw log messages, hash mismatch, arbitrary file access rejection, malformed JSON and message budget tested. CLI subprocess regression added, not executed. Full real-client acceptance, modern protocols and complete suite remain open. Direct clone blocked by DNS.

### GUI-01 — partial desktop validation
2026-12-12, Linux x86_64, Python 3.13.5, Tk 8.6: `xvfb-run -a python -m unittest discover -s tests -v` (isolated desktop.py, cli_commands.py and test_desktop.py), 6/6 passed. All operations and actual CLI parser roundtrip, file lists, empty selection, invalid arguments, shell-free mocked execution and a real Tk window (all menu items and MCP config button) tested. Window test skips without a display. Full suite, actual handler launches from window, confirmations, Windows/macOS, mobile interface and accessibility remain unverified. Direct clone blocked by DNS.

### GUI-01 — all-operation button audit
Linux x86_64, Python 3.13.5, Tk 8.6: isolated `xvfb-run -a python -m unittest discover -s tests -v`, 8/8 passed. Actual Help and Run buttons tested for 24 forms (23 executor dispatches and MCP configuration), including two additional HTML variants, dialog and confirmation cancellation, busy selection lock and JSON lists. External handlers mocked; full suite, live devices/repositories and mobile UI unverified. Acceptance remains open.

### Cross-project calls — partial validation
Linux x86_64, Python 3.13, JDK 21: 8/8 isolated tests in test_workspace_links.py and test_java_class_dirs.py passed. Real javac fixture with three synthetic Java projects: app → sdk → adv, int/long overloads and directories with spaces. Also duplicate owners, no transitive shortcut, DEX-like declarations, original edge preservation, JAR rejection and directory limit. CLI, workspace filter and desktop integration not yet tested end-to-end; acceptance open. Full suite blocked by DNS in this environment.

GUI-01: isolated desktop/cli_commands/test_desktop suite rerun on Linux, Python 3.13.5, Tk with `xvfb-run -a python -m unittest discover -s tests -v`: 9/9 passed. New test clicks the picker for two class directories (spaces, semicolon, cancellation), plus linking checkboxes in both workspace forms. External operations mocked; browser test of new edge labels not run.

### JAR/AAR — partial validation
Linux, Python 3.13, JDK 21: 13/13 isolated analyzer tests (5 new, 8 previous). Real javac resolves play(int) through JAR and AAR; nested archives, manifest exclusion, name collision, unsafe paths, multi-release, headers and limits tested. GUI-01: 10/10 under Xvfb including multi-file JAR/AAR picker, append, cancellation, argument roundtrip and previous forms. GUI external handlers mocked. Full CLI, real Android SDK, Windows/macOS unverified. REA reviewed as source/docs reference only; installation and external provider excluded.

### BIN-01 / GUI-01 — native JVM bytecode
2026-12-12, Linux, Python 3.13.5, javac 21.0.12.1: 5/5 isolated test_jvm_binary tests passed. Real .class, JAR and AAR: hash, fields, exact overload, external call, invokedynamic, partial coverage; instruction boundaries, wide, tableswitch, malformed data and trailing bytes. 11/11 isolated GUI tests under Xvfb passed including artifact picker and all-form regression (mocked executors). Two source/DEX to JVM matching and ambiguity regressions added, not run on complete checkout. Full CLI/browser, real Android SDK, Kotlin bytecode and other OS acceptance open. REA not installed; no REA code incorporated.

### BIN-01 / GUI-01 — DEX calls
2026-12-12, Linux, Python 3.13.5: 13/13 isolated test_binary, test_dex_calls, test_dex_graph tests passed (4 existing, 9 new). Synthetic DEX: instruction boundaries, switch/array payloads, versions, multi-DEX archive, offsets, SHA-256, ambiguity, external/dynamic calls, malformed method without partial edges, budgets. Not installable APKs. JVM rerun: 5/5, hashes match 5bfb3ab. GUI: 12/12 under Xvfb, actual --calls checkboxes in both forms; external handlers mocked. Android SDK/D8 absent; real APKs, full CLI, new browser/MCP fields, full suite and other OS unverified. No GitHub Actions.

### BIN-01 — debug positions
2026-12-12, Linux, Python 3.13.5, javac 21.0.12.1: 24/24 isolated tests passed (18 previous, 6 new). Actual javac -g/-g:none, different call lines, ordering/conflicts, JVM table errors, DEX state machine, file change, malformed metadata and budget; synthetic DEX preserves calls on debug failure. Browser projection, current MCP integration, real APKs, full repository suite and R8 remain open. No new commands or checkboxes: positions automatic in existing JVM and DEX --calls analyzers. No GitHub Actions.

### BIN-01 / LOG-01 / GUI-01 — name mapping
Isolated Linux, Python 3.13.5, Tk under Xvfb: 19/19 passed (6 mapping, 13 GUI). Exact signatures, arrays, input preservation, hashes, ranges/inline ambiguity, R8 metadata, duplicates, limit, log candidates, mapping.txt picker and all registered operations tested. GUI external handlers mocked. Real R8 files, build correspondence, full Retrace, full CLI, browser and MCP remain unverified. No GitHub Actions.

### JVM-01 / GUI-01 — initial Kotlin semantic analysis
Linux, Python 3.13.5, Kotlin 1.9.0, JDK 21.0.12.1: 19/19 isolated test_kotlin and test_desktop tests passed (xvfb-run -a python -m unittest discover -s tests -v in isolated suite). Five analyzer tests: invalid distribution, real Int/Long overloads, extensions, cross-file calls, .kts/build exclusion, no generated classes/string literals in graph, unresolved reference, trusted Java class directory, budget without process invocation. 14 GUI tests: previous forms/buttons and new Kotlin directory picker, shared parser roundtrip. GUI external handlers mocked. Clone blocked by DNS; full suite, end-to-end CLI, browser/MCP, Android, K2 and other OS unverified. No GitHub Actions.

### JVM-01 / GUI-01 — unified snapshot graph
Linux, Python 3.13.5, JDK 21, Kotlin 1.9.0, Tk under Xvfb: 27/27 isolated test_unified, test_workspace_links and test_desktop tests passed without skips. Six merge tests including actual Java/Kotlin sources and synthetic structural graph, six existing cross-project tests, fifteen UI/parser tests. Input/evidence preservation, file deduplication, namespaces, conflicting hashes, missing file, invalid paths, limits, real Tk multi-JSON picker and Java external identity compatibility tested. Full suite, real Gradle project, end-to-end CLI and new Studio/MCP field rendering not tested; GUI external handlers mocked. No GitHub Actions.

### JVM-01 — Java/Kotlin cross-language links
Linux, Python 3.13.5, Kotlin 1.9.0, JDK 21.0.12.1, Tk under Xvfb: 40/40 isolated tests passed without skips across `test_unified` (9), `test_workspace_links` (12), `test_gradle_source_sets` (4) and `test_desktop` (15). Two real mixed-source fixtures verified Kotlin→Java source resolution and Java→Kotlin resolution using explicit compiled Kotlin classes, including exact Int/Long overload selection. Additional tests cover suspend/value-class/internal identity exclusions, duplicate owner ambiguity, direct Gradle compile dependency gating, main/test source-set direction and cross-project Kotlin external references. GUI external handlers are mocked. Studio/MCP serialization tests were added but not run in this isolated environment; full repository suite, real Gradle project/variants, CLI end-to-end, browser rendering, Android, K2 and other OS remain unverified. No GitHub Actions.

### GRADLE-02 — inferred source-set hierarchy
The standalone source-set classifier/attacher passed 4/4 local tests: main/test/freeDebug roots, Java/Kotlin root separation, resource exclusion, traversal-path rejection, multiple roots, module ownership ambiguity and idempotence. A real `gradle_graph` integration test was added to `tests/test_gradle.py` but was not run in the isolated source snapshot. Cross-language linker tests now also cover explicit `gradle_source_set` nodes taking precedence over path inference. The full Gradle parser suite and evaluated Android variants remain unverified.

### LOG-01 — Kotlin stack symbols
Three isolated synthetic tests of `log_symbols.py` passed on Linux / Python 3.13.5 (`python -m unittest discover -s tests -v`, only `test_log_symbols.py` present). Added log report and K1 integration regressions; not executed in this change. Full acceptance and live build linkage remain OPEN.

### JVM-01 / TOOL-01 — Kotlin distribution preflight
Six isolated tests of `kotlin_toolchain.py` passed on Linux / Python 3.13.5 (`python -m unittest discover -s tests -v`, isolated directory). Local Kotlin 1.9.0-release-358 layout reported `ready`, `verified: false`. `javap` against that compiler confirmed the `JvmFileClassInfo` getters used by the previous LOG-01 change; this is not an end-to-end compiler test. CLI, desktop dispatch and inventory regressions added but not executed here. K2 semantic analysis, live compiler integration and full acceptance remain OPEN.

Preflight follow-up: all 8 isolated tests passed (same environment), including a nonregular version marker and a simulated path resolution failure. Desktop regression now checks the actual `--kotlin-home=PATH` argument round-trip; live GUI test remains unexecuted.

### JVM-01 — external artifact declarations
2026-12-12, Linux / Python 3.13.5: 7/7 isolated `test_gradle_artifacts.py` tests passed using synthetic token streams. Real lexer/graph integration regression added to `test_gradle.py`, not executed in this change. Studio, MCP integration and full acceptance remain OPEN. No real repositories accessed by the analyzer.

Added Studio serialization and MCP search/neighbor regressions for external artifact fields and dependency configuration. These integration tests were not executed here; acceptance remains OPEN.

### JVM-01 — default version catalog
2026-12-12: 14/14 tests passed on Linux / Python 3.13.5 (`python -m unittest discover -s tests -v`, isolated directory with `test_gradle.py` and `test_gradle_catalog.py`). All five core source files and both test files were checked against the Git blob hashes in commit `bed8181`. Tests cover catalog forms, collisions, unsupported entries, limits, accessors, graph integration, renamed-catalog rejection and existing Gradle/source-set regressions. Studio and MCP regressions added but not executed; full acceptance remains OPEN.

### JVM-01 — requested version groups
2026-12-12, Linux / Python 3.13.5: 26/26 tests passed in an isolated directory (`test_gradle.py`, `test_gradle_artifacts.py`, `test_gradle_catalog.py`, `test_gradle_versions.py`, unittest discovery). Includes five new graph regressions for literal/catalog requests, unused entries, separate coordinates, multiple declarations on one line and deterministic grouping. Studio/MCP regressions added; not executed here. Full acceptance and resolved dependency validation remain OPEN.

### JVM-01 — catalog bundles and plugin requests
2026-12-12: 5/5 isolated `test_gradle_catalog_extras.py` tests passed on Linux / Python 3.13.5 with synthetic library indexes. Covers bundles, plugin versions, missing members, collisions and budgets. Script/graph regressions added, not executed in this commit. Studio/MCP and full acceptance remain OPEN.

### JVM-01 — additive custom source roots
2026-12-12: 10/10 isolated tests passed in Linux / Python 3.13.5 (`test_gradle_custom_roots.py` and `test_gradle_catalog_extras.py`, unittest discovery). Five custom-root cases cover synthetic tokens, multiple paths, rejection, scope, same-module inventory attachment and idempotence. Actual Gradle lexer/graph integration regression added, not executed here; Studio/MCP and full acceptance remain OPEN.

### Package organization regression
Python modules and regression imports migrated to subsystem packages. Full local suite and installed-wheel checks remain OPEN until executed; no CI workflow added or triggered.

2026-12-12: 10/10 isolated Gradle catalog-extra/custom-root tests passed after moving the two implementation modules and updating test imports (four Git blobs verified against candidate `e11d82b`). This isolated check did not import the full Gradle package initializer. The new full layout/import/resource regressions and recursive discovery were added but full checkout/wheel execution remains OPEN (GitHub DNS unavailable in local execution environment). Tests are now grouped by subsystem; use `python -m unittest discover -s tests -t . -v` or `python scripts/check.py`. Historical file paths above refer to their recorded commits.

### JVM-01 — Android variant candidates
Six isolated tests of `variants.py` and `test_variants.py` ran successfully on Linux with synthetic tokens and graph data. Kotlin/Groovy syntax, dimension order, filters, malformed input, budget and same-module source links covered. Expected tested Git blobs: `595a04be3d188c776c359c6020f2fb880fdb5fcd` and `ea84cae8a73d74c1b68d9227d2d261ad6ef541a0`. Real-lexer graph regression added but not executed; Studio/MCP and full acceptance OPEN.

### JVM-01 — variant dependency candidates
2026-12-12, Linux / Python 3.13.5: 5/5 isolated tests passed (`python -m unittest tests.gradle.test_variant_dependencies -v`). Synthetic graphs cover scope selection, isolation, catalog provenance, idempotence and per-variant budget. Tested blobs `f9398632ce888adf55388118473728f4c2d2f339` and `ee06a83dd0677c4b1e4d9543a8c570c73f257dc2`. Real-lexer graph regression added, not executed. Studio/MCP and full acceptance OPEN.

### JVM-01 — literal root replacements
2026-12-12: 11/11 isolated tests passed (`python -m unittest discover -s tests -t . -v`, six new and five existing custom-root cases). Tested replacement implementation and test blobs: `223f7b801cd66a8083bf5020fe898c9d1fcc277c` and `dac9025c91536d360742c6c5ef38dc94eedaa9e3`; previous custom-root blobs unchanged. Order, empty lists, rejected expressions, module/language isolation, physical evidence and idempotence covered. Real-lexer/variant graph regression added, not executed here. Studio/MCP, wheel and full acceptance OPEN.

### JVM-01 — local classpath snapshot
2026-12-12, Linux / Python 3.13.5: 5/5 isolated tests executed with `python -m unittest discover -s tests -v`, testing manifest order, hashing, privacy of absolute paths, allowed-root validation and symlink escape rejection, duplicate/schema/budget checks and empty snapshot. Tested Git blobs: `89afc436f677a5fc133d6760e43695bd8ca61366` and `43ed4e7b86278f4d2d471e959ce3e88fa2e17bd1`. CLI/desktop and locale regression tests added, not executed on the complete repository; real Gradle export, compiler integration, Studio/MCP and full acceptance OPEN.

### JVM-01 — explicit Gradle classpath export
2026-12-12, Linux / Python 3.13.5: isolated `python -m unittest discover -s tests -v` passed 10/10 (five existing importer and five new exporter tests). Gradle subprocess mocked: explicit permission, offline argv, no shell, temporary init script contract, private output, no overwrite, wrapper rejection, timeout, process failure and incorrect manifest identity. Verified blobs: `48edc17c5b38b19d03c1a2d330bc984b36ea5af2`, `9787339709b7a9dec1dfb33c1c5993c4800899d2`. CLI and desktop regression tests added but not executed on complete checkout. Gradle is absent from test environment; no actual Gradle or Android build executed. Real Gradle/AGP, Windows, filesystem portability, full GUI and compiler acceptance OPEN.

### JVM-01 — classpath reconciliation
2026-12-12, Linux / Python 3.13.5: isolated `python -m unittest discover -s tests -v` passed 5/5 synthetic tests for `resolution.py` and `test_resolution.py` (verified Git blobs `055490a02873b289c0c2fa1826668e909837fb64`, `c24df3e92edfbf4ee2d23186c738ce1eb8b7c66b`). Schema compatibility, exact identity, differing/multiple versions, compile/runtime isolation, unmatched scope, module ambiguity and edge budget covered. Importer/exporter v2, CLI, desktop regressions updated/added; not executed on the full checkout. Actual Gradle artifact API, Studio/MCP integration and full acceptance OPEN.

### JVM-01 — compiler classpath preparation
2026-12-12: `python -m unittest discover -s tests -v` in isolated `/tmp/as-jvm-cp`, 6/6 passed; order including nested AAR jars, manifest Class-Path omission, shared archive budget, staging hash mismatch, empty/manual and conflicting options, compile/runtime restriction and separate manifest root. Git blob hashes: `ab01d4cd3f4590e9989a595e81b9058522dd0974`, `d6cceedc06615f7bf972f21dd7fe85737fb1c3ad`, `a6bab0f45cdcc0b1d91b5b76f9a806071f5932bd`; importer `9da24271bf4f3da718ff87e3e1519746c8fda812`, resolution `055490a02873b289c0c2fa1826668e909837fb64`, class dirs `e04e318aa676effa0a2014e8c21cd11ea7737c5f`. Java/K1 real compiler, CLI/GUI regressions added, not executed on complete checkout; direct GitHub clone blocked by DNS. Full acceptance OPEN.

### JVM-01 — variant source scope
2026-12-12: `python -m unittest discover -s tests -v` in isolated `/tmp/as-variant-source`: 6/6 passed. Tested module/variant isolation, mixed sources, replacement exclusion, unknown/ambiguous and incomplete scope rejection, empty selection, file limits, link/path validation and compile classpath identity. Verified Git blobs `f1e8f5be2249f3c63388d85c4b4df9f391eae095`, `28bc8b84c2cf2ded4d2d565249320d38557e399f`. Real Java/Kotlin and CLI/desktop regressions added but not run in complete checkout; direct clone blocked by DNS. Studio/MCP integration, actual AGP and full acceptance OPEN.

### JVM-01 — component resolution graph
2026-12-12, Linux / Python 3.13.5: isolated `python -m unittest discover -s tests -v` in `/tmp/as-dependency-graph`, 11/11 passed (six new tests and five existing v2 classpath exporter tests). Component-level cycles, constraints, root/non-root edges, unresolved requests, substitution, partial selectors, strict references, limits, empty reports, offline/permission/no-overwrite contracts tested; Gradle subprocess mocked. Verified blobs: `e9be98001078c9db685ca409e33a856a19b92a76`, `24733e416b918906d5124a65df1c23f95921c8df`, `0f9ef2fc2f21fc7a394b8786254fe533485f97ec`, regression `c8998af85e7af1400f5869b1d5d2794199c7349e`. CLI/desktop regressions added but not executed on full checkout; Gradle unavailable and direct clone blocked by DNS. Actual Gradle/AGP, Studio/MCP and full acceptance OPEN.

### JVM-01 — classpath/component links
2026-12-12, Linux / Python 3.13.5: `python -m unittest discover -s tests -v` in isolated `/tmp/as-resolution-link`, 6/6 passed. Fixtures use actual classpath and resolution graph builders with synthetic archive bytes and resolution reports. Exact GAV, multiple entries, ambiguity, mismatched module/configuration, cycles, constraints, unresolved edges, orphan/collision rejection and edge budget covered. Tested implementation and test blobs `ef15ac40851560833334e260c07ad40d5523a1cc`, `6e000fc5057441aed056dbb1bf08e0e487b96419`; unchanged dependencies `9da24271bf4f3da718ff87e3e1519746c8fda812`, `055490a02873b289c0c2fa1826668e909837fb64`, `e9be98001078c9db685ca409e33a856a19b92a76`. CLI/desktop tests added, full checkout and live Gradle not tested; Studio/MCP and full acceptance OPEN.

### JVM-01 — external JVM symbol attribution
2026-12-12: isolated `python -m unittest discover -s tests -v` in `/tmp/as-symbols`, 5/5 passed using synthetic binary graphs and actual classpath importer. Exact signature, duplicate owners, absent identities, Java/Kotlin metadata, manifest/configuration and archive hash mismatch, archive membership, partial parsing and index budget covered. Tested blobs `9526a4e1de3f0e5c63b3408e7e179f5dd6e0bd36`, `9560dfc2e5c0a793a67a4b93169af1b38a11e672`. CLI/GUI and real javac/JVM archive regression added but not run on full checkout (direct clone blocked by DNS). Actual archive scanning integration and Studio/MCP acceptance OPEN.

### JVM-01 — experimental FIR frontend
2026-12-12, Linux / OpenJDK 21.0.12.1 / Kotlin 1.9.0: `python -m unittest discover -s tests/jvm -v` in isolated `/tmp/as-fir` passed 3/3 real helper tests, not mocked. Overload selection, external callable label without JVM identity, unresolved-reference diagnostics, downgrade, nested body exclusion, cross-file/member calls and absence of generated class files covered. Verified Git blobs `6630eeacf92b6d53b873d3a14961c5a1a739cb84`, `c48f35b0cb55d9238bb59c4604ad0932fd37162f`. Python adapter, CLI/GUI and preflight regressions added but not executed on complete checkout; direct GitHub clone failed DNS. No Kotlin 2.x distribution available; stable K2 and full integration acceptance OPEN.

### Native JNI export graph
2026-12-12: `python -m unittest discover -s tests -t . -v` in isolated `/tmp/as-jni`, 5/5 passed, including a real locally compiled C ELF shared object with synthetic JVM declaration graph. Checked JNI UTF-16 escaping, long overload names, short names, malformed ELF, function visibility, exclusion of data and non-native declarations, duplicates, ambiguity and byte limits. Implementation and test blobs `8a9ff569891e8b60ef917983b6abedbca8f12a5e`, `5de1d3dd5ee6c0b96fa6095029bc2beae74da749`. CLI/GUI regression added, not run on full checkout. Actual JVM bytecode-to-JNI integration, Android ABI/ELF32 fixtures, Studio/MCP and native runtime acceptance OPEN. Kotlin 2.x unavailable; stable K2 OPEN.

### Native JNI — packaged ABI selection
2026-12-12: isolated `python -m unittest discover -s tests -t . -v` in `/tmp/as-android-jni`: 9/9 passed (four new and five previous native tests), including actual locally compiled x86-64 ELF in synthetic ZIP with synthetic Android declaration graph. ABI selection, AAB entry paths, mismatch rejection, missing entry, budgets, malformed path, hash and prior JNI regressions tested. Verified blobs `7bd2c51b2dac9469b928e6acfd7734b06b98e126`, `31c8d474209b2bc0bbd251ad6fea8624b637e066`, `0910d0d533c815e20a3c7c75b933e712e7ee8797` and existing `5de1d3dd5ee6c0b96fa6095029bc2beae74da749`. DEX flags and end-to-end package regression, CLI/GUI tests added but not executed on full checkout (direct clone DNS failure). ARM/ELF32, full integration, live Android and dynamic registration OPEN.

### JVM-01 — pinned K2 candidate preflight
2026-12-12: isolated `python -m unittest discover -s tests -t . -v` in `/tmp/as-k2-preview`: 15/15 passed (6 new K2 preflight tests and 9 shared toolchain tests). Exact stable version, internal JAR marker, oversized/malformed marker, missing files, fixed JAR allowlist, no automatic K1 fallback and existing K1 detection covered. Verified blobs `33bfd47ab4d9ca26b529dc3e76d0bddb0229908b`, `8c0d53f0c19723ac3a651fff42f44a3c6079b521`, `961146bd41e2f41b41ee92abddd24806c1bec422`, `0b247b91f9ee4bd1d715772846d95ddd8d560cf9`. Local Kotlin 1.9.0 only; release/Maven requests failed due to DNS, so new K2 Java helper was not compiled or executed. CLI and desktop regressions added but not executed on complete checkout. Real K2 tests are opt-in: set `ARCHSONDE_K2_HOME` to a trusted local 2.2.20 distribution and run `python -m unittest tests.jvm.test_k2_preview -v`. Actual K2 and full integration acceptance OPEN.

### JVM-01 — Kotlin helper output protocol
2026-12-12: isolated `python -m unittest discover -s tests -v` in `/tmp/as-kotlin-protocol`, 8/8 passed on synthetic helper records. Checked mandatory single coverage record, version and status validation, diagnostic ordering, contradictory coverage, partial-call confidence, malformed records and FIR JVM identity exclusion. Verified blobs `36cdb9cea84a5fad1ee8f3b3ff69e064c4b9ad19` and `821a24288eabce8187b5bfe3b863e491e1797d0b`. Shared Python analyzer now uses the validator; full integration and real Kotlin 2.2.20 execution remain OPEN (local Kotlin 1.9.0 only, direct GitHub access blocked by DNS).

### JVM-01 — staged K2 helper runner
2026-12-12: isolated `python -m unittest discover -s tests -v` in `/tmp/as-k2-runner`, 5/5 passed with OpenJDK 21.0.12.1. Real Java fixtures tested separate compilation and analysis failures, temporary class output, paths with spaces, blocked environment options and runtime exception-message exclusion; timeout and missing javac checks use mocks. Verified blobs `84ff5d6daa00e060b4640ef27e18668a747d1df4` and `2613787835921f586d352bdc8b8edeaf980be90d`. Previous protocol tests also passed 8/8. Added opt-in K2 Java-source and Android variant acceptance cases; not executed because Kotlin 2.2.20 distribution is unavailable (download DNS failure). Full checkout and actual K2 acceptance remain OPEN. K1/FIR 1.9 launcher unchanged. K2 now requires javac adjacent to the resolved java executable.

### JVM-01 — FIR qualified source names
2026-12-12: isolated `python -m unittest discover -s tests -v` in `/tmp/as-kotlin-symbols`, 10/10 protocol tests passed (8 prior and 2 new). Qualified names, duplicate names across overloads, invalid names, K1 incompatibility and continued rejection of FIR JVM identities covered. Verified blobs `75364a34a0d83f4ddb01ad18cb2e97c409906bd0` and `2a9ba02ed6a16a89f7b2652d1674685b17f56003`. A small Java API compile probe for ClassId/CallableId succeeded against local Kotlin 1.9.0; this is not a full semantic test. Added real FIR/K2 acceptance cases, not executed on full checkout. Kotlin 2.2.20 unavailable; exact JVM descriptor mapping and integration acceptance remain OPEN.

### JVM-01 — FIR compiler-rendered value types
2026-12-12: isolated `python -m unittest discover -s tests -v` in `/tmp/as-fir-types`, 12/12 protocol tests passed (10 existing and two new). Verified blobs `a6ffef1d3844c89f379cbd18d6bedb533dd2855f` and `073c062fc7d6992a1f4947cb4e696d9f6795199b`. The actual complete KotlinFirGraph.java helper (blob `1a0996d14771be950dde506a97e65691ec924f77`) compiled and executed via OpenJDK 21 with local Kotlin 1.9.0: clean and partial fixtures passed, including overload selection, nullable and generic return types, vararg array rendering, inferred return type, no parameters, omission of type metadata on compiler errors, and no generated project class files. Python graph integration acceptance cases added for FIR and K2 but not executed on a full checkout. Kotlin 2.2.20 remains unavailable locally; exact JVM descriptors, receiver types, canonical type identity and complete K2 acceptance remain OPEN.

### JVM-01 — FIR callable shape
2026-12-12: isolated `python -m unittest discover -s tests -v` in `/tmp/as-fir-shape`, 15/15 protocol tests passed. Verified blobs `f1973e8a7dcb1ec63a3fd09f7ebd30af8dd455af` and `ad2875438555ea32c925cdb8d38251b4cceb9188`. Complete FIR 1.9 Java helper (blob `ae97358983610f73c9e6ac1998b449e4055afd21`) compiled and executed on OpenJDK 21 with Kotlin 1.9.0 for a clean fixture and a fixture with compiler errors. Extension/nullable receiver, suspend, regular functions, correct call selection and omission of metadata on partial coverage were checked. Context records were tested synthetically; actual context syntax acceptance is OPEN (project feature flags are not enabled implicitly). K2 context parameter and receiver API was checked against JetBrains v2.2.20 generated declarations, not compiled. Full Python graph acceptance cases added for FIR and K2, not run on full checkout. Actual K2 distribution remains unavailable locally; exact JVM mapping remains OPEN.

### JVM-01 — builtin JVM signature projection
2026-12-13: isolated `python -m unittest discover -s tests -v` in `/tmp/as-jvm-type-map`, 22/22 passed (15 existing protocol tests, seven mapper tests). Verified mapper and test blobs `33f99297e89840f7168568ea288a9ecc7e914751` and `a0d88679a3739c760de4b0c0f12a2ab2391fcaa4`. Eight synthetic callable shapes matched actual Kotlin 1.9.0 compiled descriptors via javap. Independently executed the complete FIR 1.9 helper on the same eight functions, parsed real records and matched all eight projected signatures to the compiled descriptors (8/8). Covers primitive and nullable boxing, arrays, collections, extension, suspend Continuation, vararg, Unit and rejection of unsupported types. Added full Python graph assertions for FIR/K2, not run on full checkout. K2 compiler distribution unavailable. Signature projections are not verified identities and are not consumed by linkers; context parameters, custom/value classes, mangling and binary correspondence remain OPEN.

### JVM-01 — source class descriptor candidates
2026-12-13: isolated `python -m unittest discover -s tests -v` in `/tmp/as-source-class-map`, 25/25 passed (22 previous and three new tests). Verified local/remote blobs: mapper `729500d28716ee6bc03b64de4d4ef7b68a841d35`, protocol `26a303e543b38e0e72a5dd962a3cf217b3ff826b`, FIR helper `46b60914dd5e2669ad49004b5220293694b681e4`, mapper tests `8ab451fdf90eb94b20b1ef8dece17004d0177d86`, protocol tests `3e3b74d63fd3c4c94cac0014c3d29699c7f36453`. Complete FIR 1.9 helper executed on a fixture with ordinary/nested/inner classes, interface, object, value class and generic class. Three projected signatures matched actual compiled JVM descriptors via javap; value and generic class methods correctly had no candidate. New full Python integration scenarios include cross-file declaration order but were not run on a full checkout (direct GitHub clone DNS failure). K2 status API checked against pinned source; Kotlin 2.2.20 not installed. No actual JVM identity or automatic linking; external classes, generic erasure, name mangling and K2 acceptance remain OPEN.

### JVM-01 — limited generic erasure projection
2026-12-13: isolated `python -m unittest discover -s tests/jvm -v` in `/tmp/as-generic`, 7/7 new tests passed on OpenJDK 21 and Kotlin 1.9.0. Local/remote Git blobs matched for generic mapper `dcbc6fde56685ab2f43035bd6a34d61b18e4578e`, type mapper `a5c86066418cb217bae8b7284b1e22476bc9b832`, protocol `c816c498d8ed71cd7c7d321ee84fcb2452f2cb75`, FIR helper `6012cb4f50be1106135d37748cb5d784409b7f3e` and tests `eaeb15af7eff9ea8e73961970ac26880797778a5`. The complete FIR helper emitted actual records that were parsed and projected; 8/8 supported signatures matched separately compiled fixture descriptors via javap. The primitive-bound case `T : Int` was deliberately rejected (the actual descriptor was `(I)I`). Value classes and generic inner classes were excluded; malformed arity, ambiguous classes and duplicate/out-of-order bounds were tested. Analysis itself produced no project classes. Updated full FIR/K2 graph acceptance tests, including multiple bounds and class scope exclusion; not executed on a full checkout. Pinned K2 API source checked, distribution unavailable locally. No automatic linking. Class-level scope, multiple/recursive bounds, reified and primitive bounds remain OPEN.

### JVM-01 — direct class generic scope
2026-12-13: four isolated class-scope unit tests passed (`python -m unittest discover -s tests -v` in `/tmp/as-class-scope`). Local Git blobs match the repository for generic module `57d6b0ad3d62075afbd5b8e9d4564b40e6318960`, mapper `a5c86066418cb217bae8b7284b1e22476bc9b832` and tests `15e01f52779e2f607cc73d7202be51ae7131d839`. A separate Java API probe compiled, and a standalone FIR 1.9 test driver extracted real class/method bounds and value/return types on OpenJDK 21. Using those records, scoped_methods and signature_candidate matched 6/6 actual descriptors from separately compiled Kotlin fixtures via javap (class bound, shadowing, concrete method, generic array, mixed class/function bounds, unbounded class). This is not a full execution of the shipped adapter/protocol or graph. Full FIR/K2 acceptance fixtures were updated but not run: direct GitHub clone DNS unavailable, Kotlin 2.2.20 absent. Nested classes under generic owners, unsupported bounds and automatic JVM links remain excluded.

### Local K2 stability acceptance (JVM-01)
From an up-to-date dev checkout, with a trusted separate [Kotlin 2.2.20](https://github.com/JetBrains/kotlin/releases/tag/v2.2.20) distribution and JDK 17+ on PATH:

```sh
python3 -m tests.jvm.k2_acceptance /path/to/kotlinc
```

Developer acceptance only, not a user-project analysis command. No dependency download, Gradle or GitHub Actions. Checks the distribution and javac adjacent to the selected java, then runs the eight current test_k2_preview scenarios. Exit 0 requires at least eight executed tests, no failures, errors, skips or expected failures; exit 2 is preflight failure, exit 1 is acceptance failure. Record full output and `git rev-parse HEAD`. 2026-12-13: four isolated gate unit tests passed (success, incomplete/empty suite, skip/exception, assertion failure). Verified blobs `1dbc776635ce2970ddecd07339d8a5ee84986351` and `414ad2951ed650f65bfffdba19f25b13eb97ccde`. This does not verify K2 itself: local Kotlin is 1.9.0 and DNS prevents obtaining 2.2.20. Preview status retained.

### JVM-01 — representative generic upper bounds
2026-12-13: 7/7 isolated tests passed (three new bound-erasure tests and four class-scope regressions). Verified local/remote blobs: generic module `a5e9f3d15d214913f2f0b1bd3b25b57fe8f48d38`, mapper `f035a178d2f708f158845a2799ca2405093d5663`, bound tests `34bdb5a432504f972a9923f8fae96adbed3108cc`. An independent FIR 1.9 probe using the new selectedBound algorithm ran on OpenJDK 21; its selected bounds projected to 9/9 matching descriptors via javap on separately compiled fixtures (first interface, class priority in either order, recursive Comparable and source Box, chained type variables with and without Number bound, explicit Any). This is not a full shipped graph/protocol execution. Updated FIR/K2 graph fixtures; K2 acceptance now requires at least nine tests. K2 remains preview pending local Kotlin 2.2.20 acceptance. GitHub Actions not started. Bounds fields now contain the selected effective bound for projection, not the complete declaration's constraints.

### JVM-01 — single-field value class representation
2026-12-13: isolated `python -m unittest discover -s tests -v` in `/tmp/as-value`, 12/12 passed (5 new value-class tests and 7 generic/scope regressions). Verified Git blobs for value mapper `0dc30e791f0ea82184c5bac5cd787e37bc107c2a`, type mapper `48094b5d859a65a52144e9ebdb4af40ec0755377`, generic module `5ef622716eef8bfd5761114faaddfd71de182f82`, and new tests `56e4cd349764a233cd5360ac84f33f89d45ac188`. A separate FIR 1.9 driver extracted the primary constructor type and callable shape; all 12 projections matched independently compiled Kotlin 1.9.0 descriptors via javap. Covers primitive and reference underlying types, nullable underlying and wrapper cases, arrays, collections, extension and suspend. Added protocol and full FIR/K2 graph acceptance tests, not executed in full checkout. K2 gate now requires at least 10 tests; actual Kotlin 2.2.20 runtime acceptance pending. No exact JVM names or automatic links. Value-class members, generic/nested value representations and unknown underlying types are excluded from this projection.

### JVM-01 — top-level value-class JVM name candidates
2026-12-13: isolated `python -m unittest discover -s tests -v` in `/tmp/as-mangling`, 15/15 passed (3 new mangling tests and 12 previous value/generic/scope tests). Verified local/remote blobs for `kotlin_mangling.py` (`6bed079ff8dea443fadb6019dc54abc72877fea0`) and `test_mangling.py` (`4b4170909866b1a7f9b16af5323c5b5ffd01e130`). Separate FIR 1.9 probe extracted real callable types, eligibility and nested value-class IDs. All 7/7 candidate names and corresponding descriptors matched javap on independently compiled Kotlin 1.9.0 fixtures. Four negative cases (return-only, array-only, explicit JvmName, internal) produced no name candidate. Added protocol and graph acceptance tests, not executed on full checkout. K2 gate now requires at least eleven tests; Kotlin 2.2.20 acceptance pending. Modern ABI only; public unannotated nongeneric top-level functions, no context parameters or vararg. No exact JVM identity/linking. Reference: JetBrains Kotlin v2.2.20 `compiler/backend/src/org/jetbrains/kotlin/codegen/state/inlineClassManglingUtils.kt` and `compiler/ir/backend.jvm/src/org/jetbrains/kotlin/backend/jvm/InlineClassAbi.kt` (Apache-2.0).

### JVM-01 — declared JVM owner and explicit name candidates
2026-12-13: 19/19 isolated unit/regression tests passed in `/tmp/as-owner`, including four new owner-index tests (ordinary/nested owner, multiple methods, file-file and file-class collisions, mismatched parent). Local and remote blobs match: `kotlin_owner.py` `aac730657f04721e0d9e96f917608405dec35d8f`, `test_kotlin_owner.py` `4f4a3341fce990cfbba2e5567fd57ed2f7eb379f`. A separate Kotlin 1.9.0 FIR probe extracted six owner hints and the literal function JvmName; javap on separately compiled fixtures confirmed all six owners and `playNative(I)I`. Multifile and JvmStatic cases were excluded. The shipped adapters, protocol and full graph acceptance have not been executed end-to-end; direct clone DNS unavailable, K2 distribution absent. The K2 gate now requires at least twelve scenarios. Only simple ASCII file/class/name forms and literal sole JvmName annotations supported; collisions among indexed declarations are rejected, but this is not complete binary identity or linking.

### JVM-01 — member and internal name mangling
2026-12-13: 23/23 isolated tests passed in `/tmp/as-member` (four new member/internal tests and 19 existing regressions). Verified local/remote blobs `kotlin_mangling.py` `7b2931fd725d787773ce2bc949da3ccbed959542`, `test_member_mangling.py` `9ed6ded7da656457e31b1cc8810b45df4a357253`. Independent Kotlin 1.9.0 FIR probe on OpenJDK 21 extracted real function shapes; `javap` of a separately compiled fixture confirmed 13 complete name/descriptor pairs and three internal member base/descriptor pairs with the known fixture module suffix `player_debug`. Three negative cases were excluded. Recompiling the fixture with `player_release` changed the member suffix and left internal top-level names unchanged. Added protocol and full graph acceptance tests (not executed end-to-end); K2 gate now requires at least 13 tests. The shipped graph and K2 2.2.20 remain unverified. Internal member base is not a full name; no snapshot module name is substituted. Only unannotated, nongeneric, non-override supported public/member and internal functions; no automatic linking.

### JVM-01 — literal module-name hints and PublishedApi
2026-12-13: 27/27 isolated unit/regression tests passed in `/tmp/as-published` (four new tests, including token-level literal module-name parsing and PublishedApi). Verified local/remote blobs: `kotlin_module_name.py` `f442561e2711d52d696321d70d7b609654925fbf`, `kotlin_mangling.py` `b12496f2383d5f05c7753d7ee2cb4b8555150ad3`, `test_module_name.py` `2caebae56a2d518b52d780297ac2bd121d0dacdc`, `test_member_mangling.py` `f8d1db0fdfce53dd02f73d8f619a099877f13036`. A separate FIR 1.9 driver resolved the sole PublishedApi annotation and extracted real callable shapes. Five complete name/descriptor pairs matched independently compiled Kotlin 1.9.0 bytecode via javap: two internal methods with the fixture module `player_debug`, and three PublishedApi methods/functions without a module suffix. The token parser unit tests use a fixture lexer; production Gradle parser/source-scope wiring and complete graph are covered by new acceptance fixtures but have not been executed end-to-end here. K2 gate requires 14 scenarios; actual 2.2.20 acceptance pending. Static moduleName is only a candidate, not an evaluated Gradle setting. No Gradle execution or GitHub Actions.

### K2 acceptance on user JDK 17 (2026-12-13)
On `0ac6162d65297d510b01f42d91f355d4b6de1405`, preflight passed but all 14 scenarios stopped at helper compilation: `KtDiagnostic.getElement()` is unavailable on the base type in Kotlin 2.2.20. Fixed in `cb9425418186566c43f0c4176af0b11fe5ea68fc` by extracting the position only from `KtDiagnosticWithSource`; sourceless errors retain partial coverage without fabricated positions. Checked against JetBrains v2.2.20 source (`compiler/frontend.common/src/org/jetbrains/kotlin/diagnostics/KtDiagnostic.kt`). Existing partial-analysis acceptance now asserts diagnostic file and line. Recompilation and complete acceptance on the user's PC remain unverified; K2 is still preview.

### K2 baseline acceptance and shadowing regression (2026-12-13)
User-provided terminal report: `52ecddc62287b66f6838986720a06935d2a63631`, Kotlin 2.2.20, OpenJDK 17 on Linux, `python3 -m tests.jvm.k2_acceptance`: PASS; tests=14, failures=0, errors=0, skipped=0, expected_failures=0; elapsed 64.781 s. This is real full graph acceptance of that commit. Subsequent review identified a generic shadowing ambiguity: `class Box<T:Number>(val value:T) { fun <T:CharSequence> inferred(x:T)=value }` compiles to `(Ljava/lang/CharSequence;)Ljava/lang/Number;`, not a CharSequence return. Confirmed with locally compiled Kotlin 1.9.0 fixture and javap. Conservative scope merge suppresses differing same-name bounds; five class-scope unit tests passed on exact blobs `cef200795fffa5b8cc4b66b964a5d8f2092ad590` and `3a179249384d0b71c9bb0c399d7584090d923618`. Expanded existing real FIR/K2 fixture to assert absence for ambiguous shadowing and continued projection of equal-bound and concrete methods. Latest dev acceptance and full repository regression remain pending. No GitHub Actions.
