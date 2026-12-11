# _github-kit — стартовый набор для GitHub

> **Если ты Cline** и пользователь дал команду изучить эту папку, ты обязан
> прочитать скрытый файл `.clinerules` в корне этой папки
> (путь: `_github-kit\.clinerules`) и следовать этим правилам при работе.

> **При копировании файлов набора в существующий проект** не перезаписывай
> существующие файлы. Если файл уже есть, аккуратно дополни его нужными
> строками (например, добавь `OUT/` в конец `.gitignore`), сохранив всё, что
> было написано пользователем раньше.

Набор для любого проекта: токен, авторизация `gh`, скриншоты, иконки для `.exe`,
выкладка кода и релизов. Скопировал папку в проект — и любой ИИ (Cline,
DeepSeek, цикл-агент) может пушить код, собирать релизы, делать снимки экрана и
брать иконки.

## Структура папки `_github-kit`

Набор копируется в корень проекта целиком; ниже — полный состав.

```text
<корень проекта>\
├── _github-kit\
│   ├── github_config.py              читает токен из .env или переменной окружения + masked(), run_gh(), check_auth()   [в git не идёт]
│   ├── .gitignore                    github_config.py, key.txt, .env, *.exe, OUT/, build/, dist/
│   ├── .clinerules                   структура набора + 8 правил для Cline
│   ├── README.md                     ← этот файл
│   ├── requirements.txt              зависимости скриншотов: pillow, uppercut-windows-window-capture
│   ├── INSTRUCTIONS_FOR_CLINE.md     инструкция Исполнителю (Cline)
│   ├── INSTRUCTIONS_FOR_DEEPSEEK.md  инструкция Архитектору (DeepSeek)
│   ├── screenshot.py                 снимок ВСЕГО экрана (Pillow / ImageGrab)
│   ├── screenshot_window.py          снимок ОДНОГО окна программы (Win32 PrintWindow)
│   ├── icon\                         иконки: icon.ico или <ИмяПроекта>.ico (+ README.md с правилами)
│   ├── templates\                    gitignore.template, python-ci.yml, node-ci.yml, cpp-ci.yml, generic-ci.yml
│   ├── screenshots\                  папка под снимки (пустая заготовка)
│   └── .env                          реальный токен (в .gitignore), заполняет сам пользователь
└── screenshots\                      ← сюда оба скрипта пишут по умолчанию
```

| Путь | Назначение |
|---|---|
| `github_config.py` | читает токен GitHub (`GITHUB_TOKEN`) из `.env`/окружения и отдаёт помощников `masked()`, `run_gh()`, `check_auth()` — **в git не попадает** |
| `.gitignore` | исключения этой папки: токен, ключи, `.env`, артефакты сборки |
| `requirements.txt` | зависимости скриншотов: `pillow`, `uppercut-windows-window-capture` |
| `.clinerules` | структура набора и правила для Cline: скриншоты, иконки, токен, код vs EXE |
| `screenshot.py` | снимок **всего экрана** в `screenshots/` на Pillow (`ImageGrab`) — замена MCP |
| `screenshot_window.py` | снимок **одного окна** программы (Win32 `PrintWindow`) — картинки для README |
| `icon/` | сюда пользователь кладёт `icon.ico` или `<ИмяПроекта>.ico`; правила — `icon/README.md` |
| `templates/` | `gitignore.template`, `python-ci.yml`, `node-ci.yml`, `cpp-ci.yml`, `generic-ci.yml` |
| `INSTRUCTIONS_FOR_CLINE.md` | подробная инструкция для Исполнителя |
| `INSTRUCTIONS_FOR_DEEPSEEK.md` | как Архитектор ставит задачи на GitHub и на скриншоты |
| `screenshots/` | папка со снимками; в `.gitignore` **не** добавляется — снимки нужны в README |
| `.env` | реальный токен (в `.gitignore`): заполняет сам пользователь, в git не попадает. При передаче набора папка копируется вместе с ним — очистить перед передачей |

Куда именно попадает снимок: оба скрипта считают корнем проекта папку, внутри
которой лежит `_github-kit`, поэтому без ключа `--dir` файл ложится в
`<корень проекта>\screenshots`. Нужно держать снимки внутри набора — добавьте
`--dir _github-kit\screenshots` (в `_github-kit/screenshots/` уже лежит пустая
папка-заготовка).

## Быстрый старт

