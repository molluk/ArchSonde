# Getting started (foundation)

[User guide](user-guide.md) · [Connect and use agent skills](agents.md)

## Installing ArchSonde (desktop Developer Preview)

Prerequisites: Python 3.11+ and Git. Qt Studio uses PySide6 >=6.8,<7 (including Qt WebEngine); the CLI has no third-party Python runtime dependency. No JDK, Android SDK, ADB or LLM is required to open the demo or run inventory/Gradle-literal analysis. Source analyzers and device features require their separately documented toolchains. There is no published installer/package release assumed by these instructions.

### Linux: Arch Linux / CachyOS / KDE

Use the distribution Python and Qt packages; do not install packages with sudo pip. Install dependencies explicitly (network and administrator access for pacman), then clone the development branch:

```sh
sudo pacman -S --needed git python pyside6 qt6-webengine
git clone --branch dev https://github.com/molluk/ArchSonde.git
cd ArchSonde
python3 -m archsonde --help
python3 -m archsonde --lang en gui launch
```

Select Demo for a quick check, or select the project directory and Analyze. No mandatory save/export. These commands work in fish as well as POSIX shells. To create the desktop and application-menu shortcut, from the repository root with the same Python:

```sh
python3 -m archsonde --lang en gui install-shortcut
```

If the XDG desktop directory is disabled, add --menu-only. Launchers are user-local, no sudo; reinstall after relocating the checkout or changing Python. If needed install xdg-user-dirs. To set Russian with English fallback use `python3 -m archsonde --lang ru --fallback-lang en settings locales --save`.

### Other Linux distributions and macOS: isolated Python environment

