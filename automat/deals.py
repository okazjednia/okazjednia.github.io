"""Wykrywanie prawdziwych okazji.

Nie wierzymy na słowo "przekreślonym cenom" sklepów: okazja to sytuacja, w której
dzisiejsza cena jest wyraźnie niższa niż typowa cena z naszego własnego monitoringu
(mediana z ostatnich N dni) i jest najniższa w tym okresie.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta

from .db import Baza
from .feeds import Produkt


@dataclass
class Okazja:
    produkt: Produkt
    cena_odniesienia: float   # typowa cena z historii (albo cena sklepu sprzed promocji)
    najnizsza_wczesniej: float | None
    dni_historii: int
    zrodlo: str               # "monitoring" albo "sklep"

    @property
    def rabat(self) -> float:
        return round(100 * (1 - self.produkt.cena / self.cena_odniesienia), 1)

    @property
    def oszczednosc(self) -> float:
        return round(self.cena_odniesienia - self.produkt.cena, 2)


def _pasuje_do_filtrow(p: Produkt, f: dict) -> bool:
    if p.cena < f.get("min_cena", 0) or p.cena > f.get("max_cena", 10**9):
        return False
    tekst = f"{p.tytul} {p.kategoria} {p.marka}".lower()
    if any(s.lower() in tekst for s in f.get("wyklucz_slowa", [])):
        return False
    tylko = f.get("tylko_kategorie", [])
    if tylko and not any(k.lower() in p.kategoria.lower() for k in tylko):
        return False
    return True


def _nazwa(tytul: str) -> str:
    return "".join(z for z in tytul.lower() if z.isalnum())


def znajdz_okazje(baza: Baza, produkty: list[Produkt], cfg: dict, teraz: datetime) -> list[Okazja]:
    dni = cfg.get("dni_historii", 30)
    min_dni = cfg.get("min_dni_historii", 7)
    min_rabat = cfg.get("min_rabat_proc", 15)
    przerwa = timedelta(days=cfg.get("nie_powtarzaj_przez_dni", 14))
    od = teraz - timedelta(days=dni)

    okazje = []
    for p in produkty:
        if not _pasuje_do_filtrow(p, cfg.get("filtry", {})):
            continue

        historia = baza.historia(p.klucz, od, teraz)
        okazja = None
        if len(historia) >= min_dni:
            typowa = statistics.median(historia)
            najnizsza = min(historia)
            if p.cena < najnizsza and p.cena <= typowa * (1 - min_rabat / 100):
                okazja = Okazja(p, typowa, najnizsza, len(historia), "monitoring")
        elif cfg.get("ufaj_cenom_sklepu", False) and p.cena_sklepu_przed:
            # brak własnej historii – opcjonalnie bierzemy cenę sprzed promocji podaną przez sklep
            if p.cena <= p.cena_sklepu_przed * (1 - min_rabat / 100):
                okazja = Okazja(p, p.cena_sklepu_przed, None, len(historia), "sklep")

        if okazja is None:
            continue

        ostatnia = baza.ostatnia_publikacja(p.klucz)
        if ostatnia is not None:
            kiedy = datetime.fromisoformat(ostatnia["kiedy"])
            if teraz - kiedy < przerwa and p.cena >= ostatnia["cena"] * 0.97:
                continue  # już było, a cena nie spadła wyraźnie niżej
        okazje.append(okazja)

    okazje.sort(key=lambda o: (o.rabat, o.oszczednosc), reverse=True)

    # ten sam produkt bywa w kilku sklepach: zostaje najtańsza oferta i nie powtarzamy jej po innym sklepie
    najtansze: dict[str, Okazja] = {}
    for o in okazje:
        n = _nazwa(o.produkt.tytul)
        if n not in najtansze or o.produkt.cena < najtansze[n].produkt.cena:
            najtansze[n] = o
    byly = [(_nazwa(r["tytul"]), r["klucz"], r["cena"]) for r in baza.tytuly_od(teraz - przerwa)]
    return [o for o in okazje if najtansze[_nazwa(o.produkt.tytul)] is o
            and not any(n == _nazwa(o.produkt.tytul) and k != o.produkt.klucz and o.produkt.cena >= c * 0.97
                        for n, k, c in byly)]
