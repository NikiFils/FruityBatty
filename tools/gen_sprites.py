# -*- coding: utf-8 -*-
"""Генератор и обработчик спрайтов: `--provider folder|pollinations` → `_exchange\\wrk\\out`.

Это тот самый скрипт, который предложен в исследовании (Задача 6, раздел 3):
сначала **получаем** картинку (из папки или из бесплатного Pollinations без
ключей), потом **обрабатываем** её одним общим пайплайном и только потом кладём
в `_exchange\\wrk\\out` — откуда её забирает умный импорт или человек.

Пайплайн постобработки (всё на Pillow, никаких новых пакетов):

1. `strip_logo` — срезает нижний-правый угол (у Pollinations там логотип);
2. `chroma_key` — вырезает однотонный фон по цвету углов (из `bat\\importer.py`);
3. `fit_to_canvas` — вписывает в полотно 96×96 (яблоко 56×56) через LANCZOS;
4. `alpha_stats` — проверка «настоящей» прозрачности и плотности картинки;
5. `save_series` — имя `bat_fly_00.png` / `apple_00.png`, как требует
   `ASSETS_GUIDE.md` и загрузчик `bat\\sprites.py`.

Запуск:

    py -3.15 tools\\gen_sprites.py --provider folder --dry-run
    py -3.15 tools\\gen_sprites.py --provider folder --source _exchange\\wrk\\inbox
    py -3.15 tools\\gen_sprites.py --provider pollinations --series fly --frames 2

Бесплатный Pollinations отдаёт одну картинку не чаще, чем раз в 45 секунд,
поэтому между запросами выдерживается пауза (`--delay`, по умолчанию 46 с), а
полученное кэшируется в `out\\cache` — повторный запуск не тратит лимит.
Ответы приходят в JPEG с логотипом, отсюда и первые два шага пайплайна.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:      # запуск как `py -3.15 tools\\gen_sprites.py`
    sys.path.insert(0, str(PROJECT_ROOT))

from bat.importer import chroma_key, has_alpha, opaque_ratio   # noqa: E402
from bat.sprites import fit_to_canvas                            # noqa: E402

WRK_DIR = PROJECT_ROOT / "_exchange" / "wrk"
DEFAULT_INBOX = WRK_DIR / "inbox"
DEFAULT_OUT = WRK_DIR / "out"

POLLINATIONS_URL = "https://image.pollinations.ai/prompt/{prompt}"
DEFAULT_DELAY = 46.0           # лимит бесплатного Pollinations: 45 с между картинками
REQUEST_TIMEOUT = 90.0
LOGO_FRACTION = 0.09           # какую долю по краям срезать вместе с логотипом
MIN_OPAQUE = 0.05
MAX_OPAQUE = 0.98
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")

STYLE_PROMPT = ("flat vector game sprite, thick outline, single subject, centered,"
                " plain white background, no text, no shadow")


@dataclass(frozen=True)
class SeriesSpec:
    """Что нужно проекту: сколько кадров, какого размера и с каким промптом."""

    name: str
    frames: int
    size: int
    subject: str

    @property
    def prompt(self) -> str:
        return f"cute cartoon {self.subject}, {STYLE_PROMPT}"

    def file_name(self, index: int) -> str:
        prefix = "apple" if self.name == "apple" else f"bat_{self.name}"
        return f"{prefix}_{index:02d}.png"


SPECS: dict[str, SeriesSpec] = {
    "fly": SeriesSpec("fly", 6, 96, "bat flying with wings up"),
    "glide": SeriesSpec("glide", 4, 96, "bat gliding with wings spread"),
    "scared": SeriesSpec("scared", 4, 96, "frightened bat with wide eyes"),
    "sleep": SeriesSpec("sleep", 1, 96, "bat sleeping upside down"),
    "apple": SeriesSpec("apple", 4, 56, "red apple with a leaf"),
}


@dataclass
class FrameResult:
    """Итог по одному кадру: сохранили или отклонили (и почему)."""

    name: str
    saved: Path | None = None
    reason: str = ""

    @property
    def ok(self) -> bool:
        return self.saved is not None


# --- провайдеры ------------------------------------------------------------
def pollinations_url(prompt: str, width: int, height: int, seed: int) -> str:
    """URL картинки Pollinations (бесплатно, без ключа)."""
    encoded = urllib.parse.quote(prompt, safe="")
    return (f"https://image.pollinations.ai/prompt/{encoded}"
            f"?width={width}&height={height}&seed={seed}&safe=true")


def _cache_path(cache_dir: Path, url: str) -> Path:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
    return cache_dir / f"{digest}.img"


def fetch_pollinations(url: str, cache_dir: Path, timeout: float = REQUEST_TIMEOUT,
                       retries: int = 1, delay: float = DEFAULT_DELAY) -> Image.Image:
    """Скачивает картинку (или берёт из кэша). На лимит 402 — ждёт и повторяет."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = _cache_path(cache_dir, url)
    if cached.is_file():
        with Image.open(cached) as raw:
            return raw.convert("RGBA")

    request = urllib.request.Request(url, headers={"User-Agent": "BatWidget/1.0"})
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = response.read()
            cached.write_bytes(payload)
            with Image.open(cached) as raw:
                return raw.convert("RGBA")
        except Exception as exc:                     # noqa: BLE001 - сеть бывает разной
            last_error = exc
            if attempt < retries:
                wait = delay if "402" in str(exc) or "429" in str(exc) else 5.0
                time.sleep(wait)
    raise RuntimeError(f"не удалось получить картинку {url}: {last_error}")


