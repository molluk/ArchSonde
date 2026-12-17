# Screen architecture map

Current phase S01: static XML inventory, fragment slots, include candidates, resource variants and module attribution (resource owner only). Search in existing Studio; tree depth up to 32 within existing node budget.

Planned:
- S02: Activity/Fragment class identity and layout binding (setContentView, inflate, ViewBinding, DataBinding, Compose), navigation XML, FragmentManager/childFragmentManager operations, Leanback and custom hosts. Never infer ownership from a file name.
- S03: authorized local debug runtime capture with separate Activity/window, FragmentManager instance tree, lifecycle, back stack, View parent and bounds, overlays/dialogs, measured z-order when available. Device/session/time and app build provenance. No production instrumentation by default.
- S04: local screenshot association with instance bounds, full-window capture and cropped visible region; distinguish occluded, offscreen, no-view and unavailable, never reconstruct hidden pixels or represent a composite crop as an isolated Fragment. SurfaceView/DRM/FLAG_SECURE may be blank; respect protection. Manual screenshot import with explicit provenance.
- S05: dedicated vertical screen map and layer stack, lazy expansion, module/class source jump, separate navigation and composition edges, revision/session comparison, export and agent skill/MCP access.

A class definition, fragment instance, XML declaration, layout resource and captured screen state are separate identities. Activity ownership, containment, back stack, navigation and visual overlap are different relationships. For twenty or more stacked fragments, use collapsed groups, search, focus, breadcrumbs, a layer list, visibility filters and viewport virtualization instead of a full expanded tree. Do not claim exact runtime reconstruction from source.


Persistence: use workspace refresh to retain prior XML snapshot and rebuild the selected project's Gradle graph. Screenshot/annotation storage and stable class/instance identity across captures are planned, not yet implemented. Do not silently reattach historical images to changed XML nodes.

S02 first layer: Activity and named fragment XML declarations to class candidates on clean merged source graphs (JVM descriptor or FIR/K2 ClassId); single-line R.layout arguments to setContentView/inflate, candidate resources and unique exact semantic API call attribution (Java/K1). Existing Studio screen relation. No proof of inheritance, selected R namespace, runtime ownership or revision equivalence. Cross-module/custom roots, FIR layout-call proof, navigation XML, FragmentTransaction/childFragmentManager, ViewBinding/DataBinding and Compose remain open.

S02 Navigation XML: conventional res/navigation[-qualifier] declarations, nested navigation, fragment/activity/dialog destinations, local action target and direct start destination candidates, include variants and named NavHostFragment graph attribute. Dedicated Studio Navigation relation distinct from screen containment; destination class candidates use merged semantic graph. No runtime/back stack, dynamic FragmentTransaction, Compose Navigation, cross-document ID resolution or AGP overlays.

S02 attributed javac layer: exact int setContentView/inflate overloads and direct Android framework/AndroidX FragmentTransaction add/replace/remove/show/hide/attach/detach calls. Start/end offsets distinguish fluent chains. Resolved resource field symbols and fragment expression types are retained separately. XML candidates require explicit matching module namespace, compatible source-set and bounded variants; only direct new yields fragment class candidates. Older same-line lexical ownership is suppressed when attributed layout calls exist. Kotlin, manager acquisition and commit flow, resource table and runtime still open.

S02 direct Java transaction chains: bounded exact beginTransaction → ordered known operations → commit/commitNow or allowing-state-loss variants; direct recognized manager getters and conservative receiver status, optional addToBackStack request. `screen_transaction_step` records lexical order, not execution order or successful commit. Unknown intermediate calls, aliases/assignment flow, Kotlin, receiver-instance parent tree and runtime remain open.

S02 FIR screen calls: recognize Java/enhancement-origin Android members, no static/extension/generic calls, exact callable owner ClassId and known parameter shapes. `fir_android_api_shape` is inferred, not exact JVM identity. R field owner/name and fragment constructor/static type kept separately. FIR offsets are callee-start/expression-end. Merged graph reuses existing screen resource/class candidates. K1 unchanged; K2 adapter implementation awaits compiler acceptance. Kotlin chains/DSL remain next.

S02 FIR direct chains: exact recognized Java member owner/type shapes, synthetic Java getter IDs and current-class this symbol, callee-start/end pairs linked to attributed operation records; order is lexical, not observed execution. K2 adapter code awaits acceptance. No local/alias flow or extension DSL. Same screen view and existing graph queries; gate includes both screen and chain integration fixtures.

