"""Strony tematyczne (docs/lista/*.html), np. „Ekspresy do kawy do 500 zł”, z cenami aktualnymi z dnia przebiegu."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import yaml

from . import strona as s
from .produkty import model, w_sklepach
from .writer import zl

e = s.e
ILE = 14
STYL = """
.lt{padding:26px 28px;margin:0 0 20px}.lt h1{font-size:28px;line-height:1.2;font-weight:600}.lt p{margin-top:10px;max-width:70ch;color:#3b3d42}
.sciezka{font-size:14px;color:var(--szary);padding:12px 0}.poz{list-style:none;margin:0 0 28px;padding:0}
.poz li{display:grid;grid-template-columns:120px 1fr auto auto;gap:22px;align-items:center;padding:16px 24px;border-top:1px solid var(--linia)}.poz li:first-child{border-top:0}
.poz img{width:120px;height:100px;object-fit:contain}.poz h2{font-size:17px;line-height:1.35;font-weight:600}.poz h2 a{color:inherit}.poz small{display:block;font-size:14px;color:var(--szary);margin-top:4px}
.poz .dla{font-size:15px;color:#3b3d42;margin-top:6px}.tb{padding:20px 28px;margin:0 0 20px}.tb h2{font-size:19px;margin-bottom:8px}.tb p{font-size:14px;color:var(--szary);margin-top:10px}.prz{overflow-x:auto}.tb .bokiem{display:none;margin:0 0 6px}
.tb table{border-collapse:collapse;width:100%;font-size:15px}.tb th,.tb td{text-align:left;padding:10px 16px 10px 0;border-top:1px solid var(--linia);vertical-align:top}.tb thead th{border-top:0;font-size:14px;color:var(--szary);font-weight:600}.tb tbody th{font-weight:600;min-width:150px}.tb td:last-child{white-space:nowrap}
.poz .kw{font-size:22px;font-weight:700;white-space:nowrap}.poz .kup{margin:0}.nn{padding:20px 24px;margin-bottom:36px}.nn h2{font-size:19px;margin-bottom:8px}.py{padding:20px 28px;margin-bottom:28px}.py h2{font-size:19px}.py h3{font-size:16px;margin-top:16px}.py p{margin-top:4px;max-width:70ch;color:#3b3d42}.nn a{display:inline-block;margin:4px 18px 4px 0}
@media(max-width:700px){.tb{padding:16px}.tb th,.tb td{padding-right:12px;min-width:76px}.tb tbody th{min-width:116px}.tb .bokiem{display:block}.lt{padding:18px 16px}.lt h1{font-size:23px}.poz li{grid-template-columns:84px 1fr;gap:6px 14px;padding:14px 16px}.poz img{width:84px;height:84px;grid-row:1/3}.poz .kup{grid-column:1/3;width:100%;margin-top:6px}}
"""


def _wiersze(tabela: dict, pozycje: list[dict]) -> list[dict]:
    """Wiersze tabeli dla modeli, które dziś są na liście. Kolory tego samego modelu to jeden wiersz z najniższą ceną."""
    wynik = []
    for m in tabela.get("modele") or []:
        kody = m["kod"] if isinstance(m["kod"], list) else [m["kod"]]
        # bez cyfry lub litery tuż obok: 013390000 to nie 113390000, a Vacu Power 100 to nie 1000
        wzor = re.compile("|".join(rf"(?<![0-9]){re.escape(str(k))}(?![0-9A-Za-z])" for k in kody), re.I)
        pasuje = [w for w in pozycje if wzor.search(w["p"].tytul)]
        if pasuje:
            wynik.append({**m, "w": min(pasuje, key=lambda w: w["p"].cena)})
            for w in pasuje:
                w["dla"] = m.get("dla", "")
    return sorted(wynik, key=lambda m: m["w"]["p"].cena)


def _tabela(t: dict, adresy: dict) -> str:
    if len(t.get("wiersze") or []) < 2:
        return ""
    glowa = "".join(f'<th scope="col">{e(k)}</th>' for k in ["Model", *t["kolumny"], "Cena"])
    wiersze = ""
    for m in t["wiersze"]:
        a = _podstrona(m["w"], adresy)
        nazwa = f'<a href="{a}">{e(m["nazwa"])}</a>' if a else e(m["nazwa"])
        wiersze += (f'<tr><th scope="row">{nazwa}</th>' + "".join(f"<td>{e(str(x))}</td>" for x in m["dane"])
                    + f'<td><b>{zl(m["w"]["p"].cena)}</b></td></tr>')
    return (f'<section class="tb biale"><h2>Porównanie modeli</h2><p class="bokiem">Przesuń tabelę w bok, żeby zobaczyć resztę.</p><div class="prz" tabindex="0" role="region" aria-label="Porównanie modeli"><table><thead><tr>{glowa}</tr></thead><tbody>{wiersze}</tbody></table></div>'
            '<p>Dane z opisów sklepów. Kreska oznacza, że sklep tego nie podaje.</p></section>')


def dobierz(plik: str | Path, produkty: list, tabele: str | Path = "") -> list[dict]:
    """Tematy z produktami od najtańszego. Ten sam model z kilku sklepów jest raz, z najniższą ceną."""
    if not Path(plik).exists():
        return []
    tab = (yaml.safe_load(Path(tabele).read_text(encoding="utf-8")) or {}) if tabele and Path(tabele).exists() else {}
    wynik = []
    for t in yaml.safe_load(Path(plik).read_text(encoding="utf-8")) or []:
        reczne, wzor = set(t.get("produkty") or []), re.compile(t.get("tytul", "."), re.I)
        pozycje, byly = [], set()
        for p in sorted(produkty, key=lambda p: p.cena):
            if p.cena > t["cena_do"] or not p.zdjecie or (reczne and p.klucz not in reczne):
                continue
            if not wzor.search(p.tytul) or t.get("kategoria", "").lower() not in (p.kategoria or "").lower():
                continue
            kod = model(p.tytul) or p.klucz
            if kod not in byly:
                byly.add(kod)
                pozycje.append({"p": p, "zdjecie": p.zdjecie, "oferty": w_sklepach(p.tytul, produkty)})
        if pozycje:
            wynik.append({"adres": f"lista/{t['adres']}.html", "nazwa": t["nazwa"], "opis": t["opis"], "pytania": t.get("pytania") or [], "cena_do": t["cena_do"],
                          "ile": len(pozycje), "pozycje": pozycje[:ILE],
                          "kolumny": tab.get(t["adres"], {}).get("kolumny", []), "wiersze": _wiersze(tab.get(t["adres"], {}), pozycje[:ILE])})
    return wynik


def _podstrona(w: dict, adresy: dict) -> str | None:
    """Model mógł dostać podstronę pod kluczem z drugiego sklepu."""
    return next((adresy[k] for k in [w["p"].klucz, *(o.klucz for o in w["oferty"])] if k in adresy), None)


def _pozycja(w: dict, mini: dict, adresy: dict) -> str:
    p = w["p"]
    tytul = re.split(r"\*{3}", p.tytul)[0].strip()
    podstrona = _podstrona(w, adresy)
    nazwa = f'<a href="{podstrona}">{e(tytul)}</a>' if podstrona else e(tytul)
    inne = [f"{e(o.sklep)} {zl(o.cena)}" for o in w["oferty"] if o.sklep != p.sklep]
    return (f'<li><img src="{e(mini.get(p.zdjecie, p.zdjecie))}" alt="{e(tytul)}" loading="lazy"><div><h2>{nazwa}</h2>'
            f'<small>{e(p.sklep)}{", także " + ", ".join(inne) if inne else ""}</small>{f'<p class="dla">{e(w["dla"])}</p>' if w.get("dla") else ""}</div><div class="kw">{zl(p.cena)}</div>'
            f'<a class="kup" href="{e(p.url)}" rel="sponsored nofollow noopener" target="_blank" aria-label="Sprawdź w {e(p.sklep)}: {e(tytul)}">Sprawdź w {e(p.sklep)}</a></li>')


def zapisz(tematy: list[dict], cfg: dict, katalog: str | Path, teraz: datetime, adresy: dict) -> None:
    folder = Path(katalog) / "lista"
    folder.mkdir(parents=True, exist_ok=True)
    nazwa, baza, mini = cfg.get("nazwa", "Okazje Dnia"), cfg.get("adres_strony", "").rstrip("/"), cfg.get("miniatury", {})
    for t in tematy:
        poz, url = t["pozycje"], f"{baza}/{t['adres']}"
        najt = zl(poz[0]["p"].cena)
        opis = f"{t['nazwa']} z cenami ze sklepów. Najtańszy produkt na liście kosztuje {najt}. Ceny sprawdzamy codziennie."
        ld = json.dumps([{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": nazwa, "item": f"{baza}/"},
            {"@type": "ListItem", "position": 2, "name": t["nazwa"], "item": url}]},
            {"@context": "https://schema.org", "@type": "ItemList", "name": t["nazwa"], "numberOfItems": len(poz), "itemListElement": [
                {"@type": "ListItem", "position": i, "name": re.split(r"\*{3}", w["p"].tytul)[0].strip(),
                 **({"url": f"{baza}/{a}"} if (a := _podstrona(w, adresy)) else {})} for i, w in enumerate(poz, 1)]}], ensure_ascii=False).replace("<", "\\u003c")
        reszta = "".join(f'<a href="{x["adres"]}">{e(x["nazwa"])}</a>' for x in tematy if x is not t)
        pyt = "".join(f"<h3>{e(q['p'])}</h3><p>{e(q['o'])}</p>" for q in t.get("pytania", []))
        pyt = f'<section class="py biale"><h2>Jak wybrać</h2>{pyt}</section>' if pyt else ""
        ile = f"Pokazujemy {len(poz)} najtańszych z {t['ile']}" if t["ile"] > len(poz) else f"Liczba produktów na liście: {len(poz)}"
        (Path(katalog) / t["adres"]).write_text(f"""<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8"><base href="../"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(t['nazwa'])}: ceny w sklepach | {e(nazwa)}</title>
<meta name="description" content="{e(opis)}"><link rel="canonical" href="{e(url)}">
<meta property="og:type" content="website"><meta property="og:title" content="{e(t['nazwa'])}"><meta property="og:description" content="{e(opis)}">
<meta property="og:url" content="{e(url)}"><meta property="og:image" content="{e(poz[0]["p"].zdjecie)}">
<meta name="theme-color" content="#1c1c1e"><link rel="icon" href="{s.FAVICON}">
<script type="application/ld+json">{ld}</script><style>{s.CSS}{STYL}</style></head><body>
{s._naglowek(cfg, False)}
<main class="w"><p class="sciezka"><a href="index.html">{e(nazwa)}</a> / Zestawienia. Reklama, linki do sklepów są <a href="informacje.html">afiliacyjne</a>.</p>
<div class="lt biale"><h1>{e(t['nazwa'])}</h1><p>{e(t['opis'])}</p>
<p>{ile}, od najtańszego. Ceny z {teraz:%d.%m.%Y}, bez kosztów dostawy, tylko ze sklepów, z którymi współpracujemy.</p></div>
{_tabela(t, adresy)}
<ol class="poz biale">{''.join(_pozycja(w, mini, adresy) for w in poz)}</ol>
{pyt}{f'<section class="nn biale"><h2>Inne zestawienia</h2>{reszta}</section>' if reszta else ''}</main>
{s._stopka(cfg, teraz)}
</body></html>""", encoding="utf-8")
    zostaw = {Path(t["adres"]).name for t in tematy}
    for f in folder.glob("*.html"):
        if f.name not in zostaw:
            f.unlink()


def temat_produktu(tematy: list[dict]) -> dict[str, tuple[str, str]]:
    """{klucz produktu: (adres, nazwa) zestawienia, na którym jest}, także dla tego samego modelu z innych sklepów."""
    wynik = {}
    for t in tematy:
        for w in t["pozycje"]:
            for k in [w["p"].klucz, *(o.klucz for o in w["oferty"])]:
                wynik.setdefault(k, (t["adres"], t["nazwa"]))
    return wynik
