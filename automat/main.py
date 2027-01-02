"""Jeden przebieg automatu: pobierz feedy -> zapisz ceny -> znajdź okazje -> opublikuj."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import analiza, katalog as kat, pinterest, polecane, porady, produkty as karty, publishers, social, strona, tematy as tem
from .db import Baza
from .deals import znajdz_okazje
from .feeds import wczytaj_feed
from .writer import napisz_post


def uruchom(cfg: dict, teraz: datetime | None = None, na_sucho: bool = False) -> list:
    teraz = teraz or datetime.now(timezone.utc).replace(tzinfo=None)  # wszędzie UTC, strona przelicza na czas polski
    baza = Baza(cfg.get("baza", "dane/ceny.db"))

    produkty, wczytane = [], set()
    for feed in cfg["feedy"]:
        try:
            lista = wczytaj_feed(feed)
            print(f"• {feed['sklep']}: {len(lista)} produktów")
            produkty += lista
            if lista:
                wczytane.add(feed["sklep"])
        except Exception as e:  # jeden zepsuty feed nie zatrzymuje reszty
            print(f"! {feed['sklep']}: nie udało się wczytać feedu ({e})")

    s_cfg = cfg.get("social", {})
    plik_porad = cfg.get("porady", "porady.yaml")
    katalog = cfg.get("strona", {}).get("katalog", "docs")
    a_cfg = cfg.get("analiza", {})
    analiza_wl = a_cfg.get("wlaczona", True)
    if not na_sucho:
        social.sprawdz_meta()
        if analiza_wl:
            analiza.zbierz_wyniki(baza, teraz, a_cfg.get("mierz_dni", 14))
    if s_cfg.get("wlaczone", True) and not na_sucho:
        social.opublikuj_kolejke(baza, cfg, teraz)  # materiały z poprzednich przebiegów
        try:
            porady.zmierz(baza, teraz)
            porady.opublikuj(plik_porad, baza, cfg, teraz)
        except Exception as e:  # porada nie może zatrzymać reszty przebiegu
            print(f"! porady: {e}")

    rank = analiza.ranking(baza, teraz, a_cfg.get("ranking_dni", 60)) if analiza_wl else {}
    baza.zapisz_ceny(produkty, teraz)
    okazje = znajdz_okazje(baza, produkty, cfg.get("okazje", {}), teraz)
    limit = cfg.get("okazje", {}).get("max_postow_na_przebieg", 3)
    if analiza_wl:
        limit = analiza.limit_teraz(rank, teraz, limit)
        wybrane = analiza.dopasuj(okazje, rank, limit)
    else:
        wybrane = okazje[:limit]
    # zatwierdzone posty bez obniżki (polecane.yaml) mają pierwszeństwo i liczą się do tych samych limitów
    polec = polecane.wybierz(cfg.get("polecane", "polecane.yaml"), baza, produkty, teraz)
    wybrane = wybrane[:max(0, limit - len(polec))]
    # limit dzienny: nowe konto, które publikuje seriami, wygląda dla Instagrama i Facebooka jak spam
    dziennie = cfg.get("okazje", {}).get("max_postow_dziennie")
    z_porada = porady.dzien_porady(plik_porad, baza, teraz)
    if z_porada:  # w dniu z poradą jedna reklama zamiast dwóch
        dziennie = 1
    if dziennie is not None:
        dzis = len(baza.tytuly_od(teraz.replace(hour=0, minute=0, second=0, microsecond=0)))
        polec = polec[:max(0, dziennie - dzis)]
        wybrane = wybrane[:max(0, dziennie - dzis - len(polec))]
    if not polec and not wybrane:  # sprawdzona obniżka ma pierwszeństwo przed zwykłym produktem
        polec = polecane.z_listy(cfg.get("posty", "posty.yaml"), baza, produkty, rank, teraz, 1 if z_porada else 2)
    print(f"• znalezione okazje: {len(okazje)}, publikuję: {len(wybrane)}")

    for o, w in polec:
        nr = baza.zapisz_publikacje(o, polecane.tekst(o, w), teraz)
        print(f"• polecane: nr {nr} {o.produkt.tytul}, {o.produkt.cena} zł")
        if s_cfg.get("wlaczone", True):
            try:
                polecane.przygotuj(o, w, nr, katalog)
            except Exception as e:  # bez materiałów nic nie publikujemy na socialach
                print(f"  ! polecane: {e}")
                continue
            social.zakolejkuj(baza, s_cfg, nr, teraz)

    kanaly = cfg.get("kanaly", {})
    for o in wybrane:
        tekst = napisz_post(o, cfg)
        print("\n" + "-" * 60 + f"\n{tekst}\n" + "-" * 60)
        nr = baza.zapisz_publikacje(o, tekst, teraz)
        p = o.produkt
        if s_cfg.get("wlaczone", True):
            folder = social.przygotuj(
                {"nr": nr, "tytul": p.tytul, "cena": p.cena, "cena_odniesienia": o.cena_odniesienia,
                 "rabat": o.rabat, "zdjecie": p.zdjecie, "kategoria": p.kategoria, "marka": p.marka,
                 "wiecej_zdjec": p.wiecej_zdjec, "sklep": p.sklep},
                tekst, katalog, cfg.get("strona", {}).get("nazwa", "Okazje Dnia"))
            print(f"  materiały na social media: {folder}")
            social.zakolejkuj(baza, s_cfg, nr, teraz)
        if not na_sucho:
            if kanaly.get("telegram", True):
                publishers.telegram(tekst, p.zdjecie)
            # na Facebooka trafia link od razu tylko wtedy, gdy nie publikujemy tam grafik
            if kanaly.get("facebook", True) and not s_cfg.get("facebook"):
                publishers.facebook(tekst, p.url)

    na_stronie: set[str] = set()
    publikacje = baza.ostatnie_publikacje(cfg.get("strona", {}).get("ile_na_stronie", 120))
    if kanaly.get("strona", True):
        strona_cfg = dict(cfg.get("strona", {}), ranking_kategorii=analiza.kolejnosc_kategorii(rank),
                          historia={r["klucz"]: baza.wykres(r["klucz"], teraz) for r in publikacje if r["rabat"]})
        # tylko sklepy z wczytanym feedem: awaria feedu nie może oznaczyć wszystkiego jako wyprzedane
        w_feedzie = {p.klucz for p in produkty}
        strona_cfg["niedostepne"] = {r["klucz"] for r in publikacje if r["klucz"].split(":")[0] in wczytane and r["klucz"] not in w_feedzie}
        try:
            strona_cfg["kody"] = strona.kody(cfg.get("kody", "kody.yaml"), teraz)
        except Exception as e:
            print(f"! kody rabatowe: {e}")
        strona_cfg["katalog_produktow"] = kat.wybierz(cfg.get("katalog", "katalog.yaml"), produkty,
                                                      {r["klucz"] for r in publikacje}, teraz)
        try:
            tematy = tem.dobierz(cfg.get("tematy", "tematy.yaml"), produkty, cfg.get("tabele", "tabele.yaml"))
        except Exception as e:
            tematy = []
            print(f"! strony tematyczne: {e}")
        strona_cfg["tematy"] = [(t["adres"], t["nazwa"]) for t in tematy]
        strona_cfg["temat_produktu"] = tem.temat_produktu(tematy)
        strona_cfg["miniatury"] = kat.miniatury([*publikacje, *strona_cfg["katalog_produktow"],
                                                 *(w for t in tematy for w in t["pozycje"])], katalog)
        strona_cfg["filmy"] = kat.filmy(publikacje, katalog)
        na_stronie = {r["klucz"] for r in [*publikacje, *strona_cfg["katalog_produktow"]]}
        wpisy = karty.opisy(cfg.get("posty", "posty.yaml"), cfg.get("polecane", "polecane.yaml"))
        try:
            # własne opisy tylko na podstrony; Pinterest i posty dalej biorą teksty z postów
            opisane = {k: {**wpisy.get(k, {}), **w} for k, w in karty.opisy(cfg.get("opisy", "opisy.yaml")).items()}
            strona_cfg["adresy_produktow"] = karty.zapisz(
                publikacje, strona_cfg, katalog, teraz, lambda k: baza.wykres(k, teraz, 365), produkty, {**wpisy, **opisane})
        except Exception as e:  # przerwany przebieg nie zapisałby, co już wyszło na socialach
            print(f"! podstrony produktów: {e}")
        try:
            tem.zapisz(tematy, strona_cfg, katalog, teraz, strona_cfg.get("adresy_produktow", {}))
        except Exception as e:
            print(f"! strony tematyczne: {e}")
        try:
            pinterest.zapisz([r for r in publikacje if r["klucz"] not in strona_cfg["niedostepne"]], strona_cfg, katalog, strona_cfg.get("adresy_produktow", {}), wpisy,
                             tematy=tematy, teraz=teraz)
        except Exception as e:
            print(f"! kanał dla Pinteresta: {e}")
        publishers.strona(publikacje, strona_cfg, katalog, teraz)
    # pliki graficzne/filmy trzymamy tylko dla produktów widocznych na stronie
    social.sprzataj_media(katalog, {r["nr"] for r in publikacje[: s_cfg.get("trzymaj_media_dla", 60)]})
    baza.sprzataj(teraz, zostaw=na_stronie)
    if analiza_wl and not na_sucho:
        tekst = analiza.zapisz_raport(rank, teraz, cfg)
        analiza.wyslij_tygodniowy(tekst, teraz, cfg)
    return wybrane


def main() -> None:
    ap = argparse.ArgumentParser(description="Automat promocji")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--na-sucho", action="store_true", help="nie wysyłaj na Telegram/Facebook")
    ap.add_argument("--data", help="udawana data przebiegu RRRR-MM-DD (do testów)")
    a = ap.parse_args()
    cfg = yaml.safe_load(Path(a.config).read_text(encoding="utf-8"))
    teraz = datetime.fromisoformat(a.data + "T12:00:00") if a.data else None
    uruchom(cfg, teraz, a.na_sucho)


if __name__ == "__main__":
    main()
