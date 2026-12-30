"""Podstrony produktów (docs/produkt/*.html), mapa strony i robots.txt dla wyszukiwarek.

Na podstronie jest to, czego nie ma w sklepie: nasze zapisy ceny i porównanie sklepów, które mają ten sam model.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import yaml
from PIL import Image, ImageDraw

from . import strona as s
from .writer import zl

e = s.e
STYL = """
.pr{display:grid;grid-template-columns:1fr 1.1fr;gap:32px;padding:28px;margin:0 0 20px}.pr .fot{height:420px}.pr h1{font-size:26px;line-height:1.25;font-weight:600}
.pr .cena{font-size:40px}.pr ul{margin:14px 0 0;padding-left:20px}.pr li{margin:3px 0}.sciezka{font-size:14px;color:var(--szary);padding:12px 0}
.dwa{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:28px}.dwa>section{padding:20px 24px}.dwa h2,.inne h2{font-size:19px;margin-bottom:10px}
.dwa table{border-collapse:collapse;width:100%}.dwa td,.dwa th{text-align:left;padding:10px 8px 10px 0;border-top:1px solid var(--linia);font-weight:400}.dwa tr:first-child>*{border-top:0}.dwa td:last-child{text-align:right}
.dwa p{font-size:15px;color:#3b3d42;margin-top:10px}.dwa .wyk{max-width:none}.pr video{width:200px;border-radius:8px;margin-top:18px;background:#1c1c1e}.inne{margin-bottom:36px}
@media(max-width:700px){.pr,.dwa{grid-template-columns:1fr}.pr{padding:16px;gap:16px}.pr .fot{height:260px}.pr h1{font-size:21px}.pr .kup{width:100%}}
"""


def _slug(tekst: str) -> str:
    t = unicodedata.normalize("NFD", tekst.lower().replace("ł", "l"))
    t = "".join(z for z in t if not unicodedata.combining(z))
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:70].strip("-")


def adres(r) -> str:
    """Numer ze sklepu na końcu, żeby dwa produkty o tej samej nazwie miały różne adresy."""
    return f"produkt/{_slug(r['tytul'])}-{_slug(r['klucz'].split(':')[-1])}.html"


def model(tytul: str) -> str | None:
    """Kod modelu ETA (9 cyfr, czasem z literą), taki sam w różnych sklepach."""
    m = re.search(r"(?<!\d)(\d{9}[A-Z]?)(?![A-Z\d])", tytul) if re.search(r"\bETA(?![a-z])", tytul, re.I) else None
    return m[1] if m else None


def w_sklepach(tytul: str, produkty: list) -> list:
    """Najtańsza oferta tego samego modelu z każdego sklepu, od najtańszej."""
    kod = model(tytul)
    if not kod:
        return []
    naj = {}
    for p in produkty:
        if model(p.tytul) == kod and (p.sklep not in naj or p.cena < naj[p.sklep].cena):
            naj[p.sklep] = p
    return sorted(naj.values(), key=lambda p: p.cena)


def opisy(*pliki: str | Path) -> dict[str, dict]:
    """Hasła i cechy produktów, które przygotowaliśmy do postów: {klucz: wpis}."""
    wynik = {}
    for plik in pliki:
        if Path(plik).exists():
            dane = yaml.safe_load(Path(plik).read_text(encoding="utf-8")) or []
            for w in (dane.get("posty") or []) if isinstance(dane, dict) else dane:
                wynik[f"{w['sklep']}:{w['id']}"] = w
    return wynik


def _data(dzien: str) -> str:
    return f"{dzien[8:10]}.{dzien[5:7]}.{dzien[:4]}"


def _historia(punkty: list) -> tuple[str, str]:
    """Tabela dni, w których cena się zmieniła. Zwraca (html, dzień ostatniej zmiany)."""
    if not punkty:
        return "", ""
    zmiany = [punkty[0]]
    for dzien, cena in punkty[1:]:
        if abs(cena - zmiany[-1][1]) >= .01:
            zmiany.append((dzien, cena))
    ceny = [c for _, c in punkty]
    if len(zmiany) == 1:
        tresc = f"<p>Zapisujemy tę cenę od {_data(punkty[0][0])} i do tej pory się nie zmieniła: {zl(ceny[-1])}.</p>"
    else:
        wiersze = "".join(f"<tr><th>od {_data(d)}</th><td>{zl(c)}</td></tr>" for d, c in reversed(zmiany[-8:]))
        tresc = (f"<table>{wiersze}</table><p>Od {_data(punkty[0][0])} najniższa cena to {zl(min(ceny))}, "
                 f"a najwyższa {zl(max(ceny))}.</p>")
    return s._wykres(punkty) + tresc, zmiany[-1][0]


def _strona(r, cfg: dict, teraz: datetime, punkty: list, oferty: list, wpis: dict, inne: list) -> tuple[str, str]:
    nazwa, baza = cfg.get("nazwa", "Okazje Dnia"), cfg.get("adres_strony", "").rstrip("/")
    mini, dzial = cfg.get("miniatury", {}), s._kategoria(r["kategoria"])
    url = f"{baza}/{adres(r)}"
    hist, zmiana = _historia(punkty)
    aktualna = next((p for p in cfg["_feed"].values() if p.klucz == r["klucz"]), None)
    cena, link = (aktualna.cena, aktualna.url) if aktualna else (r["cena"], r["url"])
    zlote, grosze = f"{cena:.2f}".split(".")
    zlote = f"{int(zlote):,}".replace(",", "&nbsp;")
    # tytuły sklepów bywają długie, więc w tytule strony zostaje początek nazwy
    tytul = wpis.get("tytul") or r["tytul"]
    krotki = re.split(r" [–—|] |\*{3}", tytul)[0]
    cechy = f"<ul>{''.join(f'<li>{e(x)}</li>' for x in wpis['fakty'])}</ul>" if wpis.get("fakty") else ""
    haslo = f'<p class="opis-p">{e(wpis["haslo"])}</p>' if wpis.get("haslo") else ""
    stan = "cena sprawdzona " + f'<span data-kiedy="{teraz.isoformat()}">{teraz:%d.%m.%Y}</span>' if aktualna else \
        f"cena z {_data(r['kiedy'][:10])}, teraz nie ma go w ofercie sklepu"
    kup = (s.BRAK if r["klucz"] in cfg.get("niedostepne", ()) else
           f'<a class="kup" style="display:inline-flex" href="{e(link)}" rel="sponsored nofollow noopener" target="_blank">'
           f'Sprawdź w {e(r["sklep"] or "sklepie")}</a>')
    film = (f'<video controls preload="none" playsinline poster="media/nr{r["nr"]}/okladka.jpg" src="media/nr{r["nr"]}/film.mp4" '
            f'aria-label="Film: {e(r["tytul"])}"></video>') if r["nr"] in cfg.get("filmy", ()) else ""

    kod = s._kod(cfg.get("kody", {}).get(r["klucz"]), cena) if aktualna else ""

    porownanie = ""
    if len(oferty) > 1:
        wiersze = "".join(
            f'<tr><th>{e(p.sklep)}</th><td><b>{zl(p.cena)}</b></td><td><a href="{e(p.url)}" rel="sponsored nofollow noopener" '
            f'target="_blank" aria-label="Sprawdź w {e(p.sklep)}">Sprawdź</a></td></tr>' for p in oferty)
        roznica = oferty[-1].cena - oferty[0].cena
        zdanie = (f"Taniej jest teraz w {e(oferty[0].sklep)}, różnica to {zl(roznica)}." if roznica >= .01
                  else "W obu sklepach cena jest teraz taka sama." if len(oferty) == 2 else "Cena jest teraz wszędzie taka sama.")
        porownanie = (f'<section class="biale"><h2>Ceny w sklepach</h2><table>{wiersze}</table><p>{zdanie} '
                      f'Porównujemy sklepy, z którymi współpracujemy, bez kosztów dostawy.</p></section>')
    hist = f'<section class="biale"><h2>Historia ceny</h2>{hist}</section>' if hist else ""
    reszta = "".join(
        f'<article class="k biale"><div class="fot"><img src="{e(mini.get(x["zdjecie"], x["zdjecie"]))}" alt="" loading="lazy"></div>'
        f'<div class="tr"><h3><a href="{adres(x)}">{e(x["tytul"])}</a></h3><div class="ceny"><b>{zl(x["cena"])}</b></div></div></article>' for x in inne)
    reszta = f'<section class="inne"><h2>Zobacz też</h2><div class="siatka">{reszta}</div></section>' if inne else ""

    foto = mini.get(r["zdjecie"], r["zdjecie"] or "")
    foto_url = foto if foto.startswith("http") else f"{baza}/{foto}"
    fakty = wpis.get("fakty") or []
    lista = cfg.get("temat_produktu", {}).get(r["klucz"])
    lista = f'<p class="opis-p">Porównaj z innymi: <a href="{e(lista[0])}">{e(lista[1])}</a></p>' if lista else ""
    opis = (f"{krotki}: {zl(cena)} w sklepie {r['sklep']}. " + (f"{', '.join([fakty[0], *(x[0].lower() + x[1:] for x in fakty[1:3])])}. " if fakty else "")
            + ("Porównanie cen w sklepach i historia ceny." if porownanie else "Historia ceny z naszych zapisów."))
    schema = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": nazwa, "item": f"{baza}/"},
        {"@type": "ListItem", "position": 2, "name": r["tytul"], "item": url}]}]
    if aktualna:
        schema.append({"@context": "https://schema.org", "@type": "Product", "name": tytul, **({"description": ". ".join(fakty)} if fakty else {}), "image": foto_url, "url": url,
                       **({"brand": {"@type": "Brand", "name": aktualna.marka}} if aktualna.marka else {}),
                       "offers": {"@type": "Offer", "price": f"{cena:.2f}", "priceCurrency": "PLN", "availability": "https://schema.org/InStock",
                                  "seller": {"@type": "Organization", "name": r["sklep"]}}})
    ld = json.dumps(schema, ensure_ascii=False).replace("<", "\\u003c")

    return f"""<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8"><base href="../"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(krotki)}: cena i historia ceny | {e(nazwa)}</title>
<meta name="description" content="{e(opis)}"><link rel="canonical" href="{e(url)}">
<meta property="og:type" content="website"><meta property="og:title" content="{e(krotki)}, {zl(cena)}"><meta property="og:description" content="{e(opis)}">
<meta property="og:url" content="{e(url)}"><meta property="og:image" content="{e(foto_url)}">
<meta name="theme-color" content="#1c1c1e"><link rel="icon" href="{s.FAVICON}">
<script type="application/ld+json">{ld}</script><style>{s.CSS}{STYL}</style></head><body>
{s._naglowek(cfg, False)}
<main class="w"><p class="sciezka"><a href="index.html">{e(nazwa)}</a> / {e(dzial)}. Reklama, linki do sklepów są <a href="informacje.html">afiliacyjne</a>.</p>
<article class="pr biale"><div class="fot"><img src="{e(foto)}" alt="{e(r['tytul'])}"></div>
<div><h1>{e(tytul)}</h1><p class="meta">{f"nr {r['nr']}, " if r['nr'] else ""}{e(r['sklep'] or '')}, {stan}</p>{haslo}{cechy}
<div class="ceny"><div class="cena">{zlote}<sup>{grosze} zł</sup></div></div>{kod}
{kup}<br>{lista}{film}</div></article>
<div class="dwa">{hist}{porownanie}</div>{reszta}</main>
{s._stopka(cfg, teraz)}
</body></html>""", zmiana


def _okladka_strony(plik: Path, nazwa: str) -> None:
    """Obrazek, który widać po wysłaniu linku do strony, np. na WhatsAppie albo Facebooku."""
    if plik.exists():
        return
    from .social import CZARNY, font, rysuj_logo
    im = Image.new("RGB", (1200, 630), (249, 205, 128))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((60, 60, 1140, 570), 36, fill="white")
    rysuj_logo(d, 130, 180, 130)
    d.text((300, 245), nazwa, font=font(92), fill=CZARNY, anchor="lm")
    d.text((130, 400), "Rzeczy do domu z cenami ze sklepów", font=font(46, False), fill=CZARNY, anchor="lm")
    d.text((130, 475), "okazje-dnia.pl", font=font(46), fill=CZARNY, anchor="lm")
    im.save(plik, optimize=True)


def zapisz(publikacje: list, cfg: dict, katalog: str | Path, teraz: datetime, historia, produkty: list, wpisy: dict) -> dict[str, str]:
    """Tworzy podstrony, sitemap.xml i robots.txt. Zwraca {klucz: adres podstrony}. `historia(klucz)` daje [(dzień, cena), ...]."""
    katalog = Path(katalog)
    (katalog / "produkt").mkdir(parents=True, exist_ok=True)
    cfg = dict(cfg, _feed={p.klucz: p for p in produkty})
    rows = {}
    for r in [*publikacje, *cfg.get("katalog_produktow", [])]:
        rows.setdefault(r["klucz"], r)  # publikacje są od najnowszej, więc zostaje najnowszy numer
    adresy = {k: adres(r) for k, r in rows.items()}
    lista = list(rows.values())
    baza = cfg.get("adres_strony", "").rstrip("/")
    mapa = [(f"{baza}/", teraz.date().isoformat())]
    for n, r in enumerate(lista):
        dzial = s._kategoria(r["kategoria"])
        # zaczynamy od następnego na liście, żeby każdy produkt był u kogoś podlinkowany
        kolejne = lista[n + 1:] + lista[:n]
        inne = ([x for x in kolejne if s._kategoria(x["kategoria"]) == dzial] + [x for x in kolejne if s._kategoria(x["kategoria"]) != dzial])[:4]
        tresc, zmiana = _strona(r, cfg, teraz, historia(r["klucz"]), w_sklepach(r["tytul"], produkty), wpisy.get(r["klucz"], {}), inne)
        (katalog / adresy[r["klucz"]]).write_text(tresc, encoding="utf-8")
        mapa.append((f"{baza}/{adresy[r['klucz']]}", max(zmiana, r["kiedy"][:10] if r["nr"] else "") or teraz.date().isoformat()))
    mapa.append((f"{baza}/{s.JAK}", ""))
    mapa += [(f"{baza}/{a}", "") for a, _ in cfg.get("tematy", [])]
    zostaw = {Path(a).name for a in adresy.values()}
    for f in (katalog / "produkt").glob("*.html"):
        if f.name not in zostaw:
            f.unlink()
    if baza:
        (katalog / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"<url><loc>{e(u)}</loc>{f'<lastmod>{d}</lastmod>' if d else ''}</url>\n" for u, d in mapa) + "</urlset>\n", encoding="utf-8")
        (katalog / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {baza}/sitemap.xml\n", encoding="utf-8")
    _okladka_strony(katalog / "og.png", cfg.get("nazwa", "Okazje Dnia"))
    return adresy