class FolderProvider:
    """Берёт готовые картинки из папки (по кругу, если кадров меньше, чем нужно)."""

    def __init__(self, source: Path) -> None:
        self.source = Path(source)

    def images(self) -> list[Path]:
        if not self.source.is_dir():
            return []
        return sorted(
            path for path in self.source.iterdir()
            if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
        )

    def get(self, spec: SeriesSpec, index: int) -> Image.Image | None:
        paths = self.images()
        if not paths:
            return None
        path = paths[index % len(paths)]
        with Image.open(path) as raw:
            return raw.convert("RGBA")


class PollinationsProvider:
    """Бесплатный Pollinations: один запрос на кадр, с паузой и кэшем."""

    def __init__(self, cache_dir: Path, delay: float = DEFAULT_DELAY,
                 seed: int = 1000, retries: int = 1) -> None:
        self.cache_dir = Path(cache_dir)
        self.delay = float(delay)
        self.seed = int(seed)
        self.retries = int(retries)
        self._last_request = 0.0

    def get(self, spec: SeriesSpec, index: int) -> Image.Image:
        """Картинка кадра; между запросами выдерживается лимит 45 с."""
        wait = self.delay - (time.monotonic() - self._last_request)
        if self._last_request and wait > 0:
            time.sleep(wait)
        url = pollinations_url(spec.prompt, spec.size * 4, spec.size * 4,
                               self.seed + index)
        self._last_request = time.monotonic()
        return fetch_pollinations(url, self.cache_dir, retries=self.retries,
                                  delay=self.delay)


# --- постобработка ---------------------------------------------------------
def strip_logo(image: Image.Image, fraction: float = LOGO_FRACTION) -> Image.Image:
    """Срезает поля по краям — вместе с логотипом, который рисует Pollinations."""
    width, height = image.size
    dx = int(width * fraction)
    dy = int(height * fraction)
    if width - 2 * dx < 8 or height - 2 * dy < 8:
        return image
    return image.crop((dx, dy, width - dx, height - dy))


def alpha_stats(image: Image.Image) -> dict:
    """Что мы знаем о прозрачности: есть ли она и как плотно закрашена картинка."""
    rgba = image.convert("RGBA")
    return {
        "has_alpha": has_alpha(rgba),
        "opaque": round(opaque_ratio(rgba), 3),
        "size": rgba.size,
    }


def prepare(image: Image.Image, size: int, tolerance: int | None = None,
            logo: bool = False) -> tuple[Image.Image, str]:
    """Полный пайплайн: логотип → фон → полотно. Возвращает (картинка, заметка)."""
    notes: list[str] = []
    result = image.convert("RGBA")
    if logo:
        result = strip_logo(result)
        notes.append("логотип срезан")
    if not has_alpha(result):
        result, keyed = chroma_key(result, tolerance)
        notes.append("фон вырезан" if keyed else "фон однотонным не оказался")
    result = fit_to_canvas(result, (size, size))
    return result, ", ".join(notes)


def validate(image: Image.Image) -> str:
    """Пустая строка — картинка годится; иначе причина отказа."""
    stats = alpha_stats(image)
    if not stats["has_alpha"]:
        return "нет прозрачного фона"
    if stats["opaque"] < MIN_OPAQUE:
        return f"почти пустая ({stats['opaque'] * 100:.1f} % непрозрачных)"
    if stats["opaque"] > MAX_OPAQUE:
        return f"нет прозрачности ({stats['opaque'] * 100:.1f} % залито)"
    return ""


def series_specs(selected: list[str] | None, frames: int | None,
                 size: int | None) -> list[SeriesSpec]:
    """Выбранные серии с возможностью переопределить число кадров и размер."""
    names = list(SPECS) if not selected or "all" in selected else selected
    specs: list[SeriesSpec] = []
    for name in names:
        spec = SPECS.get(name)
        if spec is None:
            continue
        specs.append(SeriesSpec(
            spec.name,
            frames if frames else spec.frames,
            size if size else spec.size,
            spec.subject,
        ))
    return specs