1. Скопировать папку `_github-kit` в корень проекта.
2. Авторизовать `gh` (раздел 1) и проверить: `gh auth status`.
3. Работать по назначению:
   * код — `git add` / `commit` / `push` (раздел 4);
   * `.exe` — только `gh release create`, никогда `git add` (раздел 5);
   * скриншоты — `screenshot_window.py` (окно программы) или `screenshot.py`
     (весь экран), файлы в `screenshots/` (раздел 2);
   * иконки — брать из `icon/`, не рисовать (раздел 3).

## 1. Токен и авторизация `gh` CLI

В файлах набора токенов нет (только плейсхолдеры). Исключение — файл `.env`,
который вы заполняете сами. В текущем состоянии в нём может быть ваш рабочий
токен.
`github_config.py` берёт `GITHUB_TOKEN` из переменной окружения, а если её нет —
читает `.env` рядом с собой (перечень переменных — `.env.example`). Файл `.env`
добавлен в `.gitignore`, поэтому в репозиторий не попадает. Дублировать токен в
других файлах нельзя: в README, отчётах, логах и коммитах только `masked()` →
`ghp_****p6HS`.

> **Внимание:** в текущем `.env` может быть ваш личный токен. При передаче папки
> другому человеку или публикации в открытый доступ проверяйте наличие и
> содержимое файла `.env` и удаляйте его при необходимости.

Настройка один раз (в папке `_github-kit`):

Если файла `.env` ещё нет — скопируйте `.env.example` в `.env`. Если файл уже
есть — **НЕ перезаписывайте** его. Откройте и впишите `GITHUB_TOKEN` вручную,
сохранив всё, что там было (права: `repo` + `workflow`).

Авторизация `gh` — без вывода токена в консоль: `github_config.py` передаёт
токен дочерним процессам через переменную окружения `GH_TOKEN`, поэтому
`gh auth login --with-token` не нужен, а `echo "<токен>" | ...` запрещён (токен
попадёт в историю команд). Если `gh` вызывается руками из этой же консоли —
положите значение из `.env` в `GH_TOKEN`.

Проверка (обе команды безопасны, токен не печатают):

```cmd
gh auth status
py -3 _github-kit\github_config.py
```

Как читать вывод:

| Строка вывода | Что значит |
|---|---|
| `Logged in to github.com account <аккаунт>` | токен принят, всё готово |
| `Token scopes: 'repo', 'workflow'` | хватает для пуша, релизов и Actions |
| `Missing required token scopes: 'read:org'` | на работу с репозиториями владельца не влияет; нужно только для операций внутри организаций |
| `Active account: false` | есть второй аккаунт; активен верхний в списке |

Второй способ — не записывать токен в настройки `gh`, а отдавать его через
переменную окружения `GH_TOKEN`. Именно так работает `run_gh()`:

```python
from github_config import GITHUB_TOKEN, run_gh, masked

print(masked())                                    # ghp_****p6HS — для отчёта
run_gh("auth", "status")                           # проверка
run_gh("release", "create", "v1.0.0", "OUT\\App.exe", "--title", "v1.0.0")
```

Правила безопасности:

* токен не печатать в логи, отчёты и коммит-сообщения — только `masked()`;
* `github_config.py` не должен попасть в git, проверка:
  `git check-ignore -v github_config.py` (должна вывести строку из `.gitignore`);
* если токен всё же уехал в коммит — считать его скомпрометированным и
  перевыпустить, а коммит переписать.

## 2. Скриншоты для GitHub

### Вариант A — MCP-сервер `remote-pc-mcp` (рекомендуется)

Если MCP подключён, скриншот делает сам сервер: Cline вызывает инструмент и
получает картинку прямо в чат — ни Python, ни скриптов не нужно.

Установка:

1. В Cline открыть панель **MCP Servers** (иконка MCP вверху чата) →
   **Configure MCP Servers** (`cline_mcp_settings.json`).
2. Добавить сервер `remote-pc-mcp` и указать команду запуска из README этого
   сервера (`command` / `args`):

```json
{
  "mcpServers": {
    "remote-pc-mcp": {
      "command": "<команда запуска из README remote-pc-mcp>",
      "args": ["<аргументы из README remote-pc-mcp>"],
      "disabled": false,
      "autoApprove": ["screenshot"]
    }
  }
}
```

3. Сохранить → перезагрузить окно Cline → в списке инструментов появится
   захват экрана.

### Вариант B — MCP нет: `screenshot.py`

