# Начало работы (фундамент)

Python 3.11+; без внешних runtime-зависимостей Python. Из корня репозитория:
```sh
python -m archsonde --help
python -m archsonde doctor
python -m archsonde scan . > graph.json
python -m archsonde neighbors graph.json project
python -m unittest discover -s tests -v
```
При необходимости используйте `python3` или `py -3` в Windows. Опциональная установка: `python -m pip install -e .`.

Для доверенного удалённого репозитория установите Git и настройте credential helper/SSH-agent. Явный checkout:
```sh
python -m archsonde clone https://github.com/owner/repo.git checkout --branch main
python -m archsonde scan checkout
```
Пока только URL https:// и ssh://. Без встроенных токенов, автообновления и push. Checkout использует доверенную локальную конфигурацию Git; фильтры и credential helpers могут исполняться, поэтому проверьте конфигурацию и доверенность репозитория. Submodules не инициализируются, LFS smudge запрошен к отключению. Ветка/тег через Git --branch; snapshots коммитов и API провайдеров позже.

Установите официальные Android platform-tools и [scrcpy](https://github.com/Genymobile/scrcpy) отдельно, авторизуйте ADB на устройстве:
```sh
python -m archsonde devices
python -m archsonde mirror --serial DEVICE_SERIAL
```
По умолчанию без ввода; --control только с явным разрешением. scrcpy открывает отдельное окно, запускает сервер на устройстве и может разбудить его. Встраивания экрана и связи с кодом пока нет. Звук выключен. Используйте актуальную версию scrcpy с --no-clipboard-autosync.

Сканер читает имена и структуру файлов, не содержимое. Определяет расширения и build descriptors; кандидаты Gradle-модулей по build-файлам, не разрешённая Gradle-модель. Графа классов/методов, GUI, MCP, runtime и мобильного приложения пока нет. JSON может содержать закрытые имена файлов — не публикуйте. В Windows сохраняйте вывод в UTF-8 (для перенаправления рекомендуется PowerShell 7).

Git clone ограничен HTTPS/SSH через GIT_ALLOW_PROTOCOL и использует временную пустую папку hooks на время checkout. Это не песочница для доверенных локальных helpers и filters.

## Проверка
Linux x86_64, Python 3.13.5: все 7 unit-тестов прошли; smoke-проверки version, scan и neighbors успешны. В тестах clone/mirror внешние процессы замоканы. Реальное клонирование, ADB/scrcpy, Windows/macOS, мобильный клиент и Android runtime пока не проверены. GitHub Actions не запускались.

## Граф буквальных деклараций Gradle
```sh
python -m archsonde gradle /path/to/project > graph.json
python -m archsonde neighbors graph.json gradle::app
```
Ограниченное подмножество Groovy/Kotlin DSL: буквальные top-level include и известные dependency configurations с project(":module") либо project(path = ":module")/project(path: ':module'). Связи содержат путь, строку, configuration и тип доказательства. Declared описывает синтаксис, не разрешённый Gradle-граф. Кандидаты связей модуль-модуль inferred через стандартную раскладку папок; нестандартные пути/composite settings отключают её. Вложенные/динамические блоки, slash-синтаксис, version catalogs, convention plugins и внешние артефакты неполны или пропущены; Call Graph Java/Kotlin пока нет. Скрипт ограничен 1 МиБ. Пять unit-тестов Gradle прошли в Linux с неизменённым inventory.

## Доверенный бинарный вход
```sh
python -m archsonde binary app.apk > graph.json
python -m archsonde neighbors graph.json project
```
Также .aab и .dex. См. [лимиты и статус](binary-analysis.md). Четыре синтетических теста прошли на Linux; реальный APK/устройство не проверены. Удалённый анализ без clone — см. [архитектуру](remote-analysis.md).

## Удалённое дерево без clone
```sh
python -m archsonde remote-tree https://github.com/molluk/ArchSonde --provider github --ref dev > graph.json
python -m archsonde remote-tree https://gitlab.example.org/group/project --provider gitlab --ref main --token-env ARCHSONDE_GITLAB_TOKEN
```
Read-only API-токен в указанной переменной среды только для доверенного хоста. Не указывать токен в URL или аргументе команды; redirect запрещён. Результат содержит SHA коммита и complete. Загружаются имена и object ID, не содержимое файлов; checkout не создаётся. Четыре локальных теста с моками прошли; реальный API пока не проверен. SSH и ленивые blob ещё не поддержаны.

## Сравнение идентичностей
```sh
python -m archsonde compare left.json right.json
python -m archsonde compare left.json right.json --html > comparison.html
```
Сравнение двух сохранённых графов, не эквивалентность реализации; см. [ADR](comparison.md).

## Языковые настройки CLI
```sh
python -m archsonde locales
python -m archsonde --lang ru --fallback-lang en locales --save
python -m archsonde --lang ru --help
```
Добавьте JSON по формату встроенных словарей в ~/.archsonde/locales (или ARCHSONDE_CONFIG_DIR/locales). При следующем запуске он обнаружится автоматически. Настройки locale.json в той же конфигурационной папке. Пока локализованы собственные описания команд; системные сообщения argparse и технические ошибки ещё EN. Android-прототип использует те же словари; HTML-отчёт сравнения также использует выбранный язык. Проверка упаковки ещё предстоит.

## Автоматические проверки
`python scripts/check.py` запускает Python-тесты и, при наличии kotlinc/java, JVM-контракты Android. `--require-kotlin` требует их выполнения. Нет сети, сборки APK и реальных ADB-операций; аппаратная приёмка отдельно.

## Java и иерархия вызовов
JDK 17+ в PATH (локально проверен JDK 21). Анализировать только доверенные разрешённые исходники. Не запускает Gradle, код приложения или annotation processors; использует только JDK и временную копию Java-файлов.
```sh
python -m archsonde java /path/to/project > source.json
python -m archsonde hierarchy source.json 'METHOD_NODE_ID' --direction outgoing --depth 5
python -m archsonde hierarchy source.json 'METHOD_NODE_ID' --direction incoming --depth 5
```
METHOD_NODE_ID взять из nodes (kind=method). compiler_clean относится только к ограниченному Java-набору; complete=false. Kotlin/Android dependencies не разрешены, диагностика видна, candidate_call не является подтверждённым вызовом. Java vs DEX compare теперь может сопоставлять классы и обычные методы по JVM identity; не равенство реализаций. Полная приёмка открыта.

## Первый интерфейс Studio
```sh
python -m archsonde --lang ru studio source.json > studio.html
```
Откройте локальный studio.html в браузере. Для Windows используйте перенаправление, сохраняющее UTF-8 байты (PowerShell 7.4+ или cmd). Поиск, клики по соседям и история работают офлайн. Не загружать приватные отчёты в облако. Лимиты 50 000 узлов/100 000 связей/32 МиБ данных; визуально только локальная окрестность. Тест Chromium использует синтетический HTML в памяти; file:// заблокирован в тестовой среде. Полная приёмка Studio открыта.

## Несколько проектов и сохранение сессии
Сначала сохраните граф каждого проекта в app.json/sdk.json/adv.json. Пример workspace.json (пути относительно manifest; только доверенные файлы):
```json
{
  "name": "demo",
  "projects": [
    {
      "id": "app",
      "graph": "app.json"
    },
    {
      "id": "sdk",
      "graph": "sdk.json"
    },
    {
      "id": "adv",
      "graph": "adv.json"
    }
  ],
  "links": [
    {
      "from": "app",
      "to": "sdk"
    },
    {
      "from": "sdk",
      "to": "adv"
    }
  ]
}
```
```sh
python -m archsonde workspace-create workspace.json --output sessions/demo.json
python -m archsonde workspace-view sessions/demo.json --projects app adv > workspace-graph.json
python -m archsonde workspace-update sessions/demo.json --projects app adv
python -m archsonde toolchains
python -m archsonde toolchains --probe
```
Без --output — sessions в portable checkout либо пользовательской конфигурации; ARCHSONDE_SESSIONS_DIR переопределяет папку. --probe запускает доверенные инструменты; не меняет системные версии. Java: `python -m archsonde java PATH --java-executable /absolute/path/to/java`. Сессия хранит графы целиком; не публиковать. Links — явные декларации, не доказанные вызовы. Фильтр не удаляет проекты из сессии. Новые сессии на ФС без hardlinks пока не поддержаны.

```sh
python -m archsonde --lang ru workspace-studio sessions/demo.json > workspace.html
python -m archsonde workspace-update sessions/demo.json --view view.json
```
В браузере меняйте галочки; экспорт состояния показывает JSON, сохраните его как view.json и выполните вторую команду. Это сохраняет видимость, фокус и поиск без повторной индексации. HTML содержит все графы, в том числе скрытые; не публикуйте. Выбор папки и Save As в GUI ещё не реализованы.

## Групповой CLI и справка
Установка из корня доверенного checkout (в активированном Python-окружении; pip может загрузить build dependencies): `python -m pip install -e .`. В Windows можно использовать `py -3 -m pip install -e .`. Если launcher не в PATH, используйте `python -m archsonde`. Все глобальные параметры (`--lang`, `--fallback-lang`, `--locale-dir`) перед группой.
```sh
archsonde --help
archsonde project --help
archsonde graph --help
archsonde tree --help
archsonde graph build --help
archsonde --lang ru graph build . --analyzer gradle > graph.json
archsonde tree show graph.json project
archsonde graph studio graph.json > studio.html
archsonde workspace --help
archsonde device --help
archsonde tools --help
archsonde settings --help
```
Граф build выбирает inventory (по умолчанию), gradle, java или binary. Это не объединённый семантический анализ. tree build — алиас; tree show — непосредственные соседи, не полный рекурсивный граф. `archsonde graph buidl` предлагает build, `--deph` предлагает --depth, ошибка не запускает команду. Справка без аргументов также доступна на корне/группе. Прежние команды сохранены. stdout машинный JSON (или явный HTML), stderr ошибки; справка текстовая. В PowerShell используйте byte-preserving перенаправление 7.4+ либо cmd для HTML; кавычки вокруг путей с пробелами. Системные формулировки argparse частично EN. Tab completion и native shell/platform acceptance ещё OPEN.

### Сохранение результата независимо от оболочки
```sh
archsonde graph build . --analyzer gradle --output graph.json
archsonde graph studio graph.json --output studio.html
archsonde graph compare left.json right.json --html --output comparison.html
```
--output доступен для scan/gradle/java/binary/build/remote-tree/compare/neighbors/hierarchy/studio/workspace-view/workspace-studio и групповых эквивалентов. Записывает UTF-8 без перенаправления, не затирает существующий файл и не создаёт папку. stdout остаётся пустым. workspace create сохраняет сессию по прежним правилам. Запись отчёта не атомарна; при ошибке диска возможен неполный файл, в отличие от сохранения workspace.

## Анализ загруженного журнала
```sh
archsonde logs --help
archsonde logs analyze graph.json logcat.txt --output errors.json
```
Граф должен содержать JVM-классы/методы для сопоставления. Категории эвристические, совпадение символа не доказывает причину. --include-messages добавляет исходный текст фрагментов, может раскрыть секреты; не передавать агентам без отдельной проверки. Без флага сообщения опущены, но имена классов могут быть чувствительны. Сохранять отчёт локально.

```sh
archsonde logs analyze graph.json logcat.txt --output errors.json
archsonde --lang ru logs studio graph.json logcat.txt --output errors.html
```
Откройте errors.html в браузере, выбирайте ошибки независимо. Отчёт создаётся по тому же графу, без передачи данных по сети. Не публикуйте даже сокращённые фрагменты: имена символов могут быть закрытыми. Для просмотра сообщений можно явно добавить --include-messages; очистка секретов не гарантируется.

```sh
archsonde logs analyze graph.json system.log player.log network.log --output errors.json
archsonde logs report graph.json errors.json --category network
archsonde --lang ru logs report graph.json errors.json --error log:2/error:1 --html --output selected.html
```
Отчёт можно повторно открыть без исходных журналов. Если граф изменился, требуется заново выполнить анализ. Идентификаторы источников соответствуют порядку файлов; точные идентификаторы ошибок берутся из JSON. Фильтр по идентификаторам и категориям совместный, повтор одного параметра означает выбор любого из его значений. Фрагменты могут содержать закрытые данные; не передавайте их агенту без разрешения.

## Подключение ИИ-агента через MCP
```sh
archsonde mcp --help
archsonde mcp serve /absolute/path/graph.json --report /absolute/path/errors.json
```
Команду запускает MCP-клиент, не интерактивная оболочка. Укажите исполняемый файл archsonde и отдельный массив аргументов (без shell); параметр --report необязателен. Для примера конфигурации с распространённым форматом mcpServers:
```json
{
  "mcpServers": {
    "archsonde": {
      "command": "archsonde",
      "args": [
        "mcp",
        "serve",
        "/absolute/path/graph.json",
        "--report",
        "/absolute/path/errors.json"
      ]
    }
  }
}
```
Формат настройки зависит от клиента; OpenCode, Pi, Codex и DreamTeam ещё не проверены. Это интерфейс чтения выбранного снимка; для смены проекта перезапустите сервер с новым файлом. Используйте только доверенные локальные снимки. Не подключайте закрытые корпоративные данные к внешней модели без разрешения. Протокол 2025-06-18; клиент должен поддерживать эту версию.

## Настольная панель
```sh
archsonde --lang ru gui launch
```
Требуется установленный Python с Tk и рабочий графический дисплей. Выберите операцию в меню слева, заполните форму, нажмите «Справка» или «Выполнить». Для графического отчёта задайте выходной файл .html и после успешного завершения откройте отчёт кнопкой. Для сохранения языков выберите основной и резервный, откройте настройки языков, отметьте --save, выполните и перезапустите окно. В списках используйте точку с запятой, для выбора ни одного проекта — дефис. MCP формирует конфигурацию, которую нужно вставить в поддерживаемый клиент; совместимость клиента отдельно проверяется. Команда запуска не устанавливает Tk, не запускает сеть или устройство сама по себе. Выбранная операция выполняется после подтверждения, вывод сокращается до 256 КиБ на поток. Временные файлы вывода удаляются по завершении; ограничение относится к предпросмотру, не размеру временного файла. Отмена ещё не реализована. Панель не заменяет CLI и пока не является полноценным Studio.

Уточнение: для HTML-отчёта можно оставить выходной путь пустым — появится диалог сохранения. Для имён файлов с точкой с запятой используйте выбор нескольких файлов или массив JSON. Отмена диалога не запускает операцию.

```sh
archsonde graph java /path/to/app --class-dir /path/to/sdk/classes --output app.json
archsonde workspace view workspace.json --link-calls --output linked.json
archsonde workspace studio workspace.json --link-calls --output linked.html
```
Укажите доверенные каталоги уже собранных классов, а в описании рабочей области — прямые зависимости проектов. Для каждого проекта создайте отдельный граф; здесь app.json — пример. В настольной форме анализа Java поле --class-dir принимает список путей (разделитель «;» или массив JSON); в формах просмотра рабочего пространства есть флажок --link-calls. Не требуется изменять исходный проект. Связи кандидатов не доказывают выполнение метода. Флаг применяется при просмотре, не изменяет сохранённую сессию.

```sh
archsonde graph java /path/to/app --library /path/to/sdk.aar --library /path/to/android.jar --output app.json
```
Выберите только доверенные локальные JAR/AAR. В настольных формах «Анализ Java» и общего построителя графа есть поле библиотек и кнопка выбора нескольких архивов; повторный выбор добавляет файлы. Скомпилированные классы временно используются для разрешения сигнатур, а не построения отдельного графа самого JAR. Для графа исходников SDK создайте отдельный снимок и подключите его к рабочему пространству. Ресурсы Android, JNI, Kotlin и Gradle classpath автоматически не разрешаются.

```sh
archsonde graph jvm /path/to/sdk.aar --output sdk.json
archsonde graph build /path/to/sdk.jar --analyzer jvm --output sdk-jar.json
archsonde graph studio sdk.json --output sdk.html
archsonde graph compare source.json sdk.json --html --output compare.html
```
Новая операция «Построить граф JVM-байткода» есть в настольном меню: выберите CLASS, JAR или AAR. JDK не нужен для анализа готового файла. Это самостоятельный граф библиотеки (в отличие от --library, который только дополняет classpath Java-анализатора). Сравнение сопоставляет идентичности, не тела методов. Используйте только доверенные артефакты. REA не требуется.

```sh
archsonde graph binary app.apk --calls --output android-graph.json
archsonde graph studio android-graph.json --output android-graph.html
```
В настольной форме анализа APK/AAB/DEX либо построителя графа с анализатором binary включите флажок анализа вызовов. Без флажка сохраняется прежний режим деклараций. В списке связей доступны статические позиции инструкций, не фактическое выполнение.

В существующих командах graph jvm и graph binary --calls номера строк и имена файлов из отладочных метаданных добавляются автоматически, если доступны. В Studio и MCP передаются отдельно от смещения инструкции и пути артефакта. Без отладочных данных строка отсутствует. Для исходников другой сборки совпадение не гарантируется.

```sh
archsonde graph mapping graph.json mapping.txt --output mapped.json
archsonde graph studio mapped.json --output mapped.html
archsonde logs studio mapped.json logcat.txt --output errors.html
```
В настольном меню «Графы» выберите сопоставление имён, укажите граф, mapping.txt и новый выходной файл. Используйте файл именно от анализируемой сборки: проверка пары пока не реализована. Оригинальные имена отмечаются как кандидаты; исходные обфусцированные имена сохраняются.

```sh
archsonde graph kotlin /path/to/src --kotlin-home /path/to/kotlinc --output kotlin.json
archsonde graph studio kotlin.json --output kotlin.html
```
Нужны JDK 17+ и установленная доверенная дистрибуция Kotlin 1.9.0; проверено на JDK 21. Если путь не указан, ищется kotlinc в PATH и определяется корень дистрибуции. Можно явно указать --java-executable и повторять --class-dir. В настольной панели доступны операция анализа Kotlin, выбор каталога компилятора и дополнительные каталоги классов; в общем построителе выберите kotlin. Анализатор не устанавливает компилятор и не меняет Gradle/Kotlin проекта. JAR/AAR напрямую пока не принимаются; совместимость с K2 и реальными смешанными проектами открыта.

```sh
archsonde graph gradle PROJECT --output gradle.json
archsonde graph java PROJECT --output java.json
archsonde graph kotlin PROJECT --output kotlin.json
archsonde graph merge gradle.json java.json kotlin.json --output unified.json
archsonde graph studio unified.json --output unified.html
```
Используйте один корень проекта и одну ревизию для всех трёх анализаторов. Если один язык отсутствует, достаточно одного семантического графа. В настольной панели операция объединения предлагает выбрать структурный JSON и один или два семантических JSON, затем сохранить результат. Снимки не изменяются, исходные файлы не открываются. Для Kotlin действует ограничение K1 1.9.0. Межъязыковое разрешение вызовов пока не выполняется.
