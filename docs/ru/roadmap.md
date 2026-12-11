# Дорожная карта

Без обещаний дат и совместимости до проверки. Синхронизировать с английской версией.

| Этап | Результат | Критерий приёмки |
|---|---|---|
| 0 | Фундамент | Переносимый CLI, контракт графа, безопасная локальная инвентаризация, тесты, двуязычная документация |
| 1 | Java/Kotlin/Gradle | Смешанный тестовый проект; разрешённые связи модулей/классов/методов, позиции, явные неразрешённые цели |
| 2 | Studio | Интерактивный большой граф, фильтры, переходы в код, diff; smoke-тесты Linux/Windows/macOS |
| 3 | Агенты | Read-only MCP/CLI/Skills, ограниченные запросы с доказательствами, разрешения |
| 4 | Git workspaces | Локальные папки и HTTPS/SSH clone, snapshots, refresh/diff, тест корпоративного GitLab/CA/VPN |
| 5 | Android runtime | Debug-only Gradle/ASM SDK; тесты API 24 и современных устройств, spans, Logcat, OkHttp |
| 6 | UI inspector | scrcpy, дерево UI, связи с кодом, фокус/DPAD, скриншоты, timeline, проверка разрешений |
| 7 | Диагностика | Сеть/логи/метрики, сравнение трасс, ANR, тестовые сценарии, ограниченный overhead |
| 8 | Mobile и расширения | Адаптивный web, автономный Android ADB Host + компаньон с сопряжением, исследование iOS, Plugin SDK |
| 9 | Другие языки | Python, JS/TS; затем C/C++, Dart, C#, Go, Rust, Swift, PHP по вкладу сообщества |

Git и scrcpy CLI-адаптеры можно внедрить раньше как независимые части. Статическую и runtime-поддержку учитываем отдельно. GitHub Actions не запускаются до явного решения сопровождающих.

Реализация фундамента: CLI инвентаризации/соседей, явный clone, ADB devices, внешний scrcpy, базовые unit-тесты и первый Skill. Проверки на разных ОС и реальных устройствах ещё предстоят.

Мобильный ADB начат раньше: TCP/USB Android-прототип и smoke-тест валидации команд. Сборка и аппаратная проверка, pairing, streaming, трансляция и агенты впереди. См. [ADR](mobile-adb.md).

Этап 1 начат: ограниченный граф буквальных Gradle-деклараций, происхождение связей и пять unit-тестов. Разрешённая Gradle-модель и семантический Java/Kotlin-анализ ещё предстоят.

| Расширение | Результат | Приёмка |
|---|---|---|
| B0 (начат) | Бинарные декларации | Классы/методы DEX и наследование, APK/AAB inventory; синтетические тесты; реальные артефакты ещё не проверены |
| B1 | Граф байткода и JADX | Offset инструкций, multi-DEX resolution, mapping, декомпиляция без исполнения |
| B2 | Installed/split | Авторизованный выбор пакета ADB, доступные APK, объединение split, runtime/UI |
| R1 | Remote API workspace | GitHub/корпоративный GitLab, закреплённое дерево и ленивые blob, pagination/coverage, без clone |
| R2 | Универсальный Git | Явный partial cache, поддержка фильтра, без скрытого полного fallback |
| R3 | Remote worker | Аутентифицированный анализ на сервере без передачи исходников клиенту |

R1 начат: HTTPS-адаптер дерева GitHub/GitLab, фиксация коммита, явный env-токен, статус неполного покрытия. Четыре локальных теста с моками; реальный API и ленивые blob ещё предстоят.

## Новые обязательные направления
- C1: compare CLI и два синхронизированных графа.
- P1: typed Method Playground и изолированные runner; P2: Network Playground mock/live с разрешениями.
- A1: менеджер авторизации и private repo acceptance.
- UX1: общая дизайн-система, adaptive Studio/Mobile, accessibility.
- QA: постоянный [реестр тестов](testing.md); критерии обязательны для приёмки.

C1 начат: JSON и офлайн HTML сравнение идентичностей; source semantic, R8, edge diff и Studio впереди.

I18N-01 начат: единые EN/RU словари, CLI и Android import/fallback, локальный runner. HTML локализован; APK, Studio и UI-приёмка ещё OPEN.

JVM-01: первый Java semantic adapter и bounded call hierarchy реализованы; Kotlin, разрешённый Gradle/Android classpath, полиморфизм, наследование и Studio остаются OPEN.

Studio начат: интерактивный offline-граф соседей, поиск, свойства и навигация. Полноценный desktop/web service, compare, zoom/pan, MCP и UI runtime ещё OPEN.

WS-01/SESSION-01/TOOL-01 начаты: объединение графов, snapshot и фильтры CLI, диагностика инструментов и явный JDK. Автоматическое разрешение cross-project, GUI-сессии, полный profile manager и матрица версий OPEN.

Первый workspace-studio: галочки и экспорт view state; GUI Save As/автосохранение, полное разрешение зависимостей, layout и приёмка остаются OPEN.