Cline (или любой ИИ) пишет/запускает скрипт на `PIL.ImageGrab`, снимок
складывается в `screenshots/` проекта. Готовый скрипт уже лежит в наборе:

```cmd
py -3 _github-kit\screenshot.py                          :: screenshots\shot_2026-12-04_18-30-00.png
py -3 _github-kit\screenshot.py --delay 3                :: пауза, чтобы успеть открыть окно
py -3 _github-kit\screenshot.py --all-monitors           :: все мониторы одним файлом
py -3 _github-kit\screenshot.py --monitor 2              :: только второй монитор
py -3 _github-kit\screenshot.py --region 0 0 1280 720 --out ui_before
py -3 _github-kit\screenshot.py --dir screenshots\ui     :: своя папка
```

| Ключ | Что делает |
|---|---|
| `--dir` | папка для снимков (по умолчанию `<корень проекта>\screenshots`) |
| `--out` | имя файла без пути; расширения нет — добавится `.png` |
| `--delay СЕК` | пауза перед снимком |
| `--all-monitors` | все мониторы в одно изображение |
| `--monitor N` | только монитор N (`1` — основной), работает через WinAPI |
| `--region X Y Ш В` | прямоугольник области |

Что важно знать:

* нужен только Pillow: `py -3 -m pip install pillow` (на этой машине уже стоит,
  PIL 13.0.0);
* файл с тем же именем не перезаписывается — добавляется `_2`, `_3`;
* `--monitor` только для Windows (перечисление мониторов через
  `EnumDisplayMonitors`), на один монитор можно не указывать;
* для снимка нужен активный рабочий стол — из сессии службы/CI будет ошибка
  «Снимок не удался»;
* снимки нужны для README — значит `screenshots/` **не** добавляем в
  `.gitignore`, а `*.png` в репозитории держим разумного размера.

### Вариант C — снимок отдельного окна: `screenshot_window.py`

Когда нужны картинки конкретных окон программы (Blender, PixForge, вкладки,
диалоги), а не весь экран: скрипт снимает **одно окно** через Win32
`PrintWindow` — без панели задач, обоев и чужих окон. Окно не выводится на
передний план, поэтому снимать можно фоном и пачкой подряд.

Один раз поставить пакет (только `ctypes`, без зависимостей):

```cmd
py -3 -m pip install uppercut-windows-window-capture
```

```cmd
py -3 _github-kit\screenshot_window.py --list           :: какие окна есть и их точные заголовки
py -3 _github-kit\screenshot_window.py --list Blender   :: окна, где в заголовке есть «Blender»
py -3 _github-kit\screenshot_window.py "Blender"        :: окно целиком, вместе с заголовком
py -3 _github-kit\screenshot_window.py "PixForge" --out converter_batch
py -3 _github-kit\screenshot_window.py "PixForge" --client --out converter_tab_settings
py -3 _github-kit\screenshot_window.py "Blender" --timeout 10 --restore
py -3 _github-kit\screenshot_window.py "Blender" --max-width 1200   :: ужать под README
```

| Ключ | Что делает |
|---|---|
| `--list [заголовок]` | перечислить окна (хэндл, pid, размер, класс, заголовок) и выйти |
| `--out` / `--dir` | имя файла / папка (по умолчанию `<корень проекта>\screenshots`) |
| `--client` | только клиентская область: без заголовка окна и рамки |
| `--restore` | развернуть свёрнутое окно (пауза на перерисовку — автоматически) |
| `--delay СЕК` | пауза перед снимком (анимация, подгрузка) |
| `--timeout СЕК` | сколько ждать появления окна |
| `--match` | `substring` (по умолчанию), `exact`, `glob`, `regex` |
| `--class-name` / `--pid` / `--hwnd` | искать окно по классу, процессу или хэндлу |
| `--first` | первое подходящее окно вместо самого большого |
| `--max-width ПИКС` | уменьшить снимок (нужен Pillow) |
| `--fallback` | `bitblt` (по умолчанию), `screen`, `none` — если `PrintWindow` не сработал |
| `--no-full-content` | без `PW_RENDERFULLCONTENT` — для окон, которые с ним выходят чёрными |
| `--no-crop-to-frame` | не срезать невидимую рамку изменения размера |

Что важно знать:

* невидимая рамка Win10/11 срезается по умолчанию (`frame bounds`), поэтому
  снимок получается ровно по видимому краю окна;