Install Git and Python 3.11+ using your platform's supported method (including venv support). Use a Python version for which PySide6 wheels are available. From the trusted cloned dev checkout:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[qt]'
.venv/bin/python -m archsonde --help
.venv/bin/python -m archsonde gui launch
```

On Linux, optionally run `.venv/bin/python -m archsonde gui install-shortcut` from this directory. macOS shortcut packaging is not implemented. Qt may require platform-specific system libraries. For CLI-only installation use `-e .` instead of `-e '.[qt]'`.

### Windows (PowerShell)

Install Git and Python 3.11+ (with Python Launcher, choose a supported PySide6 Python version):

```powershell
git clone --branch dev https://github.com/molluk/ArchSonde.git
cd ArchSonde
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[qt]'
.\.venv\Scripts\python.exe -m archsonde --help
.\.venv\Scripts\python.exe -m archsonde gui launch
```

No execution-policy change or activation needed. Windows/macOS installation and graphical acceptance are OPEN; not a compatibility claim.

### Update and troubleshoot

From the existing checkout, first check for local changes with `git status`, then `git switch dev` and `git pull --ff-only origin dev`. If using editable installation, rerun the same venv pip install command when dependencies/package metadata change. Do not reset or discard local changes. Close Studio before updating. For dependency diagnosis use `python3 -m archsonde tools doctor`; for the optional legacy Tk form use `python3 -m archsonde gui launch --legacy-tk` (Tk installed, graphical session). On Arch, install tk separately if needed. For venv commands use the same interpreter path as above. If Qt import fails, verify `python3 -c "from PySide6 import QtWidgets, QtWebEngineWidgets"` with the selected interpreter. Run from a graphical session; headless CLI works without Qt. See [testing](testing.md) for acceptance. Installation does not automatically install agent skills, Gradle, JDK or Android tools.

Python 3.11+; no runtime Python dependencies. From the repository root:
```sh
python -m archsonde --help
python -m archsonde doctor
python -m archsonde scan . > graph.json
python -m archsonde neighbors graph.json project
python -m unittest discover -s tests -v
```
Use `python3` on systems where needed, or `py -3` on Windows. Optional installation: `python -m pip install -e .`.

For a trusted remote repository, install Git and configure its credential helper/SSH agent. Explicit checkout:
```sh
python -m archsonde clone https://github.com/owner/repo.git checkout --branch main
python -m archsonde scan checkout
```
Only https:// and ssh:// URLs are currently accepted. No embedded credentials, automatic updates or push. The checkout uses your trusted local Git configuration; filters/credential helpers may run, so review local configuration and trust the remote. Submodules are not initialized and LFS smudge is requested to be skipped. Branch/tag via Git --branch; commit snapshots and provider-specific integrations are future work.

Install official Android platform-tools and [scrcpy](https://github.com/Genymobile/scrcpy) separately; authorize ADB on the device first:
```sh
python -m archsonde devices
python -m archsonde mirror --serial DEVICE_SERIAL
```
Read-only input by default; add --control only with explicit approval. scrcpy starts an external window and device-side server, may wake the device, and does not yet embed the screen or correlate it to code. Audio disabled. Use a current scrcpy version with --no-clipboard-autosync.

The scanner reads names and filesystem structure, not file contents. It recognizes source extensions and build descriptors; Gradle module candidates are inferred from build files, not resolved Gradle projects. This limitation applies to inventory; separate Java/Kotlin analyzers, Qt Studio and MCP are described below. Graph JSON may include private filenames; do not publish it. Save output as UTF-8 on Windows (PowerShell 7 recommended for redirection).

Git clone is restricted to HTTPS/SSH via GIT_ALLOW_PROTOCOL and uses a temporary empty hooks directory during checkout. These controls do not sandbox trusted local helpers and filters.


## Developer Preview — try it now

Run from the repository root (Python 3.11+):

```sh
python -m archsonde gui launch
python -m archsonde graph demo --output demo.html
python -m archsonde graph explore /path/to/project --analyzer gradle --output project.html
```

Open the HTML files in your browser. Qt Studio opens in one window; choose Demo or analyze a project. Tk is only required for the optional --legacy-tk form. CLI HTML export is optional. Demo data is illustrative, not analyzed or observed execution. Explore reads real local file inventory or static Gradle declarations; neither quickstart mode runs Gradle, downloads dependencies or requires JDK/SDK. Full Kotlin/Java analysis is available separately through existing forms. Pre-alpha developer preview, not a production-ready release.

## Validation
Linux x86_64, Python 3.13.5: all 7 unit tests passed; CLI version, scan and neighbors smoke checks passed. External processes in clone/mirror tests are mocked. Real remote checkout, ADB/scrcpy, Windows/macOS, mobile and Android runtime remain unverified. No GitHub Actions were run.

## Literal Gradle graph
```sh
python -m archsonde gradle /path/to/project > graph.json
python -m archsonde neighbors graph.json gradle::app
```
Restricted Groovy/Kotlin DSL subset: literal top-level include calls and known dependency configurations with project(":module") or project(path = ":module")/project(path: ':module'). Edges carry path, line, configuration and evidence. Declared edges describe source syntax, not a resolved/evaluated dependency graph. Module-to-module candidate edges are inferred via conventional folder mapping; custom paths/composite settings disable it. Nested/dynamic blocks, slash syntax, version catalogs, convention plugins and external artifact resolution are incomplete or skipped; no Java/Kotlin call graph yet. Each script limited to 1 MiB. Five Gradle unit tests passed on Linux against the unchanged inventory module.

## Trusted binary input
```sh
python -m archsonde binary app.apk > graph.json
python -m archsonde neighbors graph.json project
```
Also .aab and .dex. See [limits and status](binary-analysis.md). Four synthetic tests passed on Linux; no actual APK/device validation. For remote without clone see [design](remote-analysis.md).

## Remote tree without clone
```sh
python -m archsonde remote-tree https://github.com/molluk/ArchSonde --provider github --ref dev > graph.json
python -m archsonde remote-tree https://gitlab.example.org/group/project --provider gitlab --ref main --token-env ARCHSONDE_GITLAB_TOKEN
```
Use a read-only API token in the named environment variable only for a trusted host. Do not put the token in the URL or command line; no redirect is allowed. The result includes pinned commit SHA and complete flag. This fetches filenames and object IDs only, not contents, and does not create a Git checkout. Four local/mock tests passed; live API not yet validated. No SSH or lazy blob support yet.

## Identity comparison
```sh
python -m archsonde compare left.json right.json
python -m archsonde compare left.json right.json --html > comparison.html
```
Comparison of two saved graphs, not implementation equivalence; see [ADR](comparison.md).

## CLI language preferences
```sh
python -m archsonde locales
python -m archsonde --lang ru --fallback-lang en locales --save
python -m archsonde --lang ru --help
```
Add a JSON matching the bundled catalogs to ~/.archsonde/locales (or ARCHSONDE_CONFIG_DIR/locales). Discovered on next invocation. locale.json preferences live in the same configuration folder. Custom command descriptions are localized; argparse built-in and technical errors still EN. Android prototype uses the same catalogs; Comparison HTML uses the selected language too. Packaging validation remains pending.

## Automated checks
`python scripts/check.py` runs Python tests and Android JVM contracts when kotlinc/java exist; `--require-kotlin` makes them mandatory. No network, APK build or real ADB operations; hardware acceptance separate.

## Java and call hierarchy
JDK 17+ on PATH (JDK 21 tested). Analyze trusted authorized source only. No Gradle, application code or annotation processors; JDK and temporary copies of Java files only.
```sh
python -m archsonde java /path/to/project > source.json
python -m archsonde hierarchy source.json 'METHOD_NODE_ID' --direction outgoing --depth 5
python -m archsonde hierarchy source.json 'METHOD_NODE_ID' --direction incoming --depth 5
```
Read METHOD_NODE_ID from nodes (kind=method). compiler_clean covers only limited Java input; complete=false. Kotlin/Android dependencies are not resolved; diagnostics visible, candidate_call is not a confirmed call. Java vs DEX compare can now match classes and ordinary methods by JVM identity, not implementation equality. Full acceptance open.

## First Studio interface
```sh
python -m archsonde --lang ru studio source.json > studio.html
```
Open local studio.html in a browser. On Windows use byte-preserving redirection (PowerShell 7.4+ or cmd). Search, neighbor selection and history work offline. Do not upload private reports. Limits 50,000 nodes/100,000 edges/32 MiB data; visualized local neighborhood only. Chromium test uses synthetic HTML in memory; file:// is blocked in test environment. Full Studio acceptance remains open.

## Multi-project sessions
Save each project graph as app.json/sdk.json/adv.json. Example workspace.json (paths relative to manifest; trusted files only):
```json
{
  "name": "demo",
  "projects": [
    {
      "id": "app",
      "graph": "app.json"
    },
    {
      "id": "sdk",
      "graph": "sdk.json"
    },
    {
      "id": "adv",
      "graph": "adv.json"
    }
  ],
  "links": [
    {
      "from": "app",
      "to": "sdk"
    },
    {
      "from": "sdk",
      "to": "adv"
    }
  ]
}
```
```sh
python -m archsonde workspace-create workspace.json --output sessions/demo.json
python -m archsonde workspace-view sessions/demo.json --projects app adv > workspace-graph.json
python -m archsonde workspace-update sessions/demo.json --projects app adv
python -m archsonde toolchains
python -m archsonde toolchains --probe
```
Without --output, sessions in portable checkout or user config; ARCHSONDE_SESSIONS_DIR overrides. --probe executes trusted tools without changing versions. Java: `python -m archsonde java PATH --java-executable /absolute/path/to/java`. Session embeds graphs; keep private. Links are explicit declarations, not proven calls. Filters do not remove projects from the session. New session creation on filesystems without hardlinks is not supported yet.

```sh
python -m archsonde --lang ru workspace-studio sessions/demo.json > workspace.html
python -m archsonde workspace-update sessions/demo.json --view view.json
```
Toggle project checkboxes in browser; export view state shows JSON, save it as view.json and use the second command. Saves visibility, focus and search without reindexing. HTML embeds all graphs, even hidden ones; keep private. GUI folder selection and Save As pending.

## Grouped CLI and help
Install from the trusted checkout root in an active Python environment: `python -m pip install -e .` (pip may download build dependencies). On Windows, `py -3 -m pip install -e .` is an alternative. If launcher is not on PATH use `python -m archsonde`. Global options (`--lang`, `--fallback-lang`, `--locale-dir`) go before the group.
```sh
archsonde --help
archsonde project --help
archsonde graph --help
archsonde tree --help
archsonde graph build --help
archsonde --lang ru graph build . --analyzer gradle > graph.json
archsonde tree show graph.json project
archsonde graph studio graph.json > studio.html
archsonde workspace --help
archsonde device --help
archsonde tools --help
archsonde settings --help
```
Graph build selects inventory (default), gradle, java or binary; not combined semantic analysis. tree build aliases it; tree show returns immediate neighbors, not a recursive full tree. `archsonde graph buidl` suggests build; `--deph` suggests --depth; errors never execute a correction. Root/group without arguments also prints help. Legacy commands preserved. Machine JSON stdout (or explicit HTML), stderr errors; help is text. Use PowerShell 7.4+ byte-preserving redirection or cmd for HTML; quote paths with spaces. System argparse messages partly EN. Tab completion and native shell/platform acceptance remain OPEN.

### Shell-independent output files
```sh
archsonde graph build . --analyzer gradle --output graph.json
archsonde graph studio graph.json --output studio.html
archsonde graph compare left.json right.json --html --output comparison.html
```
--output is supported for scan/gradle/java/binary/build/remote-tree/compare/neighbors/hierarchy/studio/workspace-view/workspace-studio and grouped equivalents. Writes UTF-8 without redirection, never overwrites or creates a directory; stdout remains empty. Workspace create retains its previous session semantics. Report writes are not atomic; disk errors may leave incomplete files, unlike workspace persistence.

## Inspect imported logs
```sh
archsonde logs --help
archsonde logs analyze graph.json logcat.txt --output errors.json
```
Graph must contain JVM classes/methods for matching. Categories are heuristic; symbol match does not prove cause. --include-messages includes original excerpt text and can expose secrets; never send to agents without separate review. Default omits messages but symbol names may be sensitive. Keep reports local.

```sh
archsonde logs analyze graph.json logcat.txt --output errors.json
archsonde --lang ru logs studio graph.json logcat.txt --output errors.html
```
Open errors.html in browser and select errors independently. Report uses the same graph without network transfer. Keep even reduced excerpts private; symbol names may be sensitive. Explicit --include-messages includes messages without guaranteed secret redaction.

```sh
archsonde logs analyze graph.json system.log player.log network.log --output errors.json
archsonde logs report graph.json errors.json --category network
archsonde --lang ru logs report graph.json errors.json --error log:2/error:1 --html --output selected.html
```
Reopen without original logs. If the graph changes, reanalyze. Source IDs follow input order; get exact error IDs from JSON. ID and category filters combine with AND; repeated values within a filter use OR. Excerpts may contain private data; do not pass to an agent without authorization.

## Connect an AI agent through MCP
```sh
archsonde mcp --help
archsonde mcp serve /absolute/path/graph.json --report /absolute/path/errors.json
```
The MCP client launches the command, not an interactive shell. Set the archsonde executable and separate argument array (no shell); --report is optional. Example for clients using the common mcpServers format:
```json
{
  "mcpServers": {
    "archsonde": {
      "command": "archsonde",
      "args": [
        "mcp",
        "serve",
        "/absolute/path/graph.json",
        "--report",
        "/absolute/path/errors.json"
      ]
    }
  }
}
```
Configuration varies by client; OpenCode, Pi, Codex and DreamTeam are not yet tested. This is a read-only snapshot interface; restart with a new file to switch projects. Use trusted local snapshots only. Do not connect private corporate data to external models without authorization. Protocol 2025-06-18; client must support this version.

## Legacy Tk operations panel
The default Qt window is `archsonde --lang ru gui launch` (see UX-R1 below). For operations not migrated yet:
```sh
archsonde --lang ru gui launch --legacy-tk
```
Requires Python with Tk and a graphical display. Select an operation, fill its form, click Help or Run. For graphical reports set an .html output file, then open it after successful completion. To persist languages choose primary/fallback, open locale settings, enable --save, run and restart. Use semicolons for lists and a dash for no projects. MCP generates configuration to paste into a supported client; client compatibility is separately unverified. Launch does not install Tk or access network/devices by itself. Selected operations run after confirmation; previews capped at 256 KiB per stream. Temporary output files are removed after completion; cap applies to preview, not temporary file size. Cancellation pending. Panel does not replace CLI or constitute full Studio.

For HTML reports, leave the output path empty to open a save dialog. For filenames containing semicolons use multi-file selection or a JSON array. Cancelling the dialog does not execute the operation.

```sh
archsonde graph java /path/to/app --class-dir /path/to/sdk/classes --output app.json
archsonde workspace view workspace.json --link-calls --output linked.json
archsonde workspace studio workspace.json --link-calls --output linked.html
```
Select trusted already compiled class directories and declare direct dependencies in the workspace manifest. Create a separate graph for each project; app.json is an example. The desktop Java form accepts a list for --class-dir (semicolon or JSON array); workspace view forms have a --link-calls checkbox. No source changes required. Candidate links are not runtime evidence. The flag applies to the view, not the saved session.

```sh
archsonde graph java /path/to/app --library /path/to/sdk.aar --library /path/to/android.jar --output app.json
```
Select trusted local JAR/AAR only. Desktop Java and graph builder forms have a library field and multi-file picker; subsequent picks append files. Compiled classes help resolve signatures, not build a separate graph of the JAR itself. Analyze SDK sources separately and add them to a workspace. Android resources, JNI, Kotlin and Gradle classpath are not automatically resolved.

```sh
archsonde graph jvm /path/to/sdk.aar --output sdk.json
archsonde graph build /path/to/sdk.jar --analyzer jvm --output sdk-jar.json
archsonde graph studio sdk.json --output sdk.html
archsonde graph compare source.json sdk.json --html --output compare.html
```
The new JVM bytecode graph action is in the desktop menu: pick CLASS, JAR or AAR. No JDK required for a compiled artifact. Unlike --library, which supplements Java analyzer classpath, this builds a standalone library graph. Compare matches identities, not method bodies. Trusted artifacts only. REA not required.

```sh
archsonde graph binary app.apk --calls --output android-graph.json
archsonde graph studio android-graph.json --output android-graph.html
```
Enable the call analysis checkbox in the APK/AAB/DEX form or graph builder with analyzer binary. Without it the declaration-only mode remains. Relations display static instruction positions, not runtime execution.

Existing graph jvm and graph binary --calls commands automatically attach debug line and file metadata when available. Studio and MCP keep these separate from instruction offset and artifact path. Missing debug data means no source line. Source correspondence to a different build is not guaranteed.

```sh
archsonde graph mapping graph.json mapping.txt --output mapped.json
archsonde graph studio mapped.json --output mapped.html
archsonde logs studio mapped.json logcat.txt --output errors.html
```
Choose name mapping in the desktop Graph menu, select graph, mapping.txt and new output file. Use the mapping from the analyzed build; pair verification is not implemented yet. Original names are candidates; residual names remain.

```sh
archsonde graph kotlin /path/to/src --kotlin-home /path/to/kotlinc --output kotlin.json
archsonde graph studio kotlin.json --output kotlin.html
```
Requires JDK 17+ and a trusted installed Kotlin 1.9.0 distribution; tested with JDK 21. Without explicit path, discover kotlinc on PATH and infer distribution root. Optional --java-executable and repeatable --class-dir. Desktop Kotlin operation includes compiler directory picker and class directories; select kotlin in generic builder. No compiler installation or project Gradle/Kotlin changes. See the pinned K2 instructions below; full real-project coverage is not claimed.

```sh
archsonde graph gradle PROJECT --output gradle.json
archsonde graph java PROJECT --output java.json
archsonde graph kotlin PROJECT --output kotlin.json
archsonde graph merge gradle.json java.json kotlin.json --output unified.json
archsonde graph studio unified.json --output unified.html
```
Use the same project root and revision for all analyzers. If one language is absent, one semantic graph is enough. The desktop merge operation selects structure JSON and one or two semantic JSONs and saves the result. Inputs are unchanged, source paths are not opened. Kotlin K1 1.9.0 limitation remains. Cross-language call resolution is not implemented.

### Kotlin stack matching
Existing log import and Studio highlight Kotlin methods with conservative JVM identities when unique. Source-name fallback and top-level file-class names (including ordinary `@file:JvmName`) are candidates only; they never create links between adjacent frames. No guessing from filename or `Kt` suffix; no multifile or synthetic-name reconstruction. Import remains local; no verified build identity.

### Check Kotlin adapter availability
```sh
archsonde tools list --kotlin-home /path/to/kotlin
```
The `kotlin_analysis` result reports version, family, adapter, missing JARs and status: `ready`, `missing`, `invalid_distribution`, or `unsupported_version`. `verified: false` means no compiler compatibility test was run. The selected distribution is independent of PATH and does not change the project's build settings. The existing desktop toolchains form provides the same option. Kotlin 2.x semantic analysis remains unimplemented.

### External Gradle libraries
The existing `archsonde graph gradle PATH --output graph.json` command includes simple GAV artifact declarations. Open the same graph in Studio and search by group/name/version. Edges show the declared configuration and location. Different requested versions remain separate, not a claim of a selected version or conflict. The existing desktop Gradle operation uses the same analyzer.

The same Gradle operation reads the default version catalog and links simple `implementation(libs.okhttp)` requests as inferred candidates. Catalog and build-script provenance is available on edges in Studio and MCP. Recognized but unresolved simple library references and unsupported catalog entries appear in graph diagnostics. Other DSL forms may be skipped. No Gradle execution is needed.

Search for `gradle_artifact_family` in Studio or MCP to inspect libraries with multiple requested versions. Follow each version to its incoming declaration/reference edges for script locations. The coverage bar shows the number of such groups; this is not a Gradle conflict report.

The Gradle operation also indexes simple `libs.bundles.*` and `alias(libs.plugins.*)` requests. Search for `gradle_bundle` or `gradle_plugin` in Studio or MCP; inspect incoming and outgoing edges for members and the requested apply mode. No plugin execution is performed.

The same Gradle operation now lists literal additive Java/Kotlin source roots. Select a `gradle_source_set` in Studio and inspect incoming `declares_source_root` edges and outgoing candidate file membership. This is not the evaluated Gradle source model.

The existing Gradle graph operation now includes `android_build_type`, `android_flavor_dimension`, `android_product_flavor` and `android_variant` nodes. Select a variant candidate in Studio or MCP to inspect its components and candidate source sets; no build is started.

In the existing Gradle graph operation select an Android variant candidate and inspect outgoing `candidate_variant_dependency` edges. Original configuration, scope and bucket distinguish common, build-type and flavor-specific requests. This is a candidate dependency view, not a Gradle resolution report.

The Gradle operation also displays literal source-root replacement policies. Open `gradle_source_root_policy` in Studio to inspect original declarations and effective/superseded candidates; selecting a variant shows candidate effective roots without discarding the physical files.

### Import a local classpath snapshot
Provide a JSON manifest, replacing these illustrative paths with existing local directories/files. Relative entries are based on the primary directory. Additional directories must be selected explicitly; the desktop operation uses the same fields. Keep the input manifest private. It is not generated by ArchSonde yet.

```json
{
  "schema_version": 1,
  "module": ":app",
  "configuration": "debugCompileClasspath",
  "entries": [
    {"kind": "class_dir", "path": "app/build/classes"},
    {"kind": "jar", "path": "/local/gradle-cache/example.jar"}
  ]
}
```

```sh
archsonde graph classpath /local/project snapshot.json --allow-root /local/gradle-cache --output classpath-graph.json
archsonde graph studio classpath-graph.json --output classpath.html
```

### Export with installed Gradle
Select a trusted project and locally installed Gradle matching the project, with required dependencies already cached. The new desktop form contains the same arguments and an explicit trust checkbox. Build configuration and plugins execute even offline. Keep the exported manifest private, and adjust the allowed roots for the import to match local caches and SDK outputs. The output snapshot must not already exist. Example paths are illustrative.

```sh
archsonde graph collect-classpath /local/project :app debugCompileClasspath --gradle-executable /opt/gradle/bin/gradle --output snapshot.json --trust-build
archsonde graph classpath /local/project snapshot.json --allow-root /local/gradle-cache --output classpath-graph.json
```

### Compare declared and reported versions
Export a new schema-2 snapshot with `graph collect-classpath`, then select a static graph from the same project/revision. In the existing classpath desktop form the optional structure field performs the same operation. Match edges show reported versions, not verified direct resolution. An absent match is not an error; older schema-1 snapshots have no component identity.

```sh
archsonde graph gradle /local/project --output static.json
archsonde graph classpath /local/project snapshot.json --allow-root /local/gradle-cache --structure static.json --output reconciled.json
archsonde graph studio reconciled.json --output reconciled.html
```

### Analyze sources with a compile classpath snapshot
Use the new fields in the existing Java/Kotlin/build forms, or the corresponding CLI options. Select the relevant source directory; the manifest root is separate and defaults to the source directory. Do not combine the manifest with `--class-dir` or `--library`. These example paths are placeholders. Source paths in these graphs are relative to the selected source directory, so do not merge them blindly with a project-root inventory.

```sh
archsonde graph java /local/project/app/src/main --classpath-manifest snapshot.json --classpath-root /local/project --allow-root /local/gradle-cache --output java.json
archsonde graph kotlin /local/project/app/src/main --classpath-manifest snapshot.json --classpath-root /local/project --allow-root /local/gradle-cache --output kotlin.json
```

### Select Android variant sources
The Java/Kotlin/build forms expose source module and source variant fields. Supply the project root, not a source subdirectory, and an explicitly indexed variant. Both fields are required together. The classpath snapshot is optional; when supplied it must describe the matching variant compile configuration. The examples use placeholder paths and a `freeDebug` candidate. Output retains project-relative source paths.

```sh
archsonde graph java /local/project --source-module :app --source-variant freeDebug --classpath-manifest snapshot.json --allow-root /local/gradle-cache --output java.json
archsonde graph kotlin /local/project --source-module :app --source-variant freeDebug --classpath-manifest snapshot.json --allow-root /local/gradle-cache --output kotlin.json
```

### Inspect transitive dependencies
Use the new collect-resolution desktop operation or the corresponding CLI. Select a trusted root project, module, resolvable configuration, installed Gradle, and a new output graph file. The operation requires explicit trust and offline cache availability. Open the resulting graph in Studio or read-only MCP. Example paths are illustrative.

```sh
archsonde graph collect-resolution /local/project :app debugCompileClasspath --gradle-executable /opt/gradle/bin/gradle --output resolution.json --trust-build
archsonde graph studio resolution.json --output resolution.html
```

### Join resolved components and artifacts
Use the optional resolution file field in the existing classpath form. Select a resolution graph and classpath manifest collected for the same module/configuration/revision. The optional static graph preserves declared request links. In Studio follow `candidate_component_artifact` from a resolved component to its archive entry. Example paths are placeholders.

```sh
archsonde graph classpath /local/project snapshot.json --allow-root /local/gradle-cache --structure static.json --resolution resolution.json --output linked.json
archsonde graph studio linked.json --output linked.html
```

### Follow JVM references to libraries
In the existing classpath form select an optional Java/Kotlin source graph analyzed using the same manifest. Use `--source-graph` in CLI. The optional static and resolution graphs retain the dependency chain. Follow `candidate_symbol_artifact` from an external method reference to its archive, then incoming `candidate_component_artifact` to the resolved component. Unmatched references do not prove missing libraries. Only one source graph is supported per operation. Paths below are examples.

```sh
archsonde graph classpath /local/project snapshot.json --allow-root /local/gradle-cache --structure static.json --resolution resolution.json --source-graph java.json --output attributed.json
archsonde graph studio attributed.json --output attributed.html
```

### Experimental FIR on Kotlin 1.9.0
Enable the experimental FIR checkbox in the Kotlin form (or the Kotlin analyzer in build). Default analysis remains K1. Both require a trusted Kotlin 1.9.0 distribution; installed Kotlin 2.x is still rejected rather than silently falling back. Toolchain inventory lists the experimental adapter without certifying its runtime compatibility. The source graph records `compiler_frontend`. Example paths are illustrative.

```sh
archsonde graph kotlin /local/project --experimental-fir --kotlin-home /opt/kotlin-1.9.0 --output fir.json
archsonde graph studio fir.json --output fir.html
```

### Inspect JNI exports
Select a JVM bytecode graph and one or more local `.so` files in the JNI desktop operation. Follow `candidate_jni_binding` from a native declaration to the export, then the incoming containment link to the library. Use matching build artifacts and architecture; no compatibility or actual loading is proven. Example paths are illustrative.

```sh
archsonde graph jvm classes.jar --output jvm.json
archsonde graph jni jvm.json --native-library libexample.so --output jni.json
archsonde graph studio jni.json --output jni.html
```

### Inspect JNI in APK/AAB
Select the new Android JNI operation in the desktop form, a package and one ABI. Optional calls enables existing symbolic DEX invocation analysis. Open the output graph in Studio or MCP. The package is read locally; nothing is installed or executed.

```sh
archsonde graph android-jni app.apk --abi arm64-v8a --calls --output android-jni.json
archsonde graph studio android-jni.json --output android-jni.html
```

### Run the pinned K2 adapter
Use an already installed trusted Kotlin 2.2.20 distribution from the [official release](https://github.com/JetBrains/kotlin/releases/tag/v2.2.20), separate from any project compiler or system default. The desktop Kotlin/build form has an opt-in K2 preview checkbox and existing Kotlin home picker. Do not select the experimental FIR 1.9 checkbox simultaneously. The `preview_available` status only certifies the preflight checks; the pinned adapter is stable for its accepted scope (14/14 on Linux/JDK 17 at `dfc1eb37fdf243ccea647d817a8b3922403d08f5`). The legacy `--k2-preview` flag, status and graph identifier remain for compatibility; K1 is still the default. Inventory exposes `adapter_maturity=stable_pinned`; local distribution preflight does not certify that installation. No tools are downloaded by ArchSonde. Example paths are placeholders.

```sh
archsonde tools list --kotlin-home /opt/kotlin-2.2.20
archsonde graph kotlin /local/project --kotlin-home /opt/kotlin-2.2.20 --k2-preview --output k2.json
```

### Kotlin ↔ bytecode candidates
Compare a clean pinned K2 source graph and an existing JVM or Android binary graph with `archsonde graph compare source.json binary.json --html --output comparison.html` (or choose Compare in the desktop panel and enable HTML). JSON includes a separate `kotlin_binary_candidates` section. A complete candidate owner/name/descriptor must match a unique binary declaration; ambiguous owners, missing declarations and synthetic/bridge methods are not matches. No source/build verification, R8 alias matching or call edges. Ordinary public unannotated nongeneric functions with supported ABI shapes now also receive name candidates. Generic, vararg, override and other unsupported shapes remain uncomparable when a name cannot be established.

The candidate report includes per-source-method coverage, reasons for unprojected methods and input snapshot fingerprints in JSON/HTML. Counts of method nodes differ from counts of distinct identity groups when duplicates occur. Graph hashes identify the supplied snapshots; file-set hashes use recorded hashes of indexed `.kt` files and read DEX entries only. New Android binary graphs also record SHA-256 of the entire APK/AAB/DEX. Archives are copied into a bounded temporary snapshot (up to 512 MiB), hashed and parsed from that same snapshot; earlier saved graphs may omit the hash. This identifies the analyzed artifact bytes, not source/build attestation. Existing Compare desktop form and CLI need no additional option.

### Optional build evidence

Use `archsonde graph compare source.json binary.json --build-evidence build-evidence.json --html --output comparison.html` or select the optional build evidence JSON file in the existing Compare desktop form. The source graph must be a clean pinned K2 graph; select its Gradle module and variant when creating it. The binary graph must be JVM or Android. The evidence format is strict JSON, at most 16 KiB:

```json
{
  "schema_version": 1,
  "kind": "archsonde_build_evidence",
  "source_graph_sha256": "<64 lowercase hex characters>",
  "artifact_sha256": "<64 lowercase hex characters>",
  "module": ":app",
  "variant": "debug",
  "classpath_sha256": "<64 lowercase hex characters>"
}
```

The hashes above are placeholders, not valid values. `classpath_sha256` is optional; if supplied, it must match the source classpath manifest fingerprint for that module and variant. The source graph hash uses the comparison's canonical JSON fingerprint (sorted object keys, preserved array order, ASCII escapes, compact separators), not the raw JSON file hash. The artifact hash is the whole file SHA-256 recorded by the binary analyzer. An external build producer should supply this claim; copying hashes from a comparison only creates a self-consistent claim, not evidence of an actual build. Results: consistent_claim, conflict, insufficient, with per-field checks. Malformed input or unsupported graph pair is rejected. No trust upgrade or signature verification, no build execution, and no change to candidate match counts. Existing comparison without the option is unchanged.

### Capture a claim from an existing APK build

After a normal build, select **Capture build evidence from existing AGP APK metadata** in the desktop panel or run:

```sh
archsonde graph capture-build-evidence /local/project source.json /local/project/app/build/outputs/apk/debug/output-metadata.json --output build-evidence.json
archsonde graph compare source.json binary.json --build-evidence build-evidence.json --html --output comparison.html
```

The source graph must be the clean pinned K2 graph for the selected module and variant. The operation reselects the module with the static Gradle analyzer, checks the indexed Kotlin paths and their current hashes before and after taking an APK snapshot, reads AGP metadata version 3, and hashes the single unfiltered APK named by that metadata. The output directory must be the selected module's conventional `build/outputs/apk` tree. Split APKs, custom output directories, AAB, symlinks and other metadata formats are currently excluded. The resulting JSON is directly compatible with the Compare form. No Gradle invocation, project changes or overwriting an existing output file. This is a post-build observation, not capture during the compiler invocation; Java files, generated inputs, dependencies, build scripts and compile-time classpath are not independently verified, and stale APKs cannot be ruled out. The optional classpath claim is omitted.

### Observe before and after a normal build

For stricter post-build capture, prepare a baseline before starting the build:

```sh
archsonde graph prepare-build-evidence /local/project source.json /local/project/app/build/outputs/apk/debug/output-metadata.json --output baseline.json
# Run the normal trusted build separately.
archsonde graph capture-build-evidence /local/project source.json /local/project/app/build/outputs/apk/debug/output-metadata.json --baseline baseline.json --output build-evidence.json
```

Both operations are available in the desktop panel. The expected metadata path can be entered before the output directory exists. The baseline records the selected Kotlin and Java paths/content hashes (aggregate), the exact source graph, module/variant, metadata path and hashes of existing APKs directly in that output directory (up to 16, 512 MiB total). Final capture requires the same observations and an APK whose bytes differ from every recorded APK, even if a previous APK has been renamed. Identical reproducible builds are deliberately rejected in this mode. This does not detect an older APK copied from elsewhere, transient source changes, or prove that Gradle actually ran; dependencies, generated inputs and build configuration are not independently captured. Preserve baseline.json separately; the emitted claim remains the existing schema and does not attest the observation window. No Gradle execution, project modification or overwrite. Omitting --baseline retains the earlier post-build behavior.

### Observed Gradle build (opt-in)

Use **Run trusted Gradle build and observe compile/package tasks** in the desktop panel, or:

```sh
archsonde graph observe-build /local/project source.json /local/project/app/build/outputs/apk/debug/output-metadata.json --gradle-executable /local/gradle/bin/gradle --trust-build --output build-evidence.json
```

This explicitly runs the trusted project's conventional `assemble<Variant>` task using a locally installed Gradle, not the wrapper. The source graph must be the clean pinned K2 scoped graph. The command takes a baseline, uses a temporary init script to observe `compile<Variant>Kotlin` and `package<Variant>`, requires successful work from both (not skipped or up-to-date), and checks the existing source/APK observation window. Offline, no build/configuration cache, no daemon; timeout 900 seconds. It does not force reruns or delete build outputs. Build logic and plugins execute and can modify files; offline is not a sandbox. The output file must be new. A successful observation adds optional `gradle_observation` to the existing unsigned build evidence JSON; comparison validates its shape and displays the task names and baseline digest, but does not independently authenticate the observation. Requires conventional AGP task names, one unfiltered APK and changed APK bytes; identical outputs are rejected. The API callback is deprecated and not configuration-cache compatible; real Gradle/AGP acceptance is pending. No claim of exact compiler input capture or signature verification.

### Compare Kotlin with a mapped release graph

Use the existing Mapping operation on the binary graph and then Compare with the clean K2 source graph:

```sh
archsonde graph mapping binary.json mapping.txt --output mapped.json
archsonde graph compare source.json mapped.json --html --output comparison.html
```

Both operations already have desktop forms. For a mapped binary graph, the separate Kotlin candidate section uses only supported explicit original owner/name/descriptor aliases, including Kotlin mangled method names containing hyphens. The residual identity is displayed alongside the original one and is never replaced in the binary graph or exact comparison section. No residual-name fallback on mapped graphs (even for declarations without aliases). Synthetic/bridge methods, duplicate identities, ambiguous aliases, unsupported mapping metadata and inlining groups are not promoted to matches. Unsupported R8 metadata currently suppresses method alias matching for the entire mapping. Matching remains an unverified candidate; mapping SHA-256 identifies the supplied mapping, not a verified association with the artifact. No full Retrace, residual-signature transformation or runtime links.

### Studio layouts

The canvas toolbar switches between top-down Tree, Network and Neighbors. Tree follows existing contains or outgoing calls/candidate_call/candidate_calls edges; repeated vertices and cyclic/cross edges are not duplicated in the tree. Network shows existing edges within the selected neighborhood using bounded force relaxation; node colors indicate kinds, not computed communities. Choose depth 1–4; the canvas is limited to 80 vertices and 240 network edges with a truncation notice. Search and refocus to explore the rest. Graphs larger than 80 nodes start at depth 1, otherwise 2; log inspection retains Neighbors as its default. Click/Enter to focus, +/− and Ctrl+wheel to zoom, drag the background to pan and Fit to reset. Regenerate previously exported HTML. No external JS dependencies, network access or Gradle execution.

### Interactive network and mouse controls (UX-02)

Switch to Network or 3D network. Wheel zooms at the pointer, background drag pans in 2D and rotates the 3D scene. Right/middle drag or Shift+background pans. Drag a node to move it, Shift+node drag to move its visible branch (tree children or network contains edges). A click still focuses the node. Hover or keyboard focus displays full name, path, relation counts, up to eight direct children or related nodes and highlights immediate links. Network labels avoid estimated collisions; crowded labels may be hidden. Fit includes moved nodes. 3D uses x/y/z positions with a rotatable orthographic SVG projection, not WebGL. Moves change presentation only. Focus/layout/depth changes reset positions; saved layouts not implemented. Limits remain 80/240; global clustering is pending. Regenerate older HTML files.

### Multi-level 3D (UX-03)

3D Tree follows contains or outgoing call edges; 3D Network uses bidirectional traversal depth and keeps cross edges. Every depth has its own world-coordinate height, dense levels use concentric rings in XZ with staggered heights. Node size subtly reflects camera depth. Branch only switches the current network focus to its corresponding structural tree. UX-02 gestures remain available. Levels represent traversal depth, not invented semantic hierarchy: inventory does not create classes/methods. Orthographic SVG projection can overlap in certain orientations; rotate or zoom. Limits remain 80/240. Regenerate existing HTML.

## Linux/KDE shortcut

From the checkout: `python3 -m archsonde gui install-shortcut`. Or select the install-shortcut operation in the desktop panel. Creates `io.archsonde.ArchSonde.desktop` in XDG applications and the localized Desktop folder with current Python, working directory and language settings. No sudo, network or automatic launch; reruns update managed entries only. Use `--menu-only` if desktop is disabled. If xdg-user-dir is missing, an existing ~/Desktop is required (or install xdg-user-dirs). KDE may prompt for trust on first launch; trust only the file you generated. Reinstall after moving checkout/venv. To remove, delete the two generated files listed in JSON. Windows/macOS and real KDE acceptance remain open.

If desktop launch fails, run `python3 -m tkinter` in the graphical session. On Arch/CachyOS, `tk` is an optional Python dependency (`sudo pacman -S --needed tk` if absent). The CLI now distinguishes a failed Tkinter import from a failed Tk window creation and reports the underlying exception. Offline `graph demo` and `graph explore` do not require Tk.

## UX-R1 — unified Studio window (Qt preview)

`python3 -m archsonde gui launch` now opens Qt Studio (Arch/CachyOS: `sudo pacman -S --needed pyside6 qt6-webengine`; venv: `python -m pip install -e '.[qt]'`). Select project root and mode (Gradle/XML default, inventory, Java or pinned K2) and Analyze. No Gradle build; the existing interactive map appears in the same window, report in memory, explicit HTML export only, no overwrite. Off-the-record WebEngine profile, custom URL scheme and blocked external requests; no HTTP server. Separate Java/Kotlin snapshots, no automatic classpath or merge. All existing operations remain in `gui launch --legacy-tk`; migration, catalog/profiles, Git, partial reanalysis, cancellation and full redesign remain OPEN. Real Qt/KDE acceptance not yet executed.

### UX-R2 — unified analysis and snapshot exchange (preview)
Qt Studio unified mode builds Gradle/XML, adds Java/.kt analyzers only when present, and uses existing `merge_snapshots`; .kts is not Kotlin source. Supply pinned Kotlin 2.2.20 for .kt, optionally Java from JDK 17. No automatic build/classpath; partial evidence and provenance retained. Stage status, Repeat analysis repeats last successful request, failed analysis retains previous map. Open JSON loads an existing graph; Save graph explicitly exports ordinary JSON for CLI/MCP without overwriting. No autosave. SQLite catalog, Git forms and remaining operations still to migrate; graphical acceptance open.

### UX-R3 — Projects tab (preview)
Configure path/analyzer/JDK/Kotlin on Architecture, then Projects → name → Save current settings. Settings are separate in `~/.archsonde/studio-profiles.sqlite3` (or ARCHSONDE_CONFIG_DIR), contain no graph, do not execute analysis. Apply only fills form; delete does not delete sources/snapshots. Explicit Save current graph uses the existing SQLite snapshot catalog, default `~/.archsonde/catalog.sqlite3`; select existing CLI database if needed. Name ASCII 1–64, same name shares history, confirmation required. Empty name lists latest; named lists history; 30 per page. Open exact digest without rescanning. Catalog I/O runs in worker; saving supports single source graphs, not flattened workspace/demo. Existing multi-project catalogs open without writing; composition editor and CLI classpath profile migration remain OPEN. Qt/KDE acceptance OPEN. Next UX-R4 — Git history in same window.

### UX-R4 — Git tab (preview)
In the same window select Git → repository root (or Use current project) → operation. History: one revision, all local branches or first-parent renames. Commit files: explicit merge parent number. Diff: BEFORE/AFTER, path and optional old path. Blame: path and ref. Revision comparison: two compatible JSON snapshots and their selected Git revisions; unified not supported yet, provenance not verified. Separate WebEngine view and RAM slot retain the architecture map during Git requests. Repeat Git request and explicit JSON/HTML export; diff/blame contain private text and require export confirmation. No checkout/fetch/build/autosave. Legacy Tk retains three-pane direct navigation; Qt context actions and automated revision snapshot preparation remain OPEN. Qt/KDE and integration acceptance OPEN. Next UX-R5 — screen architecture.

### Screen map
Build a Gradle/XML or unified graph → Screens tab → Build screen map. Projection uses the current snapshot without rescanning or saving, Screen architecture relation selected by default; choose Navigation separately. CLI: `python3 -m archsonde graph studio architecture.json --screens --output screens.html`. New architecture invalidates previous screen map; Git remains separate. No screenshots, runtime nesting or actual back stack yet; source class links are candidates. Explicit HTML export.

### Explore a single screen branch
On Screens, search by name, path, kind or ID. The first 200 matches appear; narrow the filter if needed. Select an exact root and Build screen map. All screens returns to overview. A branch includes directed reachable screen relations and ancestor context only. Navigation and Screen architecture remain separate Studio relations. CLI and agent workflow:
```sh
archsonde graph screens architecture.json --section roots --limit 30
archsonde graph screens architecture.json --root EXACT_ID --section nodes
archsonde graph screens architecture.json --root EXACT_ID --section edges
archsonde graph studio architecture.json --screen-root EXACT_ID --output screen.html
```
MCP `list_screen_nodes` accepts section, root, limit, offset; check graph_sha256 and next_offset. No filesystem path inputs; only startup-selected snapshot, no execution. GUI does not automatically save graphs.

### Go to source
Select a node in Architecture or Screens and click Go to source. For the current local analysis, a read-only UTF-8 excerpt with line numbers (up to 20 lines before/after recorded line) appears in Source; Back to map does not rescan. Java/Kotlin/XML/Gradle supported; if the file-node SHA-256 differs, no text is displayed. Without a hash, current text is unverified. Saved JSON/SQLite and workspace show coordinates only. Explicit CLI request:
```sh
archsonde graph source-location architecture.json EXACT_NODE_ID
archsonde graph source-location architecture.json EXACT_NODE_ID --project-root /path/to/trusted/project
```
The second form includes local source text in JSON; do not share with agents without approval. MCP `get_source_location` returns coordinates, status and graph_sha256, never reads files. Preview requires POSIX dir_fd/O_NOFOLLOW; 512 KiB file and 64 KiB excerpt limits; indexed regular UTF-8 files only, no symlinks. External IDE integration and multi-project text preview remain open.

### Nested Binder Bundle
Fresh Java graph supports `bundle[user:bundle[id:long;name:string];version:int]`: one child level, eight total keys, exact putBundle/getBundle and contiguous final locals. Rebuild both sides and use existing `graph android-dispatches --binder-parcel-status mismatch_candidates` and `--binder-reply-status mismatch_candidates` filters (MCP `list_android_dispatches`), sequence edge fields and existing statuses. Extra writer keys allowed; absent/differently typed consumed keys are incompatibility candidates. Opaque vs structured stays partial. FIR/K2 also extract nested forms in preview. Parcelable, ClassLoader overload and runtime are not covered. Reduced FIR probe 13/13; full Java/FIR/K2 acceptance open.

S03.2 — bounded local JSON import (4 MiB, regular file, duplicate-key rejection), `graph runtime-screens SNAPSHOT [--root ID --limit N --offset N --output FILE]`, generated legacy Tk form and Qt Screens / Runtime (imported) tab. The separate tree retains exact instance IDs and absolute depths, supports selected branch, all and clear; import in worker, RAM only, no project graph changes or automatic device access. Failed import preserves prior observation. Sample `tests/fixtures/runtime-screen-example.json` is synthetic. 5/5 isolated import regressions on Linux/Python 3.13.5; local core blob 7c98636, importer e60b955, test 2be8dbd. CLI integration regression added but not run; Qt/KDE and full repository acceptance OPEN (DNS and PySide6 unavailable). No live collector, screenshots, runtime source correspondence or MCP exposure yet.

S03.3a — source-drop debug screen collector under `sdk/android-screen` (Apache-2.0). Explicit main-thread capture of one live debuggable AndroidX FragmentActivity; iterative child FragmentManager traversal, reference identity, capture-local IDs, schema v1 JSON in memory. No automatic capture, persistence, transport, manifest component or target modifications. Source files belong in src/debug only. Pure JVM harness 10/10 PASS (JDK 21.0.12.1, javac --release 8), Python JSON parse passed; tested core/test blobs `f04f2af`/`ca71a33`. Added Python/JVM import integration test; not run on full checkout (DNS). AndroidX adapter not compiled against real SDK; device, API24, release exclusion and performance OPEN. Framework fragments, multiple process activities, back stack, screenshots and ADB transfer remain pending. See [SDK guide](../../sdk/android-screen/README.md). Next: debug-app acceptance, explicit transfer and S03.4 read-only agent queries.

For local development agents, start with root `AGENTS.md`, the authoritative roadmap section and relevant specialist SKILL.md. Before publishing, verify `dev` HEAD, test evidence and RU/EN synchronization; preserve parallel work. Binder MCP arguments are `binder_parcel_status` and `binder_reply_status`; CLI requires positional GRAPH and `--binder-parcel-status` / `--binder-reply-status`.

### Parcelable (first stage)
Java analyzer recognizes `writeTypedObject` / `readTypedObject(Type.CREATOR)` (Android API 23+), records `typed_object[Ldemo/Item;]` in existing request/reply sequence fields. Final nongeneric classes and direct public static final exact Creator, flags 0/1. Rebuild both snapshots. Filters `graph android-dispatches GRAPH --binder-parcel-status partial_evidence` and `--binder-reply-status mismatch_candidates`; MCP `list_android_dispatches` with corresponding binder_*_status. Matching type names are partial evidence; difference is a candidate, not a runtime defect. writeToParcel/createFromParcel bodies, Kotlin, ClassLoader and ordinary writeParcelable/readParcelable remain unsupported. [Android Parcel API](https://developer.android.com/reference/android/os/Parcel).

### S03.4 — read-only imported runtime observations

Start MCP with an explicitly selected graph and observation (both trusted local files):

```sh
archsonde mcp serve GRAPH --runtime-snapshot OBSERVATION.json
archsonde graph runtime-screens OBSERVATION.json --root f2 --limit 30 --offset 0
```

Discover `list_runtime_screens` via tools/list. It accepts only `root` (exact capture-local instance ID, optional), `limit` (1–100, default 100), `offset` (0–4096, default 0). Omit root to page the imported forest; Activity rows are roots. Follow next_offset; absolute depth and parent_id are preserved even for a focused branch. CLI and MCP share validation/query/hash; MCP omits the potentially large roots array and returns root_count instead. observation_sha256 is the canonical normalized observation hash, not a signature or proof of provenance. Keep it separate from graph_sha256. graph_summary reports runtime_observation_loaded; absent selection is an explicit tool error. Legacy Tk MCP configuration form has optional runtime snapshot picker; use an absolute path. Only startup reads the selected file; it is frozen in memory and never changed by queries. No arbitrary path, device, network, screenshot pixels, capture, live updates or unsaved Qt access. Source candidates and screenshot metadata are separate tools (S03.5/S04.3). Imported evidence is incomplete and unverified; equal class names are not instance identities. Select the observation only with operator approval before handing its class/package/PID/time metadata to an agent.

### S03.3b — explicit transfer from an authorized Android debug app

After the approved debug action returns a capture, explicitly write its UTF-8 JSON to a fresh private file `files/archsonde-screen-NAME.json` on a worker thread (NAME: 1–64 ASCII letters, digits, underscores or hyphens). Use an already connected and authorized ADB device. Example for a synthetic debug app:

```sh
archsonde device pull-screen --serial emulator-5554 --package com.example --name archsonde-screen-test.json --output observation.json
archsonde graph runtime-screens observation.json
````

