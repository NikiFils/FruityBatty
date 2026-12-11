# База знаний проекта

> Конспект «что мы уже выяснили», чтобы не исследовать это заново в новом чате.
> Обновлено: 10.12.2026 (задачи 11, 14 и 22 — ссылки по арту переехали сюда из
> удалённой папки `anim_examples`). Подробные тексты задач и отчётов живут в
> `memory-bank\TASKS_ARCHIVE.md`, отчёты по задачам — в `_exchange\report.md`,
> исследование арта и анимации — в `_exchange\report_research_anim.md`.

## 1. Откуда брать спрайты: проверенные факты

Проверялось не «вообще», а под наш пайплайн: мышь 96×96, яблоко 56×56, серии
`fly/glide/scared/sleep` + 4 стадии яблока, папка `assets\custom\`, загрузка
через `Image.Resampling.LANCZOS`, окно `UpdateLayeredWindow` (нужна **настоящая
альфа**), один `.exe` без установки.

| Проверка | Результат |
|---|---|
| `GET image.pollinations.ai/prompt/...?width=256&height=256&seed=7` | **200 OK**, `image/jpeg`, ~10.7 КБ. В EXIF: `model: "sana"`, `nologo: false`, `transparent: false`, `seed: 7` |
| Документация Pollinations (APIDOCS.md) | «One model. Every image is a JPEG with a small Pollinations logo in the corner»; анонимный лимит — **одна картинка не чаще раза в 45 с** на IP; сверх лимита `402` + `Retry-After`; свой ключ на `enter.pollinations.ai` снимает лимит и логотип |
| Kenney (kenney.nl/assets) | 14+ страниц CC0-паков, есть 2D (Tiny City, Scribble Platformer…); публичного API нет, «всё сразу» — платный архив |
| MCP (github.com/modelcontextprotocol/servers) | официального сервера генерации картинок **нет** (EverArt — в архиве); транспорты: `stdio` (клиент запускает процесс) и Streamable HTTP (`http://127.0.0.1:3001/mcp`) |
| ComfyUI (script_examples/basic_api_example.py) | `POST http://127.0.0.1:8188/prompt` с JSON `{"prompt": {id: {class_type, inputs}}}`, дальше `/history`, `/view` |
| LayerDiffuse (lllyasviel/LayerDiffuse) | Apache-2.0, «transparent image layer diffusion», узлы для ComfyUI/Forge/Diffusers → **истинная RGBA** |
| rembg (danielgatis/rembg) | MIT, модели ONNX (u2net/birefnet), CLI + Python + HTTP, но **python >=3.11,<3.14** — на нашем 3.15 не встанет |

## 2. Направления и их цена

| Вариант | Качество 2D | Прозрачный фон | Сложность | Риски |
|---|---|---|---|---|
| **Pollinations** (бесплатно, без ключей) | средне: «иллюстрация», не sprite-sheet; кадры между seed не согласованы | **нет**: всегда JPEG (флаги `nologo`/`transparent` в EXIF классический эндпоинт не отрабатывает) | ★☆☆ — один `urllib.request` | 45 с на картинку, логотип в углу (на 96×96 залезет на спрайт), «best effort» без SLA, `402` при злоупотреблении |
| **MCP-серверы** | зависит от модели за сервером | зависит | ★★☆ — но это инструмент **агента**, а не виджета | официального сервера нет, неофициальные меняются, в `.exe` тянуть MCP бессмысленно |
| **ComfyUI локально + LayerDiffuse** | высокое, стиль фиксируется seed/LoRA | **да, настоящая альфа** | ★★★ — установка, модели (10+ ГБ), свои ноды | нужен GPU; обновление нод ломает workflow; первый запуск — вечер работы |
| **Спец-SDK/сервисы** (GameTorch, Retro Diffusion, Replicate) | заявлено «спрайты» | заявлено | ★★☆ | **не проверить**: GameTorch отдал пустую JS-страницу, PyPI не ответил, Retro Diffusion — таймаут; значит ключи, цена и стабильность API — лотерея, и это противоречит «никаких платных зависимостей» |
| **Парсинг OpenSource-ассетов** (Kenney CC0, OpenGameArt, itch.io) | отличное, единый стиль паков | да, PNG с альфой | ★☆☆ — zip + glob + `LANCZOS` | чужой стиль (нашу мышь рисовали вручную), летучих мышей мало; CC-BY требует атрибуции, GPL-ассеты в релиз нельзя |
| **Гибрид (рекомендован)** | как у лучшего из доступных | да, через постобработку | ★★☆ | сводится к качеству одного провайдера |

