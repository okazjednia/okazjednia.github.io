"""Szybkie filmy (1080x1920, 11 s): cięcie co sekundę w rytm muzyki, duże napisy słowo po słowie, na końcu cena.

Zdjęcia są ze sklepu i tylko je kadrujemy, kolorów nie zmieniamy. Podkłady z automat/rytm są własne
(narzedzia/rytm.py): 120 uderzeń na minutę, scena trwa 2 s, więc cięcia wypadają na uderzeniach.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from .film import DOMYSLNE, FPS, KOLORY, Ujecie, _kadr, _maska, _przygotuj, _znak, packshot
from .social import _zawijaj, font

RYTM = Path(__file__).parent / "rytm"
SCENA, KONIEC = 60, 90  # klatek
KARTA = (48, 250, 1032, 1234)
PELNE = (0, 0, 1080, 1920)
SRODEK = 1390  # środek napisu; niżej zasłaniają go przyciski aplikacji
ZOLTY = (255, 221, 51)

Kadr = tuple[Image.Image, tuple[float, float, float]]  # zdjęcie oraz środek x, y i szerokość (ułamki zdjęcia)


def _uklad(tekst: str) -> tuple[int, list[tuple[str, float, int]]]:
    """Rozmiar pisma i słowa z położeniem: najwyżej dwie wyśrodkowane linie."""
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    for r in range(104, 55, -4):
        f = font(r)
        linie = _zawijaj(d, tekst, f, 940, 9)
        if len(linie) == 2 and re.search(r" \w$", linie[0]):  # „i”, „z”, „w” nie zostaje na końcu linii
            linie = [linie[0][:-2], linie[0][-1] + " " + linie[1]]
        if len(linie) <= 2 and all(d.textlength(l, font=f) <= 960 for l in linie):
            break
    else:
        linie = _zawijaj(d, tekst, f, 940, 2)
    slowa = []
    for i, l in enumerate(linie):
        x = 540 - d.textlength(l, font=f) / 2
        y = SRODEK + round((i - (len(linie) - 1) / 2) * r * 1.15)
        for s in l.split():
            slowa.append((s, x, y))
            x += d.textlength(s + " ", font=f)
    return r, slowa


def _napis(klatka: Image.Image, uklad, i: int, od_razu: bool) -> None:
    d = ImageDraw.Draw(klatka)
    r, slowa = uklad
    for n, (s, x, y) in enumerate(slowa):
        wiek = 99 if od_razu else i - n * 4
        if wiek >= 0:
            d.text((x, y + max(0, 3 - wiek) * 9), s, font=font(r), fill=ZOLTY if re.search(r"\d", s) else "white",
                   anchor="lm", stroke_width=9, stroke_fill=(20, 20, 20))


def _ujecie(zdj: Image.Image, kadr, karta: bool, blizej: bool, kolor):
    """Zwraca funkcję i -> klatka: szybkie wejście w pierwszych klatkach, potem spokojny ruch."""
    if packshot(zdj):
        img, m, _ = _przygotuj(Ujecie(zdj, kadr, kadr, 1, None))
    else:
        img, m = zdj, 0
    pole = KARTA if karta else PELNE
    maska = _maska(pole)
    x, y, sz = kadr

    def rysuj(i: int, n: int) -> Image.Image:
        start, t = max(0, 1 - i / 7) ** 3, i / max(1, n - 1)
        skala = (1 + .16 * start - .07 * t) if blizej else (.93 - .12 * start + .07 * t)
        k = Image.new("RGB", (1080, 1920), kolor)
        k.paste(_kadr(img, *zdj.size, m, (x, y, sz * skala), pole), pole[:2], maska)
        return k
    return rysuj


def zmontuj_szybki(sceny: list[tuple[str, list[Kadr]]], koniec: Ujecie, wyjscie: Path, marka: str = "Okazje Dnia",
                   nr: int = 0, dzial: str = "") -> Image.Image | None:
    """`sceny`: napis i dwa kadry; `koniec`: cały produkt z ceną. Zwraca ostatnią klatkę (do relacji)."""
    kolory = KOLORY.get(dzial, DOMYSLNE)
    proces = None
    podklady = sorted(RYTM.glob("*.m4a"))
    audio = (["-i", str(podklady[nr % len(podklady)])] if podklady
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
        for s, (tekst, kadry) in enumerate(sceny if proces else []):
            uklad, ile = _uklad(tekst), SCENA // len(kadry)
            for q, (zdj, kadr) in enumerate(kadry):
                karta = packshot(zdj) and q == 0
                if q and not karta:  # drugie cięcie musi być wyraźnie bliżej niż pierwsze
                    widac = min(kadry[0][1][2], 1 if packshot(zdj) else zdj.height / zdj.width * 9 / 16)
                    kadr = (*kadr[:2], min(kadr[2], widac * .74))
                rysuj = _ujecie(zdj, kadr, karta, (s + q) % 2 == 0, kolory[s % 2])
                for i in range(ile):
                    klatka = rysuj(i, ile)
                    _napis(klatka, uklad, q * ile + i, s == 0)  # pierwsza klatka bywa okładką, więc od razu cały napis
                    _znak(klatka, marka)
                    proces.stdin.write(klatka.tobytes())
        img, m, pole = _przygotuj(koniec)
        maska = _maska(pole)
        for i in range(KONIEC) if proces else [KONIEC - 1]:
            klatka = Image.new("RGB", (1080, 1920), kolory[0])
            x, y, sz = koniec.od
            sz *= 1 + .3 * max(0, 1 - i / 7) ** 3 - .05 * i / (KONIEC - 1)
            klatka.paste(_kadr(img, *koniec.zdj.size, m, (x, y, sz), pole), pole[:2], maska)
            koniec.podpis(ImageDraw.Draw(klatka))
            _znak(klatka, marka)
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
