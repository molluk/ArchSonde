# Roadmap

No dates or compatibility claims until validated. Keep Russian counterpart in sync.

## Current status — 2026-12-16

**Working branch: `dev`.** Developer Preview; implementation is not acceptance. This summary and the queue below are authoritative. Entries after Development history record earlier checkpoints and may contain superseded OPEN/next statements. Keep Russian version in sync.

### Checkpoints and acceptance

| Area | Implemented / verified | Outstanding acceptance |
|---|---|---|
| Kotlin FIR/K2 | Pinned 2.2.20: user 25/25 at `d553600` (JDK 17, 178.896 s); K2→JAR 15/15 at `a9ad8d7` | Repeat gate after local transactions and nested Bundle; real classpath, AGP and mixed projects |
| I18N / startup | 10/10 at `6a9c512`; user created both XDG launchers and opened legacy Tk | Qt/KDE, Windows/macOS; launch Qt via shortcut |
| Qt Studio UX-R1–R4 | Single window, RAM graph, Gradle/Java/K2 merge, profiles, SQLite snapshots, Git tab; isolated checks | Full UI/integration suite; remaining operation migration and CLI parity |
| UX-R5 / screens | S01 XML, Navigation and S02 static candidates; screen selection, source navigation, CLI/MCP; projection 10/10, location/preview 6/6 | Real projects, visual acceptance, K2 repeat; runtime import and AndroidX collector preview; device acceptance and screenshots pending |

### Active queue (priority order)