## 3. Рекомендованная архитектура (реализована в `tools\gen_sprites.py`)

Делать не «генератор», а **офлайн-скрипт с провайдерами и одним общим
постпроцессингом**:

1. **Виджет остаётся офлайн.** В `.exe` не появляется ни сети, ни ключей, ни
   новых пакетов: скрипт — инструмент разработчика, результат кладётся в
   `assets\custom\`, который виджет уже читает.
2. **Один постпроцессинг на всех.** Что бы ни отдал провайдер (JPEG с логотипом,
   RGBA от LayerDiffuse, PNG из пака), дальше идут одни и те же шаги: обрезка
   логотипа → вырезание фона (chroma key по цвету углов, без внешних пакетов) →
   вписывание в полотно `ImageOps.pad(..., LANCZOS)` → проверка альфы и
   премультипликации.
3. **Провайдеры подключаются по одному.** Бесплатный Pollinations даёт «идею и
   позы» уже сегодня; ComfyUI+LayerDiffuse — когда качество станет важно;
   CC0-паки — когда нужно быстро и легально.

Порядок внедрения по возрастанию цены и качества: **CC0-паки → Pollinations →
ComfyUI+LayerDiffuse**. MCP и платные SDK — только для работы Архитектора в
чате, в код проекта не идут.

```
tools\gen_sprites.py
    --provider folder|pollinations
    --series fly --frames 6 --size 96 --seed 1000 --out _exchange\wrk\out
    --dry-run            показать план и промпты, ничего не качать
