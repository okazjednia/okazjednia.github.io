"""Materiały na Instagram, Facebook i TikTok: grafiki, krótkie filmy i opisy.

Dla każdej okazji powstaje folder docs/media/nr<N>/ z plikami:
  post.png   1080x1350  (post na Instagram / Facebook)
  story.png  1080x1920  (relacja / story)
  film.mp4   1080x1920, ok. 8 s  (Reels / TikTok / Shorts)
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
import subprocess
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
    d.text((540, y0 + 58), f"Link w bio, produkt nr {nr}", font=font(54), fill=BIALY, anchor="mm")
    d.text((540, y0 + 114), "link afiliacyjny, cena z dnia publikacji", font=font(30, False), fill=(211, 213, 217), anchor="mm")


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


def plansza_startowa(okazja: dict, marka: str = "Okazje Dnia") -> Image.Image:
    img = Image.new("RGB", (1080, 1920), ZOLTY)
    d = ImageDraw.Draw(img)
    rysuj_logo(d, 60, 150, 64)
    d.text((144, 182), marka, font=font(46), fill=CZARNY, anchor="lm")
    d.text((1020, 182), "#reklama", font=font(34, False), fill=CZARNY, anchor="rm")
    d.text((540, 740), f"{proc(round(okazja['rabat']))}%", font=font(400), fill=CZARNY, anchor="mm")
    d.text((540, 1010), "taniej niż zwykle", font=font(96), fill=CZARNY, anchor="mm")
    for i, l in enumerate(_zawijaj(d, okazja["tytul"], font(52, False), 900, 2)):
        d.text((540, 1180 + i * 64), l, font=font(52, False), fill=CZARNY, anchor="mm")
    return img


# ---------- film ----------

def film(intro: Path, story: Path, wyjscie: Path) -> bool:
    """Ok. 8 s: plansza z rabatem -> przejście -> produkt z lekkim zbliżeniem. Cicha ścieżka audio
    (muzykę z biblioteki TikToka/Instagrama najlepiej dodać przy publikacji w aplikacji)."""
    if not shutil.which("ffmpeg"):
        print("  ! brak ffmpeg – pomijam film")
        return False
    filtr = ("[0]scale=1080:1920,setsar=1,fps=30[a];"
             "[1]scale=1188:2112,zoompan=z='1+0.025*on/195':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
             ":d=1:s=1080x1920:fps=30,setsar=1[b];"
             "[a][b]xfade=transition=slideup:duration=0.4:offset=1.6,format=yuv420p[v]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-framerate", "30", "-loop", "1", "-t", "2", "-i", str(intro),
           "-framerate", "30", "-loop", "1", "-t", "6.5", "-i", str(story),
           "-f", "lavfi", "-t", "8.1", "-i", "anullsrc=r=44100:cl=stereo",
           "-filter_complex", filtr, "-map", "[v]", "-map", "2:a",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-r", "30",
           "-c:a", "aac", "-b:a", "96k", "-shortest", "-movflags", "+faststart", str(wyjscie)]
    try:
        subprocess.run(cmd, check=True, timeout=300)
        return True
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        print(f"  ! film nie powstał: {e}")
        return False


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


def opis(okazja: dict, tekst_posta: str, marka: str = "Okazje Dnia") -> str:
    glowny = tekst_posta.rsplit("\n\n", 1)[0].strip()  # bez ostatniego akapitu (link i oznaczenie)
    return (f"[REKLAMA] {glowny}\n\n"
            f"Link w bio, produkt nr {okazja['nr']}.\n"
            f"Cena z chwili publikacji. Aktualną sprawdzisz w sklepie.\n\n"
            + " ".join(_hashtagi(okazja.get("kategoria", ""), okazja.get("marka", ""), marka)))


def przygotuj(okazja: dict, tekst_posta: str, katalog_strony: str | Path, marka: str = "Okazje Dnia") -> Path:
    folder = Path(katalog_strony) / "media" / f"nr{okazja['nr']}"
    folder.mkdir(parents=True, exist_ok=True)
    zdj = pobierz_zdjecie(okazja.get("zdjecie", ""))
    grafika(okazja, zdj, 1350, marka).save(folder / "post.png", optimize=True)
    grafika(okazja, zdj, 1920, marka).save(folder / "story.png", optimize=True)
    plansza_startowa(okazja, marka).save(folder / "intro.png")
    film(folder / "intro.png", folder / "story.png", folder / "film.mp4")
    (folder / "intro.png").unlink(missing_ok=True)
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
            for _ in range(36):  # Instagram przetwarza film – czekamy do 6 minut
                status = _graph("GET", kontener, fields="status_code").get("status_code")
                if status == "FINISHED":
                    break
                if status == "ERROR":
                    raise RuntimeError("Instagram odrzucił film")
                time.sleep(10)
            else:
                raise RuntimeError("Instagram zbyt długo przetwarza film")
        else:
            kontener = _graph("POST", f"{ig}/media", image_url=adres_pliku, caption=podpis)["id"]
        return _graph("POST", f"{ig}/media_publish", creation_id=kontener).get("id") or True
    except Exception as e:
        print(f"  ! Instagram: {e}")
        return False


def facebook_zdjecie(adres_obrazka: str, podpis: str, link: str) -> str | bool:
    strona = os.environ.get("FB_PAGE_ID")
    if not (strona and os.environ.get("FB_PAGE_TOKEN")):
        return False
    try:
        odp = _graph("POST", f"{strona}/photos", url=adres_obrazka,
                     message=podpis.replace("Link w bio, produkt nr", f"Do sklepu: {link}\nNa stronie z bio: produkt nr"))
        return odp.get("post_id") or odp.get("id") or True
    except Exception as e:
        print(f"  ! Facebook: {e}")
        return False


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
        if r["kanal"] == "instagram":
            jako_film = s.get("instagram") == "film" and (folder / "film.mp4").exists()
            ok = instagram(f"{url}/{'film.mp4' if jako_film else 'post.png'}", podpis, jako_film)
        else:
            ok = facebook_zdjecie(f"{url}/post.png", podpis, r["url"])
        baza.oznacz_social(r["nr"], r["kanal"], "opublikowano" if ok else "błąd",
                           ok if isinstance(ok, str) else None, teraz if ok else None)
