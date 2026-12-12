# ArchSonde

**Увидеть код. Проследить его поведение.**

Открытая локальная платформа визуализации архитектуры, отладки в реальном времени, исследования UI и анализа кода для разработчиков и ИИ-агентов.

[English](README.md) · [Архитектура](docs/ru/architecture.md) · [План развития](docs/ru/roadmap.md) · [Участие](CONTRIBUTING.md) · [Безопасность](SECURITY.md)

## Статус
Ранняя разработка в ветке `dev` (pre-alpha). Первый CLI: инвентаризация файлов, кандидаты Gradle-модулей, JSON-запросы соседей, явное клонирование Git, список ADB и запуск внешнего scrcpy. [Начало работы](docs/ru/getting-started.md). Запланированные возможности не означают реализованную поддержку.

## Цели
- Графы проектов, модулей, пакетов, классов, методов, вызовов и последствий изменений.
- Связь выполнения программы, логов, сетевых запросов, исключений, метрик и экранов с исходным кодом.
- Android в первую очередь (Java/Kotlin, Gradle, Android TV, XML/Compose); расширения для других языков и платформ.
- Локальные папки и удалённые Git-репозитории: GitHub, корпоративный GitLab, Bitbucket и произвольные Git-серверы.
- Linux, Windows, macOS, браузерный интерфейс и опциональный мобильный клиент Android/iOS.
- CLI, REST, MCP и переносимые Agent Skills без привязки к моделям. Для детерминированного анализа LLM не нужна.

## Лицензия
GPL-3.0-only для приложения и ядра. Независимые SDK, протоколы, инструментация Gradle и Skills планируются под Apache-2.0 с явными лицензиями компонентов. scrcpy — внешняя зависимость Apache-2.0.

Проект пока не готов к промышленной эксплуатации.

## Мобильный ADB
[Экспериментальный Android Host](mobile/android/README.ru.md) и [архитектурное решение](docs/ru/mobile-adb.md): прямая авторизованная TCP/USB-отладка без ПК плюс компаньон. APK/оборудование пока не проверены.

## Анализ Gradle (экспериментальный)
`python -m archsonde gradle PATH` добавляет буквальные объявления модулей Gradle и кандидаты project-зависимостей к графу инвентаризации. Без исполнения Gradle и семантического разрешения. См. [Начало работы](docs/ru/getting-started.md).

## Бинарный и удалённый анализ
Экспериментальный `python -m archsonde binary PATH` исследует декларации доверенных APK/AAB/DEX. [Бинарный анализ](docs/ru/binary-analysis.md) · [Удалённый анализ без полного clone](docs/ru/remote-analysis.md). Invoke-графа пока нет. Экспериментальный `remote-tree` читает метаданные дерева GitHub/GitLab по HTTPS без clone; чтение blob и семантика пока не реализованы.

## Требования и тестирование
[Сравнение](docs/ru/comparison.md) · [Лаборатория](docs/ru/playground.md) · [Авторизация](docs/ru/authentication.md) · [UI/UX](docs/ru/design-system.md) · [Тестирование](docs/ru/testing.md)

Экспериментальный `archsonde compare LEFT.json RIGHT.json [--html]` сопоставляет идентичности и выдаёт JSON или офлайн-таблицу рядом. Это ещё не синхронизированное полотно графов и не семантический source analyzer.

Общие языковые файлы EN/RU, настраиваемый резервный язык и локальные автотесты: `python scripts/check.py`. См. [дизайн-систему](docs/ru/design-system.md).

Экспериментальный `archsonde java PATH` (JDK) извлекает Java-символы, JVM-сигнатуры и статические цели вызовов; `archsonde hierarchy GRAPH NODE` обходит цепочку. Kotlin/Android classpath пока отсутствует.

Первый интерактивный offline Studio: `python -m archsonde --lang ru studio GRAPH.json > studio.html` (поиск и локальный граф соседей).

Мультипроектные сессии (`workspace-create`, `workspace-view`, `workspace-update`) и диагностика инструментов (`toolchains`). См. начало работы.

Групповой CLI: `archsonde --help`, `archsonde project --help`, `archsonde graph --help`, `archsonde tree --help`. Прежние команды сохранены; опечатки дают подсказки, не выполняются автоматически. См. [начало работы](docs/ru/getting-started.md).

Настольная панель операций: `archsonde --lang ru gui launch` (нужен Tk). Формы из общего реестра CLI; полноценный Studio ещё разрабатывается.
