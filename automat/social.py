"""Materiały na Instagram, Facebook i TikTok: grafiki, krótkie filmy i opisy.

Dla każdej okazji powstaje folder docs/media/nr<N>/ z plikami:
  post.png   1080x1350  (post na Instagram / Facebook)
  story.png  1080x1920  (relacja / story)
  film.mp4   1080x1920, ok. 13 s  (Reels / TikTok / Shorts)
  opis.txt   gotowy opis z hashtagami i oznaczeniem reklamy

Pliki leżą w docs/, więc GitHub Pages wystawia je pod publicznym adresem.
Instagram API wymaga właśnie publicznego adresu pliku, dlatego publikacja na IG/FB
odbywa się w NASTĘPNYM przebiegu automatu (gdy pliki są już na stronie).
"""
from __future__ import annotations

import io
import os
import re
import shutil
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

from .writer import proc, zl

CZERWONY, CZARNY, SZARY, BIALY = (217, 65, 43), (28, 28, 30), (98, 101, 107), (255, 255, 255)
ZOLTY, LINIA = (255, 214, 10), (223, 225, 229)

_FONTY = {
    True: ["/usr/share/fonts/opentype/inter/Inter-Black.otf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
           "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
           "/Library/Fonts/Arial Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"],
    False: ["/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"],
}


def font(rozmiar: int, gruby: bool = True) -> ImageFont.FreeTypeFont:
    for f in _FONTY[gruby]:
        if Path(f).exists():
            return ImageFont.truetype(f, rozmiar)
    return ImageFont.load_default(rozmiar)


# ---------- grafiki ----------

def rysuj_logo(d: ImageDraw.ImageDraw, x: int, y: int, bok: int, tlo=CZERWONY, kreska=BIALY) -> None:
    """Znak marki: zaokrąglony kwadrat ze strzałką w dół (spadek ceny) – ten sam co na stronie."""
    k = bok / 32
    d.rounded_rectangle((x, y, x + bok, y + bok), int(9 * k), fill=tlo)
    w = max(2, int(3 * k))
    pkt = lambda *xy: [(x + a * k, y + b * k) for a, b in zip(xy[::2], xy[1::2])]
    d.line(pkt(7, 11, 14, 18, 18, 14, 25, 21), fill=kreska, width=w, joint="curve")
    d.line(pkt(19, 21, 25, 21, 25, 15), fill=kreska, width=w, joint="curve")
    for px, py in pkt(7, 11, 25, 21, 19, 21, 25, 15):
        d.ellipse((px - w / 2, py - w / 2, px + w / 2, py + w / 2), fill=kreska)


def pobierz_zdjecie(url: str) -> Image.Image | None:
    if not url:
        return None
    try:
        r = requests.get(url, timeout=30, headers={"User-Agent": "promo-automat/1.0"})
        r.raise_for_status()
        return Image.open(io.BytesIO(r.content)).convert("RGBA")
    except Exception:
        return None


def _zawijaj(d: ImageDraw.ImageDraw, tekst: str, f, szer: int, max_linii: int) -> list[str]:
    linie, akt = [], ""
    for slowo in tekst.split():
        proba = f"{akt} {slowo}".strip()
        if d.textlength(proba, font=f) <= szer:
            akt = proba
        else:
            if akt:
                linie.append(akt)
            akt = slowo
    if akt:
        linie.append(akt)
    if len(linie) > max_linii:
        linie = linie[:max_linii]
        while linie[-1] and d.textlength(linie[-1] + "…", font=f) > szer:
            linie[-1] = linie[-1][:-1]
        linie[-1] = linie[-1].rstrip() + "…"
    return linie


