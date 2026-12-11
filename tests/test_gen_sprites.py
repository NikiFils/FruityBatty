# -*- coding: utf-8 -*-
"""Тесты генератора спрайтов: план серий, постобработка, отчёт.

Сеть не нужна: провайдер `folder` берёт картинки из временной папки, а
`pollinations` проверяется только по собранному URL.

Запуск:  py -3.15 -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PIL import Image, ImageDraw                  # noqa: E402

from tools import gen_sprites                     # noqa: E402
from tools.gen_sprites import (                   # noqa: E402
    DEFAULT_OUT, FolderProvider, FrameResult, SeriesSpec, SPECS, generate,
    parse_args, pollinations_url, prepare, series_specs, strip_logo, validate,
    write_report,
)


def make_flat(path: Path, size: int = 200) -> Path:
    """Картинка без альфы с белым фоном — генератор должен вырезать фон."""
    image = Image.new("RGB", (size, size), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    draw.ellipse((20, 20, size - 20, size - 20), fill=(120, 40, 160))
    image.save(path, "PNG")
    return path


def make_opaque(path: Path, size: int = 64) -> Path:
    """Почти полностью залитая картинка: прозрачность есть, но её 1 пиксель."""
    image = Image.new("RGBA", (size, size), (10, 10, 10, 255))
    image.putpixel((0, 0), (10, 10, 10, 0))
    image.save(path, "PNG")
    return path


def load(path: Path) -> Image.Image:
    """Читает картинку и отпускает файл (иначе Windows не даст удалить папку)."""
    with Image.open(path) as raw:
        return raw.convert("RGBA")


class SeriesPlanTests(unittest.TestCase):
    def test_default_plan_has_all_series(self) -> None:
        specs = series_specs(None, None, None)
        self.assertEqual({spec.name for spec in specs}, set(SPECS))
        fly = next(spec for spec in specs if spec.name == "fly")
        self.assertEqual((fly.frames, fly.size), (6, 96))
        apple = next(spec for spec in specs if spec.name == "apple")
        self.assertEqual((apple.frames, apple.size), (4, 56))

    def test_plan_can_be_narrowed(self) -> None:
        specs = series_specs(["fly", "apple"], frames=2, size=64)
        self.assertEqual([spec.name for spec in specs], ["fly", "apple"])
        self.assertTrue(all(spec.frames == 2 and spec.size == 64 for spec in specs))

    def test_unknown_series_ignored(self) -> None:
        self.assertEqual(series_specs(["чепуха"], None, None), [])

    def test_file_names_follow_the_guide(self) -> None:
        self.assertEqual(SPECS["fly"].file_name(0), "bat_fly_00.png")
        self.assertEqual(SPECS["sleep"].file_name(3), "bat_sleep_03.png")
        self.assertEqual(SPECS["apple"].file_name(2), "apple_02.png")

    def test_prompt_asks_for_a_flat_sprite(self) -> None:
        prompt = SPECS["fly"].prompt
        self.assertIn("flat vector", prompt)
        self.assertIn("white background", prompt)

    def test_pollinations_url(self) -> None:
        url = pollinations_url("cute bat", 384, 384, 7)
        self.assertTrue(url.startswith("https://image.pollinations.ai/prompt/"))
        self.assertIn("cute%20bat", url)
        self.assertIn("width=384", url)
        self.assertIn("seed=7", url)


class PostprocessTests(unittest.TestCase):
    def test_strip_logo_crops_edges(self) -> None:
        image = Image.new("RGBA", (100, 100), (0, 0, 0, 255))
        cropped = strip_logo(image, fraction=0.1)
        self.assertEqual(cropped.size, (80, 80))

    def test_prepare_cuts_background_and_fits_canvas(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            image = load(make_flat(Path(folder) / "flat.png"))
            prepared, note = prepare(image, 96)
        self.assertEqual(prepared.size, (96, 96))
        self.assertIn("фон вырезан", note)
        self.assertIn(prepared.mode, ("RGBA", "LA"))

    def test_validate_rejects_opaque_image(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            image = load(make_opaque(Path(folder) / "solid.png"))
        self.assertIn("нет прозрачности", validate(image))

    def test_validate_accepts_prepared_sprite(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            image = load(make_flat(Path(folder) / "flat.png"))
            prepared, _ = prepare(image, 96)
        self.assertEqual(validate(prepared), "")

    def test_validate_rejects_empty_canvas(self) -> None:
        empty = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
        self.assertIn("пустая", validate(empty))


class GenerateTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "inbox"
        self.source.mkdir()
        self.out = self.root / "out"

    def test_folder_provider_generates_series(self) -> None:
        make_flat(self.source / "bat.png")
        spec = SeriesSpec("fly", 2, 96, "bat flying")
        results = generate([spec], FolderProvider(self.source), self.out)
        self.assertEqual([result.name for result in results],
                         ["bat_fly_00.png", "bat_fly_01.png"])
        self.assertTrue(all(result.ok for result in results))
        for result in results:
            with Image.open(result.saved) as image:
                self.assertEqual(image.size, (96, 96))
        self.assertTrue((self.source / "bat.png").is_file(), "источник не переносим")

    def test_rejected_frames_have_reason(self) -> None:
        make_opaque(self.source / "solid.png")
        spec = SeriesSpec("fly", 1, 96, "bat flying")
        results = generate([spec], FolderProvider(self.source), self.out)
        self.assertFalse(results[0].ok)
        self.assertIn("нет прозрачности", results[0].reason)
        self.assertFalse((self.out / "bat_fly_00.png").exists())

    def test_empty_source_is_reported(self) -> None:
        spec = SeriesSpec("fly", 1, 96, "bat flying")
        results = generate([spec], FolderProvider(self.source), self.out)
        self.assertFalse(results[0].ok)
        self.assertIn("нет исходных картинок", results[0].reason)

    def test_dry_run_writes_nothing(self) -> None:
        make_flat(self.source / "bat.png")
        spec = SeriesSpec("fly", 3, 96, "bat flying")
        results = generate([spec], FolderProvider(self.source), self.out,
                           dry_run=True)
        self.assertEqual(len(results), 3)
        self.assertFalse(self.out.exists())

    def test_report_lists_results(self) -> None:
        results = [
            FrameResult("bat_fly_00.png", self.out / "bat_fly_00.png", "ок"),
            FrameResult("bat_fly_01.png", None, "нет прозрачности"),
        ]
        report = write_report(results, self.out, "folder")
        text = report.read_text(encoding="utf-8")
        self.assertIn("сохранено 1 из 2", text)
        self.assertIn("bat_fly_00.png", text)
        self.assertIn("нет прозрачности", text)

    def test_default_output_folder(self) -> None:
        self.assertEqual(DEFAULT_OUT.name, "out")
        self.assertEqual(DEFAULT_OUT.parent.name, "wrk")


class CommandLineTests(unittest.TestCase):
    def test_defaults(self) -> None:
        args = parse_args([])
        self.assertEqual(args.provider, "folder")
        self.assertFalse(args.dry_run)
        self.assertTrue(args.strip_logo)
        self.assertGreaterEqual(args.delay, 45.0, "лимит Pollinations — 45 с")

    def test_main_dry_run(self) -> None:
        code = gen_sprites.main(["--dry-run", "--series", "fly", "--frames", "1"])
        self.assertEqual(code, 0)

    def test_main_unknown_series(self) -> None:
        self.assertEqual(gen_sprites.main(["--dry-run", "--series", "чепуха"]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
