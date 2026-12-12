# Реестр тестирования и критерии приёмки

Единый живой список. Идентификаторы одинаковы в EN/RU. Каждый PR добавляет проверки для новой функции и регрессии. Статус по умолчанию OPEN; PASS только с датой, commit, ОС/устройством, версией зависимостей, командой и результатом. Частичный unit-тест не закрывает аппаратную/интеграционную приёмку. BLOCKED указывает препятствие; FAIL — дефект. Использовать синтетические фикстуры; реальные корпоративные данные не публиковать. GitHub Actions без разрешения не запускать. P0 — блокирует готовность соответствующей функции, P1 — расширенная приёмка, P2 — будущие адаптеры.

| ID | Priority | Статус | Проверка |
|---|---|---|---|
| CORE-01 | P0 | OPEN | Инвентаризация / граф / исключения, symlink, некорректный вход, детерминизм |
| GRADLE-01 | P0 | OPEN | Groovy/Kotlin DSL, custom mapping, composite/dynamic, циклы; сверить Gradle |
| JVM-01 | P0 | OPEN | Смешанный Java/Kotlin, перегрузки, generics, DI, callbacks, suspend, dispatch, caller/callee, строки |
| BIN-01 | P0 | OPEN | Реальный APK/AAB/DEX, multi-DEX, split, offset, большой ZIP, обфускация, mapping, invoke, сверка JADX |
| BIN-02 | P1 | OPEN | Разрешённое извлечение установленного APK, отказ, cleanup, идентификатор сборки |
| REMOTE-01 | P0 | OPEN | Public/private GitHub/GitLab, nested groups, ref, pagination, lazy reads, неполнота, лимиты |
| REMOTE-02 | P1 | OPEN | Generic HTTPS/SSH partial clone, отказ фильтра, без fallback, worker без передачи исходников |
| AUTH-01 | P0 | OPEN | Read-only токены, OAuth/SSO, expiry/revoke/403, аккаунт, keychain lock, logout, отсутствие утечек |
| AUTH-02 | P0 | OPEN | SSH key/agent, неправильный host key, custom CA, VPN/proxy, redirect, без plaintext fallback |
| CMP-01 | P0 | OPEN | Source/binary и однотипное сравнение, дубликаты, перегрузки, R8, unmatched/coverage, доказательства |
| CMP-02 | P1 | OPEN | Split sync, pan/zoom/selection, resize/swap, переходы к коду, mobile tabs, очищенный экспорт |
| METHOD-01 | P0 | OPEN | Типы, null/default, lists/maps/DTO, overloads, receiver, fixtures/mocks, неверный ввод |
| METHOD-02 | P0 | OPEN | JVM/device harness, return/exception/assertions, async trace, DI/context, timeout/cancel, повторяемость |
| METHOD-03 | P0 | OPEN | Согласие, изоляция, запрет release/arbitrary invoke, сеть off, эффекты, cleanup, без утечек |
| NET-01 | P0 | OPEN | Mock HTTP, headers/User-Agent, auth refs, query/body, status/timing, assertions, replay/diff |
| NET-02 | P0 | OPEN | Разрешённый запрос, redirect, TLS, private targets, мутации, большие/streaming bodies, маскирование |
| ADB-01 | P0 | OPEN | Desktop/mobile TCP/USB, Android TV API24, современный телефон, отказ, detach, отмена, поворот |
| ADB-02 | P1 | OPEN | Wireless pairing, TLS, порты, неверный код, revoke, VPN и reconnect |
| RUN-01 | P0 | OPEN | Debug-only ASM/ART, без release SDK, async spans, instance/PID/thread, exceptions, потери, overhead |
| INSPECT-01 | P0 | OPEN | Контекстные logs/network/metrics, trace, отличие native VLC, retention/маскирование |
| UI-01 | P1 | OPEN | scrcpy desktop/mobile, UI tree, связи с кодом, DPAD, screenshot diff, secure surface, disconnect |
| UX-01 | P0 | OPEN | Клавиатура/screen reader, WCAG AA, контраст, zoom, reduced motion, темы, EN/RU |
| UX-02 | P0 | OPEN | Desktop/mobile adaptive, 48dp, portrait/landscape, tablet, HiDPI, мониторы, большой граф |
| AGENT-01 | P0 | OPEN | CLI/MCP/Skills, ограниченные доказательства, least privilege, отказ, prompt injection в коде/логах, без секретов |
| PLATFORM-01 | P0 | OPEN | Linux/Windows/macOS install/update/uninstall, x64/arm64, offline; сборка Android APK |
| LANG-01 | P2 | OPEN | Python, TS/JS, C/C++, Dart, C#, Go, Rust, Swift, PHP; static/runtime отдельно |
| SEC-01 | P0 | OPEN | Вредоносные артефакты, лимиты, недоверенные плагины/код, изоляция, credentials/log redaction |
| PERF-01 | P1 | OPEN | Большие repo/DEX, индексация, incremental diff, отзывчивость, батарея/RAM/температура, слабые TV |
| I18N-01 | P0 | OPEN | EN/RU parity, новый неполный uk, выбранный fallback, invalid/duplicate/oversized JSON, persistence, смена и перезагрузка языка, упаковка, Android import, UI без обрезки |
| WS-01 | P0 | OPEN | Три проекта, namespace, координаты/версии, циклы, скрытие 1/2/3, отсутствие ложных рёбер, local/remote/binary |
| SESSION-01 | P0 | OPEN | Save/Save As, папка по умолчанию/выбор, offline reopen, фильтры/фокус/layout, повреждённый формат, overwrite, recovery, приватность |
| TOOL-01 | P0 | OPEN | Несколько JDK/Gradle/SDK, C++/C# ABI, версии языка/цели, отсутствующие инструменты, драйверы, ОС/архитектура, без глобальных изменений |
| CLI-01 | P0 | OPEN | Все группы/help, старые алиасы, опечатки в command/flag, коды возврата, JSON/stdout, локализация, install/PATH, PowerShell/CMD/Fish/Bash/Zsh, Unicode paths, Tab completion |
| LOG-01 | P0 | OPEN | Импорт журналов, несколько ошибок, потоки, стеки, перегрузки, R8/native, неизвестные символы, связи, фильтры графа, выбор нескольких, сохранение, локализация, защита секретов, недоверенные данные |
| GUI-01 | P0 | OPEN | Соответствие всех операций CLI и GUI, формы, справка, подтверждение, результаты, выбор путей, отмена, доступность, ОС и мобильный интерфейс |

