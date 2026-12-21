"""Analiza wyników: co ludzie lajkują, zapisują i udostępniają -> automat sam się dopasowuje.

Co przebieg:
1. pobiera z Facebooka i Instagrama wyniki postów z ostatnich dni (zasięg, polubienia,
   komentarze, zapisy, udostępnienia),
2. liczy, które kategorie i godziny wypadają lepiej od średniej,
3. częściej wybiera okazje z mocnych kategorii, ale zawsze zostawia miejsce na test
   kategorii, o których jeszcze mało wiadomo (żeby nie utknąć w jednej niszy),
4. zapisuje raport (dane/raport.md, podsumowanie w GitHub Actions) i raz w tygodniu
   wysyła go mailem, jeśli jest ustawione hasło aplikacji Gmaila.
"""
from __future__ import annotations

import os
import smtplib
import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

from .strona import _kategoria

try:
    from zoneinfo import ZoneInfo
    PL = ZoneInfo("Europe/Warsaw")
except Exception:  # pragma: no cover
    PL = timezone.utc

WAGI = {"polubienia": 1, "komentarze": 2, "zapisy": 4, "udostepnienia": 4}


# ---------- 1. pobieranie wyników ----------

def _liczba(x) -> int:
    try:
        return int(x or 0)
    except (TypeError, ValueError):
        return 0


def _wyniki_instagram(graph, media_id: str) -> dict:
    w = {}
    try:
        d = graph("GET", f"{media_id}/insights", metric="reach,likes,comments,saved,shares")
        dane = {m["name"]: m.get("values", [{}])[0].get("value") for m in d.get("data", [])}
        w = {"zasieg": dane.get("reach"), "polubienia": dane.get("likes"), "komentarze": dane.get("comments"),
             "zapisy": dane.get("saved"), "udostepnienia": dane.get("shares")}
    except Exception:
        d = graph("GET", media_id, fields="like_count,comments_count")  # starsze posty bez statystyk
        w = {"polubienia": d.get("like_count"), "komentarze": d.get("comments_count")}
    return {k: _liczba(v) for k, v in w.items()}


def _wyniki_facebook(graph, post_id: str) -> dict:
    d = graph("GET", post_id, fields="reactions.summary(total_count).limit(0),"
                                     "comments.summary(total_count).limit(0),shares")
    w = {"polubienia": d.get("reactions", {}).get("summary", {}).get("total_count"),
         "komentarze": d.get("comments", {}).get("summary", {}).get("total_count"),
         "udostepnienia": d.get("shares", {}).get("count")}
    try:
        i = graph("GET", f"{post_id}/insights", metric="post_impressions_unique")
        w["zasieg"] = i["data"][0]["values"][0]["value"]
    except Exception:
        pass  # zasięg bywa niedostępny dla świeżych postów
    return {k: _liczba(v) for k, v in w.items()}


def _wyniki_rolka(graph, film_id: str) -> dict:
    d = graph("GET", film_id, fields="likes.summary(true).limit(0),comments.summary(true).limit(0)")
    return {k: _liczba(d.get(pole, {}).get("summary", {}).get("total_count"))
            for k, pole in (("polubienia", "likes"), ("komentarze", "comments"))}


def zbierz_wyniki(baza, teraz: datetime, dni: int = 14, graph=None) -> int:
    """Aktualizuje wyniki postów z ostatnich `dni`. Zwraca liczbę zmierzonych postów."""
    if graph is None:
        if not os.environ.get("FB_PAGE_TOKEN"):
            return 0
        from .social import _graph as graph
    ile = 0
    for r in baza.posty_do_pomiaru(teraz - timedelta(days=dni)):
        try:
            pomiar = (_wyniki_instagram if r["kanal"].startswith("instagram")
                      else _wyniki_rolka if r["kanal"] == "facebook_rolka" else _wyniki_facebook)
            w = pomiar(graph, r["post_id"])
        except Exception as e:
            print(f"  ! wyniki {r['kanal']} nr{r['nr']}: {e}")
            continue
        baza.zapisz_wynik(r["nr"], r["kanal"], w, teraz)
        ile += 1
    if ile:
        print(f"• analiza: zaktualizowano wyniki {ile} postów")
    return ile


