from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from automat import writer
from automat.db import Baza
from automat.deals import znajdz_okazje
from automat.feeds import Produkt, link_afiliacyjny, parsuj_cene, parsuj_ceneo, parsuj_csv, parsuj_google, porzadkuj_kategorie

TERAZ = datetime(2026, 12, 18, 12)
CFG = {"min_dni_historii": 7, "min_rabat_proc": 15, "filtry": {}}


@pytest.mark.parametrize("tekst,oczekiwane", [
    ("199.99 PLN", 199.99), ("1 299,99 zł", 1299.99), ("1.299,50", 1299.5),
    ("1,299.50", 1299.5), ("", None), ("0 PLN", None), ("abc", None),
])
def test_parsuj_cene(tekst, oczekiwane):
    assert parsuj_cene(tekst) == oczekiwane


def test_feed_google_promocja_i_brak_towaru():
    xml = b"""<rss xmlns:g="http://base.google.com/ns/1.0"><channel>
    <item><g:id>1</g:id><g:title>A</g:title><g:link>https://x/1</g:link><g:price>100 PLN</g:price><g:sale_price>80 PLN</g:sale_price></item>
    <item><g:id>2</g:id><g:title>B</g:title><g:link>https://x/2</g:link><g:price>50 PLN</g:price><g:availability>out of stock</g:availability></item>
    </channel></rss>"""
    p = parsuj_google(xml, "S")
    assert len(p) == 1 and p[0].cena == 80 and p[0].cena_sklepu_przed == 100


def test_feed_ceneo():
    xml = b"""<offers><group><o id="7" url="https://x/7" price="49,90" avail="1"><cat>Dom</cat>
    <name>Lampa</name><imgs><main url="https://x/7.jpg"/></imgs></o>
    <o id="8" url="https://x/8" price="10" avail="99"><name>Brak</name></o></group></offers>"""
    p = parsuj_ceneo(xml, "S")
    assert [(x.id, x.cena, x.zdjecie) for x in p] == [("7", 49.9, "https://x/7.jpg")]


def test_feed_csv_srednik():
    p = parsuj_csv("id;title;url;price;old_price\n1;Krzesło;https://x/1;99,00;150\n".encode(), "S")
    assert p[0].cena == 99 and p[0].cena_sklepu_przed == 150


def test_link_afiliacyjny():
    assert link_afiliacyjny("https://s.pl/a?b=1", "https://n/k?aff=9&url={url}") == \
        "https://n/k?aff=9&url=https%3A%2F%2Fs.pl%2Fa%3Fb%3D1"
    assert link_afiliacyjny("https://s.pl/a", None) == "https://s.pl/a"


def _baza_z_historia(tmp_path, ceny, dni=10):
    b = Baza(tmp_path / "t.db")
    for d in range(dni, 0, -1):
        b.zapisz_ceny([Produkt("S", k, k, "https://x/" + k, c) for k, c in ceny.items()], TERAZ - timedelta(days=d))
    return b


def test_okazja_tylko_przy_prawdziwej_obnizce(tmp_path):
    b = _baza_z_historia(tmp_path, {"duzy": 100, "maly": 100})
    dzis = [Produkt("S", "duzy", "duzy", "u", 80), Produkt("S", "maly", "maly", "u", 95)]
    b.zapisz_ceny(dzis, TERAZ)
    ok = znajdz_okazje(b, dzis, CFG, TERAZ)
    assert [o.produkt.id for o in ok] == ["duzy"] and ok[0].rabat == 20


def test_za_krotka_historia_nie_daje_okazji(tmp_path):
    b = _baza_z_historia(tmp_path, {"x": 100}, dni=3)
    assert znajdz_okazje(b, [Produkt("S", "x", "x", "u", 50)], CFG, TERAZ) == []


def test_przekreslona_cena_sklepu_tylko_gdy_wlaczone(tmp_path):
    b = Baza(tmp_path / "t.db")
    p = [Produkt("S", "x", "x", "u", 70, cena_sklepu_przed=100)]
    assert znajdz_okazje(b, p, CFG, TERAZ) == []
    ok = znajdz_okazje(b, p, {**CFG, "ufaj_cenom_sklepu": True}, TERAZ)
    assert ok[0].zrodlo == "sklep" and ok[0].rabat == 30


def test_nie_powtarza_tej_samej_okazji(tmp_path):
    b = _baza_z_historia(tmp_path, {"x": 100})
    p = [Produkt("S", "x", "x", "u", 80)]
    o = znajdz_okazje(b, p, CFG, TERAZ)[0]
    b.zapisz_publikacje(o, "post", TERAZ)
    jutro = TERAZ + timedelta(days=1)
    assert znajdz_okazje(b, p, CFG, jutro) == []                                   # ta sama cena – pomijamy
    assert len(znajdz_okazje(b, [Produkt("S", "x", "x", "u", 70)], CFG, jutro)) == 1  # spadła dalej – publikujemy


def test_filtry(tmp_path):
    b = _baza_z_historia(tmp_path, {"kabel": 100, "drogi": 100})
    p = [Produkt("S", "kabel", "Kabel USB", "u", 50), Produkt("S", "drogi", "Lampa", "u", 50)]
    cfg = {**CFG, "filtry": {"wyklucz_slowa": ["kabel"], "max_cena": 40}}
    assert znajdz_okazje(b, p, cfg, TERAZ) == []


