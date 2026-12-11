# Architecture and product requirements

Status: initial design; implementation status is tracked in the roadmap. Decisions may evolve through ADRs.

## Core contracts
A language-neutral graph contains projects, modules, packages, files, classes, methods, UI elements, endpoints, services and external dependencies. Edges are typed (contains, imports, depends_on, calls, implements, inherits, emits, handles, binds, renders, observed_call). A symbol identity must include project/revision, qualified name and signature where available. Every finding stores provenance (relative path, source range, analyzer, revision), confidence and evidence type: declared, resolved, inferred, observed or unresolved. A static candidate must never be presented as an observed call. Graphs are not trees; cycles and polymorphic targets are first-class.

Use incremental indexing, bounded graph queries, incoming/outgoing calls, path queries, SCCs, impact and architecture diff. Data flow, sequence diagrams, DI, test coverage, deadlock/ANR and performance analysis require explicit evidence. Persist locally (SQLite planned) and export JSON, HTML, SVG and Mermaid. Separate graph schema from adapters.

## Components and boundaries
- Core: Python 3.11+ for initial portable CLI, graph and indexing; storage and query interfaces independent of GUI/LLM.
- Language/build adapters: Tree-sitter for syntax, LSP/semantic analyzers (JVM PSI/UAST or compiler integration), Gradle tooling for resolved module graphs. Static fallback must not execute builds or claim semantic certainty.
- Runtime: debug-only Android bytecode instrumentation (ASM/AGP), optional JVMTI (API 26+), JDWP, method tracing and Perfetto. Android TV API 24 is a target, not verified support. Kotlin coroutines, handlers and executors require context propagation. JNI/LibVLC needs separate adapters.
- Inspector: correlate method enter/exit/exception, logs, network, UI, thread and memory events with session ID, revision/build ID, trace/span/parent IDs, thread, monotonic timestamp and optional object ID. Explicitly distinguish direct scope, descendants and causal trace. Uncorrelated events stay unassigned; time proximity is not proof. Record loss counters, sampling and overhead. Replay is recorded history, not reverse execution.
- Network: OkHttp interceptor/event listener, Retrofit, HTTP URL connection, WebSocket, WebView, gRPC and native/media adapters. Record method, sanitized URL, status, redirects, retries, Range, timing and sizes; headers/bodies off or allowlisted, bounded and redacted. Never consume streaming bodies to inspect them. Native VLC traffic is not automatically visible to OkHttp.
- UI: bidirectional code-to-screen navigation, UI tree, screenshots, focus/DPAD, lifecycle and event mapping, diff and replay. scrcpy is the external mirroring tool (USB/TCP, authorized ADB); launch read-only by default, separate explicit consent for input. UIAutomator and runtime hooks supply hierarchy and provenance; scrcpy alone cannot map pixels to source. XML, Compose and custom views need adapters. Secure/DRM screens may be unavailable; never bypass protections. Static layout previews are separate from real captured screens.
- Studio: responsive local web interface (candidate Cytoscape.js + ELK), desktop wrapper later, native UI not required for core. Pan/zoom, clustering, expand/collapse, graph/tree/timeline, contextual logs, network, errors, metrics, code, screens and source jumps. Candidate desktop packaging requires separate validation.
- Agents: portable SKILL.md plus CLI JSON, MCP tools and REST API. Query callers/callees, source, impact, scoped logs, network, UI and trace; session start/stop, device actions, builds and editing require permission. Agent may reproduce bugs and compare before/after only on authorized targets. No cloud calls by default. Text-only models use structured UI data; vision is optional.
- Plugins: versioned capability manifest, protocol and evidence format; prefer isolated subprocess adapters over in-process arbitrary code; plugins are trusted executables, explicit installation only. Public SDK and examples planned.

