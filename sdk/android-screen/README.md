# Android screen capture — developer preview (S03.3)

Apache-2.0, independent of the GPL desktop core. This is a source-drop adapter, not a published AAR or an automatic Gradle plugin.

## Explicit integration

Copy the two Java files under `src/main/java/io/archsonde/screen/` into the target app's **src/debug/java/io/archsonde/screen/** (not src/main). The target app must already provide a compatible AndroidX Fragment library; do not change its dependency versions automatically. Do not reference this debug-only class from release source sets.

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

The result is memory-only. For explicitly approved export, write the observation and PNG to new local private files using the target's approved worker-thread workflow; transfer via an approved local workflow, then import **that observation** and attach the PNG to **result.instanceId** in Studio or use existing graph runtime-screenshot / runtime-images-pack CLI. This manual route remains operator_attached_image, verified=false. Do not reuse IDs from other observations; do not auto-export or publish. Dedicated SDK image transfer/bundle provenance and automated capture in Studio remain pending (S04.4c). MCP does not execute the SDK or expose pixels. AndroidX compilation, real Android API24/current device, protection and performance acceptance S04-M05 OPEN. Pure JVM identity checks executed separately; see testing ledger.
