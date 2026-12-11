# ADR: mobile as an independent ADB host

Android client must support both standalone ADB-host mode and workstation companion mode. Direct debugging should not require root or a PC when the target exposes an authorized ADB endpoint. Host minSdk 23 is an initial target; old Android TV API 24 is a priority target. iOS remains companion-first; direct TCP feasibility is separate, USB ADB not promised.

## Transport and session
- Legacy TCP endpoint (explicit host/port, no discovery by default); authorization on target. Never expose ADB publicly. Use trusted LAN or private VPN; legacy TCP is not encrypted.
- USB Host/OTG, optional hardware feature, explicit device picker, Android USB permission and target RSA approval. Re-enumerate after detach.
- Wireless Debugging (Android 11+ phones / Android TV 13+ per official docs), pairing port distinct from connection port, six-digit code, TLS/SPAKE2 and later mDNS discovery. No implicit downgrade. Do not store pairing code.
- Evaluate [Kadb](https://github.com/flyfishxu/Kadb) (Apache-2.0), direct TCP/USB and pairing. Initial prototype pins 2.1.5; dependency and APK build need validation. Alternate [libadb-android](https://github.com/MuntashirAkon/libadb-android) (Apache-2.0 or GPL-3.0-or-later, transitive license review required). Do not implement ADB crypto from scratch.
- Shared device/session contracts for desktop platform-tools and mobile embedded transport: capabilities, explicit selection, connection/auth state, cancellation, timeouts, operation-scoped permissions. Persistent private host identity, no backup/export by default; key rotation and explicit target-side revocation later.
- Target read-only logs/property probes first; package/process selection, live Logcat, metrics, UI tree, screenshots, bug reports, method trace and network spans next. Raw logs are sensitive, redaction needed before agent/export. APK install, shell, DPAD/touch, app start and changing state require separate approvals.
- One multiplexed transport per device per full debug session. Native scrcpy server plus mobile video decoding (MediaCodec) and protocol client, with separate read-only default, version pin and cleanup. Do not embed desktop scrcpy binary on Android; on desktop retain external scrcpy. Secure/DRM surfaces remain unavailable. Screen frames are not code provenance by themselves.
- Standalone local session can eventually use imported revision-matched graph artifacts and traces, even offline. Mobile model execution is not required. Companion mode uses paired workstation's authenticated API, never raw public ADB port.
- No action on a device without explicit target and authorization; agents inherit restrictions, no arbitrary shell exposed via read-only MCP.

References: [ADB](https://developer.android.com/tools/adb), [Android USB Host](https://developer.android.com/develop/connectivity/usb/host), [scrcpy](https://github.com/Genymobile/scrcpy).

Implementation: [experimental Android source](../../mobile/android/README.md). TCP/USB prototype only; APK and hardware not verified. Pairing transport needs review of upstream I/O deadlines/cancellation before exposure. Next: build, test on hardware, pair, streaming and scrcpy integration.
