"""Filmy z poradami (bez produktu, ceny i linku): jedna dziennie na Instagram i Facebooka, według porady.yaml.

Gotowe filmy leżą w docs/porady, więc są pod publicznym adresem. W dniu z poradą automat puszcza jedną reklamę
zamiast dwóch. Nieudanej wysyłki nie powtarzamy, bo platforma czasem publikuje film mimo zgłoszonego błędu.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

PL = ZoneInfo("Europe/Warsaw")
GODZINA = 14  # czas polski: od której wolno puścić poradę
KANALY = ("instagram", "facebook_rolka")
POLA = ("zasieg", "polubienia", "komentarze", "zapisy", "udostepnienia")


def _tabela(baza) -> None:
    baza.c.execute("CREATE TABLE IF NOT EXISTS porady (id TEXT, kanal TEXT, status TEXT, post_id TEXT, kiedy TEXT, "
                   + ", ".join(f"{p} INTEGER" for p in POLA) + ", PRIMARY KEY (id, kanal))")


def _lokalnie(teraz: datetime) -> datetime:
    return teraz.replace(tzinfo=timezone.utc).astimezone(PL)


def _stan(plik: str | Path, baza, teraz: datetime) -> tuple[dict | None, bool]:
    """Następna zaległa porada oraz czy jakaś już dziś wyszła."""
    _tabela(baza)
    dzis = _lokalnie(teraz).date().isoformat()
    wyslane = {r["id"]: r["kiedy"] for r in baza.c.execute("SELECT id, MAX(kiedy) AS kiedy FROM porady GROUP BY id")}
    byla = any(_lokalnie(datetime.fromisoformat(k)).date().isoformat() == dzis for k in wyslane.values())
    lista = (yaml.safe_load(Path(plik).read_text(encoding="utf-8")) or []) if Path(plik).exists() else []
    return next((w for w in lista if str(w["od"]) <= dzis and w["id"] not in wyslane), None), byla


def dzien_porady(plik: str | Path, baza, teraz: datetime) -> bool:
    nastepna, byla = _stan(plik, baza, teraz)
    return bool(nastepna) or byla


def opublikuj(plik: str | Path, baza, cfg: dict, teraz: datetime) -> str | None:
    """Publikuje dzisiejszą poradę. Zwraca jej id albo None."""
    from . import social
    adres = cfg.get("strona", {}).get("adres_strony", "").rstrip("/")
    w, byla = _stan(plik, baza, teraz)
    if not w or byla or not adres or not os.environ.get("FB_PAGE_TOKEN") or _lokalnie(teraz).hour < GODZINA:
        return None
    film = Path(cfg.get("strona", {}).get("katalog", "docs")) / "porady" / w["plik"]
    if not film.exists():
        print(f"! porady: brak pliku {film}")
        return None
    for kanal in KANALY:
        ok = (social.instagram(f"{adres}/porady/{w['plik']}", w["opis"], True) if kanal == "instagram"
              else social.facebook_rolka(film, w["opis"], ""))
        baza.c.execute("INSERT OR REPLACE INTO porady (id, kanal, status, post_id, kiedy) VALUES (?,?,?,?,?)",
                       (w["id"], kanal, "opublikowano" if ok else "błąd", ok if isinstance(ok, str) else None, teraz.isoformat()))
        baza.c.commit()
        print(f"• porada {w['id']}, {kanal}: {'opublikowano' if ok else 'błąd'}")
    return w["id"]


def zmierz(baza, teraz: datetime, dni: int = 14, graph=None) -> None:
    from . import analiza
    if graph is None:
        if not os.environ.get("FB_PAGE_TOKEN"):
            return
        from .social import _graph as graph
    _tabela(baza)
    for r in baza.c.execute("SELECT id, kanal, post_id FROM porady WHERE post_id IS NOT NULL AND kiedy>=?",
                            ((teraz - timedelta(days=dni)).isoformat(),)).fetchall():
        try:
            w = (analiza._wyniki_instagram if r["kanal"] == "instagram" else analiza._wyniki_rolka)(graph, r["post_id"])
        except Exception as e:
            print(f"  ! wyniki porady {r['id']}, {r['kanal']}: {e}")
            continue
        # czego platforma nie podała, zostaje puste, a nie zero
        baza.c.execute(f"UPDATE porady SET {', '.join(p + '=?' for p in POLA)} WHERE id=? AND kanal=?",
                       (*(w.get(p) for p in POLA), r["id"], r["kanal"]))
        print(f"• porada {r['id']}, {r['kanal']}: " + ", ".join(f"{p} {w[p]}" for p in POLA if p in w))
    baza.c.commit()
