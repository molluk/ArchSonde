# User guide

[Installation](getting-started.md) · [Connect skills and use them with agents](agents.md) · [Roadmap](roadmap.md)

Developer Preview on dev. This guide describes implemented operations, not all planned features. No AI model is required for deterministic analysis.

## 1. Start and analyze

From the installed environment or trusted checkout root:

```sh
python3 -m archsonde --lang en gui launch
```

1. Open Architecture. Click Demo to try the interface without a target project, or browse to an approved project root.
2. Select an analysis mode. Start with Gradle / Android XML; it does not run Gradle. For Java use a selected JDK 17+; Kotlin uses pinned K2 2.2.20 (select its installation); unified mode combines Gradle, Java and Kotlin evidence with the required toolchains. Inventory is filenames/structure only. Missing classpath and diagnostics limit semantic analysis.
3. Click Analyze. The map opens in the same window; inspect nodes and relationships, search, zoom/pan, isolate a branch and open source coordinates. Use Repeat analysis to rebuild the last request. Save graph (JSON) and Export HTML are optional, independent of analysis. Saved HTML may contain private architecture; do not upload it.
4. On Projects, save a named form profile for repeated use or explicitly Save current graph to the local snapshot catalog under a stable project name. Reopen from the catalog; each save appends history, not an automatic background analysis. Open JSON restores a graph snapshot, not its original source tree.

## 2. Choose the correct mode

| Goal | Mode / command | Limits |
|---|---|---|
| Inventory | File structure / project scan | No call resolution |
| Modules, XML and navigation | Gradle / Android XML | Literal declarations and candidates; no build |
| Java calls | Java (JDK) | Static targets, limited classpath |
| Kotlin calls | Kotlin K2 2.2.20 | Experimental, partial |
| Mixed Android architecture | Gradle + Java + Kotlin K2 | Unresolved candidates retained |
| APK/AAB/JAR/DEX | CLI graph binary or graph jvm | Declared/bytecode evidence, not runtime dispatch |

For all CLI operations use `python3 -m archsonde --help`, `graph --help`, `project --help`, or the individual action help. CLI and the optional legacy Tk operations form (`gui launch --legacy-tk`) also expose operations not yet migrated into native Qt.

## 3. Screen architecture and runtime

In Screens → Static, build the screen map of the current graph, search/select a root and build its branch. XML nesting and candidate class relations are not actual runtime containment. Source coordinates come from the current graph.

In Screens → Runtime (imported), choose Import observation with an approved schema-v1 JSON. Try the synthetic `tests/fixtures/runtime-screen-example.json` from the checkout. Expand Activity and child Fragments, select a row and Only selected branch; All screens restores the tree. Instance IDs are local to one observation, repeated classes remain separate.

Select Source candidates to compare with the current semantic graph. Choose a candidate explicitly and open coordinates/approved local preview. An exact class name or file hash does not prove build identity.

Attach or replace PNG on the selected row, or select Activity, enter authorized ADB serial and confirm Capture device display. The latter captures the whole display, not a Fragment. PNGs are unverified, memory-only until explicit Export screenshot set. To restore, import the same observation first, then Import screenshot set; a new observation clears attachments. Capture and transfer are opt-in; see [debug SDK](../../sdk/android-screen/README.md). No automatic deployment, device access or protected-content bypass.

## 4. Git, logs, comparison and multiple projects

Git tab reads approved local repository history; choose file/history/diff/commit mode and refs, then run. Compare architectural snapshots using CLI revision-diff or compare; snapshots must match the intended revisions. Log correlation, APK analysis, workspace links and Android contract inspection are available in CLI/legacy Tk; see [detailed commands](getting-started.md). Log candidates are not a causal trace. The native Qt migration is not complete.

```sh
python3 -m archsonde graph gradle /approved/project --output graph.json
python3 -m archsonde graph studio graph.json --output architecture.html
python3 -m archsonde graph screens graph.json
python3 -m archsonde graph audit graph.json EXACT_NODE_ID --section issues
python3 -m archsonde logs analyze graph.json approved.log --output logs.json
python3 -m archsonde graph compare before.json after.json --output comparison.json
```

Use new output filenames; no overwriting. Replace EXACT_NODE_ID with an actual graph ID; do not guess. For agents explicitly save an ordinary graph JSON; unsaved Studio data and SQLite catalogs are not MCP inputs. See [agent guide](agents.md).