Without --output, pull-screen emits the original schema-v1 object to stdout; explicit output never overwrites. Qt Studio → Screens → Runtime (imported) → Import from ADB: specify serial, debug package and filename, confirm. The worker loads directly into RAM; no required file save, no static graph change, failed import retains previous observation. Legacy Tk exposes the CLI operation too. The command uses ADB exec-out run-as for one restricted private filename, validates package equality and JSON schema, limits read to 4 MiB with a 20 s deadline plus cleanup. No root fallback, automatic connection/discovery, app execution, remote deletion, capture or agent-initiated device access. Existing MCP consumes only explicitly selected local files. Package match and validation do not authenticate capture provenance. Live device acceptance remains OPEN.

### S03.5 — imported runtime instance → source class candidates

```sh
archsonde graph runtime-source GRAPH.json OBSERVATION.json f2
archsonde mcp serve GRAPH.json --runtime-snapshot OBSERVATION.json
```

Discover `get_runtime_source_candidates` through tools/list; pass instance (capture-local ID), limit (1–10), offset (0–100000). CLI uses the same query. Exact JVM binary names including nested dollar names match recorded javac/K1 descriptors or FIR reference ClassId; simple names, filenames and binary-only declarations are not guessed. Semantic Java/Kotlin, unified source and visible workspace graphs supported. Result includes separate observation_sha256 and graph_sha256, instance, status (unique_candidate, ambiguous_candidates, unmatched, unsupported_graph), total, items and next_offset. Each candidate has static node ID, relative source path, recorded line, project ID, identity evidence and module ID only for a unique recorded file/module containment relation. A module candidate is not a resolved Gradle variant. A single name match does not prove APK/build identity, class-loader identity, runtime subtype or current file content. No automatic reading of source files, edits, capture or device operation. Use existing get_source_location / graph source-location separately for metadata and explicitly approved local preview.