| Stage | State | Next work / criterion |
|---|---|---|
| QA-01 | In progress | Strict Python gate implemented (8/8 isolated); run full suite, actual Qt/KDE smoke, K2 25+ with no skips; real Android project and coverage report; [pending acceptance IDs](testing.md#pending-environment-dependent-acceptance-16-december-2026) |
| UX-R5 / S02/S05 | In progress | Screen selection, branch isolation and source navigation implemented; visual acceptance, runtime extension and IDE integration; S03.1–S03.2 runtime import and Qt/CLI implemented; S03.3a AndroidX debug source-drop preview; S03.4 read-only imported observation MCP implemented; S03.3b explicit ADB transfer in Qt/CLI preview; S03.5 source-name candidate correlation (CLI/Qt/MCP) implemented; S03.5b explicit candidate navigation and pagination in Qt implemented; S04.1 local PNG attachment per runtime instance in RAM/Qt + metadata CLI implemented; device/GUI acceptance, build identity, S04.2 explicit screenshot set export/import and CLI metadata implemented; S04.3 metadata-only MCP for explicitly selected screenshot set implemented; S04.4a authorized whole-display capture attached to Activity (CLI/Qt) implemented; S04.4b single selected Fragment View SDK preview (identity checks passed, Android compilation/device pending); S04.4c ASF transfer, explicit local/ADB Qt import and CLI export/inspect implemented; S04.5a native runtime thumbnail tree, search and branch-state retention implemented; S04.5b native card/edge canvas with stable layout, bounded disclosure and tree selection sync implemented in preview; Android/device/GUI acceptance pending |
| E04 | In progress | Bundle: javac/FIR/K2 preview. Parcelable: nominal type/CREATOR in javac, core 7/7, javac probe 16/16; next serializer bodies, FIR/K2, ClassLoader, Messenger/AIDL |
| P03 | Planned | Changed file/module/dependency invalidation, selective rebuild with full fallback |
| UX-R6 / E09 / LOG-01 | Partial | Embedded ADB/scrcpy, log import/filtering, opt-in runtime evidence; static map is not a trace |
| UX-R7 / E07–E08 | Partial | CLI, 22 read-only MCP tools and 8 specialist skills plus entry point; integrated skills manager and client acceptance |
| UX-R8 | Planned | Agreed redesign, accessibility, stable semantic zoom and progressive disclosure, mouse control, usable project structure; Windows/macOS |
| FLOW-01 | Planned | Named business scenarios, stable versioned views, architecture lint / code coverage checks, revision diffs and scoped unused-flow candidates; see [design requirements](design-system.md#flow-01--ux-r8--semantic-architecture-views-planned) |
| UX-R3/P02/P05 | Partial | Profiles and SQLite catalog available; multi-project editing, Qt classpath, repo identity and project cards |
| UX-R4/GIT-H | Partial | File/branch history, renames, diff/blame, commit files, compatible snapshot comparison; Qt direct navigation, automated revision snapshots, unified diff |
| JVM-01 / B0–B2 / C1 | Partial | Gradle declarations/variants, classpath import, Java/Kotlin/JVM/DEX, JNI, mapping, comparison; real artifacts, exact links and provenance |
| E01–E03/E06 | Partial | Workspace, manifests, Intent and end-to-end relations; real mixed projects, effective variants and object flow |
| E05 / A03–A06 | Planned | HTTP contracts, impact, metrics, grouping and violations |
| P04 | Planned | Revision-scoped screenshots, logs, notes and agent research |
| R1–R3/A1 | Partial | HTTPS GitHub/GitLab tree and explicit clone; lazy blobs, SSH/partial cache, auth/CA/VPN, remote worker |
| P1/P2 / Mobile / languages | Planned / prototypes | Method/Network Playground, Android ADB companion, plugins and other semantic language adapters |

Rules: no automatic graph persistence; separate analysis and export. Each new workflow requires CLI/GUI parity and relevant skill updates. Keep static, candidate and runtime evidence distinct. Legacy Tk stays until migration. No Gradle/device/network execution without explicit permission. Git history is not rewritten.

QA-01 / S03.2: added opt-in Qt runtime smoke (depth 25, branch/all, invalid import, clear and architecture isolation) and bilingual actionable acceptance queue. Smoke not executed here; QA-01-A, UX-R1-M01, UX-R5-M01, S03.2-M01, S03.3-M01/M02, JVM-01-M01, AGENT-01-M01 and PLATFORM-01-M01 remain OPEN. No change to runtime capabilities or MCP catalog.

S03.4: explicit startup observation via `--runtime-snapshot`, read-only `list_runtime_screens`, canonical observation hash and CLI/Tk parity. No live collection or static/runtime correlation. Core isolated regression 8/8 PASS on exact blobs at `b840f60`; full MCP/CLI/Tk and agent acceptance OPEN (DNS); AGENT-01-M01 extended. Next: explicit authorized transfer workflow, source correlation and screenshots (S04).

S03.3b: explicit read of one debug observation through ADB, restricted name and package validation, bounded bytes/time, CLI and Qt RAM import. Isolated 6/6 regression PASS; real ADB, Qt and full integration OPEN (S03.3-M03). Next: correlate imported instances with source candidates without claiming build identity; S04 screenshots.

S03.5: query one imported instance against source class identities, return bounded candidates, project/module/path/line and separate hashes. Core isolated 5/5 PASS; full CLI/MCP/Qt and real-project acceptance OPEN (S03.5-M01). Next: candidate source navigation and S04 screenshot evidence; build correspondence remains separate.

S03.5b: explicit source candidate selection, next/first page and guarded navigation in the existing Source tab. Isolated page-context tests 4/4 PASS; Qt smoke expanded but not run (S03.5-M02 OPEN). Next: S04 screenshot evidence with explicit binding to imported instances; build identity remains separate.

S04.1: explicit local PNG per capture-local instance, bounded validation and stripped ancillary metadata, separate original/display hashes, Qt preview and replace/remove in RAM, CLI metadata. Isolated tests 5/5 PASS; Qt/CLI integration OPEN (S04-M01). Next: explicit portable screenshot manifest and metadata-only agent queries; later authorized capture and screen visualization; no automatic saving.

S04.2: versioned portable JSON set of sanitized PNGs tied to one observation hash; explicit Qt export/import, no overwrite, transactional RAM replacement, CLI pack/inspect. Isolated 10/10 combined PNG/set tests PASS; full CLI/Qt OPEN (S04-M02). Desktop installation/update instructions RU/EN with README links added. Next: S04.3 metadata-only MCP access, then authorized capture and visual screen tree.

S04.3: explicitly select validated screenshot set together with runtime observation at MCP startup. Metadata-only `list_runtime_screenshots`, exact instance filter shared with CLI inspect, frozen index without image bytes, Tk configuration parity. Isolated PNG/set/metadata tests 12/12 PASS; MCP/CLI/Tk and agent acceptance OPEN (S04-M03). Next: authorized screen capture S04.4 and visual screen tree S04.5.

S04.4a: one explicit authorized default display PNG via ADB, operator attachment to Activity only; separate unverified evidence, bounded capture, CLI new bundle and Qt RAM. 22/22 isolated tests PASS, device/CLI/Qt acceptance OPEN (S04-M04). Next: S04.4b authorized debug Fragment view evidence, then S04.5 visual tree. FLOW-01 and UX-R8 semantic zoom added from Habr / Service Visualizer research; no external engine or copied code.

S04.4b: SDK single explicit selected Fragment software View render preview; exact ID from the same traversal, schema v1 unchanged, no retained Android objects. JDK 10/10 existing + 8/8 new identity checks, Python import 2/2; Android adapter uncompiled, device OPEN (S04-M05). Next S04.4c dedicated transfer/provenance, then visual tree S04.5. User and agent setup/usage guides RU/EN published; actual client acceptance remains OPEN.

S04.4c: binary ASF v1 with one observation/Fragment/PNG, bounded validation and checksum; explicit local and authorized private-file ADB import, transactional Qt runtime replacement, optional observation and bundle export, CLI metadata, existing MCP evidence support. Isolated Python 10/10 PASS; JVM 2/2 input checks and Java-to-Python import PASS. Full CLI/Qt/MCP/device OPEN (S04-M06); next S04.5 visual tree with thumbnails and stable layout. No automatic capture or saving.

S04.5a: native runtime tree thumbnails (compact/96/160/240 px), resizable detail pane, exact-instance branch search, retained selection and expansion within the observation, no graph rebuild on thumbnail size changes; reset on new observation. Pure presentation tests 5/5 PASS, Qt acceptance S04-M07 OPEN. Next S04.5b visual card/edge canvas with stable layout and bounded progressive disclosure, then FLOW-01. No new CLI/MCP data contract.

S04.5b: native card canvas (thumbnail, exact instance, containment edges), stable per-observation layout, bounded 160-card projection with full selected ancestor path, mouse pan/zoom and selection/source sync. Isolated tree/layout tests 10/10 PASS; graphical S04-M08 OPEN. S04 implementation preview complete, acceptance remains open. Next FLOW-01a versioned named scenarios and lint; UX-R8 automatic semantic zoom, free branch movement and full redesign planned.

## Development history (historical checkpoints)

S03.1 — imported runtime observation contract: `archsonde.runtime.screen_snapshot` validates one capture (schema_version=1, capture_id, package, pid, captured_at_ms, instances). Each instance has id, kind (activity/fragment), class_name, parent_id; Activity roots have null parent, fragments require a known parent. IDs are capture-local, never class identities. Iterative breadth-first normalization and paged branch queries support up to 4096 instances and depth 128; reject duplicate IDs, dangling parents, cycles and extra fields. Stable ID ordering is not z-order. Evidence is imported_runtime_observation, complete=false; producer claims are not authenticated and absence is not proof. No device access, screenshot, lifecycle, back stack, source correlation, CLI, Qt or MCP yet. 7/7 isolated regression tests on Linux/Python 3.13.5 (25-level synthetic chain); full checkout unavailable (DNS), real Android acceptance OPEN. Next: bounded local import with CLI/Qt parity, then explicit debug-only producer and read-only agent queries.

QA-01: `python scripts/qa_gate.py --report /tmp/archsonde-qa.json` runs Python unittest discovery. PASS requires a nonempty, complete suite without failures, errors, skips, expected failures or unexpected successes. INCOMPLETE and FAIL exit 1; report write errors exit 2. Optional report path must be new (prefer outside the checkout); JSON contains test counts, duration, timestamp, platform, Python, Git HEAD and dirty flag (null when unavailable), not raw test output. PASS describes only the discovered Python suite, not K2, mobile JVM, Qt/KDE or real-project acceptance. 2026-12-16: 8/8 isolated gate regressions passed on Linux x86_64/Python 3.13.5; blobs `267ba29` / `6428ead` verified at `e622687`. Full checkout unavailable (DNS); QA-01 remains OPEN. Existing `scripts/check.py` unchanged.

### Earlier JVM-01 checkpoints (2026-12-13)

- [x] Pinned Kotlin K2 2.2.20 semantic acceptance: 14/14 on Linux/JDK 17 at `52ecddc62287b66f6838986720a06935d2a63631`.
- [x] Stable pinned adapter: 14/14 repeated acceptance after the shadowing fix at `dfc1eb37fdf243ccea647d817a8b3922403d08f5` (Linux/JDK 17, 63.757 s). Explicit selection and legacy identifiers retained.
- [ ] Exact JVM/DEX correspondence and project-specific compiler settings.
- [x] Initial separate K2-to-JVM/DEX candidate table in existing compare operation; real K2-to-JAR acceptance: 15/15 at `a9ad8d7781a022229dd76d6ad58f10016d41f30a` (74.045 s, Linux/JDK 17).

| Phase | Deliverable | Acceptance |
|---|---|---|
| 0 | Foundation | Portable CLI, graph contracts, safe local inventory, tests, bilingual docs |
| 1 | Java/Kotlin/Gradle | Mixed-language fixture; exact resolved module/class/method relations, source locations, unresolved targets explicit |
| 2 | Studio | Interactive large graph, filters, source links, diff; Linux/Windows/macOS smoke tests |
| 3 | Agent interface | Read-only MCP/CLI/skills, bounded evidence queries, permission gates |
| 4 | Git workspaces | Local and HTTPS/SSH clone, revision snapshots, refresh/diff, corporate GitLab/CA/VPN test |
| 5 | Android runtime | Debug-only Gradle/ASM SDK; API 24 & modern device tests, correlated spans, Logcat and OkHttp |
| 6 | UI inspector | scrcpy, UI tree, code links, focus/DPAD, screenshots and timeline; authorization checks |
| 7 | Diagnostics | Correlated network/logs/metrics, trace compare, ANR, test fixtures; bounded overhead |
| 8 | Mobile & extensions | Responsive browser, standalone Android ADB host + paired companion; iOS feasibility; plugin SDK |
| 9 | More languages | Python, JS/TS; then C/C++, Dart, C#, Go, Rust, Swift, PHP based on contributions |

Remote Git and scrcpy CLI adapters may be introduced earlier as independent vertical slices. Static support and runtime support are tracked separately. No GitHub Actions until maintainers enable them deliberately.

Foundation implementation: CLI inventory/neighbor query, explicit clone, ADB devices, external scrcpy, basic unit tests and initial skill. Platform and real-device validation pending.

Mobile ADB vertical slice started early: direct TCP/USB Android prototype and command validation smoke test. Build and hardware tests, pairing, streaming, screen mirroring and agent integration are pending. See [ADR](mobile-adb.md).

Phase 1 started: restricted literal Gradle declaration graph, provenance and five unit tests. Evaluated Gradle model and semantic Java/Kotlin analysis remain pending.

| Extension | Deliverable | Acceptance |
|---|---|---|
| B0 (started) | Binary declarations | DEX classes/methods and inheritance, APK/AAB inventory; synthetic tests; real artifact validation pending |
| B1 | Bytecode graph and JADX | Instruction offsets, multi-DEX resolution, mapping and decompiled views, no execution |
| B2 | Installed/split analysis | Authorized ADB package selection, accessible APK pulls, split aggregation, runtime/UI linkage |
| R1 | Remote API workspace | GitHub/self-managed GitLab immutable tree and lazy blobs, pagination and coverage, no clone |
| R2 | Generic remote Git | Explicit partial Git cache, filter capability, no implicit full fallback |
| R3 | Remote worker | Authenticated server-side analysis, no source transfer to client |

R1 started: HTTPS tree-only GitHub/GitLab adapter, pinned commit, explicit env token and incomplete-coverage status. Four mocked/local tests; live API and lazy blobs pending.

## New required tracks
- C1: compare CLI and synchronized dual graph.
- P1: typed Method Playground and isolated runners; P2: Network Playground mock/live with permissions.
- A1: authentication manager and private repo acceptance.
- UX1: shared design system, adaptive Studio/Mobile, accessibility.
- QA: living [test register](testing.md); acceptance criteria required.

C1 started: JSON and offline HTML identity comparison; source semantics, R8, edge diff and Studio pending.

I18N-01 started: shared EN/RU catalogs, CLI and Android import/fallback, local test runner. HTML localized; APK, Studio and UI acceptance remain OPEN.

JVM-01: first Java semantic adapter and bounded call hierarchy implemented; Kotlin, resolved Gradle/Android classpath, polymorphism, inheritance and Studio remain OPEN.

Studio started: interactive offline neighbor graph, search, details and navigation. Full desktop/web service, compare, zoom/pan, MCP and UI runtime remain OPEN.

WS-01/SESSION-01/TOOL-01 started: merged graphs, snapshot and CLI filters, tool discovery and explicit JDK. Cross-project resolution, GUI sessions, profile manager and version matrix OPEN.

Initial workspace-studio: checkboxes and view state export; GUI Save As/autosave, complete dependency resolution, layout and acceptance remain OPEN.

CLI-01 started: unified command registry, groups, help, suggestions and compatibility. Tab completion, installation and shell/OS matrix OPEN; future features register when implemented.

LOG-01 started: text log import, error list and symbol matching. Studio panels, additional formats, build verification, persistence and agent diagnostics are next.

LOG-01: offline error map and excerpts via logs studio; acceptance, GUI import, saved selection, search, agent tools and build verification remain open.

LOG-01: batch import, graph-hash-checked report reopening, error selection and search added. Next: full log, GUI import, build linkage, session persistence and agent tools.

AGENT-01: initial stdio MCP server for a selected graph and report, six read-only tools. Real clients, newer protocol versions, shared CLI traversal engine, snapshot switching and expanded permissions pending.

GUI-01 started: desktop operations panel generated from the shared command registry. Specialized Studio screens, mobile parity, task cancellation, session selection and acceptance remain pending. New commands require GUI action and regression coverage.

Cross-project calls: initial exact JVM matching and explicit class directories available; library version verification, Gradle classpath, Kotlin and structural graph merging remain pending.

JAR/AAR Java signature resolution and standalone JVM bytecode graph implemented. REA is a technical reference for native analyzers only, not an external engine. Next: source line mapping, DEX invokes, JNI, Kotlin and Gradle.

Initial DEX instruction call graph implemented; static links exposed in Studio and MCP contract. Next: debug_info source lines, control-flow graph, R8 mapping, native links and Kotlin analysis.

JVM and DEX call debug positions added. Next: separate R8/ProGuard mapping with artifact identity verification, preservation of obfuscated names and ambiguity, then Kotlin and JNI analysis.

JVM-01: initial Kotlin 1.9.0 semantic analysis added. Next: K2 Analysis API adapter, exact JVM identities and unified Java/Kotlin/Gradle with module/variant scopes and coverage diagnostics. Do not require projects to downgrade Kotlin.

Initial Java↔Kotlin candidate-call linking and inferred Gradle source-set hierarchy implemented. Next: K2 Analysis API, evaluated Gradle sourceSets/Android variants and classpath capture (with explicit trust), custom source roots, Kotlin log-symbol matching and runtime evidence.

LOG-01: Kotlin member stack matching now distinguishes adapter JVM identities from source-name candidates; ordinary top-level Kotlin file-class names are candidate-only. Multifile, synthetic and renamed functions need additional binary analysis. Live validation and build correspondence remain OPEN.

JVM-01: shared Kotlin distribution preflight and toolchains form option added; unsupported Kotlin versions are reported without executing them. K2 Standalone adapter and real 2.x fixtures remain OPEN.

JVM-01: literal external GAV artifact declarations added to Gradle graphs, Studio and MCP. Version catalogs, resolved dependencies and classpath capture remain OPEN; no Gradle execution.

JVM-01: default version catalog fixed library aliases and version references implemented; bundles, plugin aliases, rich versions, evaluated classpath and K2 remain OPEN.

JVM-01: snapshot-wide grouping of distinct requested artifact versions and navigation to script declarations implemented. Resolved dependency conflicts, selected versions and variant classpaths remain OPEN.

JVM-01: simple catalog bundles and plugin aliases implemented with provenance and apply mode. Evaluated plugin application, rich versions, custom source roots and variant classpaths remain OPEN.

JVM-01: literal additive custom Java/Kotlin roots in conventional modules implemented. Source root replacement, custom module mappings, evaluated variants and classpath remain OPEN.

JVM-01: explicit Android build types, dimensions, flavors and partial variant candidate graph implemented. Implicit defaults, evaluated AGP variants, manifest/resources and resolved variant classpaths remain OPEN.

JVM-01: variant-scoped static dependency requests implemented; actual configuration inheritance, target variant selection, transitive resolution and classpaths remain OPEN.

JVM-01: literal source-root replacement and ordered additions now modeled; dynamic/evaluated roots, source-set filtering of semantic analysis and resolved classpath remain OPEN.

JVM-01: local classpath manifest import and inspection implemented. Opt-in Gradle collection, artifact/component correspondence, actual compiler consumption and live Gradle acceptance remain OPEN.

JVM-01: explicit offline Gradle classpath export adapter implemented; real Gradle/AGP acceptance, component mapping and consumption by source analyzers remain OPEN.

JVM-01: external artifact identity export/import and candidate comparison within explicit Android variants implemented. Project component identities (including composite builds), full dependency-resolution graph, plain JVM configuration reconciliation, compiler consumption and real Gradle/AGP acceptance remain OPEN.

JVM-01: source adapter consumption of selected compile classpath manifests implemented for Java and Kotlin K1. Variant-aware source selection, Kotlin library module metadata, full resolution graph and real compiler/Gradle acceptance remain OPEN.

JVM-01: static variant-aware selection implemented for Java/Kotlin K1, including active root filtering and classpath identity checking. Evaluated AGP model, generated source selection, dynamic roots and real compiler acceptance remain OPEN.

JVM-01: component-level dependency resolution graph exporter implemented, with constraints and unresolved edges. Live Gradle/AGP acceptance, selected variant details, project identities, resolution reasons and artifact/structural graph reconciliation remain OPEN.

JVM-01: exact-coordinate classpath/component graph association implemented, optionally retaining static request links. External symbol attribution, same-revision proof and full integration acceptance remain OPEN.

JVM-01: exact external method attribution to selected JAR/AAR entries implemented using matching manifest and ordered archive hashes. Multiple source graphs, class directory attribution, inheritance lookup, complete compiler provenance and real integration acceptance remain OPEN.

JVM-01: experimental 1.9.0 FIR frontend bridge implemented and tested locally. Stable Kotlin 2.x semantic adapter, JVM identity mapping, Java/library integration and full acceptance remain OPEN. Do not mark stable K2 complete.

Native JNI name-based ELF export graph implemented. DEX native declarations, APK native artifact inventory, RegisterNatives, native source/call graph and runtime acceptance remain OPEN. Stable Kotlin 2.x adapter is blocked by the unavailable local distribution and remains OPEN; native work proceeds independently.

DEX native access flags and APK/AAB single-ABI JNI export analysis implemented. Dynamic registration, native call graphs, ARM/ELF32 fixtures and live Android integration remain OPEN.

JVM-01: pinned stable-compiler Kotlin 2.2.20 K2 adapter candidate and explicit preflight/CLI/desktop selection implemented. Preflight regression tests passed; helper compilation, actual K2 semantic acceptance, project language settings, JVM identities and Standalone Analysis API remain OPEN. No change to K1 default.

JVM-01: shared Kotlin helper record validation now requires explicit compiler coverage and rejects inconsistent call confidence or unsupported FIR JVM identities. Protocol tests passed; actual K2 semantic and full integration acceptance remain OPEN.

JVM-01: K2 helper compilation and analysis execution are separated with stage-specific diagnostics and an explicit JDK requirement. Runner regressions passed on real Java fixtures; opt-in K2 Java-source and Android variant acceptance cases added but not yet executed. Stable K2 remains OPEN.

JVM-01: FIR 1.9 and pinned K2 helpers now emit qualified source declaration names (`kotlin_symbol_name`, `kotlin_symbol_evidence`). These are not overload identities or JVM signatures; existing source IDs and evidence rules remain unchanged. Protocol tests passed, FIR API probe compiled on 1.9.0. Full semantic acceptance and exact JVM identity mapping remain OPEN.

JVM-01: FIR/K2 helpers now emit bounded compiler-rendered value parameter types (including vararg markers) and return types only for clean compiler coverage. Display metadata, not canonical identity; no JVM signature claims. Protocol tests 12/12 and two real FIR 1.9 helper fixtures passed. Receiver/context parameters, canonical JVM type mapping and real K2 acceptance remain OPEN.

JVM-01: FIR/K2 clean callable metadata now distinguishes extension receiver, ordered context types (legacy receivers vs K2 parameters) and suspend flag, separately from value parameters and return type. Old records retain unknown shape. Protocol 15/15 and two real FIR 1.9 helper scenarios passed. Context syntax and real K2 acceptance, explicit language feature settings, canonical JVM mapping and binary correspondence remain OPEN.

JVM-01: conservative builtin Kotlin type mapper projects clean FIR callable metadata to `jvm_signature_candidate`, separate from exact JVM identity fields. Primitive/boxed types, arrays, known collections, extension, suspend and Unit covered. 22/22 local tests and 8/8 actual FIR-to-bytecode descriptor comparisons passed on 1.9.0. No automatic linking, no owner/name claims. Context parameters, custom/value classes, generic type parameters, compiler name mapping and real K2 acceptance remain OPEN.

JVM-01: FIR source class IDs and class shape are now recorded on clean analysis; a complete-declaration pass indexes unique nongeneric ordinary classes, including nested/inner classes, interfaces and objects. Signature candidates use their JVM reference descriptors, without assuming method owner/name. Value classes, expect declarations, generic classes, ambiguous IDs, unsupported names and unknown external classes are excluded. 25/25 isolated tests and 3/3 actual FIR-to-bytecode comparisons passed on 1.9.0. Generic erasure, external symbols and K2 acceptance remain OPEN.

JVM-01: limited generic erasure is implemented for unique parameterized source classes with known arity and function-local single supported reference upper bounds. Supports unbounded `T`, `T : Number`, `T : CharSequence`, arrays of bounded type parameters and generic source-class star projections. Class-level parameter scope, generic inner classes, unsupported/multiple/recursive/reified bounds and primitive/Unit bounds are not projected when needed. Candidate signatures only, with distinct `fir_generic_erasure_projection` evidence. Seven new isolated tests and eight actual FIR-to-bytecode comparisons passed on 1.9.0. Full class scope and K2 acceptance remain OPEN. Next: class parameter scope and symbol-based bounds, then value classes, name mangling and JVM owner mapping.

JVM-01: direct methods of generic classes now use explicit class bounds with method-local shadowing, retaining separate class/inherited/local metadata. Legacy incomplete scope and nested classes under generic owners remain excluded. Four isolated tests and six actual FIR-probe-to-bytecode comparisons passed on Kotlin 1.9.0; full shipped graph and K2 acceptance OPEN. Multiple/recursive bounds, captured outer parameters, value classes, name mangling and JVM identity matching remain open.

JVM-01 — K2 acceptance: local developer gate `python3 -m tests.jvm.k2_acceptance /path/to/kotlinc` rejects skipped/incomplete acceptance. Four gate unit tests passed. Promotion of the pinned adapter requires an actual Kotlin 2.2.20 acceptance report, fixes for observed defects and regression checks. Status PREVIEW; no automatic JVM links or support claims for other K2 releases.

JVM-01: representative generic bounds are selected via FIR class kinds (class over interfaces, first interface otherwise); single type-variable chains follow compiler symbol identity with cycle/depth guards. Recursive known reference bounds erase their outer generic type without recursively expanding arguments. 7/7 isolated tests and 9/9 FIR-probe-to-bytecode comparisons passed. Unknown types, ambiguous or unsupported bounds, primitive/value-class bounds and reified variables remain conservative; complete original bound lists and captured nested scopes are not yet modeled. K2 gate expanded to nine scenarios; runtime acceptance OPEN. Next: value-class representation and name mangling.

JVM-01: clean FIR now records the primary-constructor underlying type of supported nongeneric single-field value classes. Candidate projection handles direct unboxing, nullable wrapper selection and boxed array/collection positions, using separate `fir_value_class_projection` evidence. 12 isolated unit/regression tests and 12 FIR-probe-to-bytecode comparisons passed on 1.9.0. Full graph and K2 acceptance OPEN; K2 gate increased to ten scenarios. Generic and chained value representations, members of value classes, precise JVM name mangling and method owner mapping remain OPEN. No automatic identity links.

JVM-01: initial modern JVM name mangling projection for public unannotated nongeneric top-level functions accepting known value classes; nullable, nested class IDs, extension receiver, suspend continuation and ordinary placeholders verified. Separate `jvm_name_candidate` / `fir_top_level_value_mangling` evidence, never an exact identity. 15/15 isolated tests and 7/7 real FIR-probe-to-bytecode name/descriptor pairs passed. K2 gate expanded to 11 scenarios, full graph and K2 runtime acceptance OPEN. Next: JVM owner mapping and explicit JvmName metadata, then member mangling, value-class impl receivers, internal/default/bridge cases and artifact correlation.

JVM-01: declared JVM owner candidates now cover simple FileKt names, literal file JvmName, unannotated ordinary/nested class and companion methods; top-level literal JvmName overrides name mangling. Distinct candidate evidence, no exact JVM links. Owner index rejects collisions among indexed declarations. 19/19 isolated tests and six FIR-probe-to-bytecode owner matches passed; full graph and K2 acceptance OPEN (12 scenarios). Remaining: class-member mangling, internal module suffix, constant expression JvmName, multifile facade/part and JvmStatic bridges, complex generic names and value-class impl receivers.

JVM-01: modern member mangling includes the value-class return type; public class, nested/companion/object and interface methods can receive name candidates. Internal top-level names are supported; internal member base is stored separately (`jvm_name_base_candidate`, `fir_internal_member_base`, `kotlin_module_suffix_required`) pending the actual compilation module name. 23/23 isolated tests, 13 complete and three partial name/descriptor comparisons passed on Kotlin 1.9.0. Full graph/K2 acceptance OPEN (13 scenarios). Next: provenance of module name for internal suffix, PublishedApi, generic mangling, value-class impl receivers and JVM/DEX correlation. No new user-facing command; existing analysis produces the metadata.

JVM-01: sole resolved kotlin.PublishedApi on supported internal functions suppresses module suffix, retaining value-class mangling. Explicit simple ASCII moduleName literals in the selected module's top-level kotlin.compilerOptions block (assignment or set) now provide provenance for internal JVM-name candidates; no fallback to project path or snapshot module name. `kotlin_module_suffix_verified=false` until actual compiler evidence is available. Dynamic/task-specific module names and additional annotations remain unsupported. 27/27 isolated tests and 5/5 real FIR-probe-to-bytecode pairs passed; full graph/K2 acceptance OPEN (14 scenarios). No new UI actions; existing scoped Kotlin analysis emits metadata. Next: artifact-confirmed module names, generic mangling, value-class impl receivers and JVM/DEX correlation.

JVM-01: actual user acceptance of the pinned K2 baseline passed all 14 scenarios in 64.781 s, with no failures, errors, skips or expected failures. A separate review found conflicting class/method type-variable names in debug rendering; conservative projection now excludes ambiguous occurrences while preserving equal bounds and unaffected concrete signatures. Five class-scope tests passed against identical local/remote blobs; a Kotlin 1.9.0 javap fixture confirmed the differing descriptors. Expanded existing K2/FIR graph fixture; repeat acceptance pending. This supersedes earlier historical K2 acceptance OPEN entries for the accepted baseline.

JVM-01: stable pinned K2 2.2.20 accepted on Linux/JDK 17 at `dfc1eb37fdf243ccea647d817a8b3922403d08f5`; no general Kotlin 2.x support or default frontend change. Toolchain inventory exposes `adapter_maturity=stable_pinned` and `acceptance_baseline`; legacy status/CLI/graph IDs remain. The existing compare operation adds a separate `kotlin_binary_candidates` report for complete candidate owner/name/descriptor tuples from clean K2 graphs against JVM/DEX declarations, excluding synthetic/bridge methods and reporting ambiguity. No exact identity upgrade or call links. Seven isolated correlation/compare/HTML tests passed; real binary/K2 end-to-end correlation remains OPEN. Next: ordinary unannotated names, real artifact fixtures, provenance and mapping-aware evidence.

JVM-01: ordinary public unannotated nongeneric method names are now projected when the existing ABI checks determine that no mangling is needed (`fir_ordinary_public_name`), including simple overloads and top-level value-class return-only/array-only cases. Candidate comparison accepts this distinct evidence; no exact identity upgrade. 18 isolated regression tests passed; six projected tuples matched independently compiled Kotlin 1.9.0 JAR declarations via javap. New real K2 source-to-JAR comparison scenario added to the gate (15 scenarios); execution pending. Next: run the new gate, then expand candidate coverage accounting and artifact provenance before adding source-to-bytecode edges.

JVM-01: candidate comparison now reports method-level coverage (projected, matched, ambiguous, unmatched, unprojected and exclusion reasons) independently of unique identity-group counts. Input graph SHA-256 and aggregate hashes of indexed Kotlin files and read DEX entries plus recorded JVM artifact SHA-256 identify compared snapshots, not an attested build. HTML and JSON share the new data. 21/21 isolated regressions passed. Extended existing real K2-to-JAR test with coverage and artifact digest assertions; repeat execution pending. Next: complete Android archive fingerprint and independently supplied build provenance, mapping-aware matching, then separate candidate source-to-bytecode edges.

JVM-01: complete Android APK/AAB/DEX artifact fingerprint implemented. ZIP parsing uses the same bounded private temporary snapshot whose bytes are hashed; standalone DEX is hashed from the parsed byte buffer. JNI integration checks that the DEX graph's digest matches the initial package digest before native analysis. Existing comparison exposes artifact and per-DEX hashes independently, without a new CLI/GUI action. 30 isolated tests passed (9 snapshot/Android parser and 21 existing correlation/mangling regressions). Synthetic DEX in real ZIP containers tested; real D8-produced DEX and JNI integration regression still pending. Next: build provenance based on independently supplied source/artifact evidence, then mapping-aware matching and candidate source-to-bytecode edges.

JVM-01: explicit external build-evidence JSON consistency layer integrated into comparison and shared CLI/desktop form. Checks source graph and artifact hashes, Gradle module/variant and optional classpath fingerprint. Reports consistent_claim/conflict/insufficient without upgrading any identity or asserting build verification. Five new unit tests and 21 existing isolated regressions passed. Build producer integration, authenticated attestation, actual D8 fixture and GUI/whole-repository regression remain open. Next: independently captured Gradle build evidence and mapping-aware candidate correlation.

JVM-01: first automatic post-build capture from AGP v3 output-metadata.json, standard module build/outputs/apk, one unfiltered SINGLE APK. Validates selected module/variant and current indexed Kotlin paths/hashes, fingerprints the APK snapshot and emits existing build-evidence JSON through shared CLI/GUI registry. 5 new isolated capture tests + 15 previous comparison/evidence regressions passed. Static Gradle selection/CLI integration and desktop parity tests added, not executed in isolated environment. Actual build-time producer, split/AAB/custom outputs and authenticated attestation remain open.

JVM-01: optional pre/post-build observation window implemented through prepare-build-evidence and capture-build-evidence --baseline (both CLI/desktop). Same scoped graph and selected Kotlin/Java bytes required at both endpoints; all existing APK digests in the selected output directory are rejected at final capture. Four new window tests and 20 prior isolated regressions passed; additional static Gradle/CLI and desktop integration tests added but not run. This is not a Gradle task/compile-time observer or attestation; reproducible identical output is rejected. Next: trusted opt-in Gradle build-time observation and mapping-aware correlation.

JVM-01: opt-in observed Gradle assemble workflow implemented (observe-build CLI/desktop), requires explicit trust, successful reported Kotlin compile and package task work, unchanged selected sources and new APK bytes. Claim includes optional Gradle observation with task identities and baseline digest; no trust elevation. 28 isolated regression tests passed, including four new mocked observer scenarios. Optional real Gradle callback fixture and desktop roundtrip added, not yet executed. Next: run Gradle/AGP and K2 regression gates, then mapping-aware K2/DEX candidate correlation.

JVM-01: initial mapping-aware K2 correlation implemented via existing mapping and compare operations. Kotlin mangled names with hyphens are accepted by the mapping parser; explicit supported original tuples are indexed separately from residual tuples, including mapped parameter/return classes. Mapped mode never falls back to residual names, even when no alias is available. Unsupported R8 metadata suppresses method matching; no full Retrace or residual signature support. 32/32 isolated tests passed including 8 new mapping scenarios and a shipped DEX reader integration with synthetic DEX bytes. Next: scoped support for R8 synthesized/residual-signature metadata, real R8 fixture acceptance, then source-to-bytecode candidate edges. Existing Gradle/K2/desktop integration gates remain pending where not previously executed.

Developer Preview checkpoint: prioritize hands-on usability alongside JVM-01. Demo and single-step real project exploration are now exposed in the shared CLI/desktop registry; run local acceptance on developer projects before claiming preview readiness. Continue residual-signature/inlining and candidate edges separately.

### Developer Preview — Studio UX-01

- [x] Top-down structure and call trees.
- [x] Bounded force-directed network with kind colors and directed edges.
- [x] Layout switching, depth, zoom, pan, fit and keyboard navigation.
- [ ] Global project map with module/package grouping and collapsible groups.
- [ ] Node/edge filters, minimap, saved layout state.
- [ ] Source ↔ Bytecode visual candidate links, coverage and provenance.
- [ ] Acceptance on large real Android projects and interaction performance.
Graphify is a UX reference (interactive network and color groups), not an external analysis engine. Continue JVM-01 independently. Current network is a bounded focused neighborhood, not community detection; limits 80/240. Four new browser tests passed.

### Studio UX-02

- [x] Pointer-centered wheel zoom; right/middle-button pan.
- [x] Node and visible branch dragging with updated edges.
- [x] Hover contents and related-edge highlighting.
- [x] Rotatable orthographic SVG projection of spatial network.
- [x] Muted secondary edges and approximate collision-aware labels.
- [ ] Global map with module/package aggregation, community colors and expansion.
- [ ] Saved positions, advanced filters, minimap and accelerated large-scene rendering.
Next priority: global overview rather than increasing local neighborhood limits. Spatial mode is not WebGL; positions reset on focus/layout/depth changes.

### Studio UX-03

- [x] Separate spatial structure/call tree and multi-level 3D network.
- [x] Multiple rings for dense levels, staggered heights, depth-aware node sizes.
- [x] Branch-only control from network views.
- [ ] Global module/package aggregation and expandable groups.
- [ ] Persistent positions, WebGL and full real-project regression.

Levels follow existing traversal edges. Local limits 80/240 remain. A synthetic 101-node graph displayed 79 files in five rings with minimum world spacing 90.3 layout units. Next: global aggregation rather than increasing local limits.

### Studio UX-04 — global project map
- Added an offline 3D overview partitioned by workspace project, known module (containment or module ID) and source directory, not inferred semantic packages. Click a group to drill down; Up / Whole map navigate back. Large groups are paged (80 visible nodes per scene). Directed aggregate edges count original edges only; intra-group edges are counted separately; at most 240 aggregate pairs are rendered, with the total displayed. Original selection, analysis and graph facts are unchanged. Browser acceptance and real-project performance remain open.

### Studio UX-05 — in-place expansion
- Optional Expand on map mode keeps cluster anchors and surrounding nodes in one scene; click again or Collapse all to close branches. Shift-drag moves visible descendants. Camera and existing world positions are preserved during in-place changes within a scope. Only disjoint leaf groups represent original nodes when aggregating edges; dotted guides are visual grouping only. Expansion is atomic within the 80-node budget; separate drill-down remains available. Positions are not persisted across reloads. Browser acceptance remains open.

### Studio UX-06 — saved layout state
- Explicit local save and automatic restore on reopening the same graph with the same project filter; manual restore and forget; portable JSON export/import. Versioned state includes selected node, layout mode, depth, relation, camera, visible coordinates, overview scope and expanded groups. Exact graph/language fingerprint and frontier validation reject stale or malformed state before changing the scene. Browser storage may be unavailable for file URLs; use JSON then. Closed branches and other scenes are not included. Browser acceptance remains open.

### Studio UX-07 — experimental hybrid WebGL renderer
- Optional WebGL rasterization of projected nodes, directed edges and grouping guides in spatial modes. SVG still provides labels, hit targets, keyboard navigation and automatic fallback. The shared layout, camera, graph facts and saved state remain unchanged. Bounded framebuffer resolution; no external dependencies. This is a hybrid first step, not a GPU layout engine; 80-node/240-edge limits remain until real-browser and hardware performance acceptance. Hardware acceleration and full browser acceptance are open.

### Studio UX-07 — bounded dense scenes and motion optimization
- Spatial modes offer explicit 80/320 node budgets (up to 240/960 dependency edges), independent of GPU availability. Overview keeps its original 80-item partition size but allows more simultaneous expansions; changing the budget resets overview scope. State v1 accepts the optional budget field, defaulting old files to 80. Rotation and node drag update existing SVG shapes rather than recreating them; labels and depth order are recomputed at release. WebGL reuses typed vertex storage and culls offscreen geometry. CPU frame preparation time and recent motion frame cadence (not GPU execution time or monitor refresh rate) are reported. Hardware benchmarks and browser acceptance remain open.

### Studio UX-08 — workspace and scene minimap
- Independent node/details/relation panel toggles, map focus mode with Escape exit and a browser fullscreen request with focus fallback. Camera and graph selection are not reset. The minimap displays the current projected scene (not the entire hidden project), its viewport and selected node; click/drag and arrow keys pan without changing scale. The minimap is optional and disabled in legacy neighbor mode. Workspace flags are session-only. Browser acceptance remains open.

### Studio 2.0 — A01 dependency filter and shortest path
- Filter displayed edges by exact exported kind and optionally declared/resolved evidence; applies to traversal, visible relations, previews and aggregated edges without changing group membership. Select endpoints from current focus and compute directed unweighted BFS over all visible exported nodes, independent of scene budget. Results retain original edge evidence and location; visible path edges are green unless log errors take precedence. No-path is scoped to the exported graph and filters, not proof of absence in source/runtime. Filter and path are session-only; layout saves under active filters are keyed separately and require the same filter before restore. Browser acceptance remains open.

### Studio 2.0 — A02 cyclic dependencies
- Iterative Kosaraju SCC over the visible exported graph and active dependency filters, including singleton self-loops. Reports distinct cyclic groups, internal original edges, evidence counts and navigable member pages. Selected group highlights nodes and internal edges in SVG/WebGL; overview highlights aggregated groups containing members without inferring new cycles. No recursion; linear traversal plus result sorting. A component is not an ordered cycle or proof of runtime recursion. Filters and project visibility invalidate results. Browser acceptance remains open.

### Ecosystem E01 and agent access
- Workspace manifests now support optional typed `interactions` (exact namespaced endpoints, user_declared evidence) for Intent, deep link, ContentProvider, service, broadcast, HTTP and IPC. Build dependencies remain separate; hiding projects does not create shortcut edges. `audit_call_chain` MCP traverses complete reachable static snapshot scope with paginated nodes, edges and review signals. Skill documents coverage, safe source review and current limits. Next: automatic Android manifest/Intent/contract extraction, ambiguity handling, transport evidence, MCP parity for paths/SCC/impact and source-assisted review. Live client and actual private projects remain unverified.

- E01 follow-up: `graph audit` uses the same snapshot query as MCP, with desktop command form generated from the shared CLI registry. Iterative SCC marks reachable cyclic internal edges in issue pages; static cycles remain review signals. CLI/MCP pagination is identical.

- E01 verification: seven isolated Python tests of the copied audit traversal/SCC routines passed (45-node cross-app chain, reverse traversal, scope, invalid start, self-loop, 50,000-node DAG/ring, distinct SCC). Full repository CLI/MCP/desktop/workspace regressions are added but not executed in this environment.

### E02 — source manifest contracts and explicit package requests (initial E03)
- Existing Gradle graph analysis adds unmerged manifests, distinct component/filter/data declarations, package queries, literal namespace/base applicationId and lexical candidates for getLaunchIntentForPackage, getLeanbackLaunchIntentForPackage, setPackage, setClassName and ComponentName. Preserve placeholders and source-set separation; no effective variant/installed identity, no confirmed invocation or matching yet. Next: exact package/explicit component candidate linking across Workspace snapshots with ambiguity and variant guards; then constants/Intent flow. Bounded UTF-8 local reads, DTD rejection, no build. Synthetic tests added, repository acceptance OPEN.

- E02 input hardening: source scans only when a manifest is indexed; shared read budget counts rejected reads too. Gradle base identity carries declaration path and line. No new command; existing Gradle analysis exposes the data.

### E03 — explicit package candidates across workspace
- Opt-in `--link-android` on Workspace view/studio; exact unique base applicationId in main source manifest, explicit class or launcher filter candidate, access/ambiguity statuses. `graph android-requests` and MCP `list_android_requests` share paginated results; Studio shows/searches statuses. No effective variant, permission or runtime proof; file-level lexical requests do not establish enclosing method or lifecycle links. Skill updated in same change. Repository acceptance OPEN.

- E03 isolated linker verification: seven tests passed; full integration remains OPEN. Agent skill parity added to contribution requirements. Next: method-level attribution with source spans, manifest component-to-class candidates and lifecycle entry points, then literal Intent actions/URI matching and constant flow.

### E06 — sender and direct activity lifecycle candidates
- Opt-in Android workspace links now bridge a unique same-file/line qualified semantic API call to its literal request, and a main manifest activity/alias to a unique JVM/FIR class and direct supported lifecycle signatures. Statuses exposed in Studio, existing CLI/MCP request queries and graph summary. Calls-and-interactions audit traverses the bridges; strict calls-only excludes them. No source revision, override, argument-flow or runtime proof. Skill updated; integration acceptance open.

### E03/E06 follow-up — Intent field inventory
- Literal action/category, extra read/write/remove keys and URI schemes with no extra values or URI payload. Unique same-line qualified semantic API attribution; putExtra type from known overload descriptor. CLI/MCP/Studio metadata and skill updated. No object flow, delivery, requiredness or cross-app key mismatch inference. Next: conservative constant propagation, scoped Intent instance flow and route-level contract review.

### UX-R — Studio redesign (planned, user approval before implementation)
- Replace accumulated technical controls with a coherent professional workspace: left project/navigation tree, graph-first center, contextual inspector, searchable commands, compact status and progressive disclosure. Review existing user workflows and real screenshots first. Prepare alternative mockups with consistent typography, spacing, accessible contrast, restrained colors, keyboard/mouse behavior and desktop scaling. User approves concept before implementation. Preserve existing analysis/CLI/MCP functionality and saved layout compatibility; test real UI at small and ultrawide resolutions. No cosmetic-only reskin or gratuitous cards/gradients.

- Qualified source constants: bounded index of literal top-level Kotlin const val/direct object const and public Java static final String, exact qualified names and explicit imports in one conventional module/source set. Preserve declaration location in Studio/CLI/MCP. Disable constant inference on partial source reads. No compiler binding, wildcard, cross-module/variant, companion or expression evaluation. Ten isolated index tests passed; repository regression open. Next: scoped Intent instance flow.

### E03/E06 — straight-line Intent dispatch inventory
- Consecutive local Intent origin/mutations/startActivity candidates; ordered atomic links to request and field nodes; symbolic flag metadata; same-method JVM/FIR dispatch attribution, CLI/MCP/Studio and skill. No runtime or general CFG/alias proof. Unknown operations invalidate a sequence, no payload values. Next: scoped receiver-side read/write compatibility, constant/flow coverage and real-project acceptance. UX-R remains planned and requires user approval.

### E03/E06 — route-scoped Extras review
- On-demand `graph android-contract-review` / MCP `review_android_dispatch` for one dispatch. Ordered last write/removal, unique receiver component and direct lifecycle entries, bounded same-project method reachability and type review signals with exact source-node IDs. No runtime proof, mandatory-key inference or receiver object binding. CLI/desktop and skill parity; dedicated Studio review panel pending. 12 isolated core tests passed, integration acceptance open. Next: expand supported flow and receiver provenance, add Studio review navigation and test real applications.

### E04 — ContentProvider authority candidates
- First phase: direct ContentResolver URI arguments, exact literal authority matches (including semicolon-separated declarations), unique qualified API/parse in the same method, candidate cross-project edges and CLI/MCP/Studio metadata. No request payload or URI path in new nodes, no effective manifest, URI grants, permission, provider handler or runtime proof. References: Android Content provider basics and ContentResolver API. Service/IPC and dynamic URI flow remain planned. Skill parity maintained; acceptance open.

- E07/E08: split architecture-analysis into a task router and six independent specialist skills; retain scoped references and a machine-readable catalog of existing MCP tools. Load only relevant skills; no host auto-installation. Add catalog/registry acceptance tests.

- E04: operation-specific provider handler candidates for direct main Java/Kotlin class declarations. Known ContentProvider signatures, separate overload candidates, atomic budget and ambiguity handling; optional Workspace, existing provider CLI/MCP filter and Studio metadata. Inherited methods, file delegation, override/dispatch and real application acceptance remain open. Android specialist skill updated.

- E04 started Service: shared straight-line Intent flow records startService/startForegroundService/stopService. Explicit cross-project setClassName-to-main Service and direct onCreate/onStartCommand or conditional onDestroy candidates. Filters on existing CLI/MCP dispatch query, Studio metadata and owning Android skill updated; Activity Extras review excludes Service operations. No bound service, inherited callbacks, actual permissions or lifecycle proof. 12 isolated handler tests passed; full flow/integration acceptance open. Next: bindService and ServiceConnection, then Binder/AIDL.

### GIT-H — repository history and architecture over time
- GIT-H01: bounded local path history at a selected revision, simplified topological ancestry lanes, full SHA, author name, author/commit timestamps, subject/body, current refs, explicit truncated/shallow state. CLI, desktop/offline Studio, saved snapshot MCP, new git-history skill. No email field or source patches exported. No network or working-tree changes. Eight real temporary-repository tests passed; full integration open.
- GIT-H02: file context action in Studio, branch selector/all-refs view, rename following and search.
- GIT-H03: commit details, per-file diff, changed lines and blame, compare selected revisions without checkout.
- GIT-H04: compare semantic graphs at commits, architectural evolution, impact and candidate regression origins; preserve revision evidence. Include integrated history UI in UX-R concept.

- GIT-H02 partial: pinned local branch tips (max 128), single-ref first-parent rename trail (50% similarity; not a complete rename DAG), historical paths, offline search preserving lanes, CLI/desktop/MCP and git-history skill. 14 real temporary-repository tests passed; full checkout acceptance and file-node context action remain open. Next: diff/blame and context navigation.

- GIT-H03 partial: local pinned two-revision regular-file diff, explicit old/new paths, metadata-only default JSON, optional unified HTML/text, line ranges and counts, binary metadata, CLI/desktop/Studio and metadata-only MCP `list_file_diff_hunks`. git-history and change-impact skills updated. 12 real temporary-repository tests passed; whole-commit inventory, direct history-row action, side-by-side diff, blame, and full integration acceptance remain open. Next: blame and commit/file navigation, then return to E04 IPC.

- GIT-H03 partial: Git Blame pinned revision, grouped line ranges, SHA, author/date/subject, original path and line, explicit shallow/boundary metadata; optional local source HTML, metadata-only JSON default and MCP `list_file_blame_ranges`. CLI/desktop/Studio and git-history/change-impact skill parity. 12 real temporary-repository tests passed; full integration, history-row and source-node navigation, whole-commit file inventory and side-by-side diff open. Next: commit file inventory and navigation, then resume E04 IPC.

- GIT-H03 partial: commit changed-file inventory using exact direct parent (explicit for merges), root and empty commits, old/new paths, modes, object IDs, bounded rename candidates and exact diff inputs. CLI/desktop/offline Studio/MCP and git-history skill. 10 isolated real-Git tests passed; one-click history/diff navigation, root diff, side-by-side and full integration acceptance open. Next: semantic revision comparison and return to E04 IPC.

- GIT-H03 desktop navigation: dedicated Git history workspace, selected history commit → direct parent selection → changed files → unified diff, asynchronous local Git reads and exact old/new paths. Existing CLI/MCP and standalone history graph retained; git-history skill updated. Five isolated navigation tests passed, including a real Tk window under Xvfb. Direct actions from the HTML graph and architecture nodes, root diff, side-by-side/blame navigation and full checkout acceptance open. Next: architecture revision comparison and E04 IPC.

- GIT-H04 initial layer: pinned local refs and explicit compatible saved graphs, direct semantic node and edge delta, duplicate/unknown coverage, call multiplicity, exact input hashes, CLI/desktop/offline Studio and MCP change-impact skill parity. Snapshot provenance remains unverified. Automated revision extraction, unified graph support, transitive path comparison and interactive overlay open. Acceptance OPEN; next: E04 bound Service/ServiceConnection and Binder/AIDL, then continue Git history and UX-R.

- GIT-H04 verification: 8 isolated core tests and HTML smoke check passed; exact blobs and limits recorded in testing.md. Full acceptance remains OPEN.

- E04 bound Service initial route: classic three-argument bindService with literal/symbolic flags and simple connection expression, direct or simple result assignment, exact JVM overload/FIR qualified candidate; existing workspace route guards and onBind / conditional onCreate candidates, CLI/MCP/Studio and Android skill. Connection expression is lexical, not instance identity. unbindService, client callbacks, Binder/AIDL and effective runtime/permission validation remain open.

- E04 binding verification: 14 isolated Service tests and five helper smoke cases passed; exact blobs and harness limitations recorded in testing.md. Next: inventory unbindService and correlate a conservative ServiceConnection instance and callback signatures, then Binder/AIDL.

- E04 release inventory: standalone classic unbindService with exact JVM/FIR sender candidate, adjacent matching lexical expressions linked only under unique same-method attribution; binding_status filter in CLI/Desktop/MCP, Studio and agent guidance. Cross-method typed object identity and client callback mapping remain open.

- E04 Java connection first layer: compiler-clean final concrete source ServiceConnection argument, typed call-site evidence and final declaration slot; direct callback candidates, CLI/Desktop/MCP filter and Studio inspection. Kotlin FIR typed arguments, anonymous/interface-typed connections, stable cross-method identity and Binder/AIDL remain open.

- E04 Kotlin FIR/K2 typed connection protocol and shared workspace callback candidate layer added. Concrete final named source class directly implementing ServiceConnection, resolved ClassIds, direct override symbols, same call offset. Kotlin slots, anonymous classes and cross-method identity remain open; pinned K2 compiler acceptance tracked separately.

- E04 anonymous initializer candidates: Java final local/current-class field and FIR final nonlocal val with direct object initializer; source-position class and direct callbacks, no generated JVM identity. Inline arguments, local Kotlin objects, aliases and runtime identity remain open.

- E04 cross-method field release first layer: Java/FIR immutable current-class field + same this receiver, unique observed bind/unbind in different methods; additive CLI/Desktop/MCP filter and Studio evidence. Runtime lifetime and inherited/alias contexts remain open. Binder/IBinder next.

- E04 server Binder return first layer (Java): exact onBind override and direct new/final field new/null return; workspace return candidate edge and CLI/Desktop/MCP filter, Studio and agent guidance. Kotlin return analysis, client-side cast and transaction correlation, Messenger and AIDL remain open.

- E04 FIR/K2 server Binder returns: exact direct Service override evidence, direct return/new/val/null, common binder_status filter and explicit projected source ClassId provenance; K2 gate extended, acceptance OPEN. Next: client-side Binder access and transaction candidates.

- E04 Java client Binder use first layer: attributed unmodified callback parameter, seven IBinder methods, explicit direct/final-local cast and client call site candidates; separate CLI/Desktop/MCP filter and Studio evidence. Kotlin client usage and actual transact handler correlation remain open.

- E04 client FIR/K2 Binder first layer: direct IBinder API, explicit as/local val cast, existing filters and ClassId edge provenance; K2 acceptance OPEN. Next: transaction code/handler candidates and Messenger.

- E04 Java transaction-code first layer: exact direct IBinder.transact code and returned Binder direct onTransact switch case candidates; CLI/Desktop/MCP filter, Studio case nodes and agent evidence. Kotlin transaction codes/when, server method-body correlation, Messenger and AIDL remain open.

- E04 FIR/K2 and mixed-language transaction-code first layer: literal/source const val and direct when labels, existing transaction filters, independently verified client/server provenance; K2 acceptance OPEN. Next: conservative Parcel write/read and interface-token evidence.

- E04 Java Parcel request shapes: bounded token/int/string sequences, explicit empty vs unknown, per-transaction match/mismatch/partial evidence, CLI/Desktop/MCP filter and Studio/skills. Kotlin Parcel, real reply buffers, richer type/flow analysis, Messenger and AIDL remain open.

- E04 Kotlin/FIR and mixed Parcel request-shape first layer: token/int/string and explicit empty, exact receiver and bounded block, existing CLI/Desktop/MCP/Studio filter and skills; K2 acceptance OPEN. Next: reply Parcel and extended primitive/array serialization.

- E04 Java reply first layer: independent request/reply evidence, exception header and int/string shape, explicit no reply vs empty/unknown; CLI/Desktop/MCP/Studio and skills. Kotlin reply, broader control flow and types, Messenger and AIDL remain open.

- E04 FIR/K2 and mixed Binder reply first layer: existing reply filter, independent request/response shape with exception header, compiler acceptance and skills. K2 acceptance OPEN. Next: additional primitive/array serialization; Messenger and AIDL remain open.

- E04 — extend request/reply shapes with Long/Float/Double/Boolean and seven primitive array pairs in javac, FIR and K2; existing UI/CLI/MCP/skills. Compiler acceptance OPEN; next: String arrays, Bundle and Parcelable (then Messenger/AIDL).

- E04 — exact String[] and opaque Bundle envelope in Java/FIR/K2 request/reply; structured Bundle keys/types/nesting, classloader overloads and Parcelable remain open. Existing CLI/Desktop/MCP/Studio filters and skills. Compiler acceptance OPEN.

- E04 — Java flat Bundle key/type candidates, request and reply with direction-aware reader subset comparison and existing filters; structured FIR/K2 extraction and nesting remain open. Acceptance OPEN.

- E04 — flat Bundle key/type extraction added to both Kotlin helpers; shared request/reply comparisons and mixed Java/Kotlin fixtures; next nested Bundle then Parcelable. Compiler acceptance OPEN.


## Screen Architecture Map (S-series)
- S01: bounded layout XML trees, declared fragment slots, include candidates, source set and qualifier, existing Studio inspection with up to 32 depth (implemented; isolated XML probe passed, integration acceptance pending).
- S02: semantic Activity/Fragment/layout ownership and navigation/FragmentManager edges.
- S03: approved local runtime instance tree and visual layer evidence.
- S04: local screenshots linked to visible bounds, explicit unavailable/occluded states.
- S05: dedicated screen map, layer explorer, navigation and agent tools.
E04 nested Bundle and Parcelable remain next in IPC; the screen map is a separate track.


## Persistent project analysis (P-series)
- P01 (implemented): versioned workspace refresh of a selected project graph. Desktop Repeat analysis action, CLI workspace refresh, no overwrite, parent graph/session hashes and available revision metadata; explicit import for semantic snapshots. Existing sessions remain readable.
- P02: local project registry and analysis profiles; automatic revision catalog, stable identities and reopen latest snapshot without rerunning.
- P03: changed-file/module invalidation and transitive dependency impact; selective safe rebuild and full rebuild fallback.
- P04: durable screen captures, logs, findings, notes and agent research as revision-scoped evidence; stale evidence markers and manual reconciliation.
- P05: project dashboard, full/selected-module refresh buttons, compare/reopen prior versions, export/import and agent discovery. Static Studio remains read-only for now.

- P02 first layer: local SQLite catalog of immutable sessions, SHA-256 deduplication, history and open selected/latest snapshot in Studio without scanning, refresh with concurrent-change guard. CLI/Desktop. Workspace key is user-selected; repository identity, saved profiles and unified dashboard remain open.

Near-term queue: S02 semantic resource identity/navigation → E04 nested Bundle → P03 module invalidation. Continue Git history and UX-R; implementation is not full acceptance. Persist screenshots, log sessions, agent findings and notes with revision/provenance (P04). S03–S05 acceptance must cover 20+ deep fragments, Android TV API 24+, distinct containment/back stack/overlap/navigation and available screenshots. Expose actions in Desktop, Studio as implemented, CLI and suitable read-only Skills/MCP.

- P02 profiles: immutable session-scoped explicit profiles for inventory, Gradle/XML, javac and Kotlin K1/FIR/K2. Absolute local paths, source variant/module, manual or manifest classpath, compiler trust gate, clean semantic refresh only. CLI/Desktop save/show/run; no scan on profile save/open. Unified/binary recipes and repository identity remain open. Next S02, then E04 nested Bundle, P03.

- S02 first layer: same-module Activity and named XML fragment declaration → clean source class candidate (javac/K1 descriptor or FIR/K2 ClassId); same-line R.layout setContentView/inflate lexical inventory and resource variants, unique exact Android API call attribution for Java/K1. Studio Screen architecture relation and agent guidance. No verified R owner, runtime hierarchy or effective variant; cross-module/custom roots and FIR layout calls remain open. Next S02 semantic resource identity and navigation, E04 nested Bundle, P03 invalidation.

- S02 Navigation XML: res/navigation[-qualifier], nested graphs, fragment/activity/dialog, local action and direct startDestination, include variants and named NavHostFragment graph attribute. Separate Studio Screen navigation relation; destination class candidates in unified graph. Runtime/back stack, FragmentTransaction, Compose Navigation, cross-file IDs and AGP overlays remain open. Next exact layout resource symbols and dynamic FragmentManager evidence, E04 nested Bundle, P03.

- S02 javac attributed screen calls: exact API/overloads, R.layout/R.id field owner and fragment expression type; framework/AndroidX add/replace/remove/show/hide/attach/detach; distinct source ranges for fluent chains; same-module literal namespace/resource XML candidates and direct-new class candidates. Studio/Skills. Manager acquisition/childFragmentManager, commit flow, Kotlin FIR/K2, binding/Compose, actual AGP resource provenance and runtime remain open. Next: compiler-attributed manager/transaction flow and Kotlin, then E04 nested Bundle and P03.

- S02 Java transaction-chain layer: exact direct beginTransaction, known fluent operations, terminal commit/commitNow/allowing-state-loss, optional addToBackStack request and recognized manager getter/current-instance evidence. Ordered edges and grouped screen tree, Skills. Split locals/aliases, arbitrary intermediates, Kotlin, instance ownership, actual back stack and runtime remain open. Next Kotlin FIR/K2 and bounded local transaction flow, then E04 nested Bundle and P03.

- S02 Kotlin screen calls: FIR 1.9.0 and K2 2.2.20 adapter code for recognized Java Android setContentView/inflate and FragmentTransaction add/replace/remove/show/hide/attach/detach, static R fields, constructor/static types, existing unified graph and Studio. Evidence `fir_android_api_shape`, not exact JVM identity. FIR reduced probe passed; K2 compilation and full acceptance OPEN. Next Kotlin direct manager/commit chains and bounded local transaction flow, then E04 nested Bundle and P03.

- S02 Kotlin direct transaction chains implemented in FIR/K2 adapters; manager Java getter/synthetic property identity, this evidence, begin/ordered operations/commit correlation, shared Studio graph. FIR reduced probe passed; K2/full checkout acceptance OPEN. K2 gate includes screen and chain tests (minimum 25; no skips). Next bounded local transaction flow, E04 nested Bundle, P03.

- S02 bounded Java local transaction flow implemented: fresh beginTransaction, same local symbol (final/var/ordinary declaration), consecutive standalone known operations through commit, separate source ranges and evidence, existing Studio grouping. Reject intervening statements/aliases/reassignment/branches and complex arguments. Reduced javac probe passed; full integration OPEN. K2 gate unchanged (25); next Kotlin locals, E04 nested Bundle, P03.

- K2 regression: user 25/25 errors at helper compilation; v2.2.20 ABI corrections and compile-first gate implemented. Acceptance OPEN until local rerun, minimum 25 tests with no skips. `--compile-only` is compilation smoke check only.

- K2 user regression checkpoint: helper compilation PASS; 21/25 semantic acceptance at b8a8b7b. Restore direct class receiver symbol recognition and separate namespace from applicationId validation; all four affected tests retained, extension receiver regression added. Rerun 25-test gate before closing K2; then Kotlin local fragment transactions, E04 and P03.

- K2 — pinned baseline acceptance CLOSED at `d553600f9ba60c7ad445608dbdb3e89b8fb798de`: user Linux/JDK 17, Kotlin 2.2.20, 25/25, 178.896 s, zero failures/errors/skips. Not general real-project acceptance.
- S02 — bounded Kotlin local FragmentTransaction flow in FIR/K2: exact local val/var symbol, consecutive known standalone operations and commit within one block, separate graph/Studio/skill evidence. Aliases, reassignment, mixed fluent/local, branch crossings, unknown statements and runtime excluded. New integration acceptance OPEN; next E04 nested Bundle, Parcelable and P03 module invalidation.

- S02 verification: reduced real FIR 1.9.0 probe passed three expected local chains, eight excluded cases, ordered source ranges and metadata; full K2/Studio gate OPEN.

- GUI-01 / INSTALL-01: explicit Linux/XDG user launcher installation (desktop + menu, current Python and language), shared CLI/Desktop registry, no sudo/network/autostart. Theme icon, reject unrelated entries. KDE acceptance and Windows/macOS remain OPEN. E04 nested Bundle and P03 stay next.

- I18N/GUI-01: fix startup regression at `3c4199a` (camelCase Android attributes and 90 Git translations outside strings in each EN/RU), mandatory shipped catalog and CLI startup/help/demo tests. Actual GUI/KDE acceptance open; E04/P03 unchanged.

- I18N acceptance: user 10/10 on `6a9c512`; INSTALL-01 desktop/menu files created successfully. GUI startup blocked on Tk, now reports import vs window initialization cause. KDE launch acceptance remains open.

## UX-R1 — unified Studio window (Qt preview)

`python3 -m archsonde gui launch` now opens Qt Studio (Arch/CachyOS: `sudo pacman -S --needed pyside6 qt6-webengine`; venv: `python -m pip install -e '.[qt]'`). Select project root and mode (Gradle/XML default, inventory, Java or pinned K2) and Analyze. No Gradle build; the existing interactive map appears in the same window, report in memory, explicit HTML export only, no overwrite. Off-the-record WebEngine profile, custom URL scheme and blocked external requests; no HTTP server. Separate Java/Kotlin snapshots, no automatic classpath or merge. All existing operations remain in `gui launch --legacy-tk`; migration, catalog/profiles, Git, partial reanalysis, cancellation and full redesign remain OPEN. Real Qt/KDE acceptance not yet executed.

### UX-R2 — unified analysis and snapshot exchange (preview)
Qt Studio unified mode builds Gradle/XML, adds Java/.kt analyzers only when present, and uses existing `merge_snapshots`; .kts is not Kotlin source. Supply pinned Kotlin 2.2.20 for .kt, optionally Java from JDK 17. No automatic build/classpath; partial evidence and provenance retained. Stage status, Repeat analysis repeats last successful request, failed analysis retains previous map. Open JSON loads an existing graph; Save graph explicitly exports ordinary JSON for CLI/MCP without overwriting. No autosave. SQLite catalog, Git forms and remaining operations still to migrate; graphical acceptance open.

### UX-R3 — Projects tab (preview)
Configure path/analyzer/JDK/Kotlin on Architecture, then Projects → name → Save current settings. Settings are separate in `~/.archsonde/studio-profiles.sqlite3` (or ARCHSONDE_CONFIG_DIR), contain no graph, do not execute analysis. Apply only fills form; delete does not delete sources/snapshots. Explicit Save current graph uses the existing SQLite snapshot catalog, default `~/.archsonde/catalog.sqlite3`; select existing CLI database if needed. Name ASCII 1–64, same name shares history, confirmation required. Empty name lists latest; named lists history; 30 per page. Open exact digest without rescanning. Catalog I/O runs in worker; saving supports single source graphs, not flattened workspace/demo. Existing multi-project catalogs open without writing; composition editor and CLI classpath profile migration remain OPEN. Qt/KDE acceptance OPEN. Next UX-R4 — Git history in same window.

### UX-R4 — Git tab (preview)
In the same window select Git → repository root (or Use current project) → operation. History: one revision, all local branches or first-parent renames. Commit files: explicit merge parent number. Diff: BEFORE/AFTER, path and optional old path. Blame: path and ref. Revision comparison: two compatible JSON snapshots and their selected Git revisions; unified not supported yet, provenance not verified. Separate WebEngine view and RAM slot retain the architecture map during Git requests. Repeat Git request and explicit JSON/HTML export; diff/blame contain private text and require export confirmation. No checkout/fetch/build/autosave. Legacy Tk retains three-pane direct navigation; Qt context actions and automated revision snapshot preparation remain OPEN. Qt/KDE and integration acceptance OPEN. Next UX-R5 — screen architecture.

### UX-R5 / S05 — static screen tab
Screens tab projects the current graph, retaining XML/Activity/Fragment/Navigation/transactions, existing links and class/method/module context. No new graph facts or runtime claims. Independent RAM slot; new architecture invalidates the screen report. CLI `graph studio GRAPH --screens` and legacy Studio form. Fixed `fir_local_transaction_chain` owner attribution in merge. Projection 6/6 on exact blob; integration/Qt and K2 OPEN. Next: screen selection, context actions, E04 and P03.

### UX-R5 — screen selection and agent interface
Search and select exact root on Screens, directed projection without siblings via shared ancestors. CLI `graph screens`, `graph studio --screen-root`; read-only MCP `list_screen_nodes` (18 registry tools). XML/FIR/transaction metadata and step order in MCP. Core 10/10; CLI/MCP/Qt integration open. Next source context actions, E04 and P03.

### UX-R5 — source navigation
From the selected Architecture/Screens node to the Source tab and back to the map. Coordinates use exact ID, relative path, project and file-node hash. Completed local analysis permits read-only UTF-8 excerpt up to 41 lines (file ≤512 KiB, excerpt ≤64 KiB), no symlinks/nonregular files or changed hash. No hash means unverified current text. Saved and multi-project snapshots in Qt expose coordinates only, not disk reads. CLI `graph source-location GRAPH NODE` and explicit `--project-root`; MCP `get_source_location` has no filesystem access or text. Core 6/6, full CLI/MCP/Qt acceptance OPEN. Next E04 nested Bundle, then Parcelable; P03 invalidation.

### E04 — nested Bundle (javac preview)
Shared canonical format `bundle[user:bundle[id:long;name:string];version:int]`, one nested level (depth 2), eight total keys. Recursive writer→reader subset comparison for requests and reversed direction for replies; old flat/opaque syntax compatible. Javac: final outer=new Bundle(), contiguous final child=new Bundle(), direct puts, exact outer.putBundle(key,child), then writeBundle; read final child=outer.getBundle(key) and direct getters. No alias, arbitrary calls, child mutation after attach, duplicate keys or depth >2; not runtime proof. CLI/Studio/MCP retain existing fields/statuses. Core 5/5; new compiler/integration tests OPEN. FIR/K2 extraction, Parcelable and ClassLoader overload remain OPEN.

S03.2 — bounded local JSON import (4 MiB, regular file, duplicate-key rejection), `graph runtime-screens SNAPSHOT [--root ID --limit N --offset N --output FILE]`, generated legacy Tk form and Qt Screens / Runtime (imported) tab. The separate tree retains exact instance IDs and absolute depths, supports selected branch, all and clear; import in worker, RAM only, no project graph changes or automatic device access. Failed import preserves prior observation. Sample `tests/fixtures/runtime-screen-example.json` is synthetic. 5/5 isolated import regressions on Linux/Python 3.13.5; local core blob 7c98636, importer e60b955, test 2be8dbd. CLI integration regression added but not run; Qt/KDE and full repository acceptance OPEN (DNS and PySide6 unavailable). No live collector, screenshots, runtime source correspondence or MCP exposure yet.

S03.3a — source-drop debug screen collector under `sdk/android-screen` (Apache-2.0). Explicit main-thread capture of one live debuggable AndroidX FragmentActivity; iterative child FragmentManager traversal, reference identity, capture-local IDs, schema v1 JSON in memory. No automatic capture, persistence, transport, manifest component or target modifications. Source files belong in src/debug only. Pure JVM harness 10/10 PASS (JDK 21.0.12.1, javac --release 8), Python JSON parse passed; tested core/test blobs `f04f2af`/`ca71a33`. Added Python/JVM import integration test; not run on full checkout (DNS). AndroidX adapter not compiled against real SDK; device, API24, release exclusion and performance OPEN. Framework fragments, multiple process activities, back stack, screenshots and ADB transfer remain pending. See [SDK guide](../../sdk/android-screen/README.md). Next: debug-app acceptance, explicit transfer and S03.4 read-only agent queries.

### E04 — nested Bundle in Kotlin FIR/K2
Both Kotlin helpers use the javac format: one nested level, eight total keys, immutable locals, exact putBundle/getBundle, closed sequence. Actual isolated FIR 1.9.0 group probe 13/13 on synthetic API; full Java/Kotlin adapter, mixed linker and pinned K2 2.2.20 acceptance OPEN. Added request/reply regressions, seven refusals and nine frontend pairs at linker level. CLI/MCP/Studio fields unchanged; corrected actual flags --binder-parcel-status and --binder-reply-status. AGENTS.md records handoff and mandatory synchronized roadmap/testing/skills for local agents. Next Parcelable: exact signatures and CREATOR/type evidence, no execution; then P03.

### E04 — Parcelable: typed object (stage 1, javac)
Exact `Parcel.writeTypedObject(T,int)` and `readTypedObject(Parcelable.Creator<T>)` (API 23+) on attributed Parcel; write simple local identifier/parameter of a final nongeneric class, flags 0/1; read direct `Type.CREATOR` public static final and exact `Creator<Type>`. Format `typed_object[Ldemo/Item;]` is a nominal descriptor, not a field schema. Equal types yield partial_evidence; distinct types sequence_mismatch (candidate, not wire incompatibility proof). Existing 32 operations and budget retained. Core 7/7, reduced actual javac probe 16/16. Full Java adapter, linker and Qt OPEN. Next writeToParcel/createFromParcel bodies and Kotlin FIR/K2. Ordinary writeParcelable/readParcelable, Parcelable arrays/lists, Bundle Parcelable, Parcelize/generated CREATOR, ClassLoader and runtime OPEN.
