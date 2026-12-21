"""Publikacja: strona www (GitHub Pages), kanał Telegram, fanpage na Facebooku."""
from __future__ import annotations

import html
import os
from datetime import datetime
from email.utils import format_datetime
from pathlib import Path

import requests

from . import strona as szablon_strony
from .writer import proc, zl


# ---------- Telegram ----------

def telegram(tekst: str, zdjecie: str) -> bool:
    token, czat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and czat):
        return False
    api = f"https://api.telegram.org/bot{token}"
    try:
        if zdjecie and len(tekst) <= 1024:
            r = requests.post(f"{api}/sendPhoto", timeout=30,
                              data={"chat_id": czat, "photo": zdjecie, "caption": tekst})
            if r.ok:
                return True
        r = requests.post(f"{api}/sendMessage", timeout=30, data={"chat_id": czat, "text": tekst})
        if not r.ok:
            print(f"  ! Telegram: {r.status_code} {r.text[:200]}")
        return r.ok
    except requests.RequestException as e:
        print(f"  ! Telegram: {e}")
        return False


# ---------- Facebook (fanpage) ----------

def facebook(tekst: str, link: str, wersja: str = "v21.0") -> bool:
    token, strona = os.environ.get("FB_PAGE_TOKEN"), os.environ.get("FB_PAGE_ID")
    if not (token and strona):
        return False
    from .social import _token
    token = _token()
    try:
        r = requests.post(f"https://graph.facebook.com/{wersja}/{strona}/feed", timeout=30,
                          data={"message": tekst, "link": link, "access_token": token})
        if not r.ok:
            print(f"  ! Facebook: {r.status_code} {r.text[:200]}")
        return r.ok
    except requests.RequestException as e:
        print(f"  ! Facebook: {e}")
        return False


# ---------- Strona www + RSS ----------

def strona(publikacje, cfg: dict, katalog: str | Path, teraz: datetime) -> None:
    katalog = Path(katalog)
    katalog.mkdir(parents=True, exist_ok=True)
    nazwa = html.escape(cfg.get("nazwa", "Okazje dnia"))
    opis = html.escape(cfg.get("opis", "Obniżki cen sprawdzane automatycznie co kilka godzin."))
    strona_html = szablon_strony.generuj(publikacje, cfg, teraz)
    (katalog / "index.html").write_text(strona_html, encoding="utf-8")
    for plik, tresc in szablon_strony.podstrony(cfg, teraz).items():
        (katalog / plik).write_text(tresc, encoding="utf-8")
    panel_social(publikacje, katalog, nazwa)

    # RSS – przydatny do podpięcia newslettera albo innych kanałów
    adres = cfg.get("adres_strony", "")
    elementy = "".join(
        f"<item><title>{html.escape(r['tytul'])}: {zl(r['cena'])}{f" (−{proc(r['rabat'])}%)" if r['rabat'] else ""}</title>"
        f"<link>{html.escape(r['url'])}</link><guid isPermaLink=\"false\">{html.escape(r['klucz'] + r['kiedy'])}</guid>"
        f"<pubDate>{format_datetime(datetime.fromisoformat(r['kiedy']).astimezone())}</pubDate>"
        f"<description>{html.escape(r['tekst'])}</description></item>"
        for r in publikacje
    )
    rss = (f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{nazwa}</title>'
           f"<link>{html.escape(adres)}</link><description>{opis}</description>{elementy}</channel></rss>")
    (katalog / "feed.xml").write_text(rss, encoding="utf-8")


def panel_social(publikacje, katalog: Path, nazwa: str) -> None:
    """Twój panel: gotowe zdjęcia, filmy i opisy do wrzucenia (np. ręcznie na TikToka) – social.html."""
    e = html.escape
    bloki = []
    for r in publikacje:
        folder = katalog / "media" / f"nr{r['nr']}"
        if not (folder / "opis.txt").exists():
            continue
        podpis = (folder / "opis.txt").read_text(encoding="utf-8")
        film = (f'<video src="media/nr{r["nr"]}/film.mp4" controls muted playsinline></video>'
                f'<a href="media/nr{r["nr"]}/film.mp4" download>⬇ Film (Reels / TikTok)</a>'
                if (folder / "film.mp4").exists() else "")
        bloki.append(f"""<section><h2>nr {r['nr']}: {e(r['tytul'])}</h2><div class="g">
<img src="media/nr{r['nr']}/post.png" alt=""><img src="media/nr{r['nr']}/story.png" alt="">{film}</div>
<div class="l"><a href="media/nr{r['nr']}/post.png" download>⬇ Post</a><a href="media/nr{r['nr']}/story.png" download>⬇ Story</a></div>
<textarea readonly id="o{r['nr']}">{e(podpis)}</textarea>
<button onclick="navigator.clipboard.writeText(document.getElementById('o{r['nr']}').value);this.textContent='Skopiowano ✓'">Kopiuj opis</button></section>""")
    (katalog / "social.html").write_text(f"""<!DOCTYPE html><html lang="pl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Materiały | {nazwa}</title><style>
body{{font-family:system-ui,sans-serif;margin:0;background:#f5f5f4;padding:16px}}h1{{font-size:22px}}
section{{background:#fff;border-radius:12px;padding:14px;margin:0 0 16px}}h2{{font-size:16px;margin:0 0 10px}}
.g{{display:flex;gap:10px;overflow-x:auto}}.g img,.g video{{height:320px;border-radius:8px;border:1px solid #ddd}}
.l{{display:flex;gap:14px;margin:8px 0}}a{{color:#b91c1c;font-weight:600}}
textarea{{width:100%;height:150px;font-size:14px;margin-top:6px}}button{{padding:10px 16px;border:0;border-radius:8px;
background:#1c1917;color:#fff;font-weight:700;margin-top:6px}}</style></head><body>
<h1>Materiały do social media</h1>
<p>Na telefonie: pobierz film, wrzuć na TikTok (dodaj muzykę z biblioteki TikToka), wklej opis. W ustawieniach posta
TikToka włącz przełącznik „Treść komercyjna / reklama”.</p>
{''.join(bloki) or '<p>Brak materiałów.</p>'}</body></html>""", encoding="utf-8")
