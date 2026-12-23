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

from .social import CZARNY, CZERWONY, _zawijaj, font, rysuj_logo

FPS = 30
TAKT = 64  # klatek
MUZYKA = Path(__file__).parent / "muzyka"
SZER, POD = 1080, 1345  # pole zdjęcia od góry ekranu; tekst pod nim, nad strefą zasłanianą przez aplikacje
KARTA = (48, 240, 1032, 1312)  # biała karta z produktem
SZARY = (60, 56, 50)

# dwa odcienie tła na dział, na zmianę w kolejnych ujęciach
KOLORY = {
    "Kuchnia": ((249, 205, 128), (246, 188, 96)), "Lampy": ((203, 211, 170), (184, 195, 146)),
    "Sprzątanie": ((158, 208, 223), (129, 192, 211)), "Pranie": ((165, 212, 180), (137, 197, 157)),
    "Uroda i zdrowie": ((243, 180, 168), (236, 158, 144)), "Elektronika": ((184, 190, 230), (163, 171, 221)),
}
DOMYSLNE = ((229, 200, 165), (219, 183, 142))


@dataclass
class Ujecie:
    zdj: Image.Image
    od: tuple[float, float, float]  # środek x, y i szerokość kadru jako ułamki zdjęcia
    do: tuple[float, float, float]
    takty: int
    podpis: Callable[[ImageDraw.ImageDraw], None]


def napis(tekst: str, rozmiar: int = 90, nad: str = "") -> Callable[[ImageDraw.ImageDraw], None]:
    """Duży napis pod zdjęciem; `nad` to mała linia (nazwa produktu, sklep)."""
    def rysuj(d: ImageDraw.ImageDraw) -> None:
        y = POD + 28
        if nad:
            r = next((r for r in range(36, 27, -1) if d.textlength(nad, font=font(r, False)) <= 960), 28)
            d.text((60, y), _zawijaj(d, nad, font(r, False), 960, 1)[0], font=font(r, False), fill=SZARY)
            y += 48
        rozm = next((x for x in range(rozmiar, 55, -4) if len(_zawijaj(d, tekst, font(x), 960, 9)) <= 2), 56)
        f = font(rozm)
        for i, l in enumerate(_zawijaj(d, tekst, f, 960, 2)):
            d.text((60, y + i * int(rozm * 1.08)), l, font=f, fill=CZARNY)
    return rysuj


def na_bialym(zdj: Image.Image) -> Image.Image:
    tlo = Image.new("RGBA", zdj.size, "white")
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


def _przygotuj(u: Ujecie) -> tuple[Image.Image, int, tuple[int, int, int, int]]:
    """Zdjęcie, dodany margines i pole na ekranie: produkt z białego tła na białej karcie, zdjęcie z wnętrza na całą szerokość."""
    if not packshot(u.zdj):
        return u.zdj, 0, (0, 0, SZER, POD)
    w, h = u.zdj.size
    m = max(w, h)
    duze = Image.new("RGB", (w + 2 * m, h + 2 * m), "white")
    duze.paste(u.zdj, (m, m))
    return duze, m, KARTA


def _kadr(img: Image.Image, w: int, h: int, m: int, k: tuple[float, float, float], pole: tuple) -> Image.Image:
    sz, wy = pole[2] - pole[0], pole[3] - pole[1]
    bok = min(k[2] * w, img.width, img.height * sz / wy)
    wys = min(bok * wy / sz, img.height)
    x = max(min(m + k[0] * w - bok / 2, img.width - bok), 0)
    y = max(min(m + k[1] * h - wys / 2, img.height - wys), 0)
    return img.resize((sz, wy), Image.BICUBIC if bok < sz else Image.LANCZOS, box=(x, y, x + bok, y + wys))


def _maska(pole: tuple) -> Image.Image:
    """Zaokrąglone rogi karty (rysowane 4x większe, żeby krawędź była gładka)."""
    sz, wy = pole[2] - pole[0], pole[3] - pole[1]
    if pole[0] == 0:
        return Image.new("L", (sz, wy), 255)
    m = Image.new("L", (sz * 4, wy * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, sz * 4 - 1, wy * 4 - 1), 36 * 4, fill=255)
    return m.resize((sz, wy), Image.LANCZOS)


def _znak(klatka: Image.Image, marka: str) -> None:
    """Logo i oznaczenie reklamy na białych etykietach, czytelne na każdym zdjęciu."""
    d = ImageDraw.Draw(klatka)
    f, m = font(38), font(32)
    s = d.textlength(marka, font=f)
    d.rounded_rectangle((48, 140, 48 + 88 + s, 212), 16, fill="white")
    rysuj_logo(d, 60, 152, 48, CZERWONY)
    d.text((122, 176), marka, font=f, fill=CZARNY, anchor="lm")
    s = d.textlength("#reklama", font=m)
    d.rounded_rectangle((1032 - 40 - s, 140, 1032, 212), 16, fill="white")
    d.text((1012, 176), "#reklama", font=m, fill=CZARNY, anchor="rm")


def zmontuj(ujecia: list[Ujecie], wyjscie: Path, marka: str = "Okazje Dnia", nr: int = 0,
            dzial: str = "") -> Image.Image | None:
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
        for nr_u, u in enumerate(ujecia):
            kolor = KOLORY.get(dzial, DOMYSLNE)[nr_u % 2]
            plansza = Image.new("RGB", (SZER, 1920), kolor)
            tekst = Image.new("RGBA", (SZER, 1920), (*kolor, 0))
            u.podpis(ImageDraw.Draw(tekst))
            alfa = tekst.getchannel("A")
            img, m, pole = _przygotuj(u)
            maska = _maska(pole)
            n = u.takty * TAKT
            for i in range(n) if proces else [n - 1]:
                t = i / max(1, n - 1)
                t = .55 * (1 - (1 - t) ** 5) + .45 * t  # szybki początek ujęcia, potem spokojny ruch
                k = tuple(a + (b - a) * t for a, b in zip(u.od, u.do))
                klatka = plansza.copy()
                klatka.paste(_kadr(img, *u.zdj.size, m, k, pole), pole[:2], maska)
                _znak(klatka, marka)
                # napis wjeżdża od dołu; w pierwszym ujęciu stoi od razu, bo ta klatka bywa okładką
                wjazd = 1 if nr_u == 0 else min(1, (i + 1) / 10)
                zostalo = (1 - wjazd) ** 3
                klatka.paste(tekst, (0, round(110 * zostalo)),
                             alfa if wjazd == 1 else alfa.point(lambda a: int(a * wjazd)))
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