def test_post_ma_oznaczenie_reklamy_bez_claude(tmp_path, monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(k, raising=False)
    b = _baza_z_historia(tmp_path, {"x": 100})
    o = znajdz_okazje(b, [Produkt("S", "x", "Lampa", "https://aff/x", 80)], CFG, TERAZ)[0]
    post = writer.napisz_post(o, {})
    assert "80,00 zł" in post and "−20%" in post and "https://aff/x" in post and "#reklama" in post


def test_post_z_claude_i_powrot_do_szablonu(tmp_path, monkeypatch):
    import anthropic
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    b = _baza_z_historia(tmp_path, {"x": 100})
    o = znajdz_okazje(b, [Produkt("S", "x", "Lampa", "https://aff/x", 80)], CFG, TERAZ)[0]
    wywolania = []

    def falszywe_create(self, **kw):
        wywolania.append(kw)
        return SimpleNamespace(stop_reason=odp_stop, content=[SimpleNamespace(type="text", text="Lampa taniej!")])

    monkeypatch.setattr(anthropic.resources.beta.messages.Messages, "create", falszywe_create)
    odp_stop = "end_turn"
    assert writer.napisz_post(o, {}).startswith("Lampa taniej!")
    assert wywolania[0]["model"] == "claude-opus-5-5" and wywolania[0]["fallbacks"] == "default"
    odp_stop = "refusal"
    assert writer.napisz_post(o, {}).startswith("Lampa")


def test_materialy_social(tmp_path, monkeypatch):
    import shutil
    from PIL import Image
    from automat import social
    monkeypatch.setattr(social, "pobierz_zdjecie", lambda u: Image.new("RGBA", (800, 700), "white") if u else None)
    o = {"nr": 7, "tytul": "Lampa stojąca LED " * 4, "cena": 199.0, "cena_odniesienia": 259.0,
         "rabat": 23.2, "zdjecie": "x", "wiecej_zdjec": ("y",), "sklep": "s", "kategoria": "Dom > Oświetlenie", "marka": "Jasno"}
    folder = social.przygotuj(o, "Lampa taniej!\n\n👉 https://aff/x\n#reklama", tmp_path)
    from PIL import Image
    assert Image.open(folder / "post.png").size == (1080, 1350)
    assert Image.open(folder / "story.png").size == (1080, 1920)
    opis = (folder / "opis.txt").read_text()
    assert opis.startswith("[REKLAMA] Lampa taniej!") and "nr 7" in opis and "#reklama" in opis
    assert "https://aff/x" not in opis and "#oświetlenie" in opis
    if shutil.which("ffmpeg"):
        assert (folder / "film.mp4").stat().st_size > 10_000
    bez = social.przygotuj(dict(o, nr=8, zdjecie=""), "a\n\nb", tmp_path)  # bez zdjęcia: sama grafika
    assert (bez / "post.png").exists() and not (bez / "film.mp4").exists()
    social.sprzataj_media(tmp_path, set())
    assert not folder.exists()


def test_kolejka_social(tmp_path):
    b = _baza_z_historia(tmp_path, {"x": 100})
    o = znajdz_okazje(b, [Produkt("S", "x", "Lampa", "https://aff/x", 80)], CFG, TERAZ)[0]
    nr = b.zapisz_publikacje(o, "post", TERAZ)
    b.dodaj_do_kolejki(nr, "instagram", TERAZ)
    assert b.kolejka_do_publikacji((TERAZ - timedelta(minutes=1)).isoformat()) == []
    kol = b.kolejka_do_publikacji((TERAZ + timedelta(minutes=20)).isoformat())
    assert [(r["nr"], r["kanal"], r["url"]) for r in kol] == [(nr, "instagram", "https://aff/x")]
    b.oznacz_social(nr, "instagram", "opublikowano")
    assert b.kolejka_do_publikacji((TERAZ + timedelta(minutes=20)).isoformat()) == []


# ---------- analiza wyników ----------

def _post(b, klucz, kategoria, rabat_cena, wyniki, kiedy, kanal="instagram"):
    from automat.deals import Okazja
    p = Produkt("S", klucz, klucz, "https://aff/" + klucz, rabat_cena, kategoria=kategoria)
    b.zapisz_ceny([p], kiedy)
    nr = b.zapisz_publikacje(Okazja(p, 100.0, None, 10, "monitoring"), "post", kiedy)
    b.dodaj_do_kolejki(nr, kanal, kiedy)
    b.oznacz_social(nr, kanal, "opublikowano", f"id{nr}", kiedy)
    b.zapisz_wynik(nr, kanal, wyniki, kiedy)
    return nr


def test_zbieranie_wynikow_z_graph(tmp_path):
    from automat import analiza
    b = Baza(tmp_path / "t.db")
    nr = _post(b, "a", "AGD", 70, {}, TERAZ - timedelta(days=1))

    def graph(metoda, sciezka, **dane):
        assert sciezka == f"id{nr}/insights"
        return {"data": [{"name": "reach", "values": [{"value": 1000}]},
                         {"name": "saved", "values": [{"value": 7}]},
                         {"name": "likes", "values": [{"value": 20}]}]}

    assert analiza.zbierz_wyniki(b, TERAZ, graph=graph) == 1
    r = b.wyniki_postow(TERAZ - timedelta(days=5))[0]
    assert (r["zasieg"], r["zapisy"], r["polubienia"], r["kategoria"]) == (1000, 7, 20, "AGD")


def test_ranking_wybor_i_eksploracja(tmp_path):
    from automat import analiza
    from automat.deals import Okazja
    b = Baza(tmp_path / "t.db")
    for i in range(4):
        _post(b, f"agd{i}", "Małe AGD do kuchni", 70, {"polubienia": 50, "zapisy": 10}, TERAZ - timedelta(days=i + 1))
        _post(b, f"nar{i}", "Narzędzia", 70, {"polubienia": 2}, TERAZ - timedelta(days=i + 1))
    rank = analiza.ranking(b, TERAZ)
    assert rank["postow"] == 8
    assert rank["kategorie"]["Kuchnia"]["mnoznik"] > 1 > rank["kategorie"]["Narzędzia"]["mnoznik"]
    assert analiza.kolejnosc_kategorii(rank)[0] == "Kuchnia"

    def ok(klucz, kat, cena):
        return Okazja(Produkt("S", klucz, klucz, "u", cena, kategoria=kat), 100.0, None, 10, "monitoring")

    okazje = [ok("n1", "Narzędzia", 60), ok("a1", "Kuchnia", 75), ok("a2", "Kuchnia", 76), ok("z1", "Zabawki", 80)]
    wybrane = [o.produkt.id for o in analiza.dopasuj(okazje, rank, 3)]
    # AGD wygrywa mimo mniejszego rabatu, a ostatnie miejsce dostaje nieznana kategoria (test)
    assert wybrane[:2] == ["a1", "a2"] and wybrane[2] == "z1"
    tekst = analiza.raport(rank, TERAZ)
    assert "Kuchnia" in tekst and "Najlepiej działają" in tekst


def test_bez_wynikow_dziala_jak_wczesniej(tmp_path):
    from automat import analiza
    b = Baza(tmp_path / "t.db")
    rank = analiza.ranking(b, TERAZ)
    assert rank["postow"] == 0 and analiza.kolejnosc_kategorii(rank) == []
    assert "brak opublikowanych postów" in analiza.raport(rank, TERAZ)
    assert analiza.zbierz_wyniki(b, TERAZ, graph=lambda *a, **k: {}) == 0


def test_porzadkuj_kategorie():
    assert porzadkuj_kategorie("Sprzęt AGD\\Małe AGD\\Opiekacze") == "Sprzęt AGD > Małe AGD > Opiekacze"
    assert porzadkuj_kategorie("Dom i ogród &gt; Lampy") == "Dom i ogród > Lampy"
    assert porzadkuj_kategorie("Leifheit > Czysty dom", "Leifheit") == "Czysty dom"
    assert porzadkuj_kategorie("") == ""


def test_ten_sam_produkt_w_dwoch_sklepach(tmp_path):
    b = Baza(tmp_path / "c.db")
    teraz = datetime(2026, 7, 1, 12)
    pr = lambda sklep, cena: Produkt(sklep, "1", "Robot ETA 100", "https://x", cena)
    for i in range(1, 11):
        b.zapisz_ceny([pr("a", 200), pr("b", 200)], teraz - timedelta(days=i))
    cfg = {"min_dni_historii": 7, "min_rabat_proc": 15}
    ok = znajdz_okazje(b, [pr("a", 150), pr("b", 140)], cfg, teraz)
    assert [o.produkt.sklep for o in ok] == ["b"]
    b.zapisz_publikacje(ok[0], "t", teraz)
    assert znajdz_okazje(b, [pr("a", 140)], cfg, teraz + timedelta(days=1)) == []


def test_limit_dzienny(tmp_path, monkeypatch):
    from automat import main
    monkeypatch.setattr(main, "napisz_post", lambda o, cfg: "tekst")
    b = Baza(tmp_path / "c.db")
    teraz = datetime(2026, 7, 10, 8)
    stare = [Produkt("a", str(n), f"Produkt {n}", "https://x", 200) for n in range(5)]
    for i in range(1, 11):
        b.zapisz_ceny(stare, teraz - timedelta(days=i))
    tanie = [Produkt("a", str(n), f"Produkt {n}", "https://x", 100) for n in range(5)]
    monkeypatch.setattr(main, "wczytaj_feed", lambda f: tanie)
    cfg = {"baza": str(tmp_path / "c.db"), "feedy": [{"sklep": "a"}], "social": {"wlaczone": False},
           "analiza": {"wlaczona": False}, "strona": {"katalog": str(tmp_path / "docs")}, "kanaly": {"strona": False},
           "okazje": {"max_postow_na_przebieg": 1, "max_postow_dziennie": 2}}
    ile = [len(main.uruchom(cfg, teraz + timedelta(hours=h), na_sucho=True)) for h in (0, 3, 6)]
    assert ile == [1, 1, 0]
    for p in tanie:  # następnego dnia limit liczy się od nowa (nowa, niższa cena)
        p.cena = 80
    assert len(main.uruchom(cfg, teraz + timedelta(hours=24), na_sucho=True)) == 1


def test_polecane(tmp_path, monkeypatch):
    from automat import main, polecane
    lista = tmp_path / "polecane.yaml"
    lista.write_text("""
- {od: "2026-12-22 06:00", sklep: a, id: "1", haslo: H, nazwa: N, fakty: [Fakt A, Fakt B], tagi: [dom]}
- {od: "2026-12-22 14:00", sklep: a, id: "2", haslo: H2, nazwa: N2, fakty: [Fakt C], tagi: [dom]}
- {od: "2026-12-22 14:00", sklep: a, id: "brak", haslo: H3, nazwa: N3, fakty: [Fakt D], tagi: [dom]}
""", encoding="utf-8")
    monkeypatch.setattr(main, "wczytaj_feed", lambda f: [Produkt("a", n, f"P{n}", "https://x/k", 199) for n in "12"])
    zrobione = []
    monkeypatch.setattr(polecane, "przygotuj", lambda o, w, nr, kat: zrobione.append(nr))
    cfg = {"baza": str(tmp_path / "c.db"), "polecane": str(lista), "feedy": [{"sklep": "a"}],
           "social": {"wlaczone": True, "instagram": "film", "facebook": "zdjecie"}, "analiza": {"wlaczona": False},
           "strona": {"katalog": str(tmp_path / "docs")}, "okazje": {"max_postow_na_przebieg": 1, "max_postow_dziennie": 2}}
    for godz, ile in ((4, 0), (5, 1), (8, 1), (14, 2), (17, 2)):  # UTC; w Polsce o godzinę później
        main.uruchom(cfg, datetime(2026, 12, 22, godz, 17), na_sucho=True)
        assert len(zrobione) == ile, godz
    b = Baza(tmp_path / "c.db")
    assert len(b.kolejka_do_publikacji("2027")) == 4
    html_ = (tmp_path / "docs" / "index.html").read_text(encoding="utf-8")
    assert "polecane</span>" in html_ and "taniej</strong>" not in html_ and "zwykle ok." not in html_
    assert "%)" not in (tmp_path / "docs" / "feed.xml").read_text(encoding="utf-8")
    o = polecane.Okazja(Produkt("a", "1", "P1", "https://x/k", 199), 199, None, 0, "polecane")
    opis = polecane.opis(o, {"haslo": "H", "nazwa": "N", "fakty": ["Fakt A"], "tagi": ["dom"]}, 7)
    assert polecane._rodzaj("Robot sprzątający Roomba 115", "iRobot") == "Robot sprzątający"
    assert opis.startswith("[REKLAMA] N\nH.\n\n• Fakt A") and "Link w bio: okazje-dnia.pl, produkt nr 7." in opis and "#reklama" in opis


def test_nazwy_kategorii_na_stronie():
    from automat.strona import _kategoria
    assert _kategoria("Dom i ogród > Oświetlenie > Lampy") == _kategoria("Style oświetlenia > X") == "Lampy"
    assert _kategoria("Inteligentna kuchnia > Kubki") == "Kuchnia"
    assert _kategoria("Sprzęt AGD > Małe AGD do kuchni > Frytownice") == "Kuchnia"
    assert _kategoria("Narzędzia > Wiertarki") == "Narzędzia" and _kategoria(None) == "Inne"


def test_strona_z_wykresem(tmp_path):
    from automat import strona
    b = _baza_z_historia(tmp_path, {"a": 200.0})
    klucz = b.c.execute("SELECT klucz FROM ceny LIMIT 1").fetchone()[0]
    ostatni = datetime.fromisoformat(b.c.execute("SELECT MAX(dzien) FROM ceny").fetchone()[0])
    h = b.wykres(klucz, ostatni)
    assert len(h) >= 7 and strona._wykres(h[:3]) == ""
    w = dict(nr=1, klucz=klucz, kiedy="2026-07-01T10:00:00", cena=150.0, tytul="A <b>", tekst="t", url="https://x",
             zdjecie="", cena_odniesienia=200.0, rabat=25.0, sklep="s", kategoria="AGD")
    for ile in (0, 1, 3, 4, 9):
        h_ = strona.generuj([dict(w, nr=n + 1) for n in range(ile)], {"historia": {klucz: h}}, ostatni)
        assert all(h_.count(f'id="p{n + 1}"') == 1 for n in range(ile)) and "A <b>" not in h_
        assert ("<svg viewBox=\"0 0 300 58\"" in h_) == (ile > 0) and ('class="top"' in h_) == (ile >= 4)


def test_godzina_na_stronie_jest_polska():
    from automat import strona
    assert "Ostatnia aktualizacja: 22.12.2026, 00:32" in strona.generuj([], {}, datetime(2026, 12, 21, 23, 32))


def test_facebook_dostaje_link_do_sklepu(monkeypatch):
    from automat import social
    wyslane = {}
    monkeypatch.setenv("FB_PAGE_ID", "1"); monkeypatch.setenv("FB_PAGE_TOKEN", "t")
    monkeypatch.setattr(social, "_graph", lambda m, s, **k: wyslane.update(k) or {"id": "5"})
    podpis = social.opis({"nr": 3, "kategoria": "", "marka": ""}, "Tekst\n\nlink")
    social.facebook_zdjecie("https://x/post.png", podpis, "https://sklep/p")
    tresc = " ".join(map(str, wyslane.values()))
    assert "Do sklepu: https://sklep/p" in tresc and "Link w bio" not in tresc and "produkt nr 3" in tresc


def test_strona_ma_oznaczenie_reklamy_bez_prowizji():
    from automat import strona
    d = datetime(2026, 12, 22)
    s = strona.generuj([], {}, d)
    assert "Reklama. Linki do sklepów są" in s
    assert "prowizj" not in (s + "".join(strona.podstrony({}, d).values())).lower()


def test_zdjecie_na_instagram_po_filmie(tmp_path, monkeypatch):
    from automat import social
    from automat.deals import Okazja
    b = Baza(tmp_path / "t.db")
    p = Produkt("S", "a", "Lampa", "https://aff/x", 100.0)
    nr = b.zapisz_publikacje(Okazja(p, 100.0, None, 0, "polecane"), "t", TERAZ)
    folder = tmp_path / "docs" / "media" / f"nr{nr}"
    folder.mkdir(parents=True)
    for f in ("opis.txt", "film.mp4", "post.png"):
        (folder / f).write_text("x")
    wyslane = []
    monkeypatch.setattr(social, "instagram", lambda u, o, film: wyslane.append((u.split("/")[-1], film)) or "id")
    monkeypatch.setattr(social, "facebook_zdjecie", lambda u, o, l: wyslane.append(("fb", False)) or "id")
    monkeypatch.setattr(social, "facebook_rolka", lambda f, o, l: wyslane.append(("rolka", f.exists())) or "id")
    s = {"instagram": "film", "facebook": "zdjecie", "facebook_rolka": True, "zdjecie_po_godz": 5}
    cfg = {"social": s, "strona": {"adres_strony": "https://x", "katalog": str(tmp_path / "docs")}}
    social.zakolejkuj(b, s, nr, TERAZ)
    social.opublikuj_kolejke(b, cfg, TERAZ + timedelta(hours=3))
    assert sorted(wyslane) == [("film.mp4", True), ("rolka", True)]
    social.opublikuj_kolejke(b, cfg, TERAZ + timedelta(hours=5, minutes=40))
    social.opublikuj_kolejke(b, cfg, TERAZ + timedelta(hours=9))
    assert sorted(wyslane[2:]) == [("fb", False), ("post.png", False)]


def test_facebook_rolka(tmp_path, monkeypatch):
    from automat import social
    monkeypatch.setenv("FB_PAGE_ID", "1")
    monkeypatch.setenv("FB_PAGE_TOKEN", "t")
    monkeypatch.setattr(social, "_token", lambda: "t")
    monkeypatch.setattr(social.time, "sleep", lambda s: None)
    kroki, statusy, adres = [], ["processing", "ready"], ["https://rupload.facebook.com/video-upload/9"]

    def graph(m, sciezka, **k):
        if m == "GET":
            return {"status": {"video_status": statusy.pop(0)}}
        kroki.append((sciezka, k))
        return {"video_id": "9", "upload_url": adres[0]}
    monkeypatch.setattr(social, "_graph", graph)
    monkeypatch.setattr(social.requests, "post", lambda u, **k: kroki.append((u, k)) or SimpleNamespace(ok=True))
    f = tmp_path / "film.mp4"
    f.write_bytes(b"12345")
    podpis = social.opis({"nr": 3, "kategoria": "", "marka": ""}, "Tekst\n\nlink")
    assert social.facebook_rolka(f, podpis, "https://sklep/p") == "9"
    assert [k[1].get("upload_phase") for k in kroki] == ["start", None, "finish"]
    assert kroki[1][1]["headers"]["file_size"] == "5" and kroki[1][1]["data"] == b"12345"
    assert kroki[2][1]["video_state"] == "PUBLISHED" and "Do sklepu: https://sklep/p" in kroki[2][1]["description"]
    statusy[:] = ["error"]
    assert social.facebook_rolka(f, podpis, "l") is False
    adres[0] = "https://inny.example/x"  # klucz nie może wyjść poza Facebooka
    kroki.clear()
    assert social.facebook_rolka(f, podpis, "l") is False and len(kroki) == 1


def test_katalog_na_stronie(tmp_path, monkeypatch):
    from PIL import Image
    from automat import katalog, strona
    monkeypatch.setattr(katalog, "pobierz_zdjecie", lambda u: Image.new("RGBA", (1200, 900)) if "ok" in u else None)
    P = [Produkt("S", str(n), f"Rzecz {n}***DOPISEK", f"https://aff/{n}", 50.0 + n, zdjecie=f"https://ok/{n}") for n in range(6)]
    P[5].zdjecie = "https://zle/5"
    (tmp_path / "k.yaml").write_text("- S:0\n- S:1\n- S:2\n- S:3\n- S:5\n- S:nieistnieje\n")
    k = katalog.wybierz(tmp_path / "k.yaml", P, {"S:1"}, TERAZ)
    assert [w["klucz"] for w in k] == ["S:0", "S:2", "S:3", "S:5"] and k[0]["tytul"] == "Rzecz 0"
    (tmp_path / "mini").mkdir()
    (tmp_path / "mini" / "stare.jpg").write_text("x")
    m = katalog.miniatury(k, tmp_path)
    assert len(m) == 3 and len(list((tmp_path / "mini").glob("*"))) == 3
    assert Image.open(tmp_path / m["https://ok/0"]).size == (480, 360)
    h = strona.generuj([], {"katalog_produktow": k, "miniatury": m}, TERAZ)
    assert "mini/" in h and "https://zle/5" in h and "nr 0" not in h and 'id="p0"' not in h and "polecane</span>" not in h


def test_posty_z_listy(tmp_path):
    from automat import polecane
    b = Baza(tmp_path / "t.db")
    K = {"a": "Małe AGD do kuchni", "b": "Małe AGD do kuchni", "c": "Lampy", "d": "Świeże pranie"}
    P = [Produkt("S", i, i, "u", 50.0, kategoria=k) for i, k in K.items()]
    b.zapisz_ceny(P, datetime(2026, 12, 24, 5))
    f = tmp_path / "p.yaml"
    f.write_text('start: "2026-12-24"\nposty:\n' + "".join(f'- {{sklep: S, id: "{i}"}}\n' for i in K))
    rank = {"kategorie": {"Pranie": {"mnoznik": 1.8}}}

    def krok(dzien, godz):  # godziny w UTC, zimą w Polsce jest o jedną więcej
        t = datetime(2026, 12, dzien, godz)
        w = polecane.z_listy(f, b, P, rank, t)
        for o, _ in w:
            b.zapisz_publikacje(o, "", t)
        return [o.produkt.id for o, _ in w]

    assert krok(23, 9) == []            # przed startem
    assert krok(24, 4) == []            # przed 6:00
    assert krok(24, 6) == ["a"]         # rano pierwszy z listy
    assert krok(24, 9) == []            # drugi dopiero po 14:00
    assert krok(24, 15) == ["d"]        # po południu najlepszy dział
    assert krok(24, 18) == []           # najwyżej dwa dziennie
    assert krok(25, 6) == ["b"]
    assert krok(25, 15) == ["c"]
    assert krok(26, 6) == []            # lista się skończyła


def test_relacje(tmp_path, monkeypatch):
    from automat import social
    monkeypatch.setenv("FB_PAGE_TOKEN", "t"); monkeypatch.setenv("FB_PAGE_ID", "S"); monkeypatch.setenv("IG_USER_ID", "I")
    monkeypatch.setattr(social, "_token", lambda: "t")
    wywolania = []

    def graph(metoda, sciezka, **d):
        wywolania.append((sciezka, d.get("media_type") or d.get("upload_phase")))
        if d.get("upload_phase") == "start":
            return {"video_id": "V", "upload_url": "https://rupload.facebook.com/x"}
        return {"id": "K", "status_code": "FINISHED", "post_id": "P"}

    class Odp:
        ok = True

    wyslane = []
    monkeypatch.setattr(social, "_graph", graph)
    monkeypatch.setattr(social.requests, "post", lambda u, **k: wyslane.append((u, k["headers"]["file_size"])) or Odp())
    f = tmp_path / "film.mp4"
    f.write_bytes(b"12345")
    assert social.instagram_relacja("https://x/film.mp4") == "K"
    assert ("I/media", "STORIES") in wywolania and ("I/media_publish", None) in wywolania
    assert social.facebook_relacja(f) == "P" and wyslane == [("https://rupload.facebook.com/x", "5")]
    assert wywolania[-1] == ("S/video_stories", "finish")

    b = Baza(tmp_path / "t.db")
    nr = _post(b, "a", "AGD", 70, {}, TERAZ)
    social.zakolejkuj(b, {"instagram": "film", "facebook_rolka": True, "facebook": "zdjecie", "zdjecie_po_godz": 5, "relacje": True}, nr, TERAZ)
    kanaly = lambda t: {r["kanal"] for r in b.kolejka_do_publikacji(t.isoformat())}
    assert not any(k.startswith("relacja") for k in kanaly(TERAZ + timedelta(hours=1)))
    assert {"relacja_instagram", "relacja_facebook"} <= kanaly(TERAZ + timedelta(hours=6))
    b.oznacz_social(nr, "relacja_instagram", "opublikowano", "K", TERAZ)
    assert all(r["kanal"] != "relacja_instagram" for r in b.posty_do_pomiaru(TERAZ - timedelta(days=1)))


def test_podstrony_produktow(tmp_path):
    from types import SimpleNamespace as P
    from automat import produkty as k
    eta = P(klucz="a:1", sklep="a", tytul="Robot żółty ETA124890000", cena=499.0, url="https://x/1", marka="ETA")
    eta2 = P(klucz="b:9", sklep="b", tytul="Robot ETA Rover 124890000", cena=450.0, url="https://x/9", marka="ETA")
    lampa = P(klucz="a:2", sklep="a", tytul="Lampa <Dori> 123456789", cena=110.4, url="https://x/2", marka="")
    assert [p.sklep for p in k.w_sklepach(eta.tytul, [eta, eta2, lampa])] == ["b", "a"]
    assert k.w_sklepach(lampa.tytul, [lampa]) == []  # kod liczy się tylko przy marce ETA
    wiersz = lambda p, nr=0: {"nr": nr, "klucz": p.klucz, "kiedy": "2026-12-22T06:00:00", "cena": p.cena, "url": p.url, "tytul": p.tytul,
                              "tekst": "", "zdjecie": "https://x/z.jpg", "cena_odniesienia": None, "rabat": 0, "sklep": p.sklep, "kategoria": "Lampy"}
    cfg = {"adres_strony": "https://okazje-dnia.pl", "katalog_produktow": [wiersz(lampa)]}
    hist = {"a:1": [("2026-12-20", 520.0), ("2026-12-21", 520.0), ("2026-12-22", 499.0)], "a:2": [("2026-12-20", 110.4)]}
    (tmp_path / "produkt").mkdir()
    (tmp_path / "produkt" / "stary.html").write_text("x")
    adr = k.zapisz([wiersz(eta, 7)], cfg, tmp_path, datetime(2026, 12, 23), lambda q: hist[q], [eta, eta2, lampa],
                   {"a:1": {"haslo": "Myje podłogę", "fakty": ["Cicho"]}})
    assert adr["a:1"] == "produkt/robot-zolty-eta124890000-1.html" and not (tmp_path / "produkt" / "stary.html").exists()
    r = (tmp_path / adr["a:1"]).read_text(encoding="utf-8")
    assert "Taniej jest teraz w b, różnica to 49,00" in r and "od 22.12.2026" in r and "<li>Cicho</li>" in r and "prowizj" not in r
    l = (tmp_path / adr["a:2"]).read_text(encoding="utf-8")
    assert "<Dori>" not in l and "nie zmieniła" in l and "Ceny w sklepach" not in l
    mapa = (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    assert mapa.count("<loc>") == 4 and "jak-wybieramy.html" in mapa and "sitemap.xml" in (tmp_path / "robots.txt").read_text()


def test_dluzsza_historia_na_stronie(tmp_path):
    b = Baza(tmp_path / "h.db")
    for k in ("x:1", "x:2"):
        for dni in (400, 100, 1):
            b.c.execute("INSERT INTO ceny VALUES (?,?,?,?)", (k, (TERAZ - timedelta(days=dni)).date().isoformat(), 10.0, None))
    b.sprzataj(TERAZ, zostaw={"x:1"})
    assert len(b.wykres("x:1", TERAZ, 999)) == 2 and len(b.wykres("x:2", TERAZ, 999)) == 1


def test_strony_tematyczne(tmp_path):
    from types import SimpleNamespace as P
    from automat import tematy as tm
    p = lambda k, t, c: P(klucz=k, sklep=k.split(":")[0], tytul=t, cena=c, url=f"https://x/{k}", zdjecie=f"https://x/{k}.jpg", kategoria="Ekspresy", marka="ETA")
    prod = [p("a:1", "Ekspres ETA Coffito ETA017590000", 349.0), p("b:1", "Ekspres Eta Coffito 017590000 czarny", 339.0),
            p("a:2", "Ekspres <Drogi>", 900.0), p("a:3", "Odkamieniacz do ekspresu", 20.0), p("a:4", "Ekspres Mały", 100.0)]
    (tmp_path / "t.yaml").write_text("- {adres: ekspresy, nazwa: Ekspresy do 500 zł, tytul: '^ekspres', cena_do: 500, opis: Kawa.}\n"
                                     "- {adres: puste, nazwa: Nic, tytul: '^brak', cena_do: 5, opis: Nic.}\n", encoding="utf-8")
    t = tm.dobierz(tmp_path / "t.yaml", prod)
    assert len(t) == 1 and [w["p"].klucz for w in t[0]["pozycje"]] == ["a:4", "b:1"]
    (tmp_path / "lista").mkdir()
    (tmp_path / "lista" / "stara.html").write_text("x")
    tm.zapisz(t, {"adres_strony": "https://okazje-dnia.pl"}, tmp_path, TERAZ, {"a:1": "produkt/coffito.html"})
    h = (tmp_path / "lista" / "ekspresy.html").read_text(encoding="utf-8")
    assert 'href="produkt/coffito.html"' in h and "także a 349,00" in h and "sponsored" in h and "prowizj" not in h
    assert '"ItemList"' in h and '"url": "https://okazje-dnia.pl/produkt/coffito.html"' in h and 'og:image" content="https://x/a:4.jpg"' in h
    assert not (tmp_path / "lista" / "stara.html").exists()
    assert tm.dobierz(tmp_path / "brak.yaml", prod) == []


def test_tabele_porownawcze(tmp_path):
    from types import SimpleNamespace as P
    from automat import tematy as tm
    p = lambda k, t, c: P(klucz=k, sklep=k.split(":")[0], tytul=t, cena=c, url=f"https://x/{k}", zdjecie=f"https://x/{k}.jpg", kategoria="", marka="")
    prod = [p("a:1", "Prodiż Mini 113390000", 349.0), p("a:2", "Prodiż Zwykły ETA013390000", 369.0),
            p("a:3", "Prodiż C czerwony ETA013390053", 510.0), p("a:4", "Prodiż C szary ETA013390051", 499.0)]
    (tmp_path / "t.yaml").write_text("- {adres: prodize, nazwa: Prodiże, tytul: '^prodiż', cena_do: 900, opis: Garnek.}\n", encoding="utf-8")
    (tmp_path / "tab.yaml").write_text("""prodize:
  kolumny: [Moc]
  modele:
  - {kod: "013390000", nazwa: Zwykły, dane: ["475 W"], dla: Dla każdego.}
  - {kod: "113390000", nazwa: Mini, dane: ["380 W"]}
  - {kod: ["013390051", "013390053"], nazwa: Ceramic, dane: ["–"]}
  - {kod: "999", nazwa: Wycofany, dane: ["1 W"]}
""", encoding="utf-8")
    t = tm.dobierz(tmp_path / "t.yaml", prod, tmp_path / "tab.yaml")
    assert [(m["nazwa"], m["w"]["p"].klucz) for m in t[0]["wiersze"]] == [("Mini", "a:1"), ("Zwykły", "a:2"), ("Ceramic", "a:4")]
    tm.zapisz(t, {}, tmp_path, TERAZ, {"a:1": "produkt/mini.html"})
    h = (tmp_path / "lista" / "prodize.html").read_text(encoding="utf-8")
    assert "Porównanie modeli" in h and "475 W" in h and "Wycofany" not in h and h.count("Dla każdego.") == 1 and "Sprawdź w a</a>" in h


def test_prawdziwe_tabele_sa_kompletne():
    import yaml
    from pathlib import Path
    baza = Path(__file__).parent.parent
    adresy = {t["adres"] for t in yaml.safe_load((baza / "tematy.yaml").read_text(encoding="utf-8"))}
    for adres, t in yaml.safe_load((baza / "tabele.yaml").read_text(encoding="utf-8")).items():
        assert adres in adresy and all(len(m["dane"]) == len(t["kolumny"]) for m in t["modele"])


def test_publikacja_czeka_na_gotowosc(tmp_path, monkeypatch):
    from automat import social as so
    for k in ("IG_USER_ID", "FB_PAGE_ID", "FB_PAGE_TOKEN"):
        monkeypatch.setenv(k, "1")
    monkeypatch.setattr(so.time, "sleep", lambda s: None)
    monkeypatch.setattr(so, "_wyslij_plik", lambda *a: None)
    statusy, wolania = ["IN_PROGRESS", "FINISHED"], []

    def graf(metoda, sciezka, **d):
        wolania.append(sciezka)
        if metoda == "GET" and sciezka == "k1":
            return {"status_code": statusy.pop(0)}
        if metoda == "GET":
            raise RuntimeError("400 Unsupported get request")
        return {"id": "k1" if sciezka.endswith("/media") else "post", "video_id": "v1", "upload_url": "u"}
    monkeypatch.setattr(so, "_graph", graf)
    assert so.instagram("https://x/post.png", "opis", False) == "post" and wolania[-1] == "1/media_publish" and not statusy
    assert so.facebook_rolka(tmp_path / "f.mp4", "opis", "https://x") == "v1"  # brak statusu to nie błąd publikacji


def test_kanal_pinterest(tmp_path):
    import xml.etree.ElementTree as ET
    from PIL import Image
    from automat import pinterest as pt
    for nr in (3, 5):
        (tmp_path / "media" / f"nr{nr}").mkdir(parents=True)
        Image.new("RGB", (1080, 1920), (249, 205, 128)).save(tmp_path / "media" / f"nr{nr}" / "story.png")
    pub = [{"nr": n, "klucz": k, "kiedy": "2026-12-24T06:00:00"} for n, k in ((6, "a:6"), (5, "a:5"), (3, "a:3"))]
    w = {k: {"haslo": "Kawa & mleko", "nazwa": "Ekspres", "fakty": ["Mały", "Cichy"]} for k in ("a:6", "a:5", "a:3")}
    adr = {k: f"produkt/{k[2:]}.html" for k in w}
    assert pt.zapisz(pub, {"adres_strony": "https://okazje-dnia.pl"}, tmp_path, adr, w) == 1  # nr 6 bez grafiki, nr 3 za stary
    x = ET.parse(tmp_path / "pinterest.xml").getroot().find("channel/item")
    assert x.findtext("link") == "https://okazje-dnia.pl/produkt/5.html" and "Reklama" in x.findtext("description")
    assert Image.open(tmp_path / "media/nr5/pin.jpg").size == (1080, 1620)



def test_piny_zestawien_jeden_dziennie(tmp_path, monkeypatch):
    from types import SimpleNamespace as P
    from datetime import timedelta
    from PIL import Image
    from automat import pinterest as pt
    monkeypatch.setattr(pt, "pobierz_zdjecie", lambda u: Image.new("RGBA", (300, 300), "red"))
    t = [{"adres": f"lista/{n}.html", "nazwa": f"Lista {n}", "opis": "O.", "pozycje": [{"p": P(zdjecie="x")}] * 4} for n in "abc"]
    ile = lambda: (tmp_path / "pinterest.xml").read_text(encoding="utf-8").count("<item>")
    for dni, oczekiwane in ((0, 1), (0, 1), (1, 2), (2, 3), (3, 3)):
        pt.zapisz([], {"adres_strony": "https://x"}, tmp_path, {}, {}, tematy=t, teraz=TERAZ + timedelta(days=dni))
        assert ile() == oczekiwane
    assert Image.open(tmp_path / "lista/piny/a.jpg").size == (1080, 1620)


def test_wyprzedane_z_postow(tmp_path):
    from automat import produkty as k, strona
    w = lambda n, rabat=0: dict(nr=n, klucz=f"s:{n}", kiedy="2026-12-20T10:00:00", cena=100.0, tytul=f"Lampa {n}", tekst="t", url=f"https://x/{n}",
                                zdjecie="https://x/z.jpg", cena_odniesienia=200.0 if rabat else None, rabat=rabat, sklep="s", kategoria="Lampy")
    rows, teraz = [w(n, 50 if n == 1 else 0) for n in range(1, 6)], datetime(2026, 12, 29)
    h = strona.generuj(rows, {"niedostepne": {"s:1"}}, teraz)
    assert h.count(strona.BRAK) == 1 and "https://x/1" not in h and 'id="p1"' in h and "50% taniej" not in h
    assert strona.BRAK not in strona.generuj(rows, {}, teraz)
    assert strona.BRAK in strona.generuj(rows, {"niedostepne": {r["klucz"] for r in rows}}, teraz)
    adr = k.zapisz(rows, {"niedostepne": {"s:1"}}, tmp_path, teraz, lambda q: [], [], {})
    assert strona.BRAK in (tmp_path / adr["s:1"]).read_text() and strona.BRAK not in (tmp_path / adr["s:2"]).read_text()


def test_awaria_feedu_nie_oznacza_wyprzedanych(tmp_path, monkeypatch):
    from automat import main
    P = lambda s, i: Produkt(id=i, tytul=f"Lampa {s}{i}", url=f"https://x/{s}{i}", cena=100.0, zdjecie="", kategoria="Lampy", sklep=s)
    monkeypatch.chdir(tmp_path)
    baza = Baza("ceny.db")
    from automat.deals import Okazja
    for s in ("a", "b", "c"):
        baza.zapisz_publikacje(Okazja(P(s, "1"), 100.0, None, 0, "polecane"), "t", datetime(2026, 12, 20))
    def feed(f):
        if f["sklep"] == "b":
            raise OSError("awaria")
        return [P("a", "2")] if f["sklep"] == "a" else []
    monkeypatch.setattr(main, "wczytaj_feed", feed)
    widziane = {}
    monkeypatch.setattr(main.publishers, "strona", lambda pub, cfg, *a: widziane.update(cfg))
    main.uruchom({"baza": "ceny.db", "feedy": [{"sklep": x} for x in "abc"], "social": {"wlaczone": False},
                  "strona": {"katalog": "docs"}, "analiza": {"wlaczona": False}}, datetime(2026, 12, 29), na_sucho=True)
    assert widziane["niedostepne"] == {"a:1"}



def test_wlasne_opisy_i_poradniki(tmp_path):
    from types import SimpleNamespace as P
    from automat import produkty as k, tematy as tm
    p = P(klucz="i:1", sklep="i", tytul="iRobot Roomba 115 Combo", cena=519.0, url="https://x/1", marka="iRobot", zdjecie="https://x/1.jpg", kategoria="Odkurzacze")
    (tmp_path / "t.yaml").write_text("- {adres: roboty, nazwa: Roboty do 1000 zł, tytul: roomba, cena_do: 1000, opis: Opis., pytania: [{p: 'Jaki <robot>?', o: Niski.}]}\n", encoding="utf-8")
    t = tm.dobierz(tmp_path / "t.yaml", [p])
    r = {"nr": 0, "klucz": p.klucz, "kiedy": "2026-12-22T06:00:00", "cena": p.cena, "url": p.url, "tytul": p.tytul, "tekst": "",
         "zdjecie": p.zdjecie, "cena_odniesienia": None, "rabat": 0, "sklep": p.sklep, "kategoria": p.kategoria}
    cfg = {"adres_strony": "https://okazje-dnia.pl", "katalog_produktow": [r], "temat_produktu": tm.temat_produktu(t)}
    adr = k.zapisz([], cfg, tmp_path, TERAZ, lambda q: [], [p], {"i:1": {"tytul": "Robot sprzątający Roomba 115"}})
    h = (tmp_path / adr["i:1"]).read_text(encoding="utf-8")
    assert adr["i:1"] == "produkt/irobot-roomba-115-combo-1.html"  # adres się nie zmienia, bo Google już go zna
    assert "<h1>Robot sprzątający Roomba 115</h1>" in h and 'href="lista/roboty.html"' in h and "<ul></ul>" not in h
    tm.zapisz(t, cfg, tmp_path, TERAZ, adr)
    l = (tmp_path / "lista" / "roboty.html").read_text(encoding="utf-8")
    assert "Jak wybrać" in l and "Jaki &lt;robot&gt;?" in l


def test_kody_rabatowe(tmp_path):
    from types import SimpleNamespace as P
    from automat import produkty as k, strona
    plik = tmp_path / "kody.yaml"
    plik.write_text("- {kod: KUCHNIA10, procent: 10, do: 2027-01-30, produkty: ['e:1']}\n", encoding="utf-8")
    assert strona.kody(plik, datetime(2027, 1, 30, 20)).keys() == {"e:1"}
    assert strona.kody(plik, datetime(2027, 1, 31, 6)) == {} == strona.kody(tmp_path / "brak.yaml", TERAZ)
    r = [{"nr": 0, "klucz": f"e:{i}", "kiedy": "2026-12-22T06:00:00", "cena": 269.0, "url": f"https://x/{i}", "tytul": f"Frytkownica {i}", "tekst": "",
          "zdjecie": "", "cena_odniesienia": None, "rabat": 0, "sklep": "e", "kategoria": "Kuchnia"} for i in range(1, 6)]
    cfg = {"kody": strona.kody(plik, datetime(2026, 12, 30)), "katalog_produktow": r[::-1]}
    assert strona.generuj([], cfg, TERAZ).count('class="kod"') == 2  # na górze i na liście
    assert 'class="kod"' not in strona.generuj([], {**cfg, "niedostepne": {"e:1"}}, TERAZ)
    p = P(klucz="e:1", sklep="e", tytul="Frytkownica 1", cena=269.0, url="https://x/1", marka="", zdjecie="", kategoria="Kuchnia")
    adr = k.zapisz([], cfg, tmp_path, TERAZ, lambda q: [], [p], {})
    assert "242,10" in (tmp_path / adr["e:1"]).read_text(encoding="utf-8") and 'class="kod"' not in (tmp_path / adr["e:2"]).read_text(encoding="utf-8")


def test_szybki_film(tmp_path):
    import shutil
    from PIL import Image
    from automat import film_szybki as fs
    from automat.film import Ujecie, calosc
    bialy, wnetrze = Image.new("RGB", (800, 700), "white"), Image.new("RGB", (900, 600), (90, 120, 80))
    sceny = [(t, [(z, (.5, .5, 1)), (z, (.5, .5, .9))]) for t, z in
             (("Frytki i łosoś z jednego sprzętu", wnetrze), ("6 programów", bialy), ("A", bialy), ("B", wnetrze))]
    koniec = Ujecie(bialy, *calosc(bialy), 1, lambda d: None)
    k = fs.zmontuj_szybki(sceny, koniec, tmp_path / "f.mp4", nr=3, dzial="Kuchnia")
    assert k.size == (1080, 1920)
    if shutil.which("ffmpeg"):
        assert (tmp_path / "f.mp4").stat().st_size > 10_000
    assert len(list(fs.RYTM.glob("*.m4a"))) >= 2
    linie = {}
    for s, _, y in fs._uklad("Kanapki, gofry i omlety na śniadanie")[1]:
        linie.setdefault(y, []).append(s)
    assert len(linie) == 2 and all(len(l[-1]) > 1 for l in linie.values())


def test_posty_z_kolejki():
    import yaml
    from pathlib import Path
    from automat import film_szybki as fs
    posty = yaml.safe_load((Path(__file__).parent.parent / "posty.yaml").read_text(encoding="utf-8"))["posty"]
    assert len({(w["sklep"], w["id"]) for w in posty}) == len(posty)
    for w in posty:
        assert len(w["fakty"]) == 3 and len(w["ujecia"]) == 5 and all(k is None or len(k) == 7 for k in w["ujecia"])
        for t in [w["haslo"], *w["fakty"]]:
            assert fs._uklad(t)[0] >= 72, t  # napis musi być duży


def test_krotki_tytul():
    from automat.social import krotki_tytul
    assert krotki_tytul("Quartz Spiral wysokość 135cm - duży żyrandol kryształowy") == "Quartz Spiral wysokość 135cm"
    assert krotki_tytul("Zestaw do mycia podłóg CLEAN TWIST Disc Mop Ergo Mobile do podłóg") == "Zestaw do mycia podłóg CLEAN"
    assert krotki_tytul("Lampa") == "Lampa"


def test_porady(tmp_path, monkeypatch):
    from automat import polecane, porady, social
    b = Baza(tmp_path / "t.db")
    f = tmp_path / "porady.yaml"
    f.write_text("- {id: a, od: '2027-01-03', plik: a.mp4, opis: A}\n- {id: b, od: '2027-01-04', plik: b.mp4, opis: B}\n")
    (tmp_path / "porady").mkdir()
    for n in "ab":
        (tmp_path / "porady" / f"{n}.mp4").write_bytes(b"x")
    cfg = {"strona": {"adres_strony": "https://x.pl/", "katalog": str(tmp_path)}}
    wyslane = []
    monkeypatch.setattr(social, "instagram", lambda u, o, film: wyslane.append((u, o)) or "1")
    monkeypatch.setattr(social, "facebook_rolka", lambda p, o, link: wyslane.append((p.name, o)) and False)

    def krok(dzien, godz):  # UTC
        return porady.opublikuj(f, b, cfg, datetime(2027, 1, dzien, godz))

    monkeypatch.delenv("FB_PAGE_TOKEN", raising=False)
    assert krok(3, 15) is None and not wyslane  # bez kluczy nic nie zapisujemy
    monkeypatch.setenv("FB_PAGE_TOKEN", "t")
    assert krok(2, 15) is None and not porady.dzien_porady(f, b, datetime(2027, 1, 2, 15))
    assert krok(3, 8) is None and porady.dzien_porady(f, b, datetime(2027, 1, 3, 8))
    assert krok(3, 14) == "a"
    assert wyslane == [("https://x.pl/porady/a.mp4", "A"), ("a.mp4", "A")]
    assert krok(3, 17) is None and porady.dzien_porady(f, b, datetime(2027, 1, 3, 20))  # błąd nie powtarza wysyłki
    assert krok(5, 15) == "b"
    assert krok(6, 15) is None and not porady.dzien_porady(f, b, datetime(2027, 1, 6, 15))
    porady.zmierz(b, datetime(2027, 1, 6), graph=lambda m, s, **k: {"data": [{"name": "reach", "values": [{"value": 7}]}]})
    assert [r["zasieg"] for r in b.c.execute("SELECT zasieg FROM porady WHERE kanal='instagram'")] == [7, 7]

    # w dniu z poradą jedna reklama
    p = Produkt("S", "a", "a", "u", 50.0, kategoria="Lampy")
    q = Produkt("S", "b", "b", "u", 50.0, kategoria="Dom")
    g = tmp_path / "p.yaml"
    g.write_text('posty:\n- {sklep: S, id: "a"}\n- {sklep: S, id: "b"}\n')
    for o, _ in polecane.z_listy(g, b, [p, q], {}, datetime(2027, 1, 7, 7), 1):
        b.zapisz_publikacje(o, "", datetime(2027, 1, 7, 7))
    assert polecane.z_listy(g, b, [p, q], {}, datetime(2027, 1, 7, 15), 1) == []
    assert len(polecane.z_listy(g, b, [p, q], {}, datetime(2027, 1, 7, 15))) == 1


def test_porady_z_listy_sa_czyste():
    import yaml
    for w in yaml.safe_load(open("porady.yaml", encoding="utf-8")):
        assert "http" not in w["opis"] and "zł w sklepie" not in w["opis"] and len(w["opis"]) < 2200