def _wklej_zdjecie(img: Image.Image, zdj: Image.Image | None, pole: tuple[int, int, int, int], tytul: str) -> None:
    x, y, w, h = pole
    if zdj is None:
        d = ImageDraw.Draw(img)
        f = font(56)
        for i, l in enumerate(_zawijaj(d, tytul, f, w - 80, 3)):
            d.text((x + w / 2, y + h / 2 - 70 + i * 70), l, font=f, fill=SZARY, anchor="mm")
        return
    skala = min((w - 40) / zdj.width, (h - 40) / zdj.height, 1.6)
    zdj = zdj.resize((int(zdj.width * skala), int(zdj.height * skala)), Image.LANCZOS)
    img.paste(zdj, (x + (w - zdj.width) // 2, y + (h - zdj.height) // 2), zdj)


def naglowek(d: ImageDraw.ImageDraw, y: int, marka: str = "Okazje Dnia") -> None:
    rysuj_logo(d, 60, y, 64)
    d.text((144, y + 32), marka, font=font(46), fill=CZARNY, anchor="lm")
    d.text((1020, y + 32), "#reklama", font=font(34, False), fill=SZARY, anchor="rm")
    d.rectangle((60, y + 88, 1020, y + 93), fill=CZERWONY)


def rysuj_cene(d: ImageDraw.ImageDraw, x: int, y: int, cena: float, r: int, zolta: bool) -> int:
    """Cena jak na sklepowej etykiecie: duże złote, małe grosze; obniżka na żółtym tle. Zwraca prawą krawędź."""
    zlote, grosze = f"{cena:.2f}".split(".")
    zlote = f"{int(zlote):,}".replace(",", " ")
    f, m = font(r), font(int(r * .42))
    a, b = d.textlength(zlote, font=f), d.textlength(f"{grosze} zł", font=m)
    odst = int(r * .22) if zolta else 0
    if zolta:
        d.rectangle((x, y, x + a + b + 2 * odst + r * .08, y + r * 1.08), fill=ZOLTY)
    dol = y + r * .9
    d.text((x + odst, dol), zlote, font=f, fill=CZARNY, anchor="ls")
    d.text((x + odst + a + r * .08, dol - r * .72), f"{grosze} zł", font=m, fill=CZARNY, anchor="lt")
    return int(x + a + b + 2 * odst + r * .08)


def pasek_linku(d: ImageDraw.ImageDraw, y0: int, y1: int, nr: int) -> None:
    d.rectangle((0, y0, 1080, y1), fill=CZARNY)
    d.text((540, y0 + 58), f"okazje-dnia.pl, produkt nr {nr}", font=font(54), fill=BIALY, anchor="mm")
    d.text((540, y0 + 114), "link w bio (afiliacyjny), cena z dnia publikacji", font=font(30, False), fill=(211, 213, 217), anchor="mm")


def grafika(okazja: dict, zdj: Image.Image | None, wysokosc: int, marka: str = "Okazje Dnia") -> Image.Image:
    """Produkt z obniżką. okazja: tytul, cena, cena_odniesienia, rabat, nr."""
    pion = wysokosc > 1500
    img = Image.new("RGB", (1080, wysokosc), BIALY)
    d = ImageDraw.Draw(img)
    gora = 150 if pion else 44
    naglowek(d, gora, marka)
    pole_h = 660 if pion else 570
    _wklej_zdjecie(img, zdj, (60, gora + 115, 960, pole_h), okazja["tytul"])
    y = gora + 115 + pole_h + 25
    ft, krok = font(56 if pion else 50), 66 if pion else 58
    for l in _zawijaj(d, okazja["tytul"], ft, 960, 2):
        d.text((60, y), l, font=ft, fill=CZARNY)
        y += krok
    y += 22
    r = 150 if pion else 130
    rysuj_cene(d, 60, y, okazja["cena"], r, True)
    d.text((60, y + r * 1.08 + 22), f"zwykle ok. {zl(okazja['cena_odniesienia'])}, {proc(round(okazja['rabat']))}% taniej",
           font=font(46, False), fill=CZARNY)
    # w pionie pasek stoi nad dolnymi ~330 px, które zasłania opis i przyciski aplikacji; ciemne tło idzie do dołu
    pasek_linku(d, 1420 if pion else 1200, wysokosc, okazja["nr"])
    return img


# ---------- film ----------

def adres_sklepu(sklep: str) -> str:
    return {"Leifheit": "leifheitsklep.pl"}.get(sklep, sklep)


def podpis_ceny(cena: float, sklep: str, nr: int, zolta: bool):
    """Ostatnie ujęcie filmu: cena, sklep i pasek z numerem produktu."""
    def rysuj(d: ImageDraw.ImageDraw) -> None:
        rysuj_cene(d, 60, 1358, cena, 104, zolta)
        d.text((1020, 1402), "sklep internetowy", font=font(34, False), fill=CZARNY, anchor="rs")
        d.text((1020, 1452), adres_sklepu(sklep), font=font(44), fill=CZARNY, anchor="rs")
        pasek_linku(d, 1488, 1920, nr)
    return rysuj


def krotki_tytul(tytul: str, maks: int = 32) -> str:
    """Nazwa na film: bez dopisków po myślniku i przecinku, tyle całych słów, ile się czyta w 2 sekundy."""
    slowa = re.split(r" [-–] |, ", tytul.strip())[0].split()
    while len(slowa) > 1 and (len(" ".join(slowa)) > maks or len(slowa[-1]) < 3 and not slowa[-1][0].isdigit()):
        slowa.pop()
    return " ".join(slowa)


def film_obnizki(okazja: dict, zdj: Image.Image | None, wyjscie: Path, marka: str) -> None:
    """Obniżka: o ile taniej, nazwa, zwykła cena, cena z numerem. Do trzech zdjęć ze sklepu, a jak jest jedno, zbliżenia."""
    from .film import Ujecie, calosc, na_bialym, packshot
    from .film_szybki import zmontuj_szybki
    from .strona import _kategoria
    if zdj is None:
        print("  ! brak zdjęcia – pomijam film")
        return
    glowne = na_bialym(zdj)
    inne = [na_bialym(z) for z in map(pobierz_zdjecie, okazja.get("wiecej_zdjec", ())[:4]) if z and min(z.size) >= 600]
    inne = [z for z in inne if not packshot(z)][:2]  # bierzemy zdjęcia z wnętrz, packshot już mamy
    a, b = calosc(glowne)
    blizej = ((.5, .42, a[2] * .62), (.5, .58, a[2] * .62))
    kadry = [(z, *calosc(z)) for z in inne] + [(glowne, *blizej), (glowne, *blizej[::-1])]
    cale = (glowne, a)
    zmontuj_szybki([
        (f"{proc(round(okazja['rabat']))}% taniej niż zwykle", [cale, (glowne, (*b[:2], b[2] * .7))]),
        (krotki_tytul(okazja["tytul"]), [(z, k) for z, k, _ in kadry[:2]]),
        (f"Zwykle ok. {zl(okazja['cena_odniesienia'])}", [cale, (glowne, blizej[1])]),
    ], Ujecie(glowne, a, b, 1, podpis_ceny(okazja["cena"], okazja.get("sklep", ""), okazja["nr"], True)),
        wyjscie, marka, okazja["nr"], _kategoria(okazja.get("kategoria", "")))


# ---------- opis ----------

def _tag(tekst: str) -> str:
    return re.sub(r"[^\wąćęłńóśźż]", "", (tekst or "").strip().lower().replace(" ", ""))


def _hashtagi(kategoria: str, marka: str, nazwa_strony: str = "Okazje Dnia") -> list[str]:
    tagi = ["#okazja", "#promocja", "#taniej"] + ([f"#{_tag(nazwa_strony)}"] if _tag(nazwa_strony) else [])
    for slowo in re.split(r"[>/,|]", kategoria or "")[:2] + [marka or ""]:
        t = _tag(slowo)
        if 2 < len(t) < 25 and f"#{t}" not in tagi:
            tagi.append(f"#{t}")
    return tagi + ["#reklama", "#linkafiliacyjny"]


LINIA_LINKU = "Link w bio: okazje-dnia.pl, produkt nr "  # na Facebooku zamieniana na bezpośredni link


def opis(okazja: dict, tekst_posta: str, marka: str = "Okazje Dnia") -> str:
    glowny = tekst_posta.rsplit("\n\n", 1)[0].strip()  # bez ostatniego akapitu (link i oznaczenie)
    return (f"[REKLAMA] {glowny}\n\n"
            f"{LINIA_LINKU}{okazja['nr']}.\n"
            f"Cena z chwili publikacji. Aktualną sprawdzisz w sklepie.\n\n"
            + " ".join(_hashtagi(okazja.get("kategoria", ""), okazja.get("marka", ""), marka)))


def przygotuj(okazja: dict, tekst_posta: str, katalog_strony: str | Path, marka: str = "Okazje Dnia") -> Path:
    folder = Path(katalog_strony) / "media" / f"nr{okazja['nr']}"
    folder.mkdir(parents=True, exist_ok=True)
    zdj = pobierz_zdjecie(okazja.get("zdjecie", ""))
    grafika(okazja, zdj, 1350, marka).save(folder / "post.png", optimize=True)
    grafika(okazja, zdj, 1920, marka).save(folder / "story.png", optimize=True)
    film_obnizki(okazja, zdj, folder / "film.mp4", marka)
    (folder / "opis.txt").write_text(opis(okazja, tekst_posta, marka), encoding="utf-8")
    return folder


def sprzataj_media(katalog_strony: str | Path, zostaw_nr: set[int]) -> None:
    media = Path(katalog_strony) / "media"
    if not media.exists():
        return
    for f in media.iterdir():
        if f.is_dir() and f.name.startswith("nr") and f.name[2:].isdigit() and int(f.name[2:]) not in zostaw_nr:
            shutil.rmtree(f)


# ---------- automatyczna publikacja: Instagram i Facebook (Graph API) ----------

GRAPH = "https://graph.facebook.com/v21.0"


_TOKEN_STRONY: dict[str, str] = {}


def _token() -> str:
    """Klucz z GitHub Secrets to klucz konta-robota; Facebook publikuje na fanpage'u
    tokenem strony, więc raz na przebieg wymieniamy go przez /{FB_PAGE_ID}?fields=access_token."""
    klucz = os.environ["FB_PAGE_TOKEN"]
    strona = os.environ.get("FB_PAGE_ID")
    if not strona:
        return klucz
    if strona not in _TOKEN_STRONY:
        try:
            r = requests.get(f"{GRAPH}/{strona}", timeout=30,
                             params={"fields": "access_token", "access_token": klucz})
            _TOKEN_STRONY[strona] = (r.json().get("access_token") if r.ok else None) or klucz
        except requests.RequestException:
            _TOKEN_STRONY[strona] = klucz
    return _TOKEN_STRONY[strona]


def _graph(metoda: str, sciezka: str, **dane) -> dict:
    dane["access_token"] = _token()
    r = requests.request(metoda, f"{GRAPH}/{sciezka}", timeout=60,
                         **({"params": dane} if metoda == "GET" else {"data": dane}))
    if not r.ok:
        raise RuntimeError(f"{r.status_code} {r.text[:300]}")
    return r.json()


def sprawdz_meta() -> bool:
    """Test połączenia z Facebookiem i Instagramem (bez publikowania). Wypisuje wynik do logu."""
    strona, ig = os.environ.get("FB_PAGE_ID"), os.environ.get("IG_USER_ID")
    if not (os.environ.get("FB_PAGE_TOKEN") and strona):
        print("• Meta: brak kluczy – pomijam Facebook/Instagram")
        return False
    ok = True
    try:
        print(f"• Meta: fanpage OK – {_graph('GET', strona, fields='name').get('name')}")
    except Exception as e:
        print(f"! Meta: fanpage – {e}")
        ok = False
    if ig:
        try:
            print(f"• Meta: Instagram OK – @{_graph('GET', ig, fields='username').get('username')}")
        except Exception as e:
            print(f"! Meta: Instagram – {e}")
            ok = False
    return ok


def instagram(adres_pliku: str, podpis: str, film_: bool) -> str | bool:
    """Zwraca ID opublikowanego posta (do pomiaru wyników) albo False."""
    ig = os.environ.get("IG_USER_ID")
    if not (ig and os.environ.get("FB_PAGE_TOKEN")):
        return False
    try:
        if film_:
            kontener = _graph("POST", f"{ig}/media", media_type="REELS", video_url=adres_pliku,
                              caption=podpis, share_to_feed="true")["id"]
        else:
            kontener = _graph("POST", f"{ig}/media", image_url=adres_pliku, caption=podpis)["id"]
        for _ in range(36):  # do 6 minut; zdjęcie też bywa gotowe dopiero po chwili (błąd 9007)
            status = _graph("GET", kontener, fields="status_code").get("status_code")
            if status == "FINISHED":
                break
            if status == "ERROR":
                raise RuntimeError("Instagram odrzucił plik")
            time.sleep(10 if film_ else 3)
        else:
            raise RuntimeError("Instagram zbyt długo przetwarza plik")
        return _graph("POST", f"{ig}/media_publish", creation_id=kontener).get("id") or True
    except Exception as e:
        print(f"  ! Instagram: {e}")
        return False


def _podpis_fb(podpis: str, link: str) -> str:
    return podpis.replace(LINIA_LINKU, f"Do sklepu: {link}\nNa stronie okazje-dnia.pl: produkt nr ")


def facebook_zdjecie(adres_obrazka: str, podpis: str, link: str) -> str | bool:
    strona = os.environ.get("FB_PAGE_ID")
    if not (strona and os.environ.get("FB_PAGE_TOKEN")):
        return False
    try:
        odp = _graph("POST", f"{strona}/photos", url=adres_obrazka, message=_podpis_fb(podpis, link))
        return odp.get("post_id") or odp.get("id") or True
    except Exception as e:
        print(f"  ! Facebook: {e}")
        return False


def facebook_rolka(plik: Path, podpis: str, link: str) -> str | bool:
    """Rolka na fanpage'u (Reels Publishing API): start, wysłanie pliku, publikacja, sprawdzenie statusu."""
    strona = os.environ.get("FB_PAGE_ID")
    if not (strona and os.environ.get("FB_PAGE_TOKEN")):
        return False
    try:
        start = _graph("POST", f"{strona}/video_reels", upload_phase="start")
        film, adres = start["video_id"], start["upload_url"]
        _wyslij_plik(adres, plik)
        _graph("POST", f"{strona}/video_reels", upload_phase="finish", video_id=film,
               video_state="PUBLISHED", description=_podpis_fb(podpis, link))
        for _ in range(18):  # do 3 minut; dłuższe przetwarzanie kończy się już samo po stronie Facebooka
            try:
                status = _graph("GET", film, fields="status").get("status", {})
            except Exception as e:  # rolka jest już wysłana, Facebook czasem jeszcze nie zna jej numeru
                print(f"  • Facebook, rolka: statusu jeszcze nie ma ({str(e)[:80]})")
                status = {}
            if status.get("video_status") == "error":
                raise RuntimeError(f"Facebook odrzucił film: {str(status)[:300]}")
            if status.get("video_status") == "ready":
                break
            time.sleep(10)
        return film
    except Exception as e:
        print(f"  ! Facebook, rolka: {e}")
        return False


def instagram_relacja(adres_filmu: str) -> str | bool:
    """Film w relacji (znika po 24 h). API nie pozwala dodać naklejki z linkiem, adres jest w samym filmie."""
    ig = os.environ.get("IG_USER_ID")
    if not (ig and os.environ.get("FB_PAGE_TOKEN")):
        return False
    try:
        kontener = _graph("POST", f"{ig}/media", media_type="STORIES", video_url=adres_filmu)["id"]
        for _ in range(30):
            status = _graph("GET", kontener, fields="status_code").get("status_code")
            if status == "FINISHED":
                return _graph("POST", f"{ig}/media_publish", creation_id=kontener).get("id") or True
            if status == "ERROR":
                raise RuntimeError("Instagram odrzucił film")
            time.sleep(10)
        raise RuntimeError("Instagram zbyt długo przetwarza film")
    except Exception as e:
        print(f"  ! Instagram, relacja: {e}")
        return False


def _wyslij_plik(adres: str, plik: Path) -> None:
    if not adres.startswith("https://rupload.facebook.com/"):  # klucz wysyłamy tylko do Facebooka
        raise RuntimeError("nieoczekiwany adres wysyłki")
    dane = Path(plik).read_bytes()
    r = requests.post(adres, data=dane, timeout=180, headers={
        "Authorization": f"OAuth {_token()}", "offset": "0", "file_size": str(len(dane))})
    if not r.ok:
        raise RuntimeError(f"{r.status_code} {r.text[:300]}")


def facebook_relacja(plik: Path) -> str | bool:
    """Film w relacji fanpage'a (Page Stories API): start, wysłanie pliku, publikacja."""
    strona = os.environ.get("FB_PAGE_ID")
    if not (strona and os.environ.get("FB_PAGE_TOKEN")):
        return False
    try:
        start = _graph("POST", f"{strona}/video_stories", upload_phase="start")
        _wyslij_plik(start["upload_url"], plik)
        odp = _graph("POST", f"{strona}/video_stories", upload_phase="finish", video_id=start["video_id"])
        return str(odp.get("post_id") or start["video_id"])
    except Exception as e:
        print(f"  ! Facebook, relacja: {e}")
        return False


def zakolejkuj(baza, s: dict, nr: int, teraz: datetime) -> None:
    """Filmy (Instagram i rolka na Facebooku) idą w następnym przebiegu, zdjęcia kilka godzin po nich."""
    pozniej = teraz + timedelta(hours=s.get("zdjecie_po_godz") or 0)
    if s.get("instagram"):
        baza.dodaj_do_kolejki(nr, "instagram", teraz)
        if s["instagram"] == "film" and s.get("zdjecie_po_godz"):
            baza.dodaj_do_kolejki(nr, "instagram_zdjecie", pozniej)
    if s.get("facebook_rolka"):
        baza.dodaj_do_kolejki(nr, "facebook_rolka", teraz)
    if s.get("facebook"):
        baza.dodaj_do_kolejki(nr, "facebook", pozniej if s.get("facebook_rolka") else teraz)
    if s.get("relacje"):
        baza.dodaj_do_kolejki(nr, "relacja_instagram", pozniej)
        baza.dodaj_do_kolejki(nr, "relacja_facebook", pozniej)


def opublikuj_kolejke(baza, cfg: dict, teraz: datetime) -> None:
    """Publikuje materiały przygotowane w poprzednich przebiegach (są już na stronie)."""
    s = cfg.get("social", {})
    adres = cfg.get("strona", {}).get("adres_strony", "").rstrip("/")
    if not adres:
        return
    katalog = cfg.get("strona", {}).get("katalog", "docs")
    granica = (teraz - timedelta(minutes=s.get("czekaj_minut", 15))).isoformat()
    for r in baza.kolejka_do_publikacji(granica):
        folder = Path(katalog) / "media" / f"nr{r['nr']}"
        if not (folder / "opis.txt").exists():
            baza.oznacz_social(r["nr"], r["kanal"], "brak plików")
            continue
        podpis = (folder / "opis.txt").read_text(encoding="utf-8")
        url = f"{adres}/media/nr{r['nr']}"
        if r["kanal"].startswith("relacja_"):
            if not (folder / "film.mp4").exists():
                baza.oznacz_social(r["nr"], r["kanal"], "brak filmu")
                continue
            ok = (instagram_relacja(f"{url}/film.mp4") if r["kanal"] == "relacja_instagram"
                  else facebook_relacja(folder / "film.mp4"))
        elif r["kanal"] == "instagram_zdjecie":
            ok = instagram(f"{url}/post.png", podpis, False)
        elif r["kanal"] == "instagram":
            jako_film = s.get("instagram") == "film" and (folder / "film.mp4").exists()
            ok = instagram(f"{url}/{'film.mp4' if jako_film else 'post.png'}", podpis, jako_film)
        elif r["kanal"] == "facebook_rolka":
            if not (folder / "film.mp4").exists():
                baza.oznacz_social(r["nr"], r["kanal"], "brak filmu")
                continue
            ok = facebook_rolka(folder / "film.mp4", podpis, r["url"])
        else:
            ok = facebook_zdjecie(f"{url}/post.png", podpis, r["url"])
        baza.oznacz_social(r["nr"], r["kanal"], "opublikowano" if ok else "błąd",
                           ok if isinstance(ok, str) else None, teraz if ok else None)
