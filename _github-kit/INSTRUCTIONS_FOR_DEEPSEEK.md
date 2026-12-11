# Инструкция для Архитектора (DeepSeek): работа с GitHub и скриншотами

## Контекст

В проекте есть папка `_github-kit` — стартовый набор для GitHub: скрипты
скриншотов, иконки, шаблоны workflow и правила для Cline. Токен в файлах набора
не хранится: `github_config.py` берёт `GITHUB_TOKEN` из переменной окружения или
из `.env` рядом с собой (перечень переменных — `.env.example`); пока токен не
задан, в коде стоит плейсхолдер `ВАШ_ТОКЕН_ЗДЕСЬ`. `.env` в `.gitignore`, в
репозиторий не попадает.

Подробности — `_github-kit/README.md`; краткие правила для Исполнителя —
`_github-kit/.clinerules` и `_github-kit/INSTRUCTIONS_FOR_CLINE.md`.

## Структура `_github-kit`

```text
_github-kit\
├── github_config.py              читает токен из .env или переменной окружения + masked(), run_gh(), check_auth()   [в git не идёт]
├── .gitignore                    github_config.py, key.txt, .env, *.exe, OUT/, build/, dist/
├── .clinerules                   правила для Cline (8 пунктов)
├── README.md                     полная инструкция: gh, скриншоты, иконки, код, релизы
├── requirements.txt              зависимости скриншотов: pillow, uppercut-windows-window-capture
├── INSTRUCTIONS_FOR_CLINE.md     инструкция Исполнителю (Cline)
├── INSTRUCTIONS_FOR_DEEPSEEK.md  ← этот файл
├── screenshot.py                 снимок ВСЕГО экрана (Pillow / ImageGrab)
├── screenshot_window.py          снимок ОДНОГО окна программы (Win32 PrintWindow)
├── icon\                         иконки пользователя: icon.ico или <ИмяПроекта>.ico (+ README.md)
├── templates\                    gitignore.template, python-ci.yml, node-ci.yml, cpp-ci.yml, generic-ci.yml
├── screenshots\                  папка под снимки (пустая заготовка)
└── .env                          реальный токен (в .gitignore), заполняет сам пользователь
```

Снимки по умолчанию падают в `<корень проекта>\screenshots` — папку рядом с
`_github-kit`: оба скрипта считают корнем проекта родителя набора. Ключ `--dir`
меняет папку (`--dir _github-kit\screenshots`, если снимки нужны внутри набора).
`screenshots/` в `.gitignore` не добавляется: снимки идут в README проекта.

## Скрипты набора: кто за что отвечает

