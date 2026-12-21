"""Posty „polecane”: ręcznie zatwierdzone produkty bez obniżki, pokazywane z aktualną ceną ze sklepu.

Lista jest w polecane.yaml. Automat bierze najwyżej jeden na przebieg, gdy minie godzina „od” (czas polski),
i tylko jeśli produkt jest w feedzie. Nigdzie nie piszemy, że cena spadła.
"""
from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from PIL import Image, ImageDraw

from .deals import Okazja
from .social import (BIALY, CZARNY, CZERWONY, KREM, SZARY, _tag, _wklej_zdjecie, _zawijaj, font,
                     pobierz_zdjecie, rysuj_logo)
from .writer import OZNACZENIE, zl

PL = ZoneInfo("Europe/Warsaw")
JASNY = (200, 196, 192)


def wybierz(plik: str | Path, baza, produkty: list, teraz: datetime) -> list[tuple[Okazja, dict]]:
    """Pierwszy zaległy, jeszcze niepublikowany wpis (0 albo 1 element). `teraz` jest w UTC, jak na GitHubie."""
    if not Path(plik).exists():
        return []
    lokalnie = teraz.replace(tzinfo=timezone.utc).astimezone(PL).replace(tzinfo=None)
    feed = {p.klucz: p for p in produkty}
    for w in yaml.safe_load(Path(plik).read_text(encoding="utf-8")) or []:
        klucz = f"{w['sklep']}:{w['id']}"
        if datetime.fromisoformat(str(w["od"])) > lokalnie or baza.ostatnia_publikacja(klucz):
            continue
        if klucz not in feed:
            print(f"! polecane: {klucz} nie ma teraz w feedzie, pomijam")
            continue
        p = feed[klucz]
        return [(Okazja(p, p.cena, None, 0, "polecane"), w)]
    return []


def tekst(o: Okazja, w: dict) -> str:
    fakty = ", ".join(f[0].lower() + f[1:] for f in w["fakty"])
    return (f"{w['haslo']}. {w['nazwa']}: {fakty}. Kosztuje {zl(o.produkt.cena)} w sklepie {o.produkt.sklep}."
            f"\n\nDo sklepu: {o.produkt.url}\n{OZNACZENIE}")


def opis(o: Okazja, w: dict, nr: int) -> str:
    tresc = tekst(o, w).rsplit("\n\n", 1)[0]
    tagi = " ".join(f"#{_tag(t)}" for t in ["okazjednia", *w.get("tagi", []), "reklama", "linkafiliacyjny"])
    return (f"[REKLAMA] {tresc}\n\nLink w bio, produkt nr {nr}.\n"
            f"Cena z dnia publikacji. Aktualną sprawdzisz w sklepie.\n\n{tagi}")


# ---------- grafiki ----------

def _glowa(d, y: int) -> None:
    rysuj_logo(d, 60, y, 64)
    d.text((144, y + 32), "Okazje Dnia", font=font(46), fill=CZARNY, anchor="lm")
    d.text((1020, y + 32), "#reklama", font=font(34, False), fill=SZARY, anchor="rm")


def _linie(d, t: str, y: int, r: int, gruby=True, kolor=CZARNY, maks=3) -> int:
    f = font(r, gruby)
    for l in _zawijaj(d, t, f, 960, maks):
        d.text((60, y), l, font=f, fill=kolor)
        y += int(r * 1.14)
    return y


def _fakty(d, fakty: list[str], y: int, r: int, odstep: int) -> None:
    for x in fakty:
        d.ellipse((60, y + r * .38, 60 + r * .42, y + r * .8), fill=CZERWONY)
        d.text((60 + r, y), x, font=font(r, False), fill=CZARNY)
        y += odstep