Qt: select an imported runtime instance → Source candidates. Existing Source tab shows metadata for the first bounded page, with a warning and back navigation. Multiple candidates are not silently resolved; use CLI/MCP for additional pages. Runtime and source graphs remain separate and in RAM unless explicitly exported. No verified runtime-to-source correspondence; see S04 for manually attached screenshots.

### S03.5b — navigate to an explicitly selected runtime source candidate

In Qt Studio, import the runtime observation, select an instance and click Source candidates. The Source tab lists the bounded page and a selector with no default candidate. Choose the exact static node (path, line, project and node ID) and click Open selected candidate. First page / Next page follow the existing query's next_offset; the range is displayed. Duplicate class names are never auto-resolved. The class-name-only warning remains visible even when a source file hash matches. A saved/imported graph or workspace exposes only snapshot coordinates; a current single-project local analysis can explicitly open the existing bounded source preview. Changed hashes, missing/ambiguous files and unsupported secure local preview retain the existing source-location restrictions. Replacing either graph or observation, or clearing the observation, invalidates selection and previous runtime source content; failed imports preserve the previous state. No source writes or automatic export. CLI/MCP equivalents are unchanged: query graph runtime-source / get_runtime_source_candidates with instance and pagination, then graph source-location / get_source_location for the selected static ID. MCP does not return source text. Explicit local CLI --project-root is a separate approved action. S03.5-M02 GUI acceptance OPEN.