```

| Блок | Что делает |
|---|---|
| `SPECS` | что нужно проекту: `fly` 6×96, `glide` 4×96, `scared` 4×96, `sleep` 1×96, `apple` 4×56 + промпт на серию (+ seed серии, чтобы кадры были «одной мышью») |
| `providers` | `FolderProvider` (готовые картинки из папки, по кругу) и `PollinationsProvider` (`urllib`, кэш по URL, пауза 46 с, повтор при `402`) |
| `postprocess` | `strip_logo` → `chroma_key` → `fit_to_canvas` (LANCZOS) → `validate` (5–98 % непрозрачных) → сохранение `bat_<серия>_NN.png` |
| `report.txt` | что сгенерировано, что отклонено и почему — человек только читает и копирует |

Цена кадра: Pollinations ≈ 45–60 с и 0 ₽, ComfyUI ≈ 10–20 с (SDXL) и 0 ₽ после
установки, CC0-пак ≈ 0 с (но чужой стиль).

## 4. Риски автогенерации и чем закрываем

| Риск | Как закрываем |
|---|---|
| Логотип Pollinations попадает на спрайт | просить 512×512 и срезать 9 % по краям (`strip_logo`) до `fit_to_canvas`; проверять `validate` |
| Кадры не «одна мышь» между seed | сначала один «якорный» кадр → остальные как image-to-image (в классическом API Pollinations этого нет → путь только через ComfyUI) |
| `rembg` не ставится на Python 3.15 | chroma key на Pillow (0 зависимостей) как основной путь; `rembg` — в отдельном venv 3.12 |
| Лицензии | CC0 — свободно; CC-BY — писать автора в `ASSETS_GUIDE.md`; GPL-ассеты не брать; SD-модели — OpenRAIL |
| «Сгенерировали 200 кадров, все плохие» | `report.txt` + `--dry-run` + ручной отбор: скрипт предлагает, человек утверждает |
| Модель отдала фотореализм вместо спрайта | в промпте фиксировать «flat vector, thick outline, single subject, centered, plain background»; в ComfyUI — LoRA на пиксель-арт |

## 5. Отложенные идеи (не реализовано)

Собрано при анализе десктопных питомцев (Shimeji, Desktop Mate, Desktop Goose,
Bongo Cat, Tiny Pasture, Desktop Gremlins). Полные формулировки —
`memory-bank\TASKS_ARCHIVE.md`, раздел 2.

| Идея | Что нужно, чтобы сделать |
|---|---|
| **Кастомные зоны** (мышь не залетает в заданные прямоугольники: панель задач, второй монитор) | список зон в `settings.json` + редактор рамкой; в физике — отталкивание (`Body.push_inside` уже есть) |
| **Реакция на активное приложение** | `GetWindowThreadProcessId` + `QueryFullProcessImageNameW` → имя exe; правила в `settings.json` (движок `foreground.py` есть) |
| **Реакция на музыку** («танцует» под ритм) | громкость через WASAPI/Core Audio на `ctypes` + серия кадров «танец» |
| **«Режим хаоса»** (тащит курсор, оставляет следы) | `SetCursorPos` (осторожно!) + очередь маленьких окон-следов |
| **«Погладить» кликом** → сердечко, +дружба | точечное снятие `WS_EX_TRANSPARENT` над спрайтом + `WM_LBUTTONDOWN`; риск помешать кликам рядом |
| **Коллекции аксессуаров и сцен** (шляпы, шарфы, очки; ночь/рассвет) | каркас готов (`bat\collections.py`); нужны PNG, «яблочные» очки, вкладка в окне настроек, отдельное окно над мышью |
| **Эволюция/настроения дня** | уровни в `mood.json` + `friendship.json`, новые серии кадров |
| **Несколько питомцев / инвентарь яблок** | `AppleManager` → инвентарь, `Bat` → список особей, вкладка «питомник» |
| **Статистика в трее** («сколько яблок съедено за день») | счётчики из `diary.txt`/`mood.json`, `pystray.Icon.title` |
| **Проверка обновлений** | сверять `bat\info.VERSION` с последним тегом GitHub через `urllib` (без новых пакетов) |

## 6. Проверено и отложено (не повторять)

| Гипотеза | Итог |
|---|---|
| Один полноэкранный прозрачный слой вместо окон на каждый спрайт | отказ: `UpdateLayeredWindow` на весь экран дороже по CPU (задача 1) |
| `pytest` в CI | отказ: в Python 3.15 не установлен, `unittest` хватает |
| Прозрачный фон из бесплатных генераторов картинок | отказ: Pollinations всегда отдаёт JPEG с логотипом → нужен постпроцессинг |
| `rembg` внутри проекта | отказ: требует Python < 3.14, у нас 3.15 |
| `--collect-all pygame` для звука в `.exe` | отказ (задача 11): собственный хук pygame переносит SDL-DLL сам, а collect-all тянул `docs/examples/tests` (14 МБ) и numpy (31 МБ) |
| Рисовать темы линиями на Pillow | отказ (задача 11): Заказчик приносит готовые PNG (`assets\themes\`), программа рисует только простую заглушку |

## 7. Арт и анимация: что выяснено в задаче 14 (09.12.2026)

Полный разбор со ссылками — `_exchange\report_research_anim.md`. Папка
`_exchange\wrk\anim_examples` **удалена в задаче 22**: её ссылки и промпты
перенесены сюда (§8), чтобы не держать в проекте лишние папки.

| Вопрос | Ответ (проверено) |
|---|---|
| Генерация **с прозрачным фоном** | **Gemini «Nano Banana 3»** (`gemini-nano-banana-3`, доки ai.google.dev): по докам **родная альфа**, **разложение на слои**, сегментация, 1K–8K, SDK `google-genai`, бесплатный уровень. Настоящую альфу руками не проверяли — проверить первым делом |
| Вектор для 3840 px | **Recraft** (`POST https://external.api.recraft.ai/v1/images/generations`, OpenAI-совместимо, **от $0.007**/картинка, SVG, Remove background, стиль по 1–10 референсам) |
| Автоспрайты с анимацией | **Ludo.ai**: Sprite Generator (промпт или своя картинка → motion-промпт/кейфреймы/референс-видео → spritesheet); **API/MCP/CLI только с Pro $35/мес**, MCP `https://mcp.ludo.ai/mcp`, REST `https://api.ludo.ai/api/`, CLI `npm i -g @ludoai/cli`. Стиль — игровой пиксель-арт, не наш |
| Свой стиль в серии | **Scenario** (обучение LoRA + API + MCP), **Layer** (layer.ai: 147 моделей, «Split into layers», MCP), Recraft «styles» по референсам |
| Пиксель-арт spritesheet | **Retro Diffusion `rd-animation`** на Replicate (walking/idle, текст и/или референс) |
| Разложить картинку на слои | **Qwen-Image-Layered** (Apache-2.0, локально, Gradio → PSD/zip), Layer «Split into layers», Nano Banana 3 |
| Оживить **один PNG** | **Spine** Essential $69 (меши/веса/IK, **экспорт PNG-последовательности**), Rive (Rive CLI, рантаймы MIT, но риг ручной), Live2D (PSD + свой runtime — избыточно), **Aseprite** (покадрово руками) |
| Image-to-Video | Kling / Seedance / Wan / Runway / Luma / Pika / MiniMax (каталог в docs.scenario.com, коллекция на Replicate); выход без альфы → нужен вырезатель фона (Photoroom/Bria) |
| **Что не подошло** | **Meta Animated Drawings** — только человекоподобные фигуры, репозиторий **архивный с 03.09.2025**; Live2D/Rive как рантайм — наш рендер понимает только PNG-кадры 96×96 |
| Вырезание фона по API | **Photoroom** `https://sdk.photoroom.com/v1/segment` (аргументы как у remove.bg, есть MCP). ⚠️ **remove.bg закрывается 01.12.2026**, переезд в Leonardo.ai |
| Бесплатные паки | Kenney (CC0, 14+ страниц, гирлянд/ветвей нет), OpenGameArt, itch.io (CC0-раздел) |

