"""Baza SQLite: historia cen i to, co już opublikowaliśmy."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from .feeds import Produkt

SCHEMAT = """
CREATE TABLE IF NOT EXISTS produkty (
    klucz TEXT PRIMARY KEY, sklep TEXT, tytul TEXT, url TEXT, zdjecie TEXT,
    kategoria TEXT, marka TEXT, ostatnio_widziany TEXT
);
CREATE TABLE IF NOT EXISTS ceny (
    klucz TEXT, dzien TEXT, cena REAL, cena_sklepu_przed REAL,
    PRIMARY KEY (klucz, dzien)
);
CREATE TABLE IF NOT EXISTS publikacje (
    klucz TEXT, kiedy TEXT, cena REAL, tytul TEXT, tekst TEXT, url TEXT,
    zdjecie TEXT, cena_odniesienia REAL, rabat REAL
);
CREATE INDEX IF NOT EXISTS idx_pub ON publikacje (klucz, kiedy);
CREATE TABLE IF NOT EXISTS social (
    nr INTEGER, kanal TEXT, dodano TEXT, status TEXT DEFAULT 'czeka',
    PRIMARY KEY (nr, kanal)
);
"""


class Baza:
    def __init__(self, sciezka: str | Path):
        Path(sciezka).parent.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(str(sciezka))
        self.c.row_factory = sqlite3.Row
        self.c.executescript(SCHEMAT)

    def zapisz_ceny(self, produkty: list[Produkt], teraz: datetime) -> None:
        dzien = teraz.date().isoformat()
        for p in produkty:
            self.c.execute(
                "INSERT INTO produkty VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(klucz) DO UPDATE SET "
                "tytul=excluded.tytul, url=excluded.url, zdjecie=excluded.zdjecie, "
                "kategoria=excluded.kategoria, marka=excluded.marka, ostatnio_widziany=excluded.ostatnio_widziany",
                (p.klucz, p.sklep, p.tytul, p.url, p.zdjecie, p.kategoria, p.marka, teraz.isoformat()),
            )
            # w ciągu dnia zapamiętujemy najniższą cenę
            self.c.execute(
                "INSERT INTO ceny VALUES (?,?,?,?) ON CONFLICT(klucz, dzien) DO UPDATE SET "
                "cena=MIN(cena, excluded.cena), cena_sklepu_przed=excluded.cena_sklepu_przed",
                (p.klucz, dzien, p.cena, p.cena_sklepu_przed),
            )
        self.c.commit()

    def historia(self, klucz: str, od: datetime, przed: datetime) -> list[float]:
        """Ceny z dni [od, przed) – bez dzisiejszego dnia."""
        rows = self.c.execute(
            "SELECT cena FROM ceny WHERE klucz=? AND dzien>=? AND dzien<? ORDER BY dzien",
            (klucz, od.date().isoformat(), przed.date().isoformat()),
        ).fetchall()
        return [r["cena"] for r in rows]

    def ostatnia_publikacja(self, klucz: str) -> sqlite3.Row | None:
        return self.c.execute(
            "SELECT * FROM publikacje WHERE klucz=? ORDER BY kiedy DESC LIMIT 1", (klucz,)
        ).fetchone()

    def zapisz_publikacje(self, okazja, tekst: str, teraz: datetime) -> int:
        """Zwraca numer publikacji (nr produktu w filmach i na stronie)."""
        p = okazja.produkt
        kursor = self.c.execute(
            "INSERT INTO publikacje VALUES (?,?,?,?,?,?,?,?,?)",
            (p.klucz, teraz.isoformat(), p.cena, p.tytul, tekst, p.url, p.zdjecie,
             okazja.cena_odniesienia, okazja.rabat),
        )
        self.c.commit()
        return kursor.lastrowid

    def ostatnie_publikacje(self, ile: int = 100) -> list[sqlite3.Row]:
        return self.c.execute(
            "SELECT p.rowid AS nr, p.*, pr.sklep, pr.kategoria FROM publikacje p LEFT JOIN produkty pr ON pr.klucz = p.klucz "
            "ORDER BY p.kiedy DESC, p.rowid DESC LIMIT ?", (ile,)
        ).fetchall()

    def dodaj_do_kolejki(self, nr: int, kanal: str, teraz: datetime) -> None:
        self.c.execute("INSERT OR IGNORE INTO social (nr, kanal, dodano) VALUES (?,?,?)",
                       (nr, kanal, teraz.isoformat()))
        self.c.commit()

    def kolejka_do_publikacji(self, przed: str) -> list[sqlite3.Row]:
        return self.c.execute(
            "SELECT s.nr, s.kanal, p.url FROM social s JOIN publikacje p ON p.rowid = s.nr "
            "WHERE s.status='czeka' AND s.dodano<=? ORDER BY s.nr", (przed,)
        ).fetchall()

    def oznacz_social(self, nr: int, kanal: str, status: str) -> None:
        self.c.execute("UPDATE social SET status=? WHERE nr=? AND kanal=?", (status, nr, kanal))
        self.c.commit()

    def sprzataj(self, teraz: datetime, dni: int = 120) -> None:
        granica = (teraz - timedelta(days=dni)).date().isoformat()
        self.c.execute("DELETE FROM ceny WHERE dzien<?", (granica,))
        self.c.execute(
            "DELETE FROM produkty WHERE ostatnio_widziany<? AND klucz NOT IN (SELECT klucz FROM publikacje)",
            (granica,),
        )
        self.c.commit()
