# -*- coding: utf-8 -*-
"""Генератор звуков виджета: WAV-файлы в `assets\\audio\\` (только стандартная библиотека).

Никаких скачанных mp3: всё синтезируется модулями `wave`, `math`, `struct`,
поэтому файлы маленькие, лицензия чистая, а громкость и тембр видны в коде.

Что получается:

    assets\\audio\\squeak.wav   тихий писк в полёте (мягкий «свист» крыльев);
    assets\\audio\\crunch.wav   хруст яблока (шум с быстрым затуханием);
    assets\\audio\\scared.wav   испуганный писк (выше и с дрожью);
    assets\\audio\\chime.wav    колокольчик: поймала яблоко;
    assets\\audio\\music.wav    уютная фоновая мелодия ~12 с (зацикливается).

Запуск:

    py -3.15 tools\\make_sounds.py            # создать/перезаписать все файлы
    py -3.15 tools\\make_sounds.py --only music

Формат: 22 050 Гц, моно, 16 бит — этого хватает для эффектов и экономит место
в `.exe` (музыка ~0.5 МБ вместо нескольких мегабайт стерео 44 100 Гц).
"""

from __future__ import annotations

import argparse
import math
import random
import struct
import wave
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = PROJECT_ROOT / "assets" / "audio"

SAMPLE_RATE = 22_050
MUSIC_SECONDS = 12.0
NOISE_SEED = 2026


