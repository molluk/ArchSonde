# Android screen capture — developer preview (S03.3)

Apache-2.0, independent of the GPL desktop core. This is a source-drop adapter, not a published AAR or an automatic Gradle plugin.

## Explicit integration

Copy all three Java files under `src/main/java/io/archsonde/screen/` into the target app's **src/debug/java/io/archsonde/screen/** (not src/main). The target app must already provide a compatible AndroidX Fragment library; do not change its dependency versions automatically. Do not reference this debug-only class from release source sets.

From an explicit debug action on the main thread of a live FragmentActivity (including AppCompatActivity):

```kotlin
val observation = io.archsonde.screen.AndroidXScreenCapture.capture(this)
```

The result is a JSON string in memory. A non-debuggable app or non-main-thread/destroyed Activity is rejected. No lifecycle registration, automatic capture, networking, logging, persistence or component exported through a manifest. Do not collect without operator approval.

If the operator explicitly requests a file, write the returned string in the app's private files directory on a worker thread (use a fresh filename), then transfer it from an authorized debug device by your usual approved workflow. No automatic ADB connection or export in this preview; S03.3b provides an explicit operator-initiated read as described below.

Import that file into Studio → Screens → Runtime (imported), or:
```sh
python3 -m archsonde graph runtime-screens observation.json
```

## Scope and limits

One selected AndroidX FragmentActivity; its FragmentManager.getFragments() and recursively its added fragments' child managers. Object identity is capture-local. Limits: 4096 instances, depth 128, ASCII class names compatible with the v1 schema. A repeated instance, invalid metadata or failed enumeration aborts the whole capture. The order of siblings does not establish z-order, navigation or visibility. Does not include all process activities, detached fragments, full back stack, Compose, framework android.app.Fragment, view trees, screenshots, or exact source/build linkage. No reflection. No Android 7 or other device compatibility claim until tested. The SDK does not need the ArchSonde mobile companion.

## Verification

`python3 -m unittest tests.runtime.test_screen_sdk -v` compiles the pure JVM collector and runs the 10-check harness, then validates its JSON through Python. No Android SDK required for this test. The pure JVM harness passed 10/10 under JDK 21, javac --release 8; JSON was parsed locally with Python. Repository cross-language test is added but not yet run. AndroidX adapter compilation, integration into a trusted debug app, release exclusion, device acceptance, and UI/main-thread performance are OPEN.

[Русский](README.ru.md)

### S03.3b — explicit transfer from an authorized Android debug app

After the approved debug action returns a capture, explicitly write its UTF-8 JSON to a fresh private file `files/archsonde-screen-NAME.json` on a worker thread (NAME: 1–64 ASCII letters, digits, underscores or hyphens). Use an already connected and authorized ADB device. Example for a synthetic debug app:

```sh
archsonde device pull-screen --serial emulator-5554 --package com.example --name archsonde-screen-test.json --output observation.json
archsonde graph runtime-screens observation.json
````

Without --output, pull-screen emits the original schema-v1 object to stdout; explicit output never overwrites. Qt Studio → Screens → Runtime (imported) → Import from ADB: specify serial, debug package and filename, confirm. The worker loads directly into RAM; no required file save, no static graph change, failed import retains previous observation. Legacy Tk exposes the CLI operation too. The command uses ADB exec-out run-as for one restricted private filename, validates package equality and JSON schema, limits read to 4 MiB with a 20 s deadline plus cleanup. No root fallback, automatic connection/discovery, app execution, remote deletion, capture or agent-initiated device access. Existing MCP consumes only explicitly selected local files. Package match and validation do not authenticate capture provenance. Live device acceptance remains OPEN.

### S04.4b — explicit Fragment View capture (SDK preview)

In the same debug-only source-drop integration, call on the main thread from an explicitly approved debug action with the **actual selected Fragment object**, not a class name, tag or ID from an earlier observation:

```kotlin
val result = io.archsonde.screen.AndroidXScreenCapture.captureFragmentView(this, selectedFragment)
val observation = result.observation
val instanceId = result.instanceId
val png = result.png()
```

The observation remains schema v1. The returned ID refers to the exact object in that same observation, resolved by reference identity; repeated class names and equals/hashCode do not merge instances. A missing, repeated or root selection rejects the capture. The result does not retain references to Android objects. PNG is a software rendering of the selected laid-out View, including its ordinary descendants; not a compositor screenshot, clipping/occlusion, z-order, visibility or playback evidence. No claim of complete UI rendering. A protected FLAG_SECURE window, a different window (including dialogs), detached/hidden/unlaid-out View or unsupported subtree containing SurfaceView, TextureView or WebView is rejected. No attempt to bypass protection. Limits: 4096 views, side 4096, 2,073,600 pixels (Full HD), 16 MiB encoded PNG; one explicit capture, no background listener. Drawing and compression are synchronous on the main thread in this preview; evaluate jank before wider use. Hardware/custom drawing can fail.

The result is memory-only. For explicitly approved export, write the observation and PNG to new local private files using the target's approved worker-thread workflow; transfer via an approved local workflow, then import **that observation** and attach the PNG to **result.instanceId** in Studio or use existing graph runtime-screenshot / runtime-images-pack CLI. This manual route remains operator_attached_image, verified=false. Do not reuse IDs from other observations; do not auto-export or publish. Dedicated SDK transfer is described below; automatic capture in Studio is not implemented. MCP does not execute the SDK or expose pixels. AndroidX compilation, real Android API24/current device, protection and performance acceptance S04-M05 OPEN. Pure JVM identity checks executed separately; see testing ledger.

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