### Правила приёмника (зашиты в код, задача 14 их только зафиксировала)

| Проверка | Значение |
|---|---|
| сторона картинки | 24…**4096** px (`IMPORT_MIN_SIDE` / `IMPORT_MAX_SIDE`) — 8K отклонится |
| непрозрачных пикселей | 5…98 % (`IMPORT_MIN_OPAQUE` / `IMPORT_MAX_OPAQUE`) |
| фон | однотонный вырезается по цвету углов, допуск 26 (`IMPORT_CHROMA_TOLERANCE`) |
| кадры мыши | вписываются в 96×96 LANCZOS (`BAT_SIZE`), яблоко 56×56, аксессуар 52×40 |
| темы | сохраняются **как есть** и режутся на тайлы по синусоиде → просить **узкую полосу** 1:6…1:10, а не квадрат |

### Известный блокер анимации (обязательно закрыть до показа кадров)

1. `bat\sprites.py` → `SpriteLibrary.sheet_for_state()` отдаёт скин
   `assets\custom\bat_fly.png` **для всех состояний**, пока файл существует.
2. `bat\importer.py` → `SKIN_KEYWORDS` содержит «bat», поэтому `bat_fly_00.png`
   распознаётся как скин и склеивается в один файл.

Итог: любая присланная серия кадров **не появится** на экране. Правка: номерные
`bat_fly_NN.png` считать серией «fly», скин `bat_fly.png` использовать как
запасной, если серии состояния нет.

## 8. Ссылки по арту (перенесено из `anim_examples`, задача 22)