* GPU-окна (Blender, 3ds Max, Electron/VS Code) снимаются с
  `PW_RENDERFULLCONTENT` — проверено на 3ds Max, VS Code, Firefox: вьюпорт и
  интерфейс отрисовываются;
* после `--restore` окно перерисовывается не сразу, поэтому скрипт сам ждёт
  1.5 с — иначе кадр выходит чёрным;
* снимок одноцветный → скрипт пишет об этом в stderr и подсказывает
  `--no-full-content`, `--fallback screen`, `--restore`;
* коды возврата: `0` — окно снято, `1` — окно не найдено или снимок не удался,
  `2` — не установлен пакет, `3` — файл сохранён, но картинка пустая;
* файл с тем же именем не перезаписывается — добавляется `_2`, `_3`.

### Примеры под конкретные задачи: настройки, конвертация, результат

Серия снимков одного окна по шагам сценария — так в README проекта получается
связный набор картинок:

```cmd
:: 1. стартовое окно программы
py -3 _github-kit\screenshot_window.py "PixForge" --out 01_main

:: 2. окно настроек — видно вкладку и параметры
py -3 _github-kit\screenshot_window.py "PixForge" --out 02_settings

:: 3. вкладка конвертации без рамки окна — только интерфейс
py -3 _github-kit\screenshot_window.py "PixForge" --client --out 03_converter

:: 4. процесс пошёл: пауза, чтобы успел обновиться прогресс
py -3 _github-kit\screenshot_window.py "PixForge" --delay 2 --out 04_progress

:: 5. результат конвертации
py -3 _github-kit\screenshot_window.py "PixForge" --out 05_result

:: 6. диалог поверх окна — сначала узнать его заголовок, потом снять
py -3 _github-kit\screenshot_window.py --list
py -3 _github-kit\screenshot_window.py "Готово" --out 06_done
```

Подстановка картинок в README проекта:

```markdown
### Настройки

![Настройки](screenshots/02_settings.png)

### Конвертация и результат

| Процесс | Результат |
|---|---|
| ![Процесс](screenshots/04_progress.png) | ![Результат](screenshots/05_result.png) |
```

Полезные сочетания для разных ситуаций:

| Задача | Команда |
|---|---|
| окно свёрнуто | `... "PixForge" --restore --out main` |
| окно ещё грузится | `... "PixForge" --timeout 15 --out main` |
| только интерфейс, без рамки и заголовка | `... "PixForge" --client --out ui` |
| уменьшить вес картинки для README | `... "PixForge" --client --max-width 1200 --out ui` |
| нужен весь рабочий стол | `py -3 _github-kit\screenshot.py --all-monitors --out desktop` |
| только второй монитор | `py -3 _github-kit\screenshot.py --monitor 2 --out desktop2` |
| своя папка вместо `screenshots/` | добавить к любой команде `--dir screenshots\ui` |

## 3. Иконки для `.exe`

Иконки лежат в папке `icon/` этого набора. Пользователь кладёт туда файлы
сам, ИИ их только использует.

Имена файлов:

| Имя | Когда использовать |
|---|---|
| `icon.ico` | универсальная иконка для любого проекта |
| `<ИмяПроекта>.ico` | отдельная иконка проекта: `PixForge_Converter.ico` |

Использование при сборке (`--icon` из набора `_exe`):

```cmd
py -3.15 _exe\build_exe.py --icon _github-kit\icon\icon.ico
```

Без `--icon` сборщик ищет иконку сам: сначала в корне проекта, затем в
`_github-kit\icon\`. Не нашёл — просто собирает без иконки и молчит. Если `--icon`
указан, а файла по этому пути нет — печатает `[ВНИМАНИЕ] Иконка не найдена.
Сборка будет выполнена без иконки.`

Если файла нет — сказать об этом пользователю одной строкой и собрать `.exe`
без иконки. Заглушки и «нарисованные» иконки не создавать: формат `.ico` с
несколькими размерами (16/32/48/256) из PNG не получается корректно.
Подробности — `icon/README.md`.

## 4. Выкладка кода (git)

Перед любой работой с GitHub — проверка авторизации:

```cmd
gh auth status
```

Порядок:

```cmd
:: 1. Проверить, что секреты не уедут в коммит
git check-ignore -v github_config.py key.txt .env

