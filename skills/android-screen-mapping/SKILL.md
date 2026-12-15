---
name: android-screen-mapping
description: Explore Android XML screen structures, declared fragment slots, layout variants and include candidates using local ArchSonde snapshots.
license: Apache-2.0
compatibility: Python 3.11+ and local ArchSonde CLI or authorized read-only MCP snapshot.
---

<!-- SPDX-License-Identifier: Apache-2.0 -->

# Android screen mapping

Build a graph using the existing `archsonde graph gradle PATH --output GRAPH` command, or use an approved graph containing Android XML inventory. Discover MCP tools/list, then use graph_summary, find_nodes and get_neighbors. Search for android_layout, android_fragment_slot, android_layout_include and android_layout_element. Follow contains for XML nesting, and candidate_layout_include separately; keep a visited set because includes may cycle. Inspect module_id, source_set, layout qualifier, XML depth and sibling order. Fragment class names are declarations, not verified JVM identities. Do not conflate XML sibling order with z-order, fragment back stack or execution sequence. Do not combine variants into one runtime tree. No screenshot or runtime collector is implemented by this skill; never claim images exist or automatically connect a device. Use existing Studio search and tree depth to inspect branches. Report skipped inputs, ambiguity and unsupported constructs. Never upload private screenshots or source. See [architecture and roadmap](references/screen-map.md).

For S02, build separate Gradle and Java/Kotlin source graphs, then use existing `archsonde graph merge STRUCTURE SOURCES... --output GRAPH`. In Studio choose Screen architecture relation and select an Activity declaration, layout or class. Inspect candidate_screen_class, candidate_screen_use_owner and candidate_screen_layout_resource, plus candidate_layout_include. Same-module/source-set class identity and unique same-line exact Android API are inferred links; unqualified R owner, inheritance, selected resource variant and runtime instance are not established. FIR/K2 ClassId can link a named class; FIR/K2 layout API overloads remain open. No cross-module or custom source-root linking yet. Use graph_summary/find_nodes/get_neighbors on the merged snapshot; preserve ambiguity and evidence.

Navigation XML: choose Studio relation Navigation (screen navigation), focus an android_navigation_graph or XML NavHostFragment. Inspect candidate_nav_start, candidate_nav_destination, candidate_nav_include, candidate_nav_host separately from XML containment. Only local unique IDs and direct start targets; includes/hosts use same-module/source-set variants. A destination's named class may get the existing candidate_screen_class link after graph merge. Action targets are candidates, not proven navigability; no runtime back stack, NavController calls, cross-file ID resolution, overlay resolution, arguments or deep links. Treat partial/ambiguous/unmatched status explicitly.
