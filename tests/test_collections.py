# -*- coding: utf-8 -*-
"""Тесты каркаса коллекций: предметы, открытие, прогресс, файл."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bat.collections import (                     # noqa: E402
    COLLECTION_NAME, DEFAULT_ACCESSORIES, DEFAULT_SCENES, Accessory, Collection,
    CollectionRegistry, Rarity, Scene, collection_path,
)


class CollectionTest(unittest.TestCase):
    def test_add_get_and_membership(self) -> None:
        collection = Collection("accessories")
        hat = collection.add(Accessory("hat", "Шляпа", Rarity.RARE, slot="hat"))
        self.assertIs(collection.get("hat"), hat)
        self.assertIn("hat", collection)
        self.assertNotIn("scarf", collection)
        self.assertEqual(len(collection), 1)
        self.assertEqual(collection.ids, ["hat"])
        self.assertEqual(collection.items, [hat])

    def test_missing_item_raises_with_hint(self) -> None:
        collection = Collection("scenes")
        with self.assertRaises(KeyError) as ctx:
            collection.get("нет")
        self.assertIn("нет", str(ctx.exception))

    def test_unlock_and_progress(self) -> None:
        collection = Collection("accessories", list(DEFAULT_ACCESSORIES))
        self.assertAlmostEqual(collection.progress, 0.0)
        self.assertTrue(collection.unlock("scarf_moon"))
        self.assertFalse(collection.unlock("scarf_moon"))     # уже открыт
        self.assertFalse(collection.unlock("нет-такого"))     # такого нет
        self.assertTrue(collection.is_unlocked("scarf_moon"))
        self.assertEqual([item.id for item in collection.owned], ["scarf_moon"])
        self.assertAlmostEqual(
            collection.progress, 1.0 / len(DEFAULT_ACCESSORIES)
        )

    def test_empty_collection_progress_is_zero(self) -> None:
        self.assertAlmostEqual(Collection("scenes").progress, 0.0)

    def test_apply_dict_skips_unknown_ids(self) -> None:
        collection = Collection("scenes", list(DEFAULT_SCENES))
        collection.apply_dict({"unlocked": ["scene_dawn", "неизвестно"]})
        self.assertEqual(collection.unlocked, {"scene_dawn"})
        collection.apply_dict(123)                            # мусор не ломает
        self.assertEqual(collection.unlocked, {"scene_dawn"})


class ItemTest(unittest.TestCase):
    def test_rarity_labels_and_defaults(self) -> None:
        item = Accessory("id", "Имя")
        self.assertEqual(item.rarity, Rarity.COMMON)
        self.assertEqual(item.rarity_label, "обычный")
        self.assertEqual(item.slot, "hat")
        scene = Scene("scene", "Сцена", Rarity.LEGENDARY, tint="#ffffff00")
        self.assertEqual(scene.rarity_label, "легендарный")
        self.assertEqual(scene.tint, "#ffffff00")

    def test_items_are_frozen(self) -> None:
        item = DEFAULT_ACCESSORIES[0]
        with self.assertRaises(Exception):
            item.name = "другое"                              # type: ignore[misc]


class RegistryTest(unittest.TestCase):
    def test_with_defaults_counts_and_progress(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            registry = CollectionRegistry.with_defaults(
                path=Path(folder) / COLLECTION_NAME
            )
        self.assertEqual(len(registry.accessories), len(DEFAULT_ACCESSORIES))
        self.assertEqual(len(registry.scenes), len(DEFAULT_SCENES))
        self.assertAlmostEqual(registry.progress, 0.0)

    def test_save_and_load_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / COLLECTION_NAME
            registry = CollectionRegistry.with_defaults(path=path)
            registry.accessories.unlock("scarf_moon")
            registry.scenes.unlock("scene_dawn")
            registry.save()
            self.assertTrue(path.is_file())
            restored = CollectionRegistry.with_defaults(path=path)
        self.assertTrue(restored.accessories.is_unlocked("scarf_moon"))
        self.assertTrue(restored.scenes.is_unlocked("scene_dawn"))
        self.assertGreater(restored.progress, 0.0)

    def test_broken_file_gives_empty_unlocks(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / COLLECTION_NAME
            path.write_text("{ не json", encoding="utf-8")
            registry = CollectionRegistry.with_defaults(path=path)
        self.assertEqual(registry.accessories.unlocked, set())

    def test_partial_file_is_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / COLLECTION_NAME
            path.write_text(json.dumps({"scenes": {"unlocked": ["scene_dawn"]}}),
                            encoding="utf-8")
            registry = CollectionRegistry.with_defaults(path=path)
        self.assertEqual(registry.scenes.unlocked, {"scene_dawn"})
        self.assertEqual(registry.accessories.unlocked, set())

    def test_collection_path_name(self) -> None:
        self.assertEqual(collection_path().name, COLLECTION_NAME)


if __name__ == "__main__":
    unittest.main(verbosity=2)
