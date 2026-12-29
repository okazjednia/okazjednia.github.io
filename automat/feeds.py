"""Czytanie feedów produktowych z sieci afiliacyjnych.

Obsługiwane formaty (to, co zwykle dają sieci typu Convertiser, WebePartners, Awin):
  - google  – Google Merchant XML (RSS z przestrzenią nazw g:)
  - ceneo   – Ceneo XML (<offers><o ...>)
  - csv     – zwykły CSV (kolumny: id,title,url,price,old_price,image,category,brand)
"""
from __future__ import annotations

import csv
import html
import io
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import requests

G = "{http://base.google.com/ns/1.0}"


@dataclass
class Produkt:
    sklep: str
    id: str
    tytul: str
    url: str
    cena: float
    cena_sklepu_przed: float | None = None  # "stara" cena podana przez sklep
    zdjecie: str = ""
    kategoria: str = ""
    marka: str = ""
    wiecej_zdjec: tuple[str, ...] = ()

    @property
    def klucz(self) -> str:
        return f"{self.sklep}:{self.id}"


def parsuj_cene(tekst: str | None) -> float | None:
    """'1 299,99 PLN' / '199.99 PLN' / '199,9' -> float."""
    if not tekst:
        return None
    t = re.sub(r"[^\d,.\-]", "", str(tekst))
    if not t:
        return None
    if "," in t and "." in t:
        # separator dziesiętny to ten, który jest ostatni
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    else:
        t = t.replace(",", ".")
    try:
        wartosc = float(t)
    except ValueError:
        return None
    return wartosc if wartosc > 0 else None


def pobierz_tresc(zrodlo: str) -> bytes:
    if zrodlo.startswith(("http://", "https://")):
        odp = requests.get(zrodlo, timeout=120, headers={"User-Agent": "promo-automat/1.0"})
        odp.raise_for_status()
        return odp.content
    return Path(zrodlo).read_bytes()


def _tekst(el: ET.Element, *nazwy: str) -> str:
    for n in nazwy:
        x = el.find(n)
        if x is not None and x.text and x.text.strip():
            return x.text.strip()
    return ""


def porzadkuj_kategorie(kat: str, sklep: str = "") -> str:
    """'Sprzęt AGD\\Małe AGD' i 'Dom &gt; Lampy' -> 'Sprzęt AGD > Małe AGD', 'Dom > Lampy'.
    Pomija pierwszy poziom, jeśli to tylko nazwa sklepu (np. 'Leifheit > Czysty dom')."""
    czesci = [c.strip() for c in re.split(r"[>\\]" if re.search(r"[>\\]|&gt;", kat or "") else "/", html.unescape(kat or "")) if c.strip()]
    if len(czesci) > 1 and czesci[0].lower() == sklep.lower():
        czesci = czesci[1:]
    return " > ".join(czesci)


def parsuj_google(dane: bytes, sklep: str) -> list[Produkt]:
    root = ET.fromstring(dane)
    wynik = []
    for item in root.iter("item"):
        cena = parsuj_cene(_tekst(item, f"{G}price"))
        promo = parsuj_cene(_tekst(item, f"{G}sale_price"))
        dostepnosc = _tekst(item, f"{G}availability").lower()
        if dostepnosc and dostepnosc.replace("_", " ") in ("out of stock", "niedostepny"):
            continue
        if cena is None:
            continue
        aktualna, przed = (promo, cena) if promo and promo < cena else (cena, None)
        wynik.append(Produkt(
            sklep=sklep,
            id=_tekst(item, f"{G}id", "guid") or _tekst(item, f"{G}link", "link"),
            tytul=_tekst(item, f"{G}title", "title"),
            url=_tekst(item, f"{G}link", "link"),
            cena=aktualna,
            cena_sklepu_przed=przed,
            zdjecie=_tekst(item, f"{G}image_link"),
            kategoria=_tekst(item, f"{G}product_type", f"{G}google_product_category"),
            marka=_tekst(item, f"{G}brand"),
        ))
    return wynik


def parsuj_ceneo(dane: bytes, sklep: str) -> list[Produkt]:
    root = ET.fromstring(dane)
    wynik = []
    for o in root.iter("o"):
        cena = parsuj_cene(o.get("price"))
        if cena is None or (o.get("avail") or "").strip().lower().replace("_", " ") in ("0", "99", "out of stock"):  # brak towaru
            continue
        img = o.find("imgs/main")
        wynik.append(Produkt(
            sklep=sklep,
            id=o.get("id", ""),
            tytul=_tekst(o, "name"),
            url=o.get("url", ""),
            cena=cena,
            zdjecie=img.get("url", "") if img is not None else "",
            kategoria=_tekst(o, "cat"),
            marka=next((a.text or "" for a in o.iter("a") if (a.get("name") or "").lower() in ("producent", "marka")), ""),
            wiecej_zdjec=tuple(i.get("url") for i in o.findall("imgs/i") if i.get("url")),
        ))
    return wynik


def parsuj_csv(dane: bytes, sklep: str) -> list[Produkt]:
    tekst = dane.decode("utf-8-sig")
    dialekt = csv.Sniffer().sniff(tekst.splitlines()[0], delimiters=",;\t")
    wynik = []
    for w in csv.DictReader(io.StringIO(tekst), dialect=dialekt):
        cena = parsuj_cene(w.get("price"))
        if cena is None:
            continue
        stara = parsuj_cene(w.get("old_price"))
        wynik.append(Produkt(
            sklep=sklep, id=w.get("id") or w.get("url", ""), tytul=w.get("title", ""),
            url=w.get("url", ""), cena=cena,
            cena_sklepu_przed=stara if stara and stara > cena else None,
            zdjecie=w.get("image", ""), kategoria=w.get("category", ""), marka=w.get("brand", ""),
        ))
    return wynik


PARSERY = {"google": parsuj_google, "ceneo": parsuj_ceneo, "csv": parsuj_csv}


def link_afiliacyjny(url: str, szablon: str | None) -> str:
    """Jeśli feed ma już linki śledzące – zostawiamy. Jeśli nie – składamy z szablonu sieci,
    np. 'https://siec.example/klik?aff=123&url={url}'."""
    if not szablon:
        return url
    return szablon.replace("{url}", quote(url, safe=""))


def wczytaj_feed(cfg: dict) -> list[Produkt]:
    parser = PARSERY[cfg.get("format", "google")]
    produkty = parser(pobierz_tresc(cfg["zrodlo"]), cfg["sklep"])
    for p in produkty:
        p.tytul = html.unescape(p.tytul)
        p.kategoria = porzadkuj_kategorie(p.kategoria, p.sklep)
        p.url = link_afiliacyjny(p.url, cfg.get("szablon_linku"))
    od = cfg.get("min_cena", 0)  # np. żeby pominąć części zamienne
    return [p for p in produkty if p.id and p.tytul and p.url and p.cena >= od]
