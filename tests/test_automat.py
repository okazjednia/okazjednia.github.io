from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from automat import writer
from automat.db import Baza
from automat.deals import znajdz_okazje
from automat.feeds import Produkt, link_afiliacyjny, parsuj_cene, parsuj_ceneo, parsuj_csv, parsuj_google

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


def test_materialy_social(tmp_path):
    import shutil
    from automat import social
    o = {"nr": 7, "tytul": "Lampa stojąca LED " * 4, "cena": 199.0, "cena_odniesienia": 259.0,
         "rabat": 23.2, "zdjecie": "", "kategoria": "Dom > Oświetlenie", "marka": "Jasno"}
    folder = social.przygotuj(o, "Lampa taniej!\n\n👉 https://aff/x\n#reklama", tmp_path)
    from PIL import Image
    assert Image.open(folder / "post.png").size == (1080, 1350)
    assert Image.open(folder / "story.png").size == (1080, 1920)
    opis = (folder / "opis.txt").read_text()
    assert opis.startswith("[REKLAMA] Lampa taniej!") and "nr 7" in opis and "#reklama" in opis
    assert "https://aff/x" not in opis and "#oświetlenie" in opis
    if shutil.which("ffmpeg"):
        assert (folder / "film.mp4").stat().st_size > 10_000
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
