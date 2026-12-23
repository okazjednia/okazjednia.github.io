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
CREATE TABLE IF NOT EXISTS wyniki (
    nr INTEGER, kanal TEXT, zasieg INTEGER, polubienia INTEGER, komentarze INTEGER,
    zapisy INTEGER, udostepnienia INTEGER, zmierzono TEXT,
    PRIMARY KEY (nr, kanal)
);
"""


class Baza:
    def __init__(self, sciezka: str | Path):
        Path(sciezka).parent.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(str(sciezka))
        self.c.row_factory = sqlite3.Row
        self.c.executescript(SCHEMAT)
        kolumny = {r["name"] for r in self.c.execute("PRAGMA table_info(social)")}
        for kol in ("post_id", "opublikowano"):  # starsze bazy nie miały tych kolumn
            if kol not in kolumny:
                self.c.execute(f"ALTER TABLE social ADD COLUMN {kol} TEXT")
        self.c.commit()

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

    def wykres(self, klucz: str, teraz: datetime, dni: int = 30) -> list[tuple[str, float]]:
        """Najniższa cena z każdego dnia, razem z dzisiejszym, do wykresu na stronie."""
        return [(r["dzien"], r["cena"]) for r in self.c.execute(
            "SELECT dzien, cena FROM ceny WHERE klucz=? AND dzien>=? ORDER BY dzien",
            (klucz, (teraz - timedelta(days=dni)).date().isoformat()))]

    def ostatnia_publikacja(self, klucz: str) -> sqlite3.Row | None:
        return self.c.execute(
            "SELECT * FROM publikacje WHERE klucz=? ORDER BY kiedy DESC LIMIT 1", (klucz,)
        ).fetchone()

    def tytuly_od(self, od: datetime) -> list[sqlite3.Row]:
        """Co ostatnio publikowaliśmy, także z innych sklepów."""
        return self.c.execute(
            "SELECT klucz, tytul, cena FROM publikacje WHERE kiedy>=?", (od.isoformat(),)).fetchall()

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

    def oznacz_social(self, nr: int, kanal: str, status: str,
                      post_id: str | None = None, kiedy: datetime | None = None) -> None:
        self.c.execute("UPDATE social SET status=?, post_id=COALESCE(?, post_id), "
                       "opublikowano=COALESCE(?, opublikowano) WHERE nr=? AND kanal=?",
                       (status, post_id, kiedy.isoformat() if kiedy else None, nr, kanal))
        self.c.commit()

    # ---------- analiza wyników ----------

    def posty_do_pomiaru(self, od: datetime) -> list[sqlite3.Row]:
        return self.c.execute(
            "SELECT nr, kanal, post_id FROM social WHERE post_id IS NOT NULL AND opublikowano>=? AND kanal NOT LIKE 'relacja%'",
            (od.isoformat(),)).fetchall()

    def zapisz_wynik(self, nr: int, kanal: str, w: dict, teraz: datetime) -> None:
        self.c.execute(
            "INSERT OR REPLACE INTO wyniki VALUES (?,?,?,?,?,?,?,?)",
            (nr, kanal, w.get("zasieg", 0), w.get("polubienia", 0), w.get("komentarze", 0),
             w.get("zapisy", 0), w.get("udostepnienia", 0), teraz.isoformat()))
        self.c.commit()

    def wyniki_postow(self, od: datetime) -> list[sqlite3.Row]:
        """Wyniki z opisem posta: kategoria, sklep, rabat, cena i godzina publikacji."""
        return self.c.execute(
            "SELECT w.*, s.opublikowano, p.rabat, p.cena, p.tytul, pr.kategoria, pr.sklep "
            "FROM wyniki w JOIN social s ON s.nr=w.nr AND s.kanal=w.kanal "
            "JOIN publikacje p ON p.rowid=w.nr LEFT JOIN produkty pr ON pr.klucz=p.klucz "
            "WHERE s.opublikowano>=?", (od.isoformat(),)).fetchall()

    def sprzataj(self, teraz: datetime, dni: int = 35, zostaw: set[str] = frozenset()) -> None:
        """Stare ceny usuwamy, poza produktami ze strony (`zostaw`): ich historia to nasza przewaga, trzymamy rok."""
        granica = (teraz - timedelta(days=dni)).date().isoformat()
        rok = (teraz - timedelta(days=365)).date().isoformat()
        self.c.execute("CREATE TEMP TABLE IF NOT EXISTS zostaw (klucz TEXT PRIMARY KEY)")
        self.c.execute("DELETE FROM zostaw")
        self.c.executemany("INSERT INTO zostaw VALUES (?)", [(k,) for k in zostaw])
        self.c.execute("DELETE FROM ceny WHERE dzien<? OR (dzien<? AND klucz NOT IN (SELECT klucz FROM zostaw))", (rok, granica))
        self.c.execute(
            "DELETE FROM produkty WHERE ostatnio_widziany<? AND klucz NOT IN (SELECT klucz FROM publikacje)",
            (granica,),
        )
        self.c.commit()