### S04.1 — manually attached screenshot for an imported instance

In Qt Studio → Screens → Runtime (imported), select the exact Activity/Fragment instance ID and click Attach or replace PNG. The selected image is previewed next to the tree, with a PNG marker and original dimensions/hash. Remove attachment removes only the selected in-memory association. Separate instances of the same class have independent images. Branch filtering and static graph reanalysis preserve attachments for the current observation; successful new observation import and Clear discard them. Failed image validation or import preserves previous data. No automatic save or export, source/device access, screenshot capture, crop, overlay inference or proof of fragment visibility.

Supported input: static noninterlaced 8-bit RGB/RGBA PNG, max 16 MiB, each side ≤4096, ≤8,388,608 pixels (3840×2160 supported by the format limit), ≤4096 chunks. CRC, bounded zlib output, filter bytes and chunk structure validated; unsupported critical chunks, animation and tRNS rejected. Ancillary metadata is removed from the display PNG; color-management fidelity is not guaranteed. Original file is not modified. RAM budget: 64 images and 64 MiB sanitized PNG bytes plus bounded thumbnails. A manually chosen image is unverified evidence; time and actual instance origin are not authenticated.

```sh
archsonde graph runtime-screenshot observation.json f2 screenshot.png
archsonde graph runtime-screenshot observation.json f2 screenshot.png --output metadata.json
```