Пометки: ✅ страница открылась и факты взяты из неё · 🟡 страница не открылась
(403/таймаут), сервис есть — цену и API смотреть в кабинете.

**Первым делом — три ссылки, дающие результат за пару кликов:**

| Что | Ссылка | Почему |
|---|---|---|
| Google AI Studio / Gemini «Nano Banana 3» | https://aistudio.google.com · доки: https://ai.google.dev/gemini-api/docs/image-generation | бесплатно в браузере; по докам **родная альфа** и **разложение на слои**, до 4K/8K; можно дать `Мышь.png` как референс и попросить «та же мышь, крылья вверх» |
| Recraft | https://www.recraft.ai · API: https://www.recraft.ai/docs | вектор (SVG) + растр, «Remove background», стиль по 1–10 референсам, API от **$0.007** за картинку |
| Rive | https://rive.app · доки: https://rive.app/docs | «agent-native» движок: **Rive CLI** для работы агентом, рантаймы MIT; риггинг PNG руками |

**Вектор 1 — полностью автоматическая генерация спрайтов:**

| Инструмент | Ссылка | Что даёт | Цена / API |
|---|---|---|---|
| Ludo.ai Sprite Generator | https://ludo.ai · https://ludo.ai/pricing | спрайт из промпта **или своей картинки** → анимация → **spritesheet** | Pro **$35/мес** даёт REST `https://api.ludo.ai/api/`, **MCP `https://mcp.ludo.ai/mcp`**, CLI `npm i -g @ludoai/cli` |
| Retro Diffusion `rd-animation` | https://replicate.com/retro-diffusion/rd-animation | анимированный **pixel-art** и spritesheet «walking/idle», текст и/или референс | оплата за запуск на Replicate |
| Scenario | https://scenario.com · https://docs.scenario.com | генерация + **обучение своего стиля (LoRA)**, батч, MCP-сервер | подписка + кредиты |
| Layer (layer.ai) | https://www.layer.ai | 147 моделей, «Characters», **Split into layers**, Remove background, Vectorize | кредиты, есть **Layer MCP** |
| PixelLab | https://www.pixellab.ai | пиксель-арт персонажи, анимация из одной картинки | 🟡 подписка |
| Pollinations (задача 6) | https://pollinations.ai | картинка по URL-промпту | 0 ₽ (1 картинка / 45 с), но **всегда JPEG с логотипом** |

**Вектор 2 — полуавтомат (пара кликов) и вырезание фона:**

| Инструмент | Ссылка | Комментарий |
|---|---|---|
| Google AI Studio (Nano Banana 3/2.1/Pro) | https://aistudio.google.com | правка **по референсу в чате**, SDK `google-genai` |
| Recraft | https://www.recraft.ai | Remove background, Vectorize, стиль по референсам |
| Layer | https://www.layer.ai | «Split into layers», стили «Characters» |
| Photoroom | https://www.photoroom.com/api | `https://sdk.photoroom.com/v1/segment`, аргументы как у remove.bg; ⚠️ **remove.bg закрывается 01.12.2026** |
| Midjourney / Krea / Freepik | https://www.midjourney.com · https://krea.ai · https://www.freepik.com/ai/image-generator | красивые фоны, но **без альфы** |

**Вектор 3 — оживить готовый `Мышь.png`:**

| Инструмент | Ссылка | Годится нам? |
|---|---|---|
| Spine | https://esotericsoftware.com/spine-purchase | **да**: меши/веса/IK, **экспорт PNG-последовательности**; Essential **$69** |
| Rive | https://rive.app · https://github.com/rive-app | частично: рантайм не нужен, но из Rive можно выгнать кадры |
| Live2D Cubism | https://www.live2d.com/en/cubism/ | избыточно (VTuber-стек, только через After Effects) |
| Meta Animated Drawings | https://sketch.metademolab.com · https://github.com/facebookresearch/AnimatedDrawings | **нет**: только человекоподобные фигуры, репозиторий архивный с 03.09.2025 |
| Image-to-Video (Kling/Seedance/Wan/Runway/Luma/Pika/MiniMax) | https://replicate.com/collections/image-to-video | только через матирование: видео без альфы → кадры → вырезание фона |
| Aseprite / Piskel | https://www.aseprite.org · https://www.piskelapp.com | да, если рисует человек (стиль 100 % свой) |
| Krita + AI Diffusion | https://github.com/Acly/krita-ai-diffusion | inpainting «дорисуй крыло в другом положении» |
| Ebsynth | https://ebsynth.com | позже: перенос стиля ключевого кадра на всю анимацию |