## Ранее зафиксированные частичные проверки
По документации предыдущих этапов: foundation 7 unit, Gradle 5 unit, Binary 4 synthetic, Remote 4 mock, mobile JVM 22 assertions. Это исторические записи, не повторная проверка текущего HEAD. Реальные API, APK, устройства, полноценный UI, Windows/macOS и Android-сборка остаются OPEN.

## Журнал запусков
Новый запуск добавлять строкой; результаты сохранять без секретов и закрытых данных.

| Дата | Commit | ID | Окружение/команда | Результат |
|---|---|---|---|---|

| 2026-12-12 | 7ee586e (сверены blobs c91910e / 11df84a) | CMP-01 | Linux x86_64, Python 3.13.5, `python -m unittest discover -s tests -v` (изолированные новые файлы) | 8/8 unit; полная приёмка OPEN |

## Стратегия автоматизации
Unit, integration, contract, regression и UI-тесты обязательны там, где технически возможны. Никаких live API/ADB/запуска неизвестного кода в стандартном наборе; аппаратные и корпоративные проверки только явно. Проверки с моками не закрывают hardware. Русские описания модулей, классов и нетривиальных инвариантов, не комментарий каждой строки. Документация EN/RU синхронна.

Запуск стандартного набора: `python scripts/check.py` (опционально `--require-kotlin`). Скрипт запускает Python и чистые JVM-контракты, сообщает SKIP при отсутствии Kotlin. Реальные ADB/сеть/GUI не запускаются. Проверка CLI/asset wiring добавлена, но полный набор ещё не запущен на текущем HEAD.

