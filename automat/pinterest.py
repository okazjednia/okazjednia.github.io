"""Kanał dla Pinteresta (docs/pinterest.xml): Pinterest sam pobiera go raz na dobę i robi piny z linkiem do naszej strony.

Obrazek pina jest bez ceny, bo pin krąży miesiącami, a cena się zmienia. Aktualna jest na podstronie produktu.
"""
from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path

from PIL import Image, ImageDraw

from .social import CZARNY, _wklej_zdjecie, _zawijaj, font, pobierz_zdjecie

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


def pin_listy(zdjecia: list, nazwa: str) -> Image.Image:
    """Pin zestawienia: cztery zdjęcia i nazwa listy."""
    im = Image.new("RGB", (1080, 1620), (249, 205, 128))
    d = ImageDraw.Draw(im)
    d.text((1020, 50), "#reklama", font=font(34, False), fill=CZARNY, anchor="rm")
    for i, z in enumerate(zdjecia[:4]):
        x, y = 40 + i % 2 * 510, 100 + i // 2 * 550
        d.rounded_rectangle((x, y, x + 490, y + 530), 28, fill="white")
        _wklej_zdjecie(im, z, (x + 25, y + 25, 440, 480), nazwa)
    rozm = next((r for r in range(92, 59, -4) if len(_zawijaj(d, nazwa, font(r), 960, 9)) <= 2), 60)
    y = 1240
    for l in _zawijaj(d, nazwa, font(rozm), 960, 2):
        d.text((60, y), l, font=font(rozm), fill=CZARNY)
        y += int(rozm * 1.1)
    d.text((60, 1490), "Porównanie cen i jak wybrać", font=font(40, False), fill=CZARNY)
    d.text((60, 1545), "okazje-dnia.pl", font=font(36), fill=CZARNY)
    return im


def _piny_list(tematy: list, baza: str, katalog: Path, teraz: datetime) -> list[str]:
    """Jeden nowy pin zestawienia dziennie, żeby Pinterest nie dostał wszystkich naraz."""
    folder = katalog / "lista" / "piny"
    folder.mkdir(parents=True, exist_ok=True)
    spis = folder / "piny.json"
    daty = json.loads(spis.read_text(encoding="utf-8")) if spis.exists() else {}
    dzis = teraz.strftime("%Y-%m-%d")
    for t in tematy:
        if any(x.startswith(dzis) for x in daty.values()):
            break
        if t["adres"] in daty:
            continue
        zdjecia = [z for z in (pobierz_zdjecie(w["p"].zdjecie) for w in t["pozycje"][:8]) if z][:4]
        if len(zdjecia) == 4:
            pin_listy(zdjecia, t["nazwa"]).save(folder / f"{Path(t['adres']).stem}.jpg", quality=88, optimize=True)
            daty[t["adres"]] = teraz.replace(tzinfo=None).isoformat(timespec="seconds")
    spis.write_text(json.dumps(daty, indent=1), encoding="utf-8")
    return [_pozycja(t["nazwa"] + ": ceny i jak wybrać", f"{baza}/{t['adres']}", f"lista-{Path(t['adres']).stem}", daty[t["adres"]],
                     f"{t['opis']} Aktualne ceny są na okazje-dnia.pl. Reklama, linki afiliacyjne.",
                     f"{baza}/lista/piny/{plik.name}", plik)
            for t in tematy if t["adres"] in daty and (plik := folder / f"{Path(t['adres']).stem}.jpg").exists()]


def _pozycja(tytul: str, url: str, guid: str, kiedy: str, opis: str, foto: str, plik: Path) -> str:
    e, data = html.escape, datetime.fromisoformat(kiedy).replace(tzinfo=timezone.utc)
    return (f"<item><title>{e(tytul)}</title><link>{e(url)}</link><guid isPermaLink=\"false\">okazjednia-{e(guid)}</guid>"
            f"<pubDate>{format_datetime(data)}</pubDate><description>{e(opis)}</description>"
            f'<enclosure url="{e(foto)}" type="image/jpeg" length="{plik.stat().st_size}"/><media:content url="{e(foto)}" medium="image" type="image/jpeg"/></item>')


def zapisz(publikacje: list, cfg: dict, katalog: str | Path, adresy: dict, wpisy: dict, ile: int = 40, tematy: list = (), teraz: datetime | None = None) -> int:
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
        tytul = f"{w['haslo']}{'' if w['haslo'][-1] in '?!' else ':'} {w['nazwa']}"
        pozycje.append(_pozycja(tytul, url, f"nr{r['nr']}", r["kiedy"], opis, foto, plik))
    if tematy:
        pozycje += _piny_list(tematy, baza, katalog, teraz or datetime.now(timezone.utc))
    (katalog / "pinterest.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>'
        f"<title>{e(cfg.get('nazwa', 'Okazje Dnia'))}</title><link>{e(baza)}/</link><description>Rzeczy do domu z cenami ze sklepów.</description>"
        f"<language>pl</language>{''.join(pozycje)}</channel></rss>\n", encoding="utf-8")
    return len(pozycje)
