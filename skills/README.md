# ArchSonde agent skills

Install the whole selected skill directory (SKILL.md plus references) through the agent host's supported mechanism. No automatic host installation. `architecture-analysis` is the entry point; the eight specialist skills can be loaded independently. `catalog.json` lists the supported read-only MCP tools for each skill; discover tools/list on the selected snapshot before use. CLI requires a trusted local checkout or install. Private snapshots stay local. Skills use Apache-2.0; see LICENSE. No agent client acceptance is implied by this catalog.

## Русский

`architecture-analysis` — точка входа. Выберите профильную специализацию под задачу и загрузите её каталог целиком, включая `references`. Каталог `catalog.json` сопоставляет скиллы с существующими MCP-инструментами. Не загружайте все скиллы без необходимости. Подключение и проверка на хосте агента выполняются отдельно, без автоматической установки.

The Qt Studio preview keeps quick analysis results only in session memory by default. Agent CLI/MCP still operates on explicitly saved snapshots; do not assume access to an unsaved GUI session. CLI commands and read-only skill contracts are unchanged.

Qt Studio по умолчанию хранит быстрый анализ в памяти сессии. CLI/MCP агентов по-прежнему работает с явно сохранёнными снимками; не предполагайте доступ к несохранённой GUI-сессии.

Screen specialist: `list_screen_nodes` (root discovery, directed branch nodes/edges, paging and snapshot hash). CLI equivalent `graph screens`; see [android-screen-mapping](android-screen-mapping/SKILL.md). The current registry declares 18 read-only tools; clients must discover actual availability. Unsaved Qt sessions are not accessible through MCP.
