# Android-сборщик экранов — Developer Preview (S03.3)

Apache-2.0, независимо от GPL-ядра desktop. Пока подключение исходниками, не опубликованный AAR и не автоматический Gradle-плагин.

## Подключение

Скопировать два Java-файла из `src/main/java/io/archsonde/screen/` в **src/debug/java/io/archsonde/screen/** исследуемого приложения, не в src/main. В приложении должна быть совместимая библиотека AndroidX Fragment; версии зависимостей автоматически не менять. Не ссылаться на debug-класс из release source sets.

Из явного debug-действия на главном потоке живой FragmentActivity (в том числе AppCompatActivity):

```kotlin
val observation = io.archsonde.screen.AndroidXScreenCapture.capture(this)
```

Результат — JSON-строка в RAM. Недопустимы non-debuggable приложение, вызов не на главном потоке и уничтоженная Activity. Нет автоматического сбора, регистрации lifecycle, сети, логирования, сохранения или экспортируемых manifest-компонентов. Сбор только по разрешению оператора.

Если оператор явно запросил файл, записать строку под новым именем в приватной директории приложения на worker-потоке, затем перенести с авторизованного debug-устройства разрешённым способом. Автоматического ADB-подключения и экспорта пока нет.

Импортировать файл через Studio → Экраны → Runtime (импорт), либо:
```sh
python3 -m archsonde graph runtime-screens observation.json
```

## Ограничения

Одна выбранная AndroidX FragmentActivity, её FragmentManager.getFragments() и дочерние managers добавленных Fragment. Идентичность экземпляров локальна для снимка. До 4096 экземпляров, глубина 128, ASCII-имена классов по схеме v1. Повтор экземпляра, некорректные метаданные или ошибка обхода отменяют весь снимок. Порядок соседей не означает z-order, навигацию или видимость. Пока нет всех Activity процесса, detached Fragment, полного back stack, Compose, android.app.Fragment, деревьев View, скриншотов и точной связи с исходниками/сборкой. Без reflection. Android 7 и другие версии не заявляются проверенными до приёмки. Мобильный клиент ArchSonde не требуется.

## Проверка

`python3 -m unittest tests.runtime.test_screen_sdk -v` компилирует чистый JVM-сборщик, запускает 10 проверок и проверяет JSON через Python-импортёр. Android SDK для этого теста не нужен. Чистый JVM-набор прошёл 10/10 на JDK 21, javac --release 8; JSON прочитан Python локально. Репозиторный кросс-языковой тест добавлен, но не запускался. Компиляция AndroidX-адаптера, интеграция в доверенное debug-приложение, исключение из release, устройство и нагрузка на главный поток — OPEN.

[English](README.md)