**Вектор 4 — фоны (гирлянда, ветвь, паутина, цветы):**

| Инструмент | Ссылка | Что даёт |
|---|---|---|
| Gemini Nano Banana 3 | https://ai.google.dev/gemini-api/docs/image-generation | альфа + слои, до 4K/8K — просить «seamless horizontal strip, transparent background» |
| Recraft V4.1 | https://www.recraft.ai/docs | SVG/вектор + растр, `POST /v1/images/generations`, OpenAI-совместимо, бесшовный тайл |
| Qwen-Image-Layered | https://github.com/QwenLM/Qwen-Image-Layered | раскладка на **N RGBA-слоёв**, экспорт в PSD/zip, Apache-2.0, нужен GPU |
| Photoroom / Bria / Pixelcut | https://www.photoroom.com/api · https://bria.ai | вырезание фона из фотографии настоящей гирлянды |
| Kenney (CC0) | https://kenney.nl/assets | 14+ страниц паков (CC0); гирлянд и ветвей нет, UI/снег/иконки есть |
| OpenGameArt / itch.io | https://opengameart.org · https://itch.io/game-assets/free | паки с альфой; проверять лицензию (GPL в релиз нельзя) |

**Промпты, которые уже работали (Kandinsky 6.5, задача 22):** «2D мультяшная
летучая мышь спит вверх, крылья открыты / завернута в крылья», «2D мультяшное
красное сердечко», «2D полупрозрачная звуковая волна», «длинная горизонтальная
полоса с гирляндой», «длинная горизонтальная еловая ветвь», «белая паутина для
левого верхнего угла». Требования к полосе — **1:6…1:10**, прозрачный фон,
без теней.

## 9. Грабли, на которые уже наступали (задача 23)

* **Картинки Заказчика с «шумом» в альфе.** У PNG от Kandinsky весь холст
  1024×1024 залит альфой 4: `Image.getchannel("A").getbbox()` считает такие поля
  содержимым, поэтому шляпа «висела» над макушкой, а бант садился на голову.
  Правильно — резать по **видимой** альфе (`alpha.point(lambda v: 255 if v > 8
  else 0).getbbox()`); так же считаются макушка/шея (`bat\accessories.py`) и
  декор тем (`bat\themes.py`).
* **pystray принимает только функции с 0–2 аргументами.** `MenuItem` смотрит
  `action.__code__.co_argcount` и кидает `ValueError` на лямбду с тремя
  параметрами. Пункт меню, которому нужен контекст (какая настройка), привязываем
  через `functools.partial`, а не замыканием с `entry=entry`.
* **tkinter нельзя трогать из чужого потока.** Окно настроек, «Справка» и
  «О программе» живут в своих потоках: снаружи только ставятся флаги, а
  `deiconify()`/`destroy()` делает таймер `root.after` внутри потока окна.
  Свёрнутое окно (`iconic`) тоже надо разворачивать — иначе кажется, что «окна
  больше не открываются».
* **Порядок окон задаётся `SetWindowPos`.** `keep_on_top()` поднимает окно в
  топмостовый слой, поэтому яблоко «в зубах» (`apple_top_layer`) создаётся
  **после** мыши и поднимается последним; `show()` порядок не меняет.
* **Спрайт-исходник смотрит влево.** Зеркалить нужно при полёте **вправо**
  (`sprite_mirror(facing_left) = not facing_left`); перевёрнутое условие давало
  «полёт спиной вперёд».


