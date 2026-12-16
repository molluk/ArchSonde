# ArchSonde

**See your code. Trace its behavior.**

Open-source, local-first architecture visualization, live debugging, UI inspection and code intelligence for developers and AI agents.

[Русский](О-проекте.md) · [User guide](docs/en/user-guide.md) · [Agent setup and usage](docs/en/agents.md) · [Architecture](docs/en/architecture.md) · [Roadmap](docs/en/roadmap.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)


## Developer Preview — try it now

**[Installation and updates](docs/en/getting-started.md#installing-archsonde-desktop-developer-preview)** — Arch/CachyOS, venv, Windows, macOS and Linux shortcuts.

Run from the repository root (Python 3.11+):

```sh
python -m archsonde gui launch
python -m archsonde graph demo --output demo.html
python -m archsonde graph explore /path/to/project --analyzer gradle --output project.html
```

Open the HTML files in your browser. Qt Studio opens in one window; choose Demo or analyze a project. Tk is only required for the optional --legacy-tk form. CLI HTML export is optional. Demo data is illustrative, not analyzed or observed execution. Explore reads real local file inventory or static Gradle declarations; neither quickstart mode runs Gradle, downloads dependencies or requires JDK/SDK. Full Kotlin/Java analysis is available separately through existing forms. Pre-alpha developer preview, not a production-ready release.

Linux/KDE: `python3 -m archsonde gui install-shortcut` installs user-local desktop and menu shortcuts, no sudo. Use `--menu-only` for the menu alone. Reinstall after moving the checkout.

## Status
Early development on `dev` (pre-alpha developer preview). Desktop operations and offline Studio now provide project inventory, static Gradle declarations, scoped Java/Kotlin analysis, JVM/DEX inspection, comparison and candidate correlation, log inspection and workspace views. ADB and scrcpy are external integrations. [Getting started](docs/en/getting-started.md). Planned features are not claims of implemented support.

## Vision
- Explore projects, modules, packages, classes, methods, dependencies, call hierarchies and impact.
- Correlate live execution, logs, HTTP requests, exceptions, performance and UI screens with source symbols.
- Android first (Java/Kotlin, Gradle, Android TV, XML/Compose); language and platform adapters for other ecosystems.
- Local folders and remote Git repositories including GitHub, self-hosted GitLab, Bitbucket and generic Git servers.
- Linux, Windows and macOS desktop/CLI; a browser UI and optional Android/iOS companion client.
- Agent-independent CLI, REST, MCP and portable Agent Skills. No model required for deterministic analysis.

## License
GPL-3.0-only for the application and core. Independently distributed SDKs, protocols, Gradle instrumentation and skills are intended to use Apache-2.0 with explicit per-component licenses. See [licensing](docs/en/architecture.md#licensing). scrcpy is an external Apache-2.0 dependency.

No production readiness or complete language support is implied.

## Mobile ADB
[Experimental Android host](mobile/android/README.md) and [design decision](docs/en/mobile-adb.md): direct authorized TCP/USB debugging without a desktop, plus companion mode. No APK/hardware validation yet.

## Gradle analysis (experimental)
`python -m archsonde gradle PATH` adds literal Gradle module declarations and project dependency candidates to the inventory graph. No Gradle execution or semantic resolution. See [Getting started](docs/en/getting-started.md).

## Binary and remote analysis
Experimental `python -m archsonde binary PATH` inspects trusted APK/AAB/DEX declarations. [Binary design](docs/en/binary-analysis.md) · [Remote without full clone design](docs/en/remote-analysis.md). Optional bounded symbolic DEX invoke analysis is available; it is not runtime dispatch. Experimental `remote-tree` reads GitHub/GitLab tree metadata over HTTPS without clone; no blob reads or semantic analysis yet.

## Requirements and testing
[Compare](docs/en/comparison.md) · [Playground](docs/en/playground.md) · [Authentication](docs/en/authentication.md) · [UI/UX](docs/en/design-system.md) · [Testing](docs/en/testing.md)

Experimental `archsonde compare LEFT.json RIGHT.json [--html]` matches identities and emits JSON or an offline side-by-side table. The exact and candidate sections are distinct; synchronized comparison canvas is not implemented.

Shared language packs (EN/RU), configurable fallback and local automatic test runner: `python scripts/check.py`. See [design system](docs/en/design-system.md).

Experimental `archsonde java PATH` (JDK) extracts Java symbols, JVM signatures and static call targets; `archsonde hierarchy GRAPH NODE` traverses calls. Pinned Kotlin K2 2.2.20 and explicit classpath snapshots are supported with documented scope limits.

First interactive offline Studio: `python -m archsonde studio GRAPH.json > studio.html` (search and local neighbor graph).

Multi-project sessions (`workspace-create`, `workspace-view`, `workspace-update`) and tool discovery (`toolchains`). See getting started.

Grouped CLI: `archsonde --help`, `archsonde project --help`, `archsonde graph --help`, `archsonde tree --help`. Legacy commands preserved; typos suggest corrections without executing them. See [getting started](docs/en/getting-started.md).

Legacy desktop operations panel: `archsonde gui launch --legacy-tk` (Tk required). Forms use the shared CLI registry; full Studio remains under development.

Core implementation is organized by subsystem under `archsonde/`; see the [architecture](docs/en/architecture.md) for package responsibilities.

### Agent skills

[Skill catalog](skills/README.md): architecture-analysis entry point and eight task-specific skills. Copy the complete selected skill directory, including references, using the agent host's supported installation workflow. No automatic installation or unverified client compatibility.

## UX-R1 — unified Studio window (Qt preview)

`python3 -m archsonde gui launch` now opens Qt Studio (Arch/CachyOS: `sudo pacman -S --needed pyside6 qt6-webengine`; venv: `python -m pip install -e '.[qt]'`). Select project root and mode (Gradle/XML default, inventory, Java or pinned K2) and Analyze. No Gradle build; the existing interactive map appears in the same window, report in memory, explicit HTML export only, no overwrite. Off-the-record WebEngine profile, custom URL scheme and blocked external requests; no HTTP server. Separate Java/Kotlin snapshots, no automatic classpath or merge. All existing operations remain in `gui launch --legacy-tk`; migration, catalog/profiles, Git, partial reanalysis, cancellation and full redesign remain OPEN. Real Qt/KDE acceptance not yet executed.
