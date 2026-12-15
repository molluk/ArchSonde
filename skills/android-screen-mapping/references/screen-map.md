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