# ---------- 2. ranking ----------

def punkty(r) -> float:
    """Jedna liczba na post: zaangażowanie (zapisy i udostępnienia ważą najwięcej) + zasięg."""
    return sum(WAGI[k] * (r[k] or 0) for k in WAGI) + (r["zasieg"] or 0) / 200


def _godzina_pl(iso: str) -> int:
    return datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).astimezone(PL).hour


def _mnozniki(grupy: dict, srednia: float, k: float) -> dict:
    """Mnożnik grupy względem średniej, ostrożny przy małej liczbie postów (k = 'wirtualne' posty średnie)."""
    wynik = {}
    for nazwa, lista in grupy.items():
        n = len(lista)
        m = (sum(lista) + k * srednia) / ((n + k) * srednia) if srednia > 0 else 1.0
        wynik[nazwa] = {"mnoznik": round(min(2.0, max(0.5, m)), 2), "postow": n,
                        "srednio": round(statistics.mean(lista), 1)}
    return wynik


def ranking(baza, teraz: datetime, dni: int = 60, k: float = 3) -> dict:
    rows = baza.wyniki_postow(teraz - timedelta(days=dni))
    if not rows:
        return {"postow": 0, "srednia": 0, "kategorie": {}, "godziny": {}, "sklepy": {}, "rabaty": {}, "top": []}
    pkt = [punkty(r) for r in rows]
    srednia = statistics.mean(pkt)
    kat, godz, sklep, rab = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    for r, p in zip(rows, pkt):
        kat[_kategoria(r["kategoria"])].append(p)
        godz[_godzina_pl(r["opublikowano"])].append(p)
        sklep[r["sklep"] or "?"].append(p)
        rab["bez obniżki" if not r["rabat"] else "15–25%" if r["rabat"] < 25 else "25–40%" if r["rabat"] < 40 else "40%+"].append(p)
    top = sorted(zip(pkt, rows), key=lambda x: x[0], reverse=True)[:5]
    return {"postow": len(rows), "srednia": round(srednia, 1),
            "kategorie": _mnozniki(kat, srednia, k), "godziny": _mnozniki(godz, srednia, k),
            "sklepy": _mnozniki(sklep, srednia, k), "rabaty": _mnozniki(rab, srednia, k),
            "top": [{"punkty": round(p, 1), "nr": r["nr"], "kanal": r["kanal"], "tytul": r["tytul"],
                     "kategoria": _kategoria(r["kategoria"])} for p, r in top]}


def kolejnosc_kategorii(rank: dict) -> list[str]:
    """Kategorie od najlepiej działających – do ułożenia filtrów na stronie."""
    return [k for k, v in sorted(rank.get("kategorie", {}).items(),
                                 key=lambda x: (x[1]["mnoznik"], x[1]["postow"]), reverse=True)]


# ---------- 3. dopasowanie wyboru ----------

def dopasuj(okazje: list, rank: dict, limit: int, min_postow: int = 3) -> list:
    """Wybiera `limit` okazji: rabat x mnożnik kategorii, plus 1 miejsce na test słabo znanej kategorii."""
    if limit <= 0 or not okazje:
        return []
    kat = rank.get("kategorie", {})

    def mn(o) -> float:
        return kat.get(_kategoria(o.produkt.kategoria), {}).get("mnoznik", 1.0)

    def znana(o) -> bool:
        return kat.get(_kategoria(o.produkt.kategoria), {}).get("postow", 0) >= min_postow

    kolejka = sorted(okazje, key=lambda o: (o.rabat * mn(o), o.oszczednosc), reverse=True)
    wybrane = kolejka[:limit]
    if limit >= 2 and rank.get("postow", 0) and all(znana(o) for o in wybrane):
        test = next((o for o in kolejka[limit:] if not znana(o)), None)
        if test is not None:
            wybrane[-1] = test  # eksploracja: sprawdzamy nową kategorię
    return wybrane


def limit_teraz(rank: dict, teraz: datetime, limit: int, min_postow: int = 5) -> int:
    """W godzinach, w których posty wyraźnie słabo idą, publikujemy o jeden mniej."""
    g = rank.get("godziny", {}).get(_godzina_pl(teraz.isoformat()))
    if g and g["postow"] >= min_postow and g["mnoznik"] < 0.7:
        return max(1, limit - 1)
    return limit


