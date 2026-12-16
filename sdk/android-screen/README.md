# Android screen capture — developer preview (S03.3)

Apache-2.0, independent of the GPL desktop core. This is a source-drop adapter, not a published AAR or an automatic Gradle plugin.

## Explicit integration

Copy the two Java files under `src/main/java/io/archsonde/screen/` into the target app's **src/debug/java/io/archsonde/screen/** (not src/main). The target app must already provide a compatible AndroidX Fragment library; do not change its dependency versions automatically. Do not reference this debug-only class from release source sets.

From an explicit debug action on the main thread of a live FragmentActivity (including AppCompatActivity):

```kotlin
val observation = io.archsonde.screen.AndroidXScreenCapture.capture(this)
```

The result is a JSON string in memory. A non-debuggable app or non-main-thread/destroyed Activity is rejected. No lifecycle registration, automatic capture, networking, logging, persistence or component exported through a manifest. Do not collect without operator approval.

If the operator explicitly requests a file, write the returned string in the app's private files directory on a worker thread (use a fresh filename), then transfer it from an authorized debug device by your usual approved workflow. No automatic ADB connection or export in this preview.

Import that file into Studio → Screens → Runtime (imported), or:
```sh
python3 -m archsonde graph runtime-screens observation.json
```

## Scope and limits

One selected AndroidX FragmentActivity; its FragmentManager.getFragments() and recursively its added fragments' child managers. Object identity is capture-local. Limits: 4096 instances, depth 128, ASCII class names compatible with the v1 schema. A repeated instance, invalid metadata or failed enumeration aborts the whole capture. The order of siblings does not establish z-order, navigation or visibility. Does not include all process activities, detached fragments, full back stack, Compose, framework android.app.Fragment, view trees, screenshots, or exact source/build linkage. No reflection. No Android 7 or other device compatibility claim until tested. The SDK does not need the ArchSonde mobile companion.

## Verification

`python3 -m unittest tests.runtime.test_screen_sdk -v` compiles the pure JVM collector and runs the 10-check harness, then validates its JSON through Python. No Android SDK required for this test. The pure JVM harness passed 10/10 under JDK 21, javac --release 8; JSON was parsed locally with Python. Repository cross-language test is added but not yet run. AndroidX adapter compilation, integration into a trusted debug app, release exclusion, device acceptance, and UI/main-thread performance are OPEN.

[Русский](README.ru.md)
