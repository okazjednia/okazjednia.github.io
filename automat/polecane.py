"""Posty „polecane”: ręcznie zatwierdzone produkty bez obniżki, pokazywane z aktualną ceną ze sklepu.

Lista jest w polecane.yaml. Automat bierze najwyżej jeden na przebieg, gdy minie godzina „od” (czas polski),
i tylko jeśli produkt jest w feedzie. Nigdzie nie piszemy, że cena spadła.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from PIL import Image, ImageDraw

from .deals import Okazja
from .film import DOMYSLNE, KOLORY, Ujecie, calosc, na_bialym
from .film_szybki import zmontuj_szybki
from .social import (BIALY, CZARNY, LINIA, LINIA_LINKU, SZARY, _tag, adres_sklepu, _wklej_zdjecie, _zawijaj, font, rysuj_logo,
                     pasek_linku, pobierz_zdjecie, podpis_ceny, rysuj_cene)
from .strona import _kategoria
from .writer import OZNACZENIE, zl

PL = ZoneInfo("Europe/Warsaw")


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


GODZINY = (6, 14)  # czas polski: od której wolno przygotować pierwszy i drugi post dnia


def z_listy(plik: str | Path, baza, produkty: list, rank: dict, teraz: datetime, dziennie: int = 2) -> list[tuple[Okazja, dict]]:
    """Następny post z posty.yaml (0 albo 1 element). Rano według listy, po południu z działu z najlepszymi
    wynikami. Nie bierze działu, który był w poprzednim poście, chyba że nic innego nie zostało."""
    if not Path(plik).exists():
        return []
    dane = yaml.safe_load(Path(plik).read_text(encoding="utf-8")) or {}
    lokalnie = teraz.replace(tzinfo=timezone.utc).astimezone(PL)
    if lokalnie.date().isoformat() < str(dane.get("start", "")):
        return []
    polnoc = lokalnie.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).replace(tzinfo=None)
    if len(baza.tytuly_od(polnoc)) >= min(dziennie, sum(lokalnie.hour >= g for g in GODZINY)):
        return []
    feed = {p.klucz: p for p in produkty}
    wolne = [(feed[k], w) for w in dane.get("posty") or []
             if (k := f"{w['sklep']}:{w['id']}") in feed and not baza.ostatnia_publikacja(k)]
    if len(wolne) < 6:
        print(f"! posty.yaml: zostało {len(wolne)} postów, trzeba dopisać nowe")
    ostatni = next((_kategoria(r["kategoria"]) for r in baza.ostatnie_publikacje(1)), None)
    wolne = [x for x in wolne if _kategoria(x[0].kategoria) != ostatni] or wolne
    if not wolne:
        return []
    if lokalnie.hour >= GODZINY[1]:
        kat = rank.get("kategorie", {})
        wolne.sort(key=lambda x: -kat.get(_kategoria(x[0].kategoria), {}).get("mnoznik", 1.0))
    p, w = wolne[0]
    return [(Okazja(p, p.cena, None, 0, "polecane"), w)]


def tekst(o: Okazja, w: dict) -> str:
    fakty = ", ".join(f[0].lower() + f[1:] for f in w["fakty"])
    return (f"{w['haslo']}{'' if w['haslo'][-1] in '?!' else '.'} {w['nazwa']}: {fakty}. Kosztuje {zl(o.produkt.cena)} w sklepie {o.produkt.sklep}."
            f"\n\nDo sklepu: {o.produkt.url}\n{OZNACZENIE}")


def _rodzaj(nazwa: str, marka: str) -> str:
    """Początek nazwy do marki, np. „Robot sprzątający Roomba 115” → „Robot sprzątający”."""
    slowa = []
    for s in nazwa.split():
        if s.lower() == (marka or "").lower() or (slowa and s[:1].isupper()) or s[:1].isdigit():
            break
        slowa.append(s)
    return " ".join(slowa[:3])


def opis(o: Okazja, w: dict, nr: int) -> str:
    # nazwa na początku i w hashtagu, bo Instagram i TikTok szukają po słowach z podpisu
    haslo = w["haslo"] + ("" if w["haslo"][-1] in "?!" else ".")
    tresc = (f"{w['nazwa']}\n{haslo}\n\n" + "\n".join(f"• {f}" for f in w["fakty"])
             + f"\n\nKosztuje {zl(o.produkt.cena)} w sklepie {o.produkt.sklep}.")
    tagi = " ".join(dict.fromkeys(f"#{t}" for t in map(_tag, [_rodzaj(w["nazwa"], o.produkt.marka), *w.get("tagi", []), o.produkt.marka or "",
                                                              "okazjednia", "reklama", "linkafiliacyjny"]) if t))
    return (f"[REKLAMA] {tresc}\n\n{LINIA_LINKU}{nr}.\n"
            f"Cena z dnia publikacji. Aktualną sprawdzisz w sklepie.\n\n{tagi}")


# ---------- grafiki ----------

def _linie(d, t: str, y: int, r: int, gruby=True, kolor=CZARNY, maks=3) -> int:
    f = font(r, gruby)
    for l in _zawijaj(d, t, f, 960, maks):
        d.text((60, y), l, font=f, fill=kolor)
        y += int(r * 1.14)
    return y


def _fakty(d, fakty: list[str], y: int, r: int, odstep: int) -> None:
    for x in fakty:
        d.line((60, y, 1020, y), fill=LINIA, width=3)
        d.text((60, y + odstep / 2), x, font=font(r, False), fill=CZARNY, anchor="lm")
        y += odstep


def post(o: Okazja, w: dict, nr: int, zdj) -> Image.Image:
    im = Image.new("RGB", (1080, 1350), KOLORY.get(_kategoria(o.produkt.kategoria), DOMYSLNE)[0])
    d = ImageDraw.Draw(im)
    rysuj_logo(d, 60, 36, 60)
    d.text((138, 66), "Okazje Dnia", font=font(44), fill=CZARNY, anchor="lm")
    d.text((1020, 66), "#reklama", font=font(34, False), fill=CZARNY, anchor="rm")
    d.rounded_rectangle((28, 128, 1052, 1186), 32, fill=BIALY)
    y = _linie(d, w["haslo"], 164, 72) + 10
    _wklej_zdjecie(im, zdj, (60, y, 960, 790 - y), w["nazwa"])
    _linie(d, w["nazwa"], 800, 38, False, SZARY, 1)
    _fakty(d, w["fakty"], 864, 40, 62)
    d.line((60, 1050, 1020, 1050), fill=LINIA, width=3)
    rysuj_cene(d, 60, 1074, o.produkt.cena, 108, False)
    d.text((1020, 1172), f"w sklepie {adres_sklepu(o.produkt.sklep)}", font=font(36, False), fill=SZARY, anchor="rs")
    pasek_linku(d, 1200, 1350, nr)
    return im


def film(o: Okazja, w: dict, nr: int, zdj, wyjscie: Path) -> Image.Image:
    """Hasło, trzy cechy, cena. `ujecia` z polecane.yaml: 5 kadrów [nr zdjęcia, x, y, szerokość, x2, y2, szerokość2]
    (ułamki zdjęcia, 0 = główne); null oznacza cały produkt. Z kadru są dwa cięcia: szersze i zbliżenie."""
    zdjecia = {0: na_bialym(zdj)}
    sceny = []
    for tekst_, k in zip([w["haslo"], *w["fakty"]], (w.get("ujecia") or [None] * 5)[:4]):
        n, od, do = (k[0], tuple(k[1:4]), tuple(k[4:7])) if k else (0, None, None)
        if n not in zdjecia:
            z = pobierz_zdjecie(o.produkt.wiecej_zdjec[n - 1]) if n <= len(o.produkt.wiecej_zdjec) else None
            zdjecia[n] = na_bialym(z) if z else None
        if not zdjecia[n]:  # sklep usunął zdjęcie: pokazujemy główne
            n, od = 0, None
        if od is None:
            od, do = calosc(zdjecia[n])
            do = (*do[:2], do[2] * .7)
        sceny.append((tekst_, [(zdjecia[n], od), (zdjecia[n], do)]))
    koniec = Ujecie(zdjecia[0], *calosc(zdjecia[0]), 1, podpis_ceny(o.produkt.cena, o.produkt.sklep, nr, False))
    return zmontuj_szybki(sceny, koniec, wyjscie, nr=nr, dzial=_kategoria(o.produkt.kategoria))


def przygotuj(o: Okazja, w: dict, nr: int, katalog: str | Path) -> Path:
    folder = Path(katalog) / "media" / f"nr{nr}"
    folder.mkdir(parents=True, exist_ok=True)
    zdj = pobierz_zdjecie(o.produkt.zdjecie)
    if zdj is None:
        raise RuntimeError(f"brak zdjęcia produktu {o.produkt.klucz}")
    post(o, w, nr, zdj).save(folder / "post.png", optimize=True)
    film(o, w, nr, zdj, folder / "film.mp4").save(folder / "story.png", optimize=True)
    (folder / "opis.txt").write_text(opis(o, w, nr), encoding="utf-8")
    return folder