This command validates the explicitly selected observation, instance and PNG and returns only metadata: observation_sha256, capture_id, instance_id, image_sha256 (original bytes), display_sha256 (sanitized PNG), width, height, evidence=operator_attached_image and verified=false. No image bytes or path in JSON; optional output never overwrites. The legacy Tk form also exposes this metadata operation. It does not persist an attachment session or create a manifest. Do not send private images to agents by default. Agent use of CLI requires operator approval for the exact file; no image attachment or arbitrary file access in MCP, registry unchanged. S04-M01 graphical/CLI acceptance OPEN; portable manifest and metadata-only MCP queries are later steps.

### S04.2 — explicit export and import of screenshot sets

In Qt Studio → Screens → Runtime, import the original observation, attach PNGs, then choose Export screenshot set. Select a new JSON filename. Later import the same observation and choose Import screenshot set; confirm replacement if attachments already exist. An unsuccessful import preserves the entire previous set; successful import replaces the set, displays all instances and keeps the static graph and observation unchanged. A new observation import still clears attachments. No autosave. The JSON file contains actual sanitized PNG bytes encoded in base64; it is private, not a metadata-only report. Keep the original observation separately. The set requires matching capture_id and canonical observation_sha256 (not merely equal instance IDs).

```sh
archsonde graph runtime-images-pack observation.json --attachment f2=screen2.png --attachment f3=screen3.png --output screenshots.json
archsonde graph runtime-images-inspect observation.json screenshots.json
```