## Cross-platform and mobile
Linux, Windows and macOS (x86_64/arm64 where dependencies support them) are desktop targets. Use platform-neutral paths, argument arrays, external tool discovery, UTF-8 and local storage. Test OS/architecture combinations before declaring support. Browser UI communicates with a local headless service. Mobile first as responsive browser client; optional Android APK companion and iOS client later. Companion connects to a trusted workstation over authenticated TLS or a private tunnel, with explicit pairing, read-only by default and revocation. It can browse graphs, logs, traces and screens. Full on-device analysis/ADB host/debugging is a separate feasibility track: Android sandbox, storage, USB and debugger restrictions apply. Do not assume iOS can host scrcpy or arbitrary build tools.

## Git workspaces
Local directory or existing checkout; remote URLs via standard Git HTTPS/SSH (GitHub, GitLab self-hosted, Bitbucket, Gitea, generic Git), branch/tag/commit selection and local isolated cache. Use SSH agent / Git credential helpers, host key verification and corporate CA; never embed credentials or disable TLS checks. Support proxy/VPN, offline cache, explicit fetch/update, commit snapshots, diffs and multiple workspaces. No automatic push, builds, hooks, submodule/LFS downloads or dependency installation; explain trusted checkout risks and request approval before executing project code. Provider-specific APIs for PR/MR links are optional; base Git import is vendor-neutral. Remote analysis takes place locally unless a separately configured self-hosted worker is explicitly selected.

## Security and performance
Local-first, no telemetry or remote model by default. Read-only source inspection; isolate caches and ignore secrets/build outputs; bounded event buffers, retention, export redaction, dropped-event counts, package allowlists and overhead measurement. No argument/body collection by default. Do not collect Authorization, Cookie, DRM secrets or personal data. Do not expose API beyond loopback without explicit authenticated configuration. Runtime code and dependencies must be absent from release builds, tested on APKs. No automatic device state changes, GitHub Actions, or untrusted project code execution. Test only synthetic/public fixtures in the public repository.

## Licensing
Root GPL-3.0-only (Core, Studio, Analyzer, CLI, Inspector, MCP). Planned independently distributable runtime SDK, Gradle plugin, public protocol/plugin SDK and skills: Apache-2.0 with explicit LICENSE/SPDX and no GPL core linkage in embedded SDKs. Separate process/protocol boundaries do not automatically resolve every licensing question. Review dependencies, notices, and distribution obligations before release. scrcpy is externally installed Apache-2.0 software; no vendored binaries yet.

### Mobile direct ADB host (required)
The earlier companion-only baseline is extended by [Mobile ADB ADR](mobile-adb.md). Standalone direct Android TCP/USB is a requirement; modern pairing and mobile scrcpy transport are separate acceptance items.

## Additional mandatory workspace modes
[Binary artifacts and installed applications](binary-analysis.md) and [remote source without full clone](remote-analysis.md) extend local source workspaces. Graph provenance must distinguish compiled declarations, reconstructed code, remote commit snapshots and observed runtime events.

## Mandatory extensions
- [Graph comparison](comparison.md)
- [Method and HTTP Playground](playground.md)
- [Authentication](authentication.md)
- [Design system](design-system.md)
- [Test register](testing.md)

### Java semantic adapter (first slice)
JDK 17+ (21 tested) using JavacTask.parse/analyze and Trees, without generate, annotation processing (-proc:none), Gradle, third-party classpath or project execution. Temporary selected Java source copy; budgets: 1500 files, 1 MiB/file, 16 MiB total, 512 MiB JVM heap, 120 s and 32 MiB output. Resource limits, not a hostile-source sandbox. JVM descriptors and erased signatures support comparison; overloads distinguished. Calls denote compiler-selected static targets, not runtime; compiler errors/skipped files downgrade edges to candidates, unresolved preserved. Kotlin, Android SDK, Gradle classpath, inheritance, DI, lambdas/initializers, runtime dispatch and constructor matching pending. Complete always false. Call hierarchy is bounded incoming/outgoing BFS preserving evidence and cycles.
