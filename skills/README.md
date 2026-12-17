# ArchSonde agent skills

Install the whole selected skill directory (SKILL.md plus references) through the agent host's supported mechanism. No automatic host installation. `architecture-analysis` is the entry point; the eight specialist skills can be loaded independently. `catalog.json` lists the supported read-only MCP tools for each skill; discover tools/list on the selected snapshot before use. CLI requires a trusted local checkout or install. Private snapshots stay local. Skills use Apache-2.0; see LICENSE. No agent client acceptance is implied by this catalog.

## Русский

`architecture-analysis` — точка входа. Выберите профильную специализацию под задачу и загрузите её каталог целиком, включая `references`. Каталог `catalog.json` сопоставляет скиллы с существующими MCP-инструментами. Не загружайте все скиллы без необходимости. Подключение и проверка на хосте агента выполняются отдельно, без автоматической установки.

The Qt Studio preview keeps quick analysis results only in session memory by default. Agent CLI/MCP still operates on explicitly saved snapshots; do not assume access to an unsaved GUI session. CLI commands and read-only skill contracts are unchanged.

Qt Studio по умолчанию хранит быстрый анализ в памяти сессии. CLI/MCP агентов по-прежнему работает с явно сохранёнными снимками; не предполагайте доступ к несохранённой GUI-сессии.

Screen specialist: `list_screen_nodes` (root discovery, directed branch nodes/edges, paging and snapshot hash). CLI equivalent `graph screens`; see [android-screen-mapping](android-screen-mapping/SKILL.md). The current registry declares 22 read-only tools; clients must discover actual availability. Unsaved Qt sessions are not accessible through MCP.

## Source navigation (UX-R5)
Discover `get_source_location` and call with `node: EXACT_NODE_ID` on the same snapshot hash. It returns relative path, recorded line, project_id, file_id, evidence, revision and optional recorded SHA-256. `hash_available` means a digest is stored, not that the current file was checked; `unverified`, `not_indexed`, `ambiguous` are limitations. Never invent a source line or treat candidate links as runtime proof. CLI `archsonde graph source-location GRAPH EXACT_NODE_ID` is metadata-only. Explicit local `--project-root` adds a bounded text excerpt for a trusted single-source snapshot, requires operator approval before source access/sharing, refuses stale hashes and symlinks. MCP never accepts a root/path or returns source text. Qt current live analysis opens a read-only Source tab; saved/workspace graphs show metadata only. No automatic save or external IDE launch.

S03.4: `list_runtime_screens` is available for an observation explicitly loaded at MCP startup with `archsonde mcp serve GRAPH --runtime-snapshot OBSERVATION.json`. Use root/limit/offset and observation_sha256, never graph IDs or arbitrary paths. No automatic device access or unsaved Qt session. See [screen skill](android-screen-mapping/SKILL.md).

S03.5: `get_runtime_source_candidates` maps one capture-local instance ID to bounded static class-name candidates. Keep observation and graph hashes separate; use CLI `graph runtime-source GRAPH OBSERVATION INSTANCE` and never claim build identity. See [screen skill](android-screen-mapping/SKILL.md).

Screenshot metadata: `list_runtime_screenshots` requires the operator-selected `--runtime-snapshot` and `--runtime-images`; exact optional instance filter, at most 64 entries, no PNG bytes. See android-screen-mapping. S04-M03 OPEN.

S04.4a: one-shot authorized whole-display capture via CLI/Qt, only Activity association, no new MCP tool; see android-screen-mapping. FLOW-01 named scenario views and independent review are planned, not available as tools yet.

[Agent setup and usage guide (EN)](../docs/en/agents.md) · [Подключение и использование скиллов (RU)](../docs/ru/агенты.md).

S04.4b: debug SDK preview for one explicitly selected Fragment View, same-observation ID, manual approved transfer/attachment; Android compile/device acceptance OPEN, no new MCP tool. See [SDK](../sdk/android-screen/README.md) and screen skill.

S04.4c: explicit local/ADB ASF import and optional observation/bundle export; existing metadata-only MCP, new evidence imported_sdk_fragment_view, verified=false. No new tool or automatic capture. S04-M06 OPEN.

S04.5a native thumbnail tree is a GUI presentation of existing runtime/attachment metadata; no new CLI/MCP tools. See android-screen-mapping and user guide; S04-M07 OPEN. S04.5b canvas preview implemented, S04-M08 OPEN.