def generate(specs: list[SeriesSpec], provider, out_dir: Path,
             tolerance: int | None = None, logo: bool = False,
             dry_run: bool = False) -> list[FrameResult]:
    """Прогоняет серии через провайдер и постобработку, пишет файлы и отчёт."""
    out_dir = Path(out_dir)
    results: list[FrameResult] = []
    if dry_run:
        for spec in specs:
            for index in range(spec.frames):
                results.append(FrameResult(
                    spec.file_name(index), None, f"план: {spec.size}×{spec.size}"
                ))
        return results

    out_dir.mkdir(parents=True, exist_ok=True)
    for spec in specs:
        for index in range(spec.frames):
            name = spec.file_name(index)
            try:
                raw = provider.get(spec, index)
            except Exception as exc:                 # noqa: BLE001 - сеть/файлы
                results.append(FrameResult(name, None, f"провайдер: {exc}"))
                continue
            if raw is None:
                results.append(FrameResult(name, None, "нет исходных картинок"))
                continue
            prepared, note = prepare(raw, spec.size, tolerance, logo=logo)
            problem = validate(prepared)
            if problem:
                results.append(FrameResult(name, None, problem))
                continue
            target = out_dir / name
            prepared.save(target, "PNG")
            results.append(FrameResult(name, target, note or "ок"))
    return results


# --- отчёт и командная строка ---------------------------------------------
REPORT_NAME = "report.txt"


def write_report(results: list[FrameResult], out_dir: Path,
                 provider_name: str) -> Path:
    """Короткий отчёт: что сохранили, что отклонили и почему."""
    from datetime import datetime

    saved = sum(1 for result in results if result.ok)
    lines = [
        f"Генератор спрайтов: провайдер «{provider_name}»",
        f"Когда: {datetime.now():%d.%m.%Y %H:%M}",
        f"Итог: сохранено {saved} из {len(results)}",
        "",
    ]
    for result in results:
        mark = "OK    " if result.ok else "ОТКАЗ "
        target = result.saved.name if result.saved else "—"
        lines.append(f"{mark}{result.name}: {target} — {result.reason}")
    path = Path(out_dir) / REPORT_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Генерация и обработка 2D-спрайтов для виджета (Pillow, без новых пакетов).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--provider", choices=("folder", "pollinations"),
                        default="folder", help="откуда брать картинки")
    parser.add_argument("--source", metavar="ПАПКА",
                        help="папка с готовыми картинками (для --provider folder)")
    parser.add_argument("--series", nargs="+", metavar="СЕРИЯ",
                        help=f"какие серии делать: {', '.join(SPECS)} или all")
    parser.add_argument("--frames", type=int, metavar="N",
                        help="переопределить число кадров в каждой серии")
    parser.add_argument("--size", type=int, metavar="PX",
                        help="переопределить размер полотна (обычно 96 и 56)")
    parser.add_argument("--seed", type=int, default=1000,
                        help="базовое зерно для провайдера pollinations")
    parser.add_argument("--delay", type=float, default=DEFAULT_DELAY, metavar="СЕК",
                        help="пауза между запросами к Pollinations (лимит 45 с)")
    parser.add_argument("--retries", type=int, default=1,
                        help="сколько раз повторять запрос при ошибке сети")
    parser.add_argument("--tolerance", type=int, default=None, metavar="0..255",
                        help="допуск при вырезании однотонного фона")
    parser.add_argument("--strip-logo", action="store_true",
                        help="срезать поля (нужно для Pollinations: там логотип)")
    parser.add_argument("--no-strip-logo", dest="strip_logo", action="store_false",
                        help="не срезать поля у картинок Pollinations")
    parser.set_defaults(strip_logo=True)
    parser.add_argument("--out", metavar="ПАПКА", help="куда сохранять готовые PNG")
    parser.add_argument("--dry-run", action="store_true",
                        help="только показать план: какие файлы и промпты будут")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    specs = series_specs(args.series, args.frames, args.size)
    if not specs:
        print(f"нет таких серий: {args.series}. Есть: {', '.join(SPECS)}, all")
        return 2

    out_dir = Path(args.out) if args.out else DEFAULT_OUT
    logo = False
    if args.provider == "pollinations":
        provider = PollinationsProvider(
            out_dir / "cache", delay=args.delay, seed=args.seed,
            retries=args.retries,
        )
        logo = args.strip_logo
    else:
        source = Path(args.source) if args.source else DEFAULT_INBOX
        provider = FolderProvider(source)
        print(f"источник картинок: {source}")

    if args.dry_run:
        print(f"план для {len(specs)} серии(й), папка результата: {out_dir}")
        for spec in specs:
            print(f"  {spec.name}: {spec.frames} кадр(ов) по {spec.size}×{spec.size}")
            print(f"    промпт: {spec.prompt}")
            for index in range(spec.frames):
                print(f"    → {spec.file_name(index)}")
        return 0

    results = generate(specs, provider, out_dir, tolerance=args.tolerance,
                       logo=logo)
    for result in results:
        mark = "OK  " if result.ok else "отказ"
        print(f"{mark} {result.name}: {result.reason}")
    report = write_report(results, out_dir, args.provider)
    saved = sum(1 for result in results if result.ok)
    print(f"готово: {saved} из {len(results)}; отчёт: {report}")
    return 0 if saved else 1


if __name__ == "__main__":
    raise SystemExit(main())