# --- запись ----------------------------------------------------------------
def write_wav(path: Path, samples: list[float]) -> Path:
    """Пишет моно 16-бит WAV; значения на входе — от -1.0 до 1.0."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = bytearray()
    for value in samples:
        clipped = max(-1.0, min(1.0, value))
        frames += struct.pack("<h", int(clipped * 32_767))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(bytes(frames))
    return path


def silence(seconds: float) -> list[float]:
    return [0.0] * int(SAMPLE_RATE * seconds)


# --- помощники синтеза -----------------------------------------------------
def tone(freq: float, seconds: float, volume: float = 0.4,
         vibrato: float = 0.0, vibrato_hz: float = 6.0,
         fade: float = 0.02) -> list[float]:
    """Синус с плавным появлением/затуханием и необязательным вибрато."""
    count = int(SAMPLE_RATE * seconds)
    samples: list[float] = []
    fade_samples = max(1, int(SAMPLE_RATE * fade))
    for index in range(count):
        t = index / SAMPLE_RATE
        phase = 2 * math.pi * freq * t
        if vibrato:
            phase += vibrato * math.sin(2 * math.pi * vibrato_hz * t)
        value = math.sin(phase) * volume
        # мягкие края: без них слышны щелчки на стыке с тишиной
        if index < fade_samples:
            value *= index / fade_samples
        left = count - index
        if left < fade_samples:
            value *= left / fade_samples
        samples.append(value)
    return samples


def glide(start_hz: float, end_hz: float, seconds: float, volume: float = 0.35,
          vibrato: float = 0.0) -> list[float]:
    """Писк с «съезжающей» высотой — так звучит живое существо, а не генератор."""
    count = int(SAMPLE_RATE * seconds)
    samples: list[float] = []
    phase = 0.0
    fade_samples = max(1, int(SAMPLE_RATE * 0.03))
    for index in range(count):
        progress = index / max(1, count - 1)
        freq = start_hz + (end_hz - start_hz) * progress
        phase += 2 * math.pi * freq / SAMPLE_RATE
        wobble = 1.0 + vibrato * math.sin(2 * math.pi * 7.0 * index / SAMPLE_RATE)
        value = math.sin(phase) * volume * wobble
        if index < fade_samples:
            value *= index / fade_samples
        left = count - index
        if left < fade_samples:
            value *= left / fade_samples
        samples.append(value)
    return samples


def noise_burst(seconds: float, volume: float = 0.5, decay: float = 40.0,
                lowpass: float = 0.35, rng: random.Random | None = None) -> list[float]:
    """Хруст: белый шум, сглаженный однополюсным фильтром и быстро гаснущий."""
    generator = rng or random.Random(NOISE_SEED)
    count = int(SAMPLE_RATE * seconds)
    samples: list[float] = []
    previous = 0.0
    for index in range(count):
        white = generator.uniform(-1.0, 1.0)
        previous += (white - previous) * lowpass        # простой low-pass
        envelope = math.exp(-decay * index / SAMPLE_RATE)
        samples.append(previous * envelope * volume)
    return samples


def mix(*tracks: list[float]) -> list[float]:
    """Накладывает дорожки друг на друга (длины могут отличаться)."""
    length = max((len(track) for track in tracks), default=0)
    result = [0.0] * length
    for track in tracks:
        for index, value in enumerate(track):
            result[index] += value
    return result


def at(offset_seconds: float, samples: list[float]) -> list[float]:
    """Ставит дорожку со сдвигом от начала."""
    return silence(offset_seconds) + samples


# --- конкретные звуки -----------------------------------------------------
def make_squeak() -> list[float]:
    """Тихий писк в полёте: два коротких «свиста» крыльев."""
    first = glide(3200.0, 2400.0, 0.10, volume=0.16, vibrato=0.25)
    second = glide(2900.0, 2100.0, 0.12, volume=0.13, vibrato=0.30)
    return at(0.0, first) + at(0.13, second)


def make_scared() -> list[float]:
    """Испуг: выше, быстрее, с дрожью."""
    first = glide(4200.0, 3000.0, 0.16, volume=0.22, vibrato=0.6)
    second = glide(3800.0, 2600.0, 0.12, volume=0.18, vibrato=0.7)
    return at(0.0, first) + at(0.18, second)


def make_crunch() -> list[float]:
    """Хруст яблока: три «надкуса» шума."""
    generator = random.Random(NOISE_SEED)
    bites = []
    for index, offset in enumerate((0.0, 0.055, 0.105)):
        bites.append(at(offset, noise_burst(
            0.05, volume=0.45 - index * 0.08, decay=90.0, lowpass=0.55,
            rng=generator,
        )))
    return mix(*bites)


def make_chime() -> list[float]:
    """Колокольчик «поймала яблоко»: два тона с мягким хвостом."""
    base = tone(880.0, 0.45, volume=0.20, fade=0.01)
    fifth = at(0.06, tone(1320.0, 0.40, volume=0.14, fade=0.01))
    return mix(base, fifth)


def make_music() -> list[float]:
    """Уютная фоновая мелодия: арпеджио в ля-миноре с тихим «пэдом».

    Аккорды: Am → F → C → G (по 3 секунды), мелодия — восьмые ноты из тонов
    аккорда. Всё тихо (0.05–0.11), чтобы не мешать работать.
    """
    chords = ((220.00, 261.63, 329.63),      # Am: A3 C4 E4
              (174.61, 220.00, 261.63),      # F : F3 A3 C4
              (261.63, 329.63, 392.00),      # C : C4 E4 G4
              (196.00, 246.94, 293.66))      # G : G3 B3 D4
    chord_seconds = 3.0
    note_seconds = 0.375                          # восьмая при 80 BPM
    tracks: list[list[float]] = []

    for index, chord in enumerate(chords):
        start = index * chord_seconds
        # «пэд»: тихий длинный аккорд
        pad = mix(*(tone(freq / 2.0, chord_seconds, volume=0.05, fade=0.25)
                    for freq in chord))
        tracks.append(at(start, pad))
        # арпеджио: тоны аккорда вверх-вниз
        pattern = (0, 1, 2, 1, 0, 2, 1, 2)
        for step, note in enumerate(pattern):
            freq = chord[note]
            if step % 4 == 2:
                freq *= 2.0                        # изредка на октаву выше
            tracks.append(at(start + step * note_seconds,
                             tone(freq, note_seconds * 0.9, volume=0.11,
                                  fade=0.03)))

    music = mix(*tracks)
    need = int(SAMPLE_RATE * MUSIC_SECONDS)       # ровно цикл, чтобы петля была ровной
    if len(music) < need:
        music += [0.0] * (need - len(music))
    music = music[:need]
    tail = int(SAMPLE_RATE * 0.06)                # гасим самый стык петли
    for index in range(tail):
        music[need - 1 - index] *= index / tail
    return music


SOUNDS = {
    "squeak": make_squeak,
    "crunch": make_crunch,
    "scared": make_scared,
    "chime": make_chime,
    "music": make_music,
}


def build(only: list[str] | None = None, out_dir: Path = AUDIO_DIR) -> list[Path]:
    """Создаёт выбранные (или все) WAV-файлы; возвращает список путей."""
    names = list(SOUNDS) if not only else [name for name in only if name in SOUNDS]
    written: list[Path] = []
    for name in names:
        path = write_wav(out_dir / f"{name}.wav", SOUNDS[name]())
        print(f"{path.name}: {path.stat().st_size:,} байт".replace(",", " "))
        written.append(path)
    unknown = sorted(set(only or ()) - set(SOUNDS))
    if unknown:
        print(f"пропущено (нет такого звука): {', '.join(unknown)}")
    return written


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Синтезирует WAV-звуки виджета в assets/audio (только stdlib).",
    )
    parser.add_argument("--only", nargs="+", metavar="ИМЯ",
                        help=f"какие звуки сделать: {', '.join(SOUNDS)}")
    parser.add_argument("--out", metavar="ПАПКА",
                        help="другая папка вместо assets/audio")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    out_dir = Path(args.out) if args.out else AUDIO_DIR
    written = build(args.only, out_dir)
    print(f"готово: {len(written)} файл(ов) в {out_dir}")
    return 0 if written else 1


if __name__ == "__main__":
    raise SystemExit(main())