# ---------- 4. raport ----------

def _tabela(tytul: str, dane: dict, format_klucza=str) -> list[str]:
    if not dane:
        return []
    w = [f"\n### {tytul}\n", "| | mnożnik | postów | średnio pkt |", "|---|---|---|---|"]
    for nazwa, v in sorted(dane.items(), key=lambda x: x[1]["mnoznik"], reverse=True):
        w.append(f"| {format_klucza(nazwa)} | {v['mnoznik']} | {v['postow']} | {v['srednio']} |")
    return w


def raport(rank: dict, teraz: datetime, nazwa: str = "Okazje Dnia") -> str:
    w = [f"# {nazwa} – raport wyników", f"Stan na {teraz.replace(tzinfo=timezone.utc).astimezone(PL):%d.%m.%Y %H:%M}",
         f"\nPostów z wynikami (60 dni): **{rank['postow']}**, średnio **{rank['srednia']}** pkt.",
         "Punkty = polubienia + 2×komentarze + 4×zapisy + 4×udostępnienia + zasięg/200. "
         "Mnożnik > 1 = lepiej od średniej; automat częściej wybiera takie okazje."]
    if not rank["postow"]:
        w.append("\nJeszcze brak opublikowanych postów z wynikami – ranking zbuduje się sam po pierwszych publikacjach.")
        return "\n".join(w) + "\n"
    w += _tabela("Kategorie", rank["kategorie"])
    w += _tabela("Godziny publikacji (czas polski)", rank["godziny"], lambda h: f"{h}:00")
    w += _tabela("Sklepy", rank["sklepy"])
    w += _tabela("Wielkość rabatu", rank["rabaty"])
    w.append("\n### Najlepsze posty\n")
    w += [f"- {t['punkty']} pkt – nr {t['nr']} ({t['kanal']}, {t['kategoria']}): {t['tytul']}" for t in rank["top"]]
    slabe = [k for k, v in rank["kategorie"].items() if v["postow"] >= 5 and v["mnoznik"] < 0.7]
    mocne = kolejnosc_kategorii(rank)[:3]
    w.append("\n### Wnioski\n")
    w.append(f"- Najlepiej działają: {', '.join(mocne)} – warto dołączyć więcej sklepów z tych kategorii.")
    if slabe:
        w.append(f"- Słabo działają: {', '.join(slabe)} – można je wykluczyć w config.yaml (filtry).")
    return "\n".join(w) + "\n"


def zapisz_raport(rank: dict, teraz: datetime, cfg: dict, sciezka: str = "dane/raport.md") -> str:
    tekst = raport(rank, teraz, cfg.get("strona", {}).get("nazwa", "Okazje Dnia"))
    Path(sciezka).parent.mkdir(parents=True, exist_ok=True)
    Path(sciezka).write_text(tekst, encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):  # widoczne w GitHub Actions przy każdym przebiegu
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(tekst)
    return tekst


def wyslij_tygodniowy(tekst: str, teraz: datetime, cfg: dict) -> bool:
    """W poniedziałek przy pierwszym porannym przebiegu wysyła raport na maila marki.
    Wymaga sekretu GMAIL_APP_PASSWORD (hasło aplikacji Google dla skrzynki marki)."""
    haslo = os.environ.get("GMAIL_APP_PASSWORD")
    mail = cfg.get("strona", {}).get("firma", {}).get("email")
    lokalnie = teraz.replace(tzinfo=timezone.utc).astimezone(PL)
    if not (haslo and mail) or lokalnie.weekday() != 0 or lokalnie.hour >= 9:
        return False
    wiad = EmailMessage()
    wiad["Subject"] = f"Raport tygodniowy {cfg.get('strona', {}).get('nazwa', 'Okazje Dnia')} – {lokalnie:%d.%m.%Y}"
    wiad["From"] = wiad["To"] = mail
    wiad.set_content(tekst)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
            s.login(mail, haslo)
            s.send_message(wiad)
        print("• analiza: raport tygodniowy wysłany mailem")
        return True
    except Exception as e:
        print(f"  ! raport mailem: {e}")
        return False
