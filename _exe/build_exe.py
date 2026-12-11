# -*- coding: utf-8 -*-
"""build_exe.py — универсальный сборщик проекта в EXE (Starter Kit `_exe`, версия 1.0).

Что делает
----------
Собирает точку входа проекта в .exe через PyInstaller:

    <Проект>\\<Приложение>.pyw          -> OUT\\<ИмяПроекта>.exe
    <Проект>\\<Приложение>_launcher.pyw -> OUT\\<ИмяПроекта>_launcher.exe

Скрипт универсальный: имя .exe берётся из константы `DEFAULT_EXE_NAME` (для
этого проекта — `FruityBatty`, задача 23), иначе из имени папки проекта; точка
входа ищется автоматически.

Где искать корень проекта
-------------------------
1. ключ `--root ПУТЬ` (или переменная окружения STARTERKIT_PROJECT_ROOT);
2. если скрипт лежит в папке кита (`_exe`, `exe`, `build_kit`) — родительская
   папка, то есть обычная схема `Проект\\_exe\\build_exe.py`;
3. иначе — папка, где лежит сам скрипт (скрипт скопировали прямо в проект).

Как ищется точка входа
----------------------
В корне проекта (не рекурсивно, служебные папки не трогаются):

* если есть `.pyw` — берутся только они (это оконные приложения);
* если `.pyw` нет — берутся `.py`;
* `build_exe.py`, `setup.py`, `conftest.py`, `test_*`, `check_*`, файлы на `_`
  не считаются точками входа;
* файл, в имени которого есть `launcher`/`launch`, считается лончером и
  собирается отдельным .exe (`<Имя>_launcher.exe`);
* если кандидатов несколько, главным считается тот, чьё имя совпадает с именем
  папки проекта или является его началом (самый большой файл — запасной
  вариант). Переопределить: `--script ФАЙЛ`.

Главное правило: внутри сборщика нет ни одного `pip install`
-------------------------------------------------------------
Он ничего не устанавливает. PyInstaller и зависимости проекта должны быть
установлены в Python 3.15 заранее. Автоустановка раньше и подвешивала сборку:
pip ждёт ввода, качает пакеты, иногда открывает диалог — и непонятно, сборка
ещё идёт или уже умерла. Если чего-то нет, скрипт печатает готовую команду и
завершается с кодом 1.

Python 3.15 обязателен
----------------------
Сборка идёт только на Python 3.15. Если скрипт запущен другим интерпретатором
(например, 3.14, с которым связан .py в Проводнике), он сам находит 3.15
(`py -3.15 -c "import sys; print(sys.executable)"`) и перезапускает себя уже на
нём — те же аргументы, то же окно консоли. Если Python 3.15 не установлен,
печатается «Для сборки нужен Python 3.15» и работа завершается (код 1).

Flet 1.x и пакет `flet_web`
---------------------------
Flet 1.x поднимает локальный сервер из отдельного пакета `flet_web`. Если в
сборку не попали `flet_web` и `flet.fastapi`, .exe умирает при старте с кодом
3221225786 / 0xC0000142. Поэтому при использовании flet автоматически
добавляются `--collect-all flet`, `--collect-all flet_desktop`,
`--collect-all flet_web` и `--hidden-import flet.fastapi`. Версии
`flet` / `flet-desktop` / `flet-web` только проверяются и печатаются.

Как запускать
-------------
    двойной клик по build_exe.py   (в конце ждёт Enter, чтобы окно не закрылось)
    python build_exe.py
    python build_exe.py --dry-run        # показать план и найденные точки входа
    python build_exe.py --clean-all      # удалить build\\temp и build\\spec
    python build_exe.py --only app       # только приложение, без лончера
    python build_exe.py --only launcher  # только лончер
    python build_exe.py --script main.pyw --name MyApp
    python build_exe.py --launcher-name Bat_launcher
    python build_exe.py --exclude-module numpy   # не тащить пакет в .exe
    python build_exe.py --launcher-collect-all assets   # данные и лончеру
    python build_exe.py --no-pause       # не ждать Enter в конце (для CI)

Иконка .exe
-----------
`--icon ФАЙЛ.ico` главнее всего. Без него иконка ищется по порядку: корень
проекта (`<Имя>.ico`, `icon.ico`, `app.ico`, `logo.ico`), затем
`_github-kit\\icon\\`, затем `assets\\` (задача 29). Для FruityBatty рабочая
иконка — `_github-kit\\icon\\icon.ico` (парение мыши, 256x256 и мелкие
размеры), а `assets\\icon.ico` — её копия в репозитории: GitHub Actions
служебных папок не видит, и сборка по тегу тоже получает иконку. Какую именно
иконку взяли, печатается в консоль и в `OUT\\build.log`.

Логи
----
    OUT\\build.log   полный вывод PyInstaller (UTF-8, перезаписывается)
    консоль          короткие шаги [1/5] … [5/5]

Первая строка — `# -*- coding: utf-8 -*-`, без shebang.
"""
import argparse
import ast
import datetime
import importlib.metadata
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve()
KIT_DIR = SCRIPT_PATH.parent