:: 2. Обычные коммиты и пуш
git add .
git commit -m "что сделано"
git push
```

Первый раз в новом проекте:

```cmd
git init
git branch -M main
copy _github-kit\templates\gitignore.template .gitignore
git add .
git commit -m "Initial commit"
gh repo create <ИмяРепозитория> --private --source . --remote origin --push
```

`gh repo create --push` сам создаёт репозиторий и пушит — токен уже авторизован,
`git remote add` с токеном внутри URL не нужен.

## 5. Выкладка `.exe` — только через `gh release create`

`.exe` **никогда** не добавляется через `git add`: бинарники раздувают
историю, ломают diff и упираются в лимит 100 МБ на файл в git.

```cmd
:: 1. Собрать (набор _exe кладёт результат в OUT\)
py -3.15 _exe\build_exe.py

:: 2. Убедиться, что .exe не попал в git
git status --short

:: 3. Создать релиз и приложить файл
gh release create v1.0.0 "OUT\App.exe" --title "v1.0.0" --notes "Что нового: ..."
```

Полезные варианты:

| Задача | Команда |
|---|---|
| несколько файлов в релиз | `gh release create v1.0.0 "OUT\App.exe" "OUT\App_launcher.exe" --title v1.0.0` |
| черновик | `gh release create v1.0.0 "OUT\App.exe" --draft` |
| предрелиз | `gh release create v1.0.0-rc1 "OUT\App.exe" --prerelease` |
| заметки из коммитов | `gh release create v1.0.0 "OUT\App.exe" --generate-notes` |
| пометить как latest | `gh release create v1.0.0 "OUT\App.exe" --latest` |
| добавить файл в готовый релиз | `gh release upload v1.0.0 "OUT\App.exe" --clobber` |
| удалить релиз | `gh release delete v1.0.0 --yes` |

Правила:

* тег — `v<версия>` (`v1.0.0`), один релиз на версию;
* в `.gitignore` проекта обязательны `*.exe`, `OUT/`, `build/`, `dist/` —
  они уже есть в `templates/gitignore.template`;
* токену хватает прав `repo` + `workflow` (проверено: `gh auth status`);
* если `gh release create` отвечает `HTTP 422` — такой тег уже существует,
  поднять версию или `gh release upload ... --clobber`.

## 6. Требования

* Git;
* GitHub CLI (`gh`) — проверено на 2.105.0;
* Python 3.10+ — для всех скриптов набора (проверено на Python 3.15.2);
* Pillow — для `screenshot.py` и для `--max-width` (проверено на Pillow 13.0.0);
* пакет `uppercut-windows-window-capture` — для `screenshot_window.py`
  (только `ctypes`, зависимостей нет):
  `py -3 -m pip install uppercut-windows-window-capture`;
* всё сразу (Pillow + пакет захвата окна):
  `py -3 -m pip install -r _github-kit\requirements.txt`;
* Cline в VS Code (для `.clinerules`), MCP `remote-pc-mcp` — опционально.

## 7. [ДЛЯ ИИ]

1. Токен брать только из окружения: переменная `GITHUB_TOKEN` (файл `.env`, см.
   `.env.example`) — через `run_gh()` или переменную `GH_TOKEN`. В файлах набора
   токенов нет (только плейсхолдеры); исключение — `.env`, который вы
   заполняете сами. Плейсхолдер сам не «заполнять» и токен у пользователя не
   выпрашивать.
2. Токен никогда не печатать: в выводе и отчётах только `masked()`
   (`ghp_****p6HS`).
3. Перед работой — `gh auth status` (токен не печатается). Если авторизация
   слетела — положить значение из `.env` в переменную окружения `GH_TOKEN`;
   `echo "<токен>" | gh auth login --with-token` не использовать: токен попадёт
   в историю консоли.
4. Скриншоты: окно программы — `screenshot_window.py "Заголовок"` (`--list`
   покажет точные заголовки), весь экран — `screenshot.py`; MCP `remote-pc-mcp`
   только если он подключён. Файлы всегда в `screenshots/`, имя — через `--out`.
5. Иконки — только из `icon/` (`icon.ico`, `<ИмяПроекта>.ico`). Не рисовать, не
   конвертировать PNG в ICO.
6. Код — `git add` / `commit` / `push`. `.exe` — **только**
   `gh release create`; `git add` для `.exe` запрещён.
7. Перед коммитом проверить `git check-ignore -v github_config.py key.txt .env`.
8. Не удалять `.gitignore`, `icon/` и `screenshots/` из проекта.
9. Отчёт о работе писать без токена и без `gh auth`-дампов.

## Лицензия

Это внутренний инструмент, не для публикации.

