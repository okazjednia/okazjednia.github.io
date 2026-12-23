"""Katalog na stronie: ręcznie wybrane produkty z katalog.yaml z aktualną ceną, bez postów na socialach."""
from __future__ import annotations

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import yaml
from PIL import Image

from .social import pobierz_zdjecie


def wybierz(plik: str | Path, produkty: list, juz_na_stronie: set[str], teraz: datetime) -> list[dict]:
    if not Path(plik).exists():
        return []
    feed = {p.klucz: p for p in produkty}
    wynik = []
    for klucz in yaml.safe_load(Path(plik).read_text(encoding="utf-8")) or []:
        p = feed.get(klucz)
        if p and p.zdjecie and klucz not in juz_na_stronie:
            wynik.append({"nr": 0, "klucz": klucz, "kiedy": teraz.isoformat(), "cena": p.cena, "url": p.url,
                          "tytul": re.split(r"\*{3}", p.tytul)[0].strip(), "tekst": "", "zdjecie": p.zdjecie,
                          "cena_odniesienia": None, "rabat": 0, "sklep": p.sklep, "kategoria": p.kategoria})
    return wynik


def miniatury(wpisy: list, katalog_strony: str | Path) -> dict[str, str]:
    """Zdjęcia sklepów mają do 2500 px, więc na stronę dajemy lekkie kopie 480 px. Zwraca {adres zdjęcia: plik}."""
    folder = Path(katalog_strony) / "mini"
    folder.mkdir(parents=True, exist_ok=True)

    def zrob(url: str) -> tuple[str, str | None]:
        nazwa = hashlib.sha1(url.encode()).hexdigest()[:16] + ".jpg"
        if not (folder / nazwa).exists():
            z = pobierz_zdjecie(url)
            if z is None:
                return url, None  # strona pokaże wtedy zdjęcie prosto ze sklepu
            tlo = Image.new("RGBA", z.size, "white")
            tlo.alpha_composite(z)
            tlo.thumbnail((480, 480), Image.LANCZOS)
            tlo.convert("RGB").save(folder / nazwa, quality=82, optimize=True)
        return url, f"mini/{nazwa}"

    with ThreadPoolExecutor(8) as ex:
        gotowe = {u: n for u, n in ex.map(zrob, {w["zdjecie"] for w in wpisy if w["zdjecie"]}) if n}
    zostaw = {Path(n).name for n in gotowe.values()}
    for f in folder.glob("*.jpg"):
        if f.name not in zostaw:
            f.unlink()
    return gotowe


def filmy(publikacje: list, katalog_strony: str | Path, ile: int = 6) -> list[int]:
    """Numery najnowszych produktów z filmem; przy okazji robi lekką okładkę (story.png waży ok. 0,5 MB)."""
    wynik = []
    for r in publikacje:
        folder = Path(katalog_strony) / "media" / f"nr{r['nr']}"
        if len(wynik) < ile and (folder / "film.mp4").exists() and (folder / "story.png").exists():
            if not (folder / "okladka.jpg").exists():
                z = Image.open(folder / "story.png").convert("RGB")
                z.thumbnail((400, 720), Image.LANCZOS)
                z.save(folder / "okladka.jpg", quality=82, optimize=True)
            wynik.append(r["nr"])
    return wynik
