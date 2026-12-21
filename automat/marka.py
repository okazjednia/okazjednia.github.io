"""Materiały marki do założenia kont: logo, zdjęcie profilowe, okładka fanpage'a.

Uruchom:  python -m automat.marka
Wynik:    folder marka/ (nazwa marki brana z config.yaml -> strona.nazwa)
Po zmianie nazwy marki uruchom ponownie.
"""
from __future__ import annotations

from pathlib import Path

import yaml
from PIL import Image, ImageDraw

from .social import BIALY, CZARNY, CZERWONY, SZARY, font, rysuj_logo
from .strona import LOGO

KREM = (250, 247, 242)


def zdjecie_profilowe(bok: int = 1080) -> Image.Image:
    """Sam znak na czerwonym tle – Instagram, TikTok i Facebook przycinają go do koła."""
    img = Image.new("RGB", (bok, bok), CZERWONY)
    d = ImageDraw.Draw(img)
    znak = int(bok * 0.85)
    rysuj_logo(d, (bok - znak) // 2, (bok - znak) // 2, znak)
    return img


def okladka(nazwa: str, haslo: str) -> Image.Image:
    """Okładka fanpage'a 1640x624. Treść w środku, bo telefon przycina boki."""
    W, H = 1640, 624
    img = Image.new("RGB", (W, H), KREM)
    d = ImageDraw.Draw(img)
    # dekoracyjne „metki” z rabatami po bokach
    for x, y, t in ((70, 90, "−23%"), (1390, 450, "−31%"), (120, 430, "−18%"), (1400, 110, "−27%")):
        d.rounded_rectangle((x, y, x + 180, y + 80), 18, fill=CZERWONY)
        d.text((x + 90, y + 40), t, font=font(46), fill=BIALY, anchor="mm")
    fn = font(96)
    szer = d.textlength(nazwa, font=fn)
    x0 = int((W - szer - 130) / 2)
    rysuj_logo(d, x0, 200, 104)
    d.text((x0 + 130, 252), nazwa, font=fn, fill=CZARNY, anchor="lm")
    d.text((W / 2, 380), haslo, font=font(40, gruby=False), fill=SZARY, anchor="mm")
    return img


def generuj(cfg: dict, katalog: str | Path = "marka") -> Path:
    s = cfg.get("strona", {})
    nazwa = s.get("nazwa", "Okazje Dnia")
    katalog = Path(katalog)
    katalog.mkdir(parents=True, exist_ok=True)
    (katalog / "logo.svg").write_text(LOGO.replace('aria-hidden="true"', 'xmlns="http://www.w3.org/2000/svg"'), encoding="utf-8")
    zdjecie_profilowe().save(katalog / "zdjecie_profilowe.png", optimize=True)
    okladka(nazwa, "Obniżki cen sprawdzane co kilka godzin").save(
        katalog / "okladka_facebook.png", optimize=True)
    return katalog


if __name__ == "__main__":
    cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    print(f"Materiały marki w: {generuj(cfg)}/")