# Имя выходного .exe для ЭТОГО проекта (задача 23: программа называется
# FruityBatty, версия 1.0). Раньше имя бралось из имени папки проекта, поэтому
# получались «Летучая_мышь_на_рабочий_стол.exe» и «..._launcher.exe».
# Пустая строка — вернуться к старому поведению (имя папки);
# ключ `--name ИМЯ` по-прежнему главнее.
DEFAULT_EXE_NAME = "FruityBatty"

# Сборка разрешена только на этой версии Python (см. шапку файла).
REQUIRED_PYTHON = (3, 15)
REQUIRED_PYTHON_TEXT = "3.15"

# Метка «этот процесс уже перезапускали». Защита от бесконечного цикла, если
# `py -3.15` найдётся, но поднимет не тот интерпретатор.
RELAUNCH_ENV = "STARTERKIT_BUILD_RELAUNCHED"
# Явное указание корня проекта (нестандартная раскладка, автотесты).
ROOT_ENV = "STARTERKIT_PROJECT_ROOT"

# Имена папки самого кита: если скрипт лежит в такой папке, проект — родитель.
KIT_FOLDER_NAMES = ("_exe", "exe", "build_kit", "_build-kit", "_build_kit")

OUT_DIR_NAME = "OUT"
BUILD_DIR_NAME = "build"
LOG_NAME = "build.log"

# 3221225786 == 0xC0000142 == STATUS_DLL_INIT_FAILED: процесс PyInstaller
# (или его изолированный подпроцесс) не смог инициализироваться.
EXIT_DLL_INIT_FAILED = 3221225786

# Что не считается точкой входа, даже если лежит в корне проекта.
SKIP_FILES = ("build_exe.py", "setup.py", "conftest.py", "conf.py",
              "noxfile.py")
SKIP_PREFIXES = ("test_", "check_", "_")
SKIP_SUFFIXES = ("_test.py", "_check.py")

# Файл с таким куском в имени — лончер (собирается отдельным .exe).
LAUNCHER_MARKERS = ("launcher", "launch")

# Импорт любого из этих модулей означает оконное приложение: .exe собирается
# без окна консоли, даже если точка входа — обычный .py.
GUI_MODULES = frozenset({
    "tkinter", "customtkinter", "flet", "kivy", "pygame", "PySimpleGUI",
    "PyQt5", "PyQt6", "PySide2", "PySide6", "wx", "dearpygui", "toga",
    "pystray", "webview",
})

# Пакеты Flet, которые обязаны совпадать по версии с самим `flet`.
# module (для импорта) -> dist (для pip).
FLET_PACKAGES = (
    ("flet", "flet"),
    ("flet_desktop", "flet-desktop"),
    ("flet_web", "flet-web"),
)

# Библиотеки, которые PyInstaller не всегда выводит из кода сам (плагины,
# ленивая загрузка, импорт по строке). Добавляются только если имя модуля
# реально встречается в тексте точки входа и модуль установлен.
COMMON_HIDDEN_IMPORTS = ("pillow_heif", "pillow_avif", "pyheif", "openpyxl",
                         "fitz", "gspread", "tkinter", "certifi",
                         "charset_normalizer")

# Откуда брать иконку, если не задан --icon: сначала корень проекта, затем
# папка набора `_github-kit\icon`, затем `assets` (задача 29: в репозитории
# лежит копия `assets\icon.ico`, поэтому иконка есть и в GitHub Actions, где
# служебной папки `_github-kit` нет).
ICON_CANDIDATES = ("icon.ico", "app.ico", "logo.ico")
KIT_ICON_DIR = Path("_github-kit") / "icon"
ASSETS_ICON_DIR = Path("assets")

NO_ENTRY_TEXT = (
    "В корне проекта не найдено ни одного .pyw или .py:\n"
    "        {root}\n"
    "        Положите build_exe.py в корень проекта (или в папку _exe внутри\n"
    "        него), чтобы точка входа лежала рядом, либо укажите файл явно:\n"
    "        --script имя.pyw")

PY = sys.executable or "python"


class BuildError(Exception):
    """Ошибка, после которой сборку продолжать нельзя."""