## 5. Problems and safe use

- Missing Qt: use the same interpreter that has PySide6/QtWebEngine; see installation. CLI works without Qt.
- No screen nodes: use Gradle/XML or unified mode and rebuild the map after analysis.
- No source candidate: inspect class names, scope and frontend diagnostics; no false identity inference.
- New project changes: Repeat analysis and save a new revision only if desired. A stored snapshot does not update itself.
- For device features use only an authorized test device and explicit consent; never bypass secure content. Do not send corporate sources, logs, screenshots or graph data to an external model without approval.

For maintainer verification, see [testing](testing.md). Real Qt/device/cross-platform and agent acceptance remains open.

SDK preview: an explicitly selected Fragment object can produce a software View PNG and its exact ID from the same observation. See [SDK instructions](../../sdk/android-screen/README.md#s044b--explicit-fragment-view-capture-sdk-preview). Use the new ASF transfer workflow below; no device/AndroidX acceptance yet.

SDK ASF import: in Runtime, open a local .asf or explicitly read a private file from the authorized device. The tree and image load together, exact Fragment selected. Save observation and Export screenshot set only if desired. See [S04.4c](getting-started.md#s044c--transfer-a-fragment-observation-and-its-image-together).

### S04.5a — native runtime thumbnail tree

Open Screens → Runtime (imported) and import an observation, optionally attach PNGs or import an ASF / screenshot set. The tree displays a thumbnail beside each attached instance, not each class; rows without images remain compact. Choose Compact tree (PNG markers only), Small / Medium / Large thumbnails (96/160/240 px maximum width). The preview column is next to the class column, and the splitter allows resizing the tree and detail pane. Horizontal scrolling, column resizing and branch isolation help with very deep nesting.

Find a class name or instance ID using the search field and Find next (Enter). Search is case-insensitive within the current branch, wraps, and reveals ancestors of the exact selected ID. Only selected branch and All screens preserve the selection and remembered expansion of other branches within the same observation. Replacing its screenshot set preserves the branch and selection; a new observation resets tree state even if its IDs coincide. Click the chosen row to see the existing larger preview and use Source candidates to inspect static class candidates. Switching thumbnail size only changes presentation, not the graph, selection or hierarchy. No new image decoding, file reads, persistence or agent action is triggered by navigation. Images are unverified; no inference of visibility or rendering order. CLI/MCP already provide the same underlying data with runtime-screens, runtime-images-inspect, list_runtime_screens, list_runtime_screenshots and get_runtime_source_candidates. No new data contract. Native tree preview implemented; actual Qt acceptance S04-M07 OPEN. See S04.5b for the implemented canvas preview; automatic semantic zoom remains planned.

### S04.5b — interactive runtime screen map (preview)

In Screens → Runtime select Screen map instead of Native tree. Cards show the class, capture-local instance ID, absolute depth, sanitized preview when attached, and unverified evidence marker. Connections mean parent/child containment in the imported observation only; they do not imply method calls, navigation, visibility or draw order. Full class name and attachment evidence are in the tooltip. Click a card to select the same native-tree row, update the detail preview and enable the existing Source candidates action when a static graph is loaded. The native tree remains the keyboard-accessible alternative.

Drag the background to pan, use the wheel or +/− to zoom, and Fit map for an overview. Choose Expand children / Collapse children for the selected card. Search by class/ID or select an instance in the native tree to reveal its path, including deep or omitted nodes. Only selected branch / All screens use the same branch selection. Positions are computed once per observation using leaf intervals and absolute depth, and remain stable during disclosure. The canvas shows at most 160 cards; the selected ancestor path (up to 129 cards) has priority, then its expanded direct children and other expanded branches. The counter reports shown/total within the branch and each card reports omitted direct children. Wide trees can have large gaps; use branch isolation and search. This is bounded disclosure, not full automatic semantic zoom; individual branch dragging, free-layout editing, method-level cards and full UX-R8 semantic zoom remain planned. Zoom and panning do not modify the graph or decode PNG again. New observation clears old canvas data; hidden canvas releases replaced/removed images. No automatic capture, file access or persistence. No new CLI/MCP data contract: use the existing runtime, screenshot metadata and source-candidate tools. Actual Qt interaction, DPI, performance and visual acceptance S04-M08 OPEN.