S02 Java local chains: exact same compiler variable symbol in a single block, fresh beginTransaction initializer and consecutive standalone operations through commit, up to 32 operations and optional addToBackStack. Separate javac_local_transaction_chain evidence and pair ranges; direct chains retained. No alias/assignment/branch crossing, complex arguments, unrelated statements, or mixed local/fluent chains. Reuse existing grouped Screen architecture mode. K2 gate unchanged (25).

S03.2/S03.3 acceptance: use the stable OPEN IDs UX-R5-M01, S03.2-M01 and S03.3-M01/M02 in [the test register](../../../docs/en/testing.md#pending-environment-dependent-acceptance-16-december-2026). Explicit local graphical smoke `python3 -m tests.ui.qt_runtime_acceptance` checks synthetic imported depth 25, branch/all, malformed input preservation and clear without modifying the static graph; only dialog results mocked. The test is added, not executed here. Device, AndroidX compilation and release exclusion are separate acceptance; no implicit collection; imported observation MCP queries are available in S03.4.

### S03.4 — read-only imported runtime observations

Start MCP with an explicitly selected graph and observation (both trusted local files):

```sh
archsonde mcp serve GRAPH --runtime-snapshot OBSERVATION.json
archsonde graph runtime-screens OBSERVATION.json --root f2 --limit 30 --offset 0
```

Discover `list_runtime_screens` via tools/list. It accepts only `root` (exact capture-local instance ID, optional), `limit` (1–100, default 100), `offset` (0–4096, default 0). Omit root to page the imported forest; Activity rows are roots. Follow next_offset; absolute depth and parent_id are preserved even for a focused branch. CLI and MCP share validation/query/hash; MCP omits the potentially large roots array and returns root_count instead. observation_sha256 is the canonical normalized observation hash, not a signature or proof of provenance. Keep it separate from graph_sha256. graph_summary reports runtime_observation_loaded; absent selection is an explicit tool error. Legacy Tk MCP configuration form has optional runtime snapshot picker; use an absolute path. Only startup reads the selected file; it is frozen in memory and never changed by queries. No arbitrary path, device, network, screenshot pixels, capture, live updates or unsaved Qt access. Source candidates and screenshot metadata are separate tools (S03.5/S04.3). Imported evidence is incomplete and unverified; equal class names are not instance identities. Select the observation only with operator approval before handing its class/package/PID/time metadata to an agent.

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

Design reference for planned FLOW-01 / UX-R8: https://habr.com/ru/articles/1120968/ and https://github.com/OctoOsmo/service-visualizer-src (README; MIT). Stable layout, semantic zoom and named scenarios are future ArchSonde-native capabilities. Do not invent execution, collapse duplicate instances or infer unused paths from missing logs. See docs/en/design-system.md. No external engine or code imported.

### S04.4b — explicit Fragment View capture (SDK preview)

In the same debug-only source-drop integration, call on the main thread from an explicitly approved debug action with the **actual selected Fragment object**, not a class name, tag or ID from an earlier observation:

```kotlin
val result = io.archsonde.screen.AndroidXScreenCapture.captureFragmentView(this, selectedFragment)
val observation = result.observation
val instanceId = result.instanceId
val png = result.png()
```

The observation remains schema v1. The returned ID refers to the exact object in that same observation, resolved by reference identity; repeated class names and equals/hashCode do not merge instances. A missing, repeated or root selection rejects the capture. The result does not retain references to Android objects. PNG is a software rendering of the selected laid-out View, including its ordinary descendants; not a compositor screenshot, clipping/occlusion, z-order, visibility or playback evidence. No claim of complete UI rendering. A protected FLAG_SECURE window, a different window (including dialogs), detached/hidden/unlaid-out View or unsupported subtree containing SurfaceView, TextureView or WebView is rejected. No attempt to bypass protection. Limits: 4096 views, side 4096, 2,073,600 pixels (Full HD), 16 MiB encoded PNG; one explicit capture, no background listener. Drawing and compression are synchronous on the main thread in this preview; evaluate jank before wider use. Hardware/custom drawing can fail.

The result is memory-only. For explicitly approved export, write the observation and PNG to new local private files using the target's approved worker-thread workflow; transfer via an approved local workflow, then import **that observation** and attach the PNG to **result.instanceId** in Studio or use existing graph runtime-screenshot / runtime-images-pack CLI. This manual route remains operator_attached_image, verified=false. Do not reuse IDs from other observations; do not auto-export or publish. Dedicated SDK transfer is described below; automatic capture is not implemented. MCP does not execute the SDK or expose pixels. AndroidX compilation, real Android API24/current device, protection and performance acceptance S04-M05 OPEN. Pure JVM identity checks executed separately; see testing ledger.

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