def post(o: Okazja, w: dict, nr: int, zdj) -> Image.Image:
    im = Image.new("RGB", (1080, 1350), KREM)
    d = ImageDraw.Draw(im)
    _glowa(d, 44)
    y = _linie(d, w["haslo"], 140, 76) + 20
    _wklej_zdjecie(im, zdj, (60, y, 960, 800 - y), w["nazwa"])
    _linie(d, w["nazwa"], 820, 38, False, SZARY, 1)
    _fakty(d, w["fakty"], 886, 42, 60)
    d.text((60, 1072), zl(o.produkt.cena), font=font(92), fill=CZERWONY)
    d.rectangle((0, 1200, 1080, 1350), fill=CZARNY)
    d.text((540, 1255), f"Link w bio  →  produkt nr {nr}", font=font(52), fill=BIALY, anchor="mm")
    d.text((540, 1312), "link afiliacyjny, cena z dnia publikacji", font=font(28, False), fill=JASNY, anchor="mm")
    return im


def scena(o: Okazja, w: dict, nr: int, zdj, ktora: int) -> Image.Image:
    im = Image.new("RGB", (1080, 1920), KREM)
    d = ImageDraw.Draw(im)
    _glowa(d, 150)
    if ktora == 0:
        y = _linie(d, w["haslo"], 270, 108) + 30
        _wklej_zdjecie(im, zdj, (60, y, 960, 1520 - y), w["nazwa"])
        return im
    _wklej_zdjecie(im, zdj, (60, 270, 960, 640), w["nazwa"])
    if ktora == 1:
        _linie(d, w["nazwa"], 945, 48, False, SZARY, 2)
        _fakty(d, w["fakty"], 1100, 62, 108)
    else:
        d.text((540, 1050), zl(o.produkt.cena), font=font(150), fill=CZERWONY, anchor="mm")
        d.text((540, 1165), f"w sklepie {o.produkt.sklep}", font=font(46, False), fill=SZARY, anchor="mm")
        d.rounded_rectangle((60, 1260, 1020, 1420), 30, fill=CZARNY)
        d.text((540, 1340), f"Link w bio, produkt nr {nr}", font=font(56), fill=BIALY, anchor="mm")
        d.text((540, 1470), "link afiliacyjny, cena z dnia publikacji", font=font(32, False), fill=SZARY, anchor="mm")
    return im


def film(sceny: list[Path], wyjscie: Path) -> bool:
    """Ok. 9 s: hasło z produktem, trzy fakty, cena z numerem. Bez muzyki (cicha ścieżka)."""
    if not shutil.which("ffmpeg"):
        print("  ! brak ffmpeg – pomijam film")
        return False
    filtr = "".join(
        f"[{i}]scale=1188:2112,zoompan=z='1+0.0003*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d=1:s=1080x1920:fps=30,setsar=1[v{i}];" for i in range(3))
    filtr += ("[v0][v1]xfade=transition=slideleft:duration=0.4:offset=2.4[x];"
              "[x][v2]xfade=transition=slideleft:duration=0.4:offset=6.0,format=yuv420p[v]")
    we = []
    for plik, t in zip(sceny, ("2.8", "4.0", "3.4")):
        we += ["-framerate", "30", "-loop", "1", "-t", t, "-i", str(plik)]
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *we, "-f", "lavfi", "-t", "9.4", "-i", "anullsrc=r=44100:cl=stereo",
           "-filter_complex", filtr, "-map", "[v]", "-map", "3:a", "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "22", "-r", "30", "-c:a", "aac", "-b:a", "96k", "-shortest", "-movflags", "+faststart", str(wyjscie)]
    try:
        subprocess.run(cmd, check=True, timeout=300)
        return True
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        print(f"  ! film nie powstał: {e}")
        return False


def przygotuj(o: Okazja, w: dict, nr: int, katalog: str | Path) -> Path:
    folder = Path(katalog) / "media" / f"nr{nr}"
    folder.mkdir(parents=True, exist_ok=True)
    zdj = pobierz_zdjecie(o.produkt.zdjecie)
    if zdj is None:
        raise RuntimeError(f"brak zdjęcia produktu {o.produkt.klucz}")
    post(o, w, nr, zdj).save(folder / "post.png", optimize=True)
    pliki = [folder / f"scena{i}.png" for i in range(3)]
    for i, f in enumerate(pliki):
        scena(o, w, nr, zdj, i).save(f)
    film(pliki, folder / "film.mp4")
    pliki[2].replace(folder / "story.png")
    for f in pliki[:2]:
        f.unlink()
    (folder / "opis.txt").write_text(opis(o, w, nr), encoding="utf-8")
    return folder