| Скрипт | Что делает | Когда просить именно его |
|---|---|---|
| `github_config.py` | читает `GITHUB_TOKEN` из `.env`/окружения (токена в коде нет), даёт `masked()` (токен как `ghp_****p6HS`), `run_gh(...)` (вызов `gh` с токеном в `GH_TOKEN`), `check_auth()` (проверка авторизации) | любая работа с GitHub: проверка авторизации, `gh`-команды, релизы |
| `screenshot.py` | снимок **всего экрана** (`PIL.ImageGrab`): `--delay`, `--all-monitors`, `--monitor N`, `--region X Y Ш В`, `--out имя`, `--dir`; файл → `screenshots/` | нужен рабочий стол целиком, несколько мониторов или конкретная область экрана |
| `screenshot_window.py` | снимок **одного окна** программы (Win32 `PrintWindow`, окно не активируется): `--list` (список окон и точных заголовков), `--client`, `--out имя`, `--delay`, `--restore`, `--max-width`, `--match`, `--pid`, `--hwnd`; файл → `screenshots/` | картинки для README: окно программы, его вкладка, диалог, настройки, результат работы |
| `icon\` | иконки пользователя: `icon.ico` (универсальная) или `<ИмяПроекта>.ico` | сборка `.exe` с иконкой; **иконки ИИ не создаёт** |
| `templates\` | `gitignore.template` и шаблоны Actions (`*-ci.yml`) | инициализация репозитория и CI |

Зависимости: `screenshot.py` — Pillow (`py -3 -m pip install pillow`);
`screenshot_window.py` — пакет `uppercut-windows-window-capture`
(`py -3 -m pip install uppercut-windows-window-capture`, только `ctypes`).


## Как ставить задачу на GitHub
Если пользователь просит «настроить GitHub», «запушить», «выложить релиз»,
«сделать скриншот для README», ты должен дать Cline задачу со следующими пунктами:

1. **Проверка авторизации:** `gh auth status`. Токен при этом не печатается.
   Если не авторизован — положить значение из `.env` в переменную окружения
   `GH_TOKEN` (её использует `run_gh()` в `github_config.py`) и проверить снова.
   `echo "<токен>" | gh auth login --with-token` не использовать: токен попадёт
   в историю консоли.
2. **Инициализация:** если в проекте нет папки `.git` — `git init`, ветка `main`,
   `.gitignore` из `_github-kit/templates/gitignore.template`.
3. **Код:** `git add` → `git commit` → `git push`. Первый раз —
   `gh repo create <Имя> --private --source . --remote origin --push`.
4. **EXE:** только `gh release create v<версия> "OUT\<Имя>.exe" --title <версия> --generate-notes`.
   Добавлять `.exe` через `git add` запрещено.
5. **Скриншоты:** отдельное окно — `py -3 _github-kit\screenshot_window.py "Заголовок"`
   (точный заголовок уточняется через `--list`); весь экран —
   `py -3 _github-kit\screenshot.py`. Результат всегда в `screenshots/`,
   осмысленное имя файла — через `--out`. MCP `remote-pc-mcp` — только если он
   реально подключён.
6. **Иконки:** брать из `_github-kit/icon/` (`icon.ico` или `<ИмяПроекта>.ico`),
   сборка — `py -3.15 _exe\build_exe.py --icon _github-kit\icon\icon.ico`. Файла
   нет — собрать без иконки и сообщить об этом одной строкой (при явном `--icon`
   сборщик сам печатает `[ВНИМАНИЕ] Иконка не найдена. Сборка будет выполнена без
   иконки.`; без `--icon` он молчит и просто собирает без иконки).
7. **Workflow:** скопировать подходящий шаблон из `_github-kit/templates/` в
   `.github/workflows/` (Python — `python-ci.yml`, Node.js — `node-ci.yml`,
   C++ — `cpp-ci.yml`, остальное — `generic-ci.yml`).

## Как ставить задачу на скриншоты

В задаче должно быть три вещи: **что снимать** (окно или экран), **как назвать
файл** и **что должно быть видно на кадре**. Готовые формулировки:

| Задача | Команда для Cline |
|---|---|
| окно настроек | `py -3 _github-kit\screenshot_window.py "PixForge" --out settings` |
| вкладка конвертации без рамки окна | `py -3 _github-kit\screenshot_window.py "PixForge" --client --out converter_tab` |
| окно с результатом конвертации | `py -3 _github-kit\screenshot_window.py "PixForge" --delay 1 --out result` |
| окно свёрнуто или ещё запускается | `py -3 _github-kit\screenshot_window.py "PixForge" --restore --timeout 10 --out main` |
| весь рабочий стол / два монитора | `py -3 _github-kit\screenshot.py --all-monitors --out desktop` |
| картинка не шире 1200 px для README | добавить к команде `--max-width 1200` |

Если точный заголовок окна неизвестен, Cline сначала запускает
`py -3 _github-kit\screenshot_window.py --list` и берёт заголовок оттуда;
придумывать заголовок «на глаз» нельзя.

## Что проверять в отчёте Исполнителя

- снимки лежат в `screenshots/` и названы по задаче (`settings`, `result`, …),
  а не `shot_2026-12-07.png` — иначе в README попадёт мусор;
- на кадре нужное окно или вкладка: без чужих окон, уведомлений и панели задач;
- иконка взята из `icon/`, а не нарисована;
- токен в отчёте показан только как `ghp_****p6HS`;
- `.exe` выложен релизом (`gh release create`), а не коммитом.

## Важно
- Не ограничивай Cline в выборе способа пуша и сборки релиза.
- Токен хранится в файле `_github-kit\.env` или в переменной окружения. Файл `.env` заполняет сам пользователь, в git он не попадает. В коде `github_config.py` токена нет.
- Токен не должен появляться в задаче, отчёте и логах — только `ghp_****p6HS`.
- Если репозиторий закрытый, прав токена `repo` + `workflow` достаточно.
- Требовать от Cline скриншот и иконку только из папок `screenshots/` и `icon/`,
  а не сгенерированные «на глаз».
