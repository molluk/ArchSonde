# ArchSonde Mobile — direct ADB prototype

[Русский](Руководство.md)

Experimental, not yet an installable release. No APK has been built or device tested. Native Android application, GPL-3.0-only, Android host minSdk 23 (target compatibility still unverified). Uses [Kadb](https://github.com/flyfishxu/Kadb) 2.1.5 (Apache-2.0) as a direct transport; no desktop ADB server required. The dependency's published artifact, transitive licenses and Android toolchain resolution still require verification. scrcpy remains the selected screen protocol, not implemented in this prototype.

Current source implements explicit TCP endpoint input and USB OTG selection/permission, fixed device property reads and PID-filtered Logcat snapshots (200 lines / 64 KiB maximum; availability of --pid depends on target firmware). Per-operation connection, no persistent debug session yet. Raw output stays in memory and can contain secrets; never send it to agents or export it. Cancel closes the active transport; the 20 s deadline is best effort and must be verified on hardware. Legacy shell cannot report a reliable exit code. No arbitrary shell, install, root, device control or network scanning.

The host's persistent RSA key is private to the application, excluded from backup. On the target accept only your own authorization prompt. Legacy TCP is not encrypted: only trusted LAN/VPN. Modern Wireless Debugging pairing, mDNS and authenticated transport verification are required next; pairing is not wired up because the upstream pairing path needs bounded/cancellable I/O review. No automatic downgrade or adb tcpip enabling.

## Build attempt
From this directory with the upstream-matched toolchain (Gradle 9.6, AGP 9.4, Android SDK 37, compatible JDK; not validated in ArchSonde):
```sh
gradle :app:assembleDebug
```
No Gradle wrapper binary is committed yet. Build downloads dependencies; run only with permission. The intended output is app/build/outputs/apk/debug/app-debug.apk after a successful build. Do not assume it exists.

## Local contract test (no Android SDK)
```sh
kotlinc app/src/main/java/io/archsonde/mobile/DebugCommands.kt checks/DebugCommandsTest.kt -include-runtime -d /tmp/archsonde-mobile-tests.jar
java -jar /tmp/archsonde-mobile-tests.jar
```
22 assertions passed in the Linux JVM smoke run. This tests validation and command construction only, not the application build or network.

## Hardware acceptance
1. On an authorized target, enable USB debugging or use already-enabled legacy TCP ADB via trusted network. On the phone select the endpoint explicitly; read device info, then read logs for a known running PID.
2. Verify invalid, unauthorized, disconnected and wrong targets fail safely. Verify USB permission denial, detach, rotation, cancellation, timeout and repeated requests.
3. Verify no secret is persisted to logs, backup or shared storage. Audit dependency licenses and key lifecycle before distribution.
4. Validate Android 7 TV and modern devices separately; add modern pairing and persistent session/streaming before integrating scrcpy.

No GitHub Actions.

## Languages
The app uses two shared JSON catalogs from archsonde/locales as assets. Choose primary and fallback, then apply. Import a new JSON via system picker; stored privately, discovered after reload. Invalid imports do not replace existing packs. Applying outside diagnostics recreates the Activity and resets form fields. APK and real UI tests remain unverified.