Each --attachment is an explicit INSTANCE=PNG argument (quote it for paths with spaces). Pack writes a new file and reports metadata on stdout; inspect validates the entire set and returns metadata only, optionally --output NEW.json. No original image paths stored or read from the bundle. Version 1 contains the observation digest, capture ID, per-instance metadata and sanitized PNG bytes. Enforce 64 images, 64 MiB sanitized bytes and a bounded encoded JSON file (~86.4 MiB), strict keys, unique IDs, dimensions and display hashes; the original image_sha256 is carried as unverified metadata because original bytes are not stored. No signature or proof of provenance. Image content may still contain secrets despite stripped metadata. Do not publish bundles. MCP does not expose image pixels or unsaved Qt state; see S04.3 for metadata; agent CLI operations require explicit approval for selected files. S04-M02 OPEN.

### S04.3 — screenshot metadata for agents (read-only MCP)

With operator approval for all three local files, start the server:

```sh
archsonde mcp serve graph.json --runtime-snapshot observation.json --runtime-images screenshots.json
archsonde graph runtime-images-inspect observation.json screenshots.json --instance f2
```

The screenshot set is optional, but requires --runtime-snapshot. The server fully validates the selected set against the observation before starting stdio, then retains only frozen metadata; no PNG bytes or local paths in the index. Use graph_summary.runtime_images_loaded to distinguish no selected set from an empty selected set. Discover `list_runtime_screenshots` via tools/list; call with {} for all attachments (max 64) or {"instance":"f2"} for one exact capture-local ID. Unknown IDs and other argument names are rejected; a known instance without an image returns an empty attachments list. No pagination needed for this bounded set. Output matches CLI inspect with optional --instance, including capture_id, observation_sha256 and per-instance dimensions, original/display hashes, evidence=operator_attached_image or operator_attached_adb_display, verified=false. Compare observation_sha256 with list_runtime_screens and get_runtime_source_candidates, not graph_sha256. A match is not proof of visibility, timing, source/build identity or original image authenticity. No image bytes, paths, source text, device control, new capture, network or unsaved Qt state can be queried. Changing the selected files requires restart. Legacy Tk MCP configuration accepts both explicit paths, resolves them to absolute paths, and refuses bundle-only selection. No automatic agent access to local files. S04-M03 and AGENT-01-M01 OPEN.

