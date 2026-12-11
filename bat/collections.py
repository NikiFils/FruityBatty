# -*- coding: utf-8 -*-
"""Каркас коллекций: аксессуары и сцены для будущих обновлений.

Пока это только модель данных — ни окна, ни картинок, ни влияния на поведение.
Смысл файла в том, чтобы следующая задача (аксессуары «шляпа/шарф», сцены
«ночь/рассвет») не придумывала структуру заново, а просто взяла готовые классы:

* `CollectionItem` — предмет вообще (id, имя, редкость, цена, файл спрайта);
* `Accessory` — предмет, который вешается на мышь (слот: шапка, шарф, очки);
* `Scene` — фон/подсветка стола;
* `Collection` — набор предметов одного вида + какие из них открыты;
* `CollectionRegistry` — обе коллекции вместе, сохранение в
  `%LOCALAPPDATA%\\BatWidget\\collection.json`.

Прогресс (`Collection.progress`) уже готов для прогресс-бара в окне настроек —
как у шкалы дружбы из `bat\\mood.py`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from bat.log import default_log_path, get_logger

log = get_logger()

COLLECTION_NAME = "collection.json"


class Rarity(str, Enum):
    """Редкость предмета — от неё потом зависят цены и подсветка в магазине."""

    COMMON = "common"
    RARE = "rare"
    EPIC = "epic"
    LEGENDARY = "legendary"


RARITY_LABELS: dict[Rarity, str] = {
    Rarity.COMMON: "обычный",
    Rarity.RARE: "редкий",
    Rarity.EPIC: "эпический",
    Rarity.LEGENDARY: "легендарный",
}


@dataclass(frozen=True)
class CollectionItem:
    """Предмет коллекции. `asset` — имя файла в `assets\\custom\\` (пока пусто)."""

    id: str
    name: str
    rarity: Rarity = Rarity.COMMON
    description: str = ""
    price: int = 0
    asset: str | None = None

    @property
    def rarity_label(self) -> str:
        return RARITY_LABELS.get(self.rarity, str(self.rarity))


@dataclass(frozen=True)
class Accessory(CollectionItem):
    """Аксессуар: то, что можно «надеть» на мышь."""

    slot: str = "hat"          # hat / scarf / glasses / wings


@dataclass(frozen=True)
class Scene(CollectionItem):
    """Сцена: подсветка и фон рабочего стола вокруг мыши."""

    tint: str = "#00000000"    # цвет подсветки, RGBA
    background: str | None = None   # имя фонового PNG в `assets\\custom\\`



class Collection:
    """Набор предметов одного вида и список открытых."""

    def __init__(self, kind: str, items: list[CollectionItem] | None = None,
                 unlocked: set[str] | None = None) -> None:
        self.kind = kind
        self._items: dict[str, CollectionItem] = {
            item.id: item for item in (items or [])
        }
        self.unlocked: set[str] = set(unlocked or ())

    # -- предметы -----------------------------------------------------------
    def add(self, item: CollectionItem) -> CollectionItem:
        self._items[item.id] = item
        return item

    def get(self, item_id: str) -> CollectionItem:
        try:
            return self._items[item_id]
        except KeyError:
            raise KeyError(
                f"нет предмета «{item_id}» в «{self.kind}», есть: {sorted(self._items)}"
            ) from None

    def __contains__(self, item_id: object) -> bool:
        return item_id in self._items

    def __len__(self) -> int:
        return len(self._items)

    @property
    def ids(self) -> list[str]:
        return sorted(self._items)

    @property
    def items(self) -> list[CollectionItem]:
        return [self._items[key] for key in self.ids]

    # -- открытие -----------------------------------------------------------
    def unlock(self, item_id: str) -> bool:
        """Открывает предмет; False — если такого нет или он уже открыт."""
        if item_id not in self._items or item_id in self.unlocked:
            return False
        self.unlocked.add(item_id)
        log.info("коллекция «%s»: открыт «%s»", self.kind, item_id)
        return True

    def is_unlocked(self, item_id: str) -> bool:
        return item_id in self.unlocked

    @property
    def owned(self) -> list[CollectionItem]:
        return [item for item in self.items if item.id in self.unlocked]

    @property
    def progress(self) -> float:
        """Доля открытых предметов 0..1 — для прогресс-бара."""
        if not self._items:
            return 0.0
        return len(self.unlocked) / len(self._items)

    # -- файл ---------------------------------------------------------------
    def to_dict(self) -> dict:
        return {"unlocked": sorted(self.unlocked)}

    def apply_dict(self, data: dict) -> "Collection":
        """Подтягивает открытые предметы из JSON (неизвестные id пропускаются)."""
        if not isinstance(data, dict):
            return self
        for item_id in data.get("unlocked", []) or []:
            if item_id in self._items:
                self.unlocked.add(str(item_id))
        return self


class CollectionRegistry:
    """Аксессуары + сцены; умеет читать и писать `collection.json`."""

    def __init__(self, accessories: Collection | None = None,
                 scenes: Collection | None = None,
                 path: Path | None = None) -> None:
        self.accessories = accessories or Collection("accessories")
        self.scenes = scenes or Collection("scenes")
        self.path = Path(path) if path else collection_path()

    @property
    def collections(self) -> tuple[Collection, Collection]:
        return self.accessories, self.scenes

    @property
    def progress(self) -> float:
        """Прогресс по всем предметам сразу (0..1)."""
        total = len(self.accessories) + len(self.scenes)
        if total == 0:
            return 0.0
        return (len(self.accessories.unlocked) + len(self.scenes.unlocked)) / total

    def to_dict(self) -> dict:
        return {
            "accessories": self.accessories.to_dict(),
            "scenes": self.scenes.to_dict(),
        }

    def save(self) -> Path:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
            self.path.write_text(payload + "\n", encoding="utf-8")
        except OSError as exc:
            log.warning("коллекции не сохранены (%s): %s", self.path, exc)
        return self.path

    def load(self) -> "CollectionRegistry":
        if not self.path.is_file():
            return self
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            log.warning("коллекции не прочитаны (%s) — пусто", exc)
            return self
        if isinstance(data, dict):
            self.accessories.apply_dict(data.get("accessories", {}))
            self.scenes.apply_dict(data.get("scenes", {}))
        return self

    @classmethod
    def with_defaults(cls, path: Path | None = None) -> "CollectionRegistry":
        """Реестр с заготовками (картинок пока нет — это только каркас)."""
        return cls(
            accessories=Collection("accessories", list(DEFAULT_ACCESSORIES)),
            scenes=Collection("scenes", list(DEFAULT_SCENES)),
            path=path,
        ).load()

    def __repr__(self) -> str:
        return (f"CollectionRegistry(accessories={len(self.accessories)}, "
                f"scenes={len(self.scenes)}, path={self.path})")


def collection_path() -> Path:
    """Файл прогресса лежит рядом с логом: `%LOCALAPPDATA%\\BatWidget`."""
    return default_log_path().parent / COLLECTION_NAME


# --- заготовки будущих наборов (id/имена/цены, без картинок) ---------------
DEFAULT_ACCESSORIES: tuple[Accessory, ...] = (
    Accessory("hat_pumpkin", "Тыква-шляпа", Rarity.RARE, "осенняя шапка", 40, slot="hat"),
    Accessory("scarf_moon", "Лунный шарф", Rarity.COMMON, "тёплый шарф", 10, slot="scarf"),
    Accessory("glasses_star", "Звёздные очки", Rarity.EPIC, "видно в темноте", 90,
              slot="glasses"),
)


DEFAULT_SCENES: tuple[Scene, ...] = (
    Scene("scene_night", "Ночное небо", Rarity.RARE, "тёмно-синяя подсветка", 50,
          tint="#1b1b3a80"),
    Scene("scene_dawn", "Рассвет", Rarity.COMMON, "тёплый розовый свет", 15,
          tint="#ff9a6b40"),
    Scene("scene_forest", "Лес", Rarity.LEGENDARY, "зелёный сумрак", 150,
          tint="#1f4d2e60"),
)


__all__ = [
    "COLLECTION_NAME", "Rarity", "RARITY_LABELS", "CollectionItem", "Accessory",
    "Scene", "Collection", "CollectionRegistry", "collection_path",
    "DEFAULT_ACCESSORIES", "DEFAULT_SCENES",
]