def _fix_console_encoding():
    """UTF-8 в консоли и в перенаправленном выводе (иначе кракозябры)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def say(text="", log=None):
    print(text, flush=True)
    if log is not None:
        log.write(text + "\n")
        log.flush()


def close_log(log):
    """Закрыть лог, если он открывался (`--dry-run` файл лога не создаёт)."""
    if log is not None:
        log.close()


def pause_if_interactive(no_pause):
    """Ждать Enter в конце, только если окно консоли живое."""
    if no_pause:
        return
    try:
        if sys.stdin is not None and sys.stdin.isatty():
            input("\nГотово. Нажмите Enter, чтобы закрыть окно…")
    except Exception:
        pass


def child_env():
    """Окружение для дочерних процессов.

    Унаследованные PYTHONHOME / PYTHONPATH ломают изолированные подпроцессы
    PyInstaller: те не стартуют и возвращают 3221225786 (0xC0000142,
    STATUS_DLL_INIT_FAILED). Поэтому они снимаются, а кодировка фиксируется.
    """
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP")}
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def find_python_315():
    """Путь к интерпретатору Python 3.15 (через лончер `py -3.15`) или None."""
    cmd = ["py", f"-{REQUIRED_PYTHON_TEXT}", "-c",
           "import sys; print(sys.executable)"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except Exception:
        return None
    if r.returncode != 0:
        return None
    for line in (r.stdout or "").splitlines():
        candidate = line.strip().strip('"')
        if candidate and Path(candidate).exists():
            return candidate
    return None


def relaunch_on_python_315(argv):
    """Проверка интерпретатора САМЫМ первым делом.

    None  — мы уже на Python 3.15, работаем в этом процессе;
    число — код выхода: либо скрипт перезапущен на 3.15 (возвращаем код
            дочернего процесса), либо 3.15 не найден (возвращаем 1).
    """
    _fix_console_encoding()
    if sys.version_info[:2] == REQUIRED_PYTHON:
        return None

    running = sys.version.split()[0]
    if os.environ.get(RELAUNCH_ENV) == "1":
        # Перезапуск уже был, а версия всё равно другая — не зацикливаемся.
        print(f"Для сборки нужен Python {REQUIRED_PYTHON_TEXT}.")
        print(f"Перезапуск не помог: сейчас запущен Python {running} "
              f"({sys.executable}).")
        pause_if_interactive("--no-pause" in argv)
        return 1

    exe = find_python_315()
    if not exe:
        print(f"Для сборки нужен Python {REQUIRED_PYTHON_TEXT}.")
        print(f"Сейчас запущен Python {running} ({sys.executable}).")
        print(f"Python {REQUIRED_PYTHON_TEXT} не найден: "
              f"`py -{REQUIRED_PYTHON_TEXT} -V` не отвечает.")
        print(f"Установите Python {REQUIRED_PYTHON_TEXT} и запустите скрипт снова.")
        pause_if_interactive("--no-pause" in argv)
        return 1

    print(f"Запущен Python {running}, а для сборки нужен "
          f"Python {REQUIRED_PYTHON_TEXT}.")
    print(f"Перезапускаю этот же скрипт через Python {REQUIRED_PYTHON_TEXT}: {exe}")
    print("", flush=True)
    env = child_env()
    env[RELAUNCH_ENV] = "1"
    try:
        return subprocess.call([exe, str(SCRIPT_PATH), *argv], env=env)
    except Exception as ex:
        print(f"Для сборки нужен Python {REQUIRED_PYTHON_TEXT}.")
        print(f"Перезапуск через {exe} не удался: {ex}")
        pause_if_interactive("--no-pause" in argv)
        return 1


def dist_version(dist):
    """Версия установленного пакета или None."""
    try:
        return importlib.metadata.version(dist)
    except Exception:
        return None


def module_installed(name):
    """Есть ли модуль (без его импорта)."""
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


# --------------------------------------------------------------------------
# Поиск проекта и целей сборки
# --------------------------------------------------------------------------

def detect_project_root(explicit=None):
    """(корень проекта, откуда он взялся).

    Порядок: --root -> STARTERKIT_PROJECT_ROOT -> родитель папки кита ->
    папка самого скрипта.
    """
    if explicit:
        return Path(explicit).expanduser().resolve(), "ключ --root"

    env_value = os.environ.get(ROOT_ENV)
    if env_value:
        candidate = Path(env_value).expanduser()
        if candidate.is_dir():
            return candidate.resolve(), f"переменная окружения {ROOT_ENV}"

    if KIT_DIR.name.lower() in KIT_FOLDER_NAMES:
        parent = KIT_DIR.parent
        if parent != KIT_DIR:
            return parent.resolve(), f"скрипт лежит в папке «{KIT_DIR.name}»"

    return KIT_DIR.resolve(), "скрипт лежит в корне проекта"


def safe_filename(text):
    """Имя файла из произвольной строки: «PixForge Converter» -> PixForge_Converter."""
    cleaned = re.sub(r"[^\w\-. ]+", "", text or "", flags=re.UNICODE).strip()
    cleaned = re.sub(r"[\s.]+", "_", cleaned)
    cleaned = cleaned.strip("-_")
    return cleaned or "app"


def is_entry_name(name):
    """Может ли файл быть точкой входа (по имени)."""
    low = name.lower()
    if low in SKIP_FILES:
        return False
    if low.startswith(SKIP_PREFIXES):
        return False
    if any(low.endswith(suffix) for suffix in SKIP_SUFFIXES):
        return False
    return True


def scan_entry_scripts(root):
    """(список точек входа, расширение). .pyw важнее .py."""
    for pattern in ("*.pyw", "*.py"):
        batch = sorted(p for p in root.glob(pattern)
                       if p.is_file() and is_entry_name(p.name))
        if batch:
            return batch, pattern[2:]
    return [], None


def split_targets(scripts):
    """(приложения, лончеры) по имени файла."""
    launchers = [p for p in scripts
                 if any(marker in p.stem.lower() for marker in LAUNCHER_MARKERS)]
    apps = [p for p in scripts if p not in launchers]
    return apps, launchers


def _norm(text):
    """Только буквы и цифры в нижнем регистре (для сравнения имён)."""
    return re.sub(r"[\W_]+", "", (text or "").lower(), flags=re.UNICODE)


def pick_main_app(candidates, folder_name):
    """Какой из нескольких кандидатов — главное приложение.

    1) имя точно совпадает с именем папки проекта;
    2) имя — начало имени папки («PixForge» для «PixForge Converter»);
    3) самый большой файл.
    """
    if len(candidates) == 1:
        return candidates[0]
    key = _norm(folder_name)
    exact = [p for p in candidates if _norm(p.stem) == key]
    if exact:
        return exact[0]
    prefix = [p for p in candidates if _norm(p.stem) and key.startswith(_norm(p.stem))]
    if prefix:
        return max(prefix, key=lambda p: len(_norm(p.stem)))
    return max(candidates, key=lambda p: p.stat().st_size)


def scan_imports(path):
    """Верхнеуровневые имена модулей, которые импортирует файл (через ast)."""
    modules = set()
    try:
        source = path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source)
    except Exception:
        return modules
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                modules.add(node.module.split(".")[0])
    return modules


def local_modules(root):
    """Модули самого проекта: их не нужно добавлять в --hidden-import."""
    names = set()
    for pattern in ("*.py", "*.pyw"):
        for path in root.glob(pattern):
            names.add(path.stem)
    try:
        for child in root.iterdir():
            if child.is_dir() and (child / "__init__.py").exists():
                names.add(child.name)
    except OSError:
        pass
    return names


def unique_name(candidate, used):
    """Уникальное имя .exe: повтор -> <имя>_2, <имя>_3, …"""
    name = candidate
    index = 2
    while name.lower() in used:
        name = f"{candidate}_{index}"
        index += 1
    used.add(name.lower())
    return name


# --------------------------------------------------------------------------
# Цели сборки
# --------------------------------------------------------------------------

@dataclass
class Target:
    """Одна сборка: один скрипт -> один .exe."""
    kind: str                      # "app" или "launcher"
    label: str                     # «Приложение» / «Лончер» — для консоли
    script: Path
    name: str                      # имя .exe без расширения
    windowed: bool                 # без окна консоли
    collect: list = field(default_factory=list)
    hidden: list = field(default_factory=list)
    exclude: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def flet_args(imports):
    """(collect, hidden, notes) для Flet 1.x. Ничего НЕ устанавливает.

    Flet 1.x поднимает локальный сервер из пакета `flet_web`; без него и без
    `flet.fastapi` .exe падает при старте (0xC0000142).
    """
    collect, hidden, notes = [], [], []
    if "flet" not in imports:
        return collect, hidden, notes

    flet_version = dist_version("flet")
    if not flet_version:
        notes.append("[!] В коде используется flet, но пакет не установлен в "
                     "этом интерпретаторе — .exe соберётся нерабочим. "
                     "Сборщик ничего не ставит: установите зависимости вручную.")
        return collect, hidden, notes

    for module, dist in FLET_PACKAGES:
        have = dist_version(dist)
        if not module_installed(module):
            notes.append(f"[!] {dist} не найден (нужен {dist}=={flet_version}) — "
                         f"в .exe не попадёт модуль {module}; приложение "
                         f"упадёт при старте с 0xC0000142.")
            continue
        collect.append(module)
        if have and have != flet_version:
            notes.append(f"[!] {dist} {have} не совпадает с flet "
                         f"{flet_version}: Flet может полезть в pip уже внутри "
                         f".exe, а там pip нет. Нужен {dist}=={flet_version}.")
    # Локальный сервер Flet 1.x — PyInstaller его из кода не выводит.
    hidden.append("flet.fastapi")
    return collect, hidden, notes


def want_windowed(opts, script, imports):
    """Собирать без окна консоли?

    .pyw — всегда оконное приложение; .py — оконное, если импортирует
    GUI-библиотеку; иначе консольное. Ключи --windowed / --console сильнее.
    """
    if opts.windowed:
        return True
    if opts.console:
        return False
    if script.suffix.lower() == ".pyw":
        return True
    return bool(imports & GUI_MODULES)


def make_target(kind, label, script, name_hint, opts, root, used_names):
    """Описание одной цели: имя .exe, --collect-all, --hidden-import."""
    imports = scan_imports(script)
    project_modules = local_modules(root)

    third_party = sorted(
        module for module in imports
        if module not in sys.stdlib_module_names
        and module not in project_modules
        and not module.startswith("_")
        and module_installed(module))

    collect, hidden, notes = flet_args(imports)

    # Библиотеки, которые PyInstaller не выводит из кода сам: берём только те,
    # чьё имя реально упоминается в точке входа и которые установлены.
    try:
        text = script.read_text(encoding="utf-8", errors="replace").lower()
    except Exception:
        text = ""
    for module in COMMON_HIDDEN_IMPORTS:
        if module in hidden or module in collect:
            continue
        if module.lower() in text and module_installed(module):
            hidden.append(module)

    for module in third_party:
        if module not in hidden and module not in collect:
            hidden.append(module)

    for module in opts.hidden:
        if module not in hidden:
            hidden.append(module)
    # Файлы данных приложения (`--collect-all`) лончеру почти никогда не нужны:
    # он показывает окно на tkinter. Поэтому --collect-all применяется только к
    # приложению, а лончеру данные добавляются отдельным ключом.
    data_modules = opts.launcher_collect if kind == "launcher" else opts.collect
    for module in data_modules:
        if module not in collect:
            collect.append(module)

    return Target(kind=kind,
                  label=label,
                  script=script,
                  name=unique_name(name_hint, used_names),
                  windowed=want_windowed(opts, script, imports),
                  collect=collect,
                  hidden=hidden,
                  exclude=list(dict.fromkeys(opts.exclude)),
                  notes=notes)


def build_targets(root, opts):
    """(список целей, сообщения для пользователя). Ошибки — BuildError."""
    notes = []

    if opts.script:
        scripts = []
        for raw in opts.script:
            path = Path(raw).expanduser()
            if not path.is_absolute():
                path = root / path
            path = path.resolve()
            if not path.is_file():
                raise BuildError(f"Нет файла-точки входа: {path}")
            scripts.append(path)
        if len(scripts) > 1:
            notes.append(f"        точки входа заданы ключом --script: "
                         f"{len(scripts)}")
    else:
        scripts, _ext = scan_entry_scripts(root)
        if not scripts:
            raise BuildError(NO_ENTRY_TEXT.format(root=root))

    apps, launchers = split_targets(scripts)
    if not apps and launchers:
        # В проекте только файл «лончера» — считаем его приложением.
        apps, launchers = [launchers[0]], launchers[1:]
    if not apps:
        raise BuildError(NO_ENTRY_TEXT.format(root=root))

    base = safe_filename(opts.name or DEFAULT_EXE_NAME or root.name)
    used = set()
    targets = []

    main_app = pick_main_app(apps, root.name)
    others = [path for path in apps if path != main_app]
    if others and not opts.script:
        notes.append("        в проекте несколько точек входа: "
                     + ", ".join(p.name for p in apps)
                     + f" -> главная {main_app.name} (собрать другие: "
                       f"--script ФАЙЛ)")
    targets.append(make_target("app", "Приложение", main_app, base,
                               opts, root, used))
    if opts.script:
        for path in others:
            extra_name = safe_filename(f"{base}_{path.stem}")
            targets.append(make_target("app", "Приложение", path, extra_name,
                                       opts, root, used))

    for path in launchers:
        launcher_name = (safe_filename(opts.launcher_name) if opts.launcher_name
                         else f"{base}_launcher")
        targets.append(make_target("launcher", "Лончер", path,
                                   launcher_name, opts, root, used))

    if opts.only == "app":
        targets = [t for t in targets if t.kind == "app"]
    elif opts.only == "launcher":
        targets = [t for t in targets if t.kind == "launcher"]
        if not targets:
            raise BuildError(
                "Лончер не найден: в корне проекта нет файла с «launcher» в "
                "имени.\n        Укажите его явно: --script имя_лончера.pyw")
    return targets, notes


# --------------------------------------------------------------------------
# Сборка
# --------------------------------------------------------------------------

def pyinstaller_available():
    try:
        result = subprocess.run([PY, "-c", "import PyInstaller"],
                                capture_output=True, text=True)
        return result.returncode == 0
    except Exception:
        return False


def pyinstaller_version():
    try:
        result = subprocess.run([PY, "-m", "PyInstaller", "--version"],
                                capture_output=True, text=True)
        return "PyInstaller " + (result.stdout or result.stderr).strip()
    except Exception:
        return "PyInstaller (версию не определить)"


def check_pyinstaller(log):
    """Есть ли PyInstaller в текущем интерпретаторе. Ничего НЕ устанавливает."""
    if pyinstaller_available():
        say(f"        {pyinstaller_version()} — уже установлен", log)
        return True
    say("[ОШИБКА] PyInstaller не установлен в этом интерпретаторе — собирать "
        "нечем. Сборщик сам ничего не ставит; установите вручную:", log)
    say(f'        "{PY}" -m pip install pyinstaller', log)
    return False


def icon_search_dirs(root):
    """Где искать иконку: корень проекта, `_github-kit\\icon`, затем `assets\\`."""
    return (root, root / KIT_ICON_DIR, root / ASSETS_ICON_DIR)


def find_icon(root, name, opts, log=None):
    """Иконка для .exe в три этапа.

    Порядок поиска:

    1. явный `--icon` (путь относительно корня проекта) — если файла нет,
       это ошибка пользователя: предупреждаем и собираем без иконки;
    2. корень проекта: `<Имя>.ico`, `icon.ico`, `app.ico`, `logo.ico`;
    3. папка набора: `<корень>\\_github-kit\\icon\\` с теми же именами;
    4. `assets\\` с теми же именами — задача 29: рабочая иконка проекта
       `FruityBatty` лежит в `_github-kit\\icon\\icon.ico`, а её копия
       `assets\\icon.ico` едет в репозиторий, поэтому сборка в GitHub Actions
       (где служебных папок нет) тоже получает иконку с парящей мышью.

    Иконки нет и `--icon` не передан — обычный сценарий: собираем без иконки
    молча, без предупреждения. Предупреждение пишется в консоль и в лог
    (`OUT\\build.log`) только когда `--icon` указан, а файла по пути нет.
    """
    if opts.icon:
        raw = Path(opts.icon).expanduser()
        path = raw if raw.is_absolute() else root / raw
        if path.is_file():
            return path
        say(f"[ВНИМАНИЕ] Иконка не найдена. Сборка будет выполнена без иконки. "
            f"Указан --icon {opts.icon}, проверен путь {path}", log)
        return None
    for directory in icon_search_dirs(root):
        for candidate in (name + ".ico", *ICON_CANDIDATES):
            path = directory / candidate
            if path.is_file():
                say(f"        иконка .exe: {path}", log)
                return path
    return None


def pyinstaller_args(target, opts, root, log=None):
    """Аргументы PyInstaller для одной цели."""
    args = ["--noconfirm", "--clean"]
    args.append("--onedir" if opts.onedir else "--onefile")
    args.append("--windowed" if target.windowed else "--console")
    args += ["--name", target.name]
    for module in target.collect:
        args += ["--collect-all", module]
    for module in target.hidden:
        args += ["--hidden-import", module]
    for module in target.exclude:
        args += ["--exclude-module", module]
    icon = find_icon(root, target.name, opts, log)
    if icon:
        args += ["--icon", str(icon)]
    return args


def full_command(target, opts, root, log=None):
    """Полная команда сборки одной цели."""
    return [PY, "-m", "PyInstaller",
            *pyinstaller_args(target, opts, root, log),
            "--distpath", str(root / OUT_DIR_NAME),
            "--workpath", str(root / BUILD_DIR_NAME / "temp"),
            "--specpath", str(root / BUILD_DIR_NAME / "spec"),
            str(target.script)]


def format_cmd(cmd):
    """Команда одной строкой, как её можно скопировать в консоль."""
    return " ".join(f'"{part}"' if " " in part or "&" in part else part
                    for part in cmd)


def exe_path_for(target, root, onedir):
    """Где PyInstaller положит .exe для этой цели."""
    out_dir = root / OUT_DIR_NAME
    if onedir:
        return out_dir / target.name / (target.name + ".exe")
    return out_dir / (target.name + ".exe")


def run_pyinstaller(cmd, log_file, root):
    """Запустить PyInstaller, дописав его вывод в OUT\\build.log."""
    started = time.time()
    with open(log_file, "a", encoding="utf-8", errors="replace") as raw:
        raw.write("\n" + "=" * 78 + "\n")
        raw.write(f"$ {format_cmd(cmd)}\n")
        raw.write("=" * 78 + "\n")
        raw.flush()
        result = subprocess.run(cmd, stdout=raw, stderr=subprocess.STDOUT,
                                cwd=str(root), env=child_env())
    return result.returncode, time.time() - started


def build_one(target, opts, root, log, log_file, index, total):
    """Собрать одну цель. True — .exe на месте."""
    if not target.script.is_file():
        say(f"[ОШИБКА] Нет файла {target.script}", log)
        return False

    target_exe = exe_path_for(target, root, opts.onedir)
    cmd = full_command(target, opts, root, log)
    say(f"[4/5] ({index}/{total}) {target.label}: {target.script.name}  ->  "
        f"{OUT_DIR_NAME}\\{target.name}"
        f"{'.exe' if not opts.onedir else '\\' + target.name + '.exe'}", log)
    say("    команда: " + format_cmd(cmd), log)
    if "flet" in target.collect:
        has_web = "flet_web" in target.collect
        say(f"    flet_web в сборке: {'да' if has_web else 'НЕТ'}", log)

    code, spent = run_pyinstaller(cmd, log_file, root)
    if code == EXIT_DLL_INIT_FAILED:
        # 0xC0000142: процесс PyInstaller (или его изолированный подпроцесс)
        # не инициализировался. Один повтор на чистом окружении.
        say(f"[!] PyInstaller упал с кодом 3221225786 (0xC0000142, "
            f"STATUS_DLL_INIT_FAILED) за {spent:.0f} с. Повторяю с чистым "
            f"окружением (без PYTHONHOME/PYTHONPATH, UTF-8)…", log)
        code, spent = run_pyinstaller(cmd, log_file, root)
    if code != 0:
        hint = ""
        if code == EXIT_DLL_INIT_FAILED:
            hint = (" Код 3221225786 = 0xC0000142: не стартует процесс. "
                    "Проверьте, что сборка не запускается из другой копии "
                    "Python (PYTHONHOME/PYTHONPATH) и что антивирус не "
                    "блокирует build\\temp\\*.")
        say(f"[ОШИБКА] PyInstaller вернул код {code} ({spent:.0f} с).{hint} "
            f"Подробности: {log_file}", log)
        return False
    if not target_exe.exists():
        say(f"[ОШИБКА] {target_exe.name} не появился в {OUT_DIR_NAME}. "
            f"Подробности: {log_file}", log)
        return False

    size = target_exe.stat().st_size
    say(f"    готово за {spent:.0f} с: {OUT_DIR_NAME}\\{target_exe.name} — "
        f"{size:,} байт".replace(",", " "), log)
    return True


# --------------------------------------------------------------------------
# Аргументы командной строки
# --------------------------------------------------------------------------

def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Универсальная сборка проекта в EXE (Starter Kit `_exe`).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=("Сборка идёт только на Python 3.15, и сборщик ничего не\n"
                "устанавливает через pip: зависимости ставятся заранее.\n"
                "\n"
                "Примеры:\n"
                "  build_exe.py                      собрать всё по автопоиску\n"
                "  build_exe.py --dry-run            показать план\n"
                "  build_exe.py --only app           только приложение\n"
                "  build_exe.py --script main.py --name MyApp\n"))
    parser.add_argument("--root", metavar="ПУТЬ",
                        help="корень проекта (по умолчанию — автоопределение)")
    parser.add_argument("--script", action="append", metavar="ФАЙЛ",
                        help="точка входа (можно несколько раз); отключает "
                             "автопоиск")
    parser.add_argument("--name", metavar="ИМЯ",
                        help="имя .exe (по умолчанию — DEFAULT_EXE_NAME, "
                             "для этого проекта FruityBatty)")
    parser.add_argument("--only", choices=("app", "launcher", "both"),
                        default="both",
                        help="что собирать (по умолчанию оба .exe)")
    parser.add_argument("--onedir", action="store_true",
                        help="папка с файлами вместо одного файла")
    window = parser.add_mutually_exclusive_group()
    window.add_argument("--windowed", action="store_true",
                        help="все .exe без окна консоли")
    window.add_argument("--console", action="store_true",
                        help="все .exe с окном консоли")
    parser.add_argument("--icon", metavar="ФАЙЛ.ico", help="иконка для .exe")
    parser.add_argument("--hidden-import", action="append", default=[],
                        dest="hidden", metavar="МОДУЛЬ",
                        help="дополнительный --hidden-import (можно несколько)")
    parser.add_argument("--collect-all", action="append", default=[],
                        dest="collect", metavar="ПАКЕТ",
                        help="дополнительный --collect-all (можно несколько); "
                             "применяется к приложению, не к лончеру")
    parser.add_argument("--launcher-collect-all", action="append", default=[],
                        dest="launcher_collect", metavar="ПАКЕТ",
                        help="дополнительный --collect-all только для лончера")
    parser.add_argument("--exclude-module", action="append", default=[],
                        dest="exclude", metavar="МОДУЛЬ",
                        help="исключить модуль из сборки (--exclude-module); "
                             "можно несколько раз, экономит десятки мегабайт")
    parser.add_argument("--launcher-name", metavar="ИМЯ",
                        help="имя .exe лончера (по умолчанию <Имя>_launcher)")
    parser.add_argument("--clean-all", action="store_true",
                        help="удалить build\\temp и build\\spec перед сборкой")
    parser.add_argument("--dry-run", action="store_true",
                        help="показать план и выйти, ничего не собирая")
    parser.add_argument("--no-pause", action="store_true",
                        help="не ждать Enter в конце")
    parser.add_argument("--no-install", action="store_true",
                        help="устарело и ни на что не влияет: сборщик ничего "
                             "не устанавливает")
    return parser.parse_args(argv)


def main(argv=None):
    _fix_console_encoding()
    opts = parse_args(argv if argv is not None else sys.argv[1:])

    root, origin = detect_project_root(opts.root)
    if not root.is_dir():
        print(f"[ОШИБКА] Корень проекта не найден: {root}")
        pause_if_interactive(opts.no_pause)
        return 1

    out_dir = root / OUT_DIR_NAME
    work_dir = root / BUILD_DIR_NAME / "temp"
    spec_dir = root / BUILD_DIR_NAME / "spec"
    log_file = out_dir / LOG_NAME

    # `--dry-run` не должен оставлять на диске ни одной новой папки или файла:
    # OUT\, build\temp, build\spec и OUT\build.log создаются только тогда,
    # когда сборка действительно будет выполняться.
    log = None
    if not opts.dry_run:
        for directory in (out_dir, work_dir, spec_dir):
            directory.mkdir(parents=True, exist_ok=True)
        log = open(log_file, "w", encoding="utf-8", errors="replace")

    say("=" * 60, log)
    say(" Сборка проекта в EXE — build_exe.py, Starter Kit `_exe`, версия 1.0", log)
    say(f" Проект : {root}", log)
    say(f" Имя    : {safe_filename(opts.name or DEFAULT_EXE_NAME or root.name)}", log)
    say(f" Вывод  : {out_dir}", log)
    say(f" Лог    : {log_file}" if log is not None
        else " Лог    : не создаётся (--dry-run)", log)
    say(f" Дата   : {datetime.datetime.now():%d.%m.%Y %H:%M:%S}", log)
    say("=" * 60, log)

    # Сюда мы попадаем уже на Python 3.15 (иначе скрипт перезапустил бы себя
    # в relaunch_on_python_315). pip внутри сборщика не вызывается вообще.
    say(f"[1/5] Python {sys.version.split()[0]}  ({PY})", log)
    say(f"[2/5] Корень проекта ({origin}): {root}", log)

    try:
        targets, notes = build_targets(root, opts)
    except BuildError as error:
        say("[ОШИБКА] " + str(error), log)
        close_log(log)
        pause_if_interactive(opts.no_pause)
        return 1

    for note in notes:
        say(note, log)
    say(f"        целей сборки: {len(targets)}", log)
    for target in targets:
        mode = "без консоли" if target.windowed else "с консолью"
        say(f"        - {target.label}: {target.script.name} -> "
            f"{OUT_DIR_NAME}\\{target.name}.exe  ({mode}, "
            f"hidden-import: {len(target.hidden)}, "
            f"collect-all: {len(target.collect)}, "
            f"exclude-module: {len(target.exclude)})", log)
        for note in target.notes:
            say("          " + note, log)

    if opts.dry_run:
        say("[dry-run] ничего не собирается. Команды:", log)
        for target in targets:
            say("        " + format_cmd(full_command(target, opts, root, log)), log)
        if opts.clean_all:
            say("        (--clean-all при --dry-run не выполняется: папки "
                "build\\temp и build\\spec не тронуты)", log)
        close_log(log)
        pause_if_interactive(opts.no_pause)
        return 0

    if opts.clean_all:
        for directory in (work_dir, spec_dir):
            if directory.exists():
                say(f"        удаляю {directory}", log)
                shutil.rmtree(directory, ignore_errors=True)
            directory.mkdir(parents=True, exist_ok=True)

    say("[3/5] Проверяю пакеты…", log)
    if any("flet" in target.collect for target in targets):
        versions = [f"flet {dist_version('flet')}"]
        versions += [f"{dist} {dist_version(dist)}"
                     for _module, dist in FLET_PACKAGES[1:]]
        say("        " + " / ".join(versions), log)
    else:
        say("        Flet в проекте не используется — проверка flet_* "
            "пропущена", log)
    if not check_pyinstaller(log):
        close_log(log)
        pause_if_interactive(opts.no_pause)
        return 1

    ok = True
    for index, target in enumerate(targets, start=1):
        ok = build_one(target, opts, root, log, log_file,
                       index, len(targets)) and ok

    say("", log)
    say("[5/5] Итог", log)
    if ok:
        say(f"Готово. Файлы в папке {OUT_DIR_NAME}:", log)
        for target in targets:
            produced = exe_path_for(target, root, opts.onedir)
            if produced.exists():
                size = produced.stat().st_size
                relative = produced.relative_to(root)
                say("      " + str(relative)
                    + f" — {size:,} байт".replace(",", " "), log)
        say("", log)
        say(f"Лог сборки: {log_file}", log)
        say(f"Запуск: {OUT_DIR_NAME}\\{targets[0].name}.exe", log)
    else:
        say("[ОШИБКА] Сборка завершилась с ошибкой. Смотрите лог:", log)
        say(f"        {log_file}", log)
        say("        Код 0xC0000142 -> проверьте flet_web в --collect-all;\n"
            "        «модуль не найден» -> добавьте "
            "--hidden-import МОДУЛЬ.", log)

    close_log(log)
    pause_if_interactive(opts.no_pause)
    return 0 if ok else 1


if __name__ == "__main__":
    # Самая первая проверка: Python 3.15. Если интерпретатор другой (например,
    # 3.14, с которым связан .py в Проводнике), скрипт сам перезапустит себя
    # на 3.15 и вернёт код уже дочернего процесса. pip не вызывается нигде.
    _exit_code = relaunch_on_python_315(sys.argv[1:])
    if _exit_code is None:
        sys.exit(main())
    sys.exit(_exit_code)