### S04.4a — explicit ADB display capture

With operator approval, display an authorized test screen on the already authorized device. Import its observation, select an Activity instance (not a Fragment), enter the exact device serial and choose Capture device display in Qt. Confirm the dialog; this captures the **entire default device display**, potentially including other applications. No root, connection/discovery, input, launch, repeated capture or protection bypass. The result is attached in RAM; no automatic export. Failed or declined capture preserves the previous attachment. Fragment capture is intentionally disabled; a whole-display image cannot establish Fragment view bounds or visibility.

```sh
archsonde device capture-screen observation.json a1 --serial emulator-5554 --output new-screens.json
archsonde graph runtime-images-inspect observation.json new-screens.json --instance a1
```

The CLI explicitly creates a new local screenshot bundle (never overwrites); stdout is metadata only. ADB runs one bounded `adb -s SERIAL exec-out screencap -p` (20 s, 16 MiB), then existing PNG validation. No temporary device file. Output may be unsupported PNG, black/blank or contain protected content omissions, especially with video/secure windows. Do not bypass Android or DRM protection. The existing v1 bundle now also accepts evidence=operator_attached_adb_display only for Activity IDs; verified=false. Older locally attached images retain operator_attached_image. Display capture time, package/foreground window, Activity correspondence and build identity are not authenticated. Device serial is not recorded in the bundle. Older ArchSonde versions may reject this new evidence value. MCP metadata tool unchanged; it can report the new value from an explicitly selected validated bundle, not execute capture. Agents must not execute the command automatically; obtain operator approval for this exact device/display, observation, instance and destination before any capture. Qt and legacy Tk require confirmation. Never publish private screenshots. S04-M04 OPEN (real ADB and graphical acceptance). Android reference: https://developer.android.com/tools/adb ; https://developer.android.com/about/versions/14/features/screenshot-detection .

### S04.4c — transfer a Fragment observation and its image together

Copy all three SDK Java files into the debug source set (see SDK integration). From the approved main-thread capture obtain FragmentImage, then call `result.transferBytes()` on an approved worker. It returns a single binary ASF v1 envelope in RAM. For explicit export only, write the bytes to a new file in the private files directory of the debug app, named `archsonde-fragment-NAME.asf` (NAME: 1–64 ASCII letters/digits/underscore/hyphen). Use exclusive creation (e.g. File.createNewFile before writing), do not reuse an existing filename; do not transfer until writing finishes. No SDK auto-save, listener, network or deployment.

Format: ASCII magic ARCHSONDE-FRAGMENT-1 followed by LF, three unsigned big-endian 32-bit lengths (UTF-8 observation JSON, ASCII instance ID, PNG), the three payloads in order and 32-byte SHA-256 over header and payloads. Observation ≤4 MiB, ID ≤128 bytes, PNG ≤16 MiB, total ≤20 MiB + 193 bytes; PNG profile and SDK pixel limit (2,073,600 pixels) still apply. The checksum detects corruption, not authenticity or deliberate re-signing. The decoder validates the whole envelope before returning a new observation and attachment set. No path or serial embedded. Raw envelope may contain private pixels and PNG metadata; keep local. Display PNG is sanitized.

Qt Studio → Screens → Runtime: **Import Fragment SDK file…** for a local ASF, or fill the authorized device serial, package and separate ASF filename, then **Import Fragment SDK from ADB…** and confirm. ADB reads only that file via exec-out run-as, bounded by the envelope size and 20 seconds; package must match. No capture, app execution, root, deletion, discovery or fallback. On success the entire observation and one image replace the prior runtime session and the exact Fragment is selected, ancestors expanded. On failure previous session is unchanged. Save observation and Export screenshot set are separate optional actions; no automatic export. Static graph stays unchanged.

```sh
archsonde device pull-fragment --serial emulator-5554 --package com.example --name archsonde-fragment-test.asf --output fragment.asf
archsonde graph runtime-fragment fragment.asf
archsonde graph runtime-fragment fragment.asf --section observation --output observation.json
archsonde graph runtime-fragment fragment.asf --bundle-output screenshots.json
archsonde graph runtime-images-inspect observation.json screenshots.json
```

Pull requires a new output file, prints metadata only. Inspect returns metadata by default or the original schema-v1 observation with --section observation; --bundle-output creates a new sanitized screenshot JSON, mutually exclusive with --output. Never overwrite existing files. The v1 screenshot set accepts imported_sdk_fragment_view only for Fragment and within SDK dimensions. verified=false; older readers may reject the new evidence value. The SDK render is not a compositor screenshot or proof of visibility/build identity. Existing MCP list_runtime_screenshots can report this evidence from the explicitly selected exported observation/bundle; no new MCP tool, no pixels or access to ASF/device. Agent CLI access to an ASF or device requires explicit permission for the exact input/output. S04-M06 OPEN (Android/device, full CLI/Qt/MCP acceptance).

### S04.5a — native runtime thumbnail tree

Open Screens → Runtime (imported) and import an observation, optionally attach PNGs or import an ASF / screenshot set. The tree displays a thumbnail beside each attached instance, not each class; rows without images remain compact. Choose Compact tree (PNG markers only), Small / Medium / Large thumbnails (96/160/240 px maximum width). The preview column is next to the class column, and the splitter allows resizing the tree and detail pane. Horizontal scrolling, column resizing and branch isolation help with very deep nesting.

Find a class name or instance ID using the search field and Find next (Enter). Search is case-insensitive within the current branch, wraps, and reveals ancestors of the exact selected ID. Only selected branch and All screens preserve the selection and remembered expansion of other branches within the same observation. Replacing its screenshot set preserves the branch and selection; a new observation resets tree state even if its IDs coincide. Click the chosen row to see the existing larger preview and use Source candidates to inspect static class candidates. Switching thumbnail size only changes presentation, not the graph, selection or hierarchy. No new image decoding, file reads, persistence or agent action is triggered by navigation. Images are unverified; no inference of visibility or rendering order. CLI/MCP already provide the same underlying data with runtime-screens, runtime-images-inspect, list_runtime_screens, list_runtime_screenshots and get_runtime_source_candidates. No new data contract. Native tree preview implemented; actual Qt acceptance S04-M07 OPEN. See S04.5b for the implemented canvas preview; automatic semantic zoom remains planned.

### S04.5b — interactive runtime screen map (preview)

In Screens → Runtime select Screen map instead of Native tree. Cards show the class, capture-local instance ID, absolute depth, sanitized preview when attached, and unverified evidence marker. Connections mean parent/child containment in the imported observation only; they do not imply method calls, navigation, visibility or draw order. Full class name and attachment evidence are in the tooltip. Click a card to select the same native-tree row, update the detail preview and enable the existing Source candidates action when a static graph is loaded. The native tree remains the keyboard-accessible alternative.

Drag the background to pan, use the wheel or +/− to zoom, and Fit map for an overview. Choose Expand children / Collapse children for the selected card. Search by class/ID or select an instance in the native tree to reveal its path, including deep or omitted nodes. Only selected branch / All screens use the same branch selection. Positions are computed once per observation using leaf intervals and absolute depth, and remain stable during disclosure. The canvas shows at most 160 cards; the selected ancestor path (up to 129 cards) has priority, then its expanded direct children and other expanded branches. The counter reports shown/total within the branch and each card reports omitted direct children. Wide trees can have large gaps; use branch isolation and search. This is bounded disclosure, not full automatic semantic zoom; individual branch dragging, free-layout editing, method-level cards and full UX-R8 semantic zoom remain planned. Zoom and panning do not modify the graph or decode PNG again. New observation clears old canvas data; hidden canvas releases replaced/removed images. No automatic capture, file access or persistence. No new CLI/MCP data contract: use the existing runtime, screenshot metadata and source-candidate tools. Actual Qt interaction, DPI, performance and visual acceptance S04-M08 OPEN.
