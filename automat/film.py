"""Krótkie filmy (1080x1920) ze zdjęć sklepu: twarde cięcia, powolny ruch kamery, jedna informacja na ujęcie.

Zdjęć nie generujemy ani nie zmieniamy, tylko kadrujemy. Podkład to własne melodie z automat/muzyka
(narzedzia/muzyka.py), więc nikt nie ma do nich praw. Takt = 64 klatki i na taktach są cięcia.
Klatki liczy Pillow, a ffmpeg tylko je koduje, dzięki temu ruch jest płynny co do ułamka piksela.
"""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw

from .social import BIALY, CZARNY, SZARY, _zawijaj, font, naglowek

FPS = 30
TAKT = 64  # klatek
MUZYKA = Path(__file__).parent / "muzyka"
BOK, GORA = 1080, 262  # kwadratowe pole zdjęcia; tekst pod nim, nad strefą zasłanianą przez aplikacje
POD = GORA + BOK


@dataclass
class Ujecie:
    zdj: Image.Image
    od: tuple[float, float, float]  # środek x, y i szerokość kadru jako ułamki zdjęcia
    do: tuple[float, float, float]
    takty: int
    podpis: Callable[[ImageDraw.ImageDraw], None]


def napis(tekst: str, rozmiar: int = 84, nad: str = "") -> Callable[[ImageDraw.ImageDraw], None]:
    """Duży napis pod zdjęciem; `nad` to mała szara linia (nazwa produktu, sklep)."""
    def rysuj(d: ImageDraw.ImageDraw) -> None:
        y = POD + 30
        if nad:
            r = next((r for r in range(36, 27, -1) if d.textlength(nad, font=font(r, False)) <= 960), 28)
            d.text((60, y), _zawijaj(d, nad, font(r, False), 960, 1)[0], font=font(r, False), fill=SZARY)
            y += 50
        f = font(rozmiar)
        for i, l in enumerate(_zawijaj(d, tekst, f, 960, 2)):
            d.text((60, y + i * int(rozmiar * 1.12)), l, font=f, fill=CZARNY)
    return rysuj


def na_bialym(zdj: Image.Image) -> Image.Image:
    tlo = Image.new("RGBA", zdj.size, BIALY + (255,))
    tlo.alpha_composite(zdj.convert("RGBA"))
    return tlo.convert("RGB")


def packshot(zdj: Image.Image) -> bool:
    """Produkt na białym tle (rogi białe), a nie zdjęcie z wnętrza."""
    w, h = zdj.size
    return sum(min(zdj.getpixel(p)) > 235 for p in ((2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3))) >= 3


def calosc(zdj: Image.Image, ruch: float = .09) -> tuple[tuple, tuple]:
    """Domyślny kadr: packshot cały z marginesem, zdjęcie z wnętrza wypełnia kwadrat."""
    w, h = zdj.size
    s = max(1, h / w) * 1.06 if packshot(zdj) else min(1, h / w)
    return (.5, .5, s), (.5, .5, s * (1 - ruch))


def _przygotuj(u: Ujecie) -> tuple[Image.Image, int, int]:
    """Biały margines wokół packshota, żeby kadr mógł wyjść poza zdjęcie."""
    if not packshot(u.zdj):
        return u.zdj, 0, 0
    w, h = u.zdj.size
    m = max(w, h) // 2
    duze = Image.new("RGB", (w + 2 * m, h + 2 * m), BIALY)
    duze.paste(u.zdj, (m, m))
    return duze, m, m


def _kadr(img: Image.Image, w: int, h: int, mx: int, my: int, k: tuple[float, float, float]) -> Image.Image:
    bok = min(k[2] * w, img.width, img.height)
    x = min(max(mx + k[0] * w - bok / 2, 0), img.width - bok)
    y = min(max(my + k[1] * h - bok / 2, 0), img.height - bok)
    return img.resize((BOK, BOK), Image.BICUBIC if bok < BOK else Image.LANCZOS, box=(x, y, x + bok, y + bok))


def zmontuj(ujecia: list[Ujecie], wyjscie: Path, marka: str = "Okazje Dnia", nr: int = 0) -> Image.Image | None:
    """Zapisuje film i zwraca ostatnią klatkę (do relacji). Bez ffmpeg film nie powstaje, klatka tak."""
    proces = None
    podklady = sorted(MUZYKA.glob("*.m4a"))
    audio = (["-i", str(podklady[nr % len(podklady)])] if podklady  # kolejne posty mają różne melodie
             else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"])
    if shutil.which("ffmpeg"):
        proces = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920",
             "-r", str(FPS), "-i", "-", *audio,
             "-map", "0:v", "-map", "1:a", "-vf", "format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "21", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(wyjscie)],
            stdin=subprocess.PIPE)
    else:
        print("  ! brak ffmpeg – pomijam film")
    klatka = None
    try:
        for u in ujecia:
            plansza = Image.new("RGB", (1080, 1920), BIALY)
            d = ImageDraw.Draw(plansza)
            naglowek(d, 150, marka)
            u.podpis(d)
            img, mx, my = _przygotuj(u)
            n = u.takty * TAKT
            for i in range(n) if proces else [n - 1]:
                t = i / max(1, n - 1)
                t = .55 * (1 - (1 - t) ** 5) + .45 * t  # szybki początek ujęcia, potem spokojny ruch
                k = tuple(a + (b - a) * t for a, b in zip(u.od, u.do))
                klatka = plansza.copy()
                klatka.paste(_kadr(img, *u.zdj.size, mx, my, k), (0, GORA))
                if proces:
                    proces.stdin.write(klatka.tobytes())
        if proces:
            proces.stdin.close()
            if proces.wait(timeout=120):
                raise OSError("ffmpeg zwrócił błąd")
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"  ! film nie powstał: {e}")
        proces.kill()
        Path(wyjscie).unlink(missing_ok=True)
    return klatka
