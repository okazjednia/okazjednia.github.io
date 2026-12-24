"""Kanał dla Pinteresta (docs/pinterest.xml): Pinterest sam pobiera go raz na dobę i robi piny z linkiem do naszej strony.

Obrazek pina jest bez ceny, bo pin krąży miesiącami, a cena się zmienia. Aktualna jest na podstronie produktu.
"""
from __future__ import annotations

import html
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path

from PIL import Image, ImageDraw

from .social import CZARNY, _zawijaj, font

OD_NR = 4  # wcześniejsze posty mają stary układ grafiki
GORA, DOL = 100, 1330  # część grafiki story z logo, #reklama i zdjęciem, bez ceny i paska „link w bio”


def pin(story: Image.Image, haslo: str, nazwa: str) -> Image.Image:
    """Pin 1080x1620 (2:3): zdjęcie z gotowej grafiki i duży napis pod nim."""
    im = Image.new("RGB", (1080, 1620), story.getpixel((8, 1400)))
    im.paste(story.crop((0, GORA, 1080, DOL)), (0, 0))
    d = ImageDraw.Draw(im)
    rozm = next((x for x in range(92, 59, -4) if len(_zawijaj(d, haslo, font(x), 960, 9)) <= 2), 60)
    linie = _zawijaj(d, haslo, font(rozm), 960, 2)
    y = 1260
    for l in linie:
        d.text((60, y), l, font=font(rozm), fill=CZARNY)
        y += int(rozm * 1.1)
    d.text((60, 1500), _zawijaj(d, nazwa, font(40, False), 960, 1)[0], font=font(40, False), fill=CZARNY)
    d.text((60, 1552), "okazje-dnia.pl", font=font(36), fill=CZARNY)
    return im


def zapisz(publikacje: list, cfg: dict, katalog: str | Path, adresy: dict, wpisy: dict, ile: int = 40) -> int:
    katalog, baza, e = Path(katalog), cfg.get("adres_strony", "").rstrip("/"), html.escape
    pozycje = []
    for r in publikacje:
        w, folder = wpisy.get(r["klucz"]), katalog / "media" / f"nr{r['nr']}"
        if r["nr"] < OD_NR or not w or r["klucz"] not in adresy or not (folder / "story.png").exists() or len(pozycje) >= ile:
            continue
        plik = folder / "pin.jpg"
        if not plik.exists():
            pin(Image.open(folder / "story.png").convert("RGB"), w["haslo"], w["nazwa"]).save(plik, quality=88, optimize=True)
        url, foto = f"{baza}/{adresy[r['klucz']]}", f"{baza}/media/nr{r['nr']}/pin.jpg"
        opis = f"{w['nazwa']}. {'. '.join(w['fakty'])}. Aktualna cena i historia ceny są na okazje-dnia.pl. Reklama, link afiliacyjny."
        data = datetime.fromisoformat(r["kiedy"]).replace(tzinfo=timezone.utc)
        pozycje.append(
            f"<item><title>{e(w['haslo'])}{'' if w['haslo'][-1] in '?!' else ':'} {e(w['nazwa'])}</title><link>{e(url)}</link><guid isPermaLink=\"false\">okazjednia-nr{r['nr']}</guid>"
            f"<pubDate>{format_datetime(data)}</pubDate><description>{e(opis)}</description>"
            f'<enclosure url="{e(foto)}" type="image/jpeg" length="{plik.stat().st_size}"/><media:content url="{e(foto)}" medium="image" type="image/jpeg"/></item>')
    (katalog / "pinterest.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>'
        f"<title>{e(cfg.get('nazwa', 'Okazje Dnia'))}</title><link>{e(baza)}/</link><description>Rzeczy do domu z cenami ze sklepów.</description>"
        f"<language>pl</language>{''.join(pozycje)}</channel></rss>\n", encoding="utf-8")
    return len(pozycje)