### Частичная проверка I18N-01 (2026-12-12)
- `d48cfd6`: Python 3.13.5/Linux x86_64, `python -m unittest discover -s tests -v` (изолированные i18n.py/test_i18n.py): 7/7 PASS; blob 913af57 / 2f2ef3b сверены.
- `2ec9015`: JVM `kotlinc LocaleLookup.kt LocaleLookupTest.kt -include-runtime -d locale.jar; java -jar locale.jar`: 6/6 PASS; blob 96ac09b / 3d09823 сверены.
- Новый локальный renderer: `python -m unittest discover -s tests -v` (изолированные i18n/report tests): 9/9 PASS (7 + 2). Полная приёмка I18N-01 OPEN; CLI end-to-end, полная suite, APK, UI, import и упаковка не проверены.

Добавлены автоматические проверки CLI end-to-end (отдельная временная конфигурация, неполный uk, сохранение fallback, перевод help и HTML, неизменность JSON), паритета словарей и ключей отчёта. В этой среде полный checkout недоступен из-за DNS; эти интеграционные тесты добавлены, но ещё не выполнены на полном репозитории. Хеши изолированно проверенных report.py/test_report_locale.py на b190f5b: 60e4ab0 / 9dc2f61. В дереве подтверждены ровно два встроенных JSON и 65 одинаковых ключей.

### JVM-01 / частичная проверка
2026-12-12, Linux x86_64, Python 3.13.5, OpenJDK 21.0.12.1: `python -m unittest discover -s tests -v` для пяти новых изолированных файлов, 8/8 PASS (4 Java, 4 hierarchy). Проверка смешанного проекта и Android остаётся OPEN. Полный checkout/CLI ещё не проверены (DNS GitHub недоступен в среде).

### Частичная проверка Studio / JVM-01
2026-12-12, Linux x86_64, Python 3.13.5, JDK 21: повторный изолированный набор `python -m unittest discover -s tests -v`: 11/11 PASS (8 Java/hierarchy + 2 Studio unit + 1 Chromium/Playwright navigation, viewport 390×844). Первоначальный file:// тест заблокирован политикой среды; переключён на set_content без сети. Проверены поиск, переходы, back/forward, экранирование и dangling edges. Не проверены полный checkout, CLI, file:// на ПК пользователя, доступность, разные платформы. Проверка браузера пропускается при отсутствии локальных Playwright/Chromium, без скачивания. Полная приёмка OPEN.

### WS-01 / SESSION-01 / TOOL-01 — частичная проверка
Linux x86_64, Python 3.13.5: 9/9 изолированных unit-тестов (`python -m unittest discover -s tests -v`), реальные version probes Java/Javac/Kotlin/clang++/g++/Node/Git прошли, dotnet/ADB/scrcpy/NVIDIA отсутствовали. Проверены namespace, фильтры, roundtrip после удаления исходного графа, отказ overwrite, custom path, отсутствие исполнения при обычном inventory. Полный checkout, CLI, GUI, Windows/macOS, FAT/exFAT и несколько установок SDK не проверены. `os.link` для атомарной публикации нового файла требует поддержку hardlinks; альтернативная ФС пока OPEN.

Добавлен браузерный регрессионный тест WS-01: переключение проектов, скрытие промежуточной зависимости, пустой вид, восстановление и экспорт view state. На момент коммита тест не выполнен; статус OPEN.

### CLI-01 — частичная проверка
2026-12-12, Linux x86_64 Python 3.13.5: `python -m unittest discover -s tests -v` (изолированный cli_commands.py/test_cli_commands.py), 9/9 PASS. Проверены help всех групп и действий, старые команды, алиасы tree, опечатки группы/действия/флага, запрет сокращений и передача Windows-пути с пробелами. Полный CLI, фактическая установка, другие оболочки/ОС и Tab completion пока OPEN; прямой git clone недоступен по DNS.

CLI-01: повторный изолированный набор Linux x86_64/Python 3.13.5 — 12/12 PASS (9 CLI parser + 3 output); проверены UTF-8, путь с кириллицей, отсутствие stdout при записи, отказ перезаписи и --output через старый/новый CLI. Добавлены три интеграционных теста main (реальный scan/build и запрет исполнения при опечатках); пока не выполнены, полный checkout недоступен. Приёмка OPEN.

### LOG-01 — частичная проверка
12.12.2026, Linux x86_64, Python 3.13.5: 7/7 синтетических тестов модуля logs.py (`python -m unittest discover -s tests -v` в изолированной папке). Проверены три категории, стеки, существующая связь, перегрузки, отсутствие ложного совпадения по простому имени, чередование потоков, исключение сообщений и лимит, некорректный граф. Полная приёмка, реальные журналы, CLI, интерфейс, native и обфускация остаются открытыми.

LOG-01: добавлена автоматическая браузерная проверка выбора одной и всех ошибок, очистки подсветки и безопасного вывода фрагментов. На момент публикации не выполнена; приёмка открыта.

### LOG-01 — пакетный импорт и повторное открытие
Шесть из шести изолированных модульных тестов `test_log_batch.py` прошли в Linux (с имитацией вызовов анализатора): независимые источники, прежний идентификатор одиночного журнала, лимит, фильтры, отказ при изменении порядка рёбер и порядок ключей JSON. Полная проверка разбора нескольких реальных журналов, командной строки, браузера, сохранения выбора в сессии и других ОС остаётся открытой. Прямое клонирование недоступно из-за DNS.

### AGENT-01 — локальный сервер MCP
2026-12-12, Linux, Python 3.13.5: `python -m unittest discover -s tests -v` (изолированные mcp_server.py/test_mcp_server.py), 7/7 модульных проверок прошли. Проверены согласование протокола, список инструментов, вызовы, пагинация, циклы и достоверность связей, исключение произвольных полей и сообщений журнала, несовпадение хеша, запрет произвольного чтения, ошибки JSON и лимит сообщения. Добавлен сквозной тест запуска через CLI, пока не выполнен. Полная приёмка с реальными MCP-клиентами, проверка новых версий протокола и общий набор тестов остаются открытыми. Прямое клонирование заблокировано DNS.

### GUI-01 — частичная проверка настольной панели
12.12.2026, Linux x86_64, Python 3.13.5, Tk 8.6: `xvfb-run -a python -m unittest discover -s tests -v` (изолированные desktop.py, cli_commands.py и test_desktop.py) — 6 из 6 проверок прошли. Проверены соответствие всех операций и разбор аргументов реальным CLI-парсером, списки файлов, пустой выбор, отклонение неверных параметров, отсутствие оболочки при имитации запуска и реальное окно Tk (все пункты меню и кнопка конфигурации MCP). Без дисплея оконная проверка пропускается. Полный набор тестов, реальный запуск обработчиков из окна, подтверждения, Windows/macOS, мобильный интерфейс и доступность ещё не проверены. Прямое клонирование заблокировано DNS.

### GUI-01 — ревизия кнопок всех операций
Linux x86_64, Python 3.13.5, Tk 8.6: `xvfb-run -a python -m unittest discover -s tests -v` в изолированном наборе — 8 из 8 проверок прошли. Реальные кнопки справки и выполнения проверены для 24 форм (23 вызова обработчика и формирование конфигурации MCP), включая два дополнительных HTML-варианта, отмену диалога и подтверждения, блокировку переключения во время задачи, списки JSON. Внешние обработчики имитируются; полный набор, работа с реальными устройствами/репозиториями и мобильный интерфейс не проверены. Приёмка открыта.

### Межпроектные вызовы — частичная проверка
Linux x86_64, Python 3.13, JDK 21: 8 из 8 изолированных тестов `test_workspace_links.py` и `test_java_class_dirs.py` прошли. Включён реальный тест трёх синтетических Java-проектов с javac: цепочка app → sdk → adv, перегрузки int/long, каталоги с пробелами. Дополнительно проверены неоднозначный владелец, отсутствие прямой связи через транзитивную зависимость, DEX-подобные объявления, сохранение исходного ребра, запрет JAR и лимит каталогов. Интеграция команд, фильтров рабочего пространства и настольной формы пока не проверена сквозным тестом; приёмка открыта. Полный набор недоступен в текущем окружении из-за DNS.

GUI-01: повторная проверка всех форм и кнопок на Linux, Python 3.13.5, Tk, `xvfb-run -a python -m unittest discover -s tests -v` в изолированном наборе desktop/cli_commands/test_desktop — 9 из 9 проверок прошли. Новый тест нажимает кнопку выбора двух каталогов классов (пробелы, точка с запятой, отмена), а также флажки сопоставления в обеих формах рабочего пространства. Обработчики внешних операций имитируются, браузерная проверка новых меток рёбер не выполнялась.
