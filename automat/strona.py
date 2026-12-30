"""Strona główna (link w bio). Statyczny HTML bez zewnętrznych skryptów, fontów i ciasteczek."""
from __future__ import annotations

import html
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from .writer import proc, zl

e = html.escape

CSS = """
:root{--tusz:#1c1c1e;--szary:#62656b;--linia:#dfe1e5;--tlo:#f0f1f3;--czerwony:#d23b26;--ciemny:#a92a18;--zolty:#ffd60a;--link:#0b4f9e}
*{box-sizing:border-box;min-width:0}html{-webkit-text-size-adjust:100%;scroll-padding-top:16px}
body{margin:0;background:var(--tlo);color:var(--tusz);font:16px/1.5 "Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
.w{max-width:1200px;margin:0 auto;padding:0 16px}a{color:var(--link)}[hidden]{display:none!important}h1,h2,h3,p{margin:0}
:focus-visible{outline:3px solid var(--link);outline-offset:2px}.gora :focus-visible,.menu :focus-visible,footer :focus-visible{outline-color:var(--zolty)}
.gora{background:var(--tusz)}.gora .w{display:flex;align-items:center;gap:14px 36px;padding-top:14px;padding-bottom:14px}
.logo{display:flex;align-items:center;gap:10px;font-weight:700;font-size:23px;color:#fff;text-decoration:none;white-space:nowrap}.logo svg{width:38px;height:38px}
.szukaj{display:flex;flex:1;max-width:640px}.szukaj input{flex:1;height:46px;border:2px solid var(--czerwony);border-right:0;border-radius:4px 0 0 4px;padding:0 14px;font:16px inherit;font-family:inherit;background:#fff;color:var(--tusz);-webkit-appearance:none}
.szukaj button,.kup{background:var(--czerwony);color:#fff;border:0;font:600 16px/1 "Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;cursor:pointer}
.szukaj button{height:46px;padding:0 24px;border-radius:0 4px 4px 0}.szukaj button:hover,.kup:hover{background:var(--ciemny)}
.social{display:flex;gap:18px;margin-left:auto;font-size:15px}.social a{color:#fff;text-decoration:none;padding:10px 0}.social a:hover{text-decoration:underline}
.menu{background:#2b2b2e}.menu .w{display:flex;overflow-x:auto;scrollbar-width:none}
.chip{flex:none;border:0;background:none;color:#fff;font:600 15px inherit;font-family:inherit;height:46px;padding:0 16px;cursor:pointer;border-bottom:4px solid transparent;border-top:4px solid transparent}
.chip:first-child{margin-left:-16px}.chip:hover{background:#3d3d41}.chip[aria-pressed=true]{border-bottom-color:var(--zolty)}
.tyt{font-size:22px;padding-top:16px}.nota{font-size:14px;color:var(--szary);padding:4px 0 12px}h2>a,h3>a{color:inherit;text-decoration:none}h2>a:hover,h3>a:hover{text-decoration:underline}
#brak{background:#fff6cf;border:1px solid #e3c640;border-radius:4px;padding:12px 16px;margin:0 0 16px}
.biale{background:#fff;border:1px solid var(--linia);border-radius:4px}
.top{display:grid;grid-template-columns:minmax(0,2.1fr) minmax(0,1fr);gap:16px;margin-bottom:28px}
.k.glowny{display:grid;grid-template-columns:1fr 1.1fr;gap:28px;padding:24px}.glowny .fot{height:340px}
.glowny h2,.szeroki h3{font-size:23px;line-height:1.25;font-weight:600}.glowny .tr{justify-content:center}
.opis-p{color:#3b3d42;margin-top:10px}
.bok{padding:18px 20px}.bok h2{font-size:18px;margin-bottom:6px}
.bok a{display:grid;grid-template-columns:64px 1fr;gap:12px;align-items:center;padding:10px 0;border-top:1px solid var(--linia);color:inherit;text-decoration:none}
.bok a:hover span{text-decoration:underline}.bok img{width:64px;height:64px;object-fit:contain}.bok b{display:block}.bok em{font-style:normal;color:#b3200d;font-weight:600;margin-left:8px}
.bok span{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:15px;line-height:1.35}
.bok p{font-size:15px;color:#3b3d42;margin:0 0 12px}.bok p b{display:inline}
.pasek{display:flex;justify-content:space-between;align-items:center;gap:8px 20px;flex-wrap:wrap;margin-bottom:12px}.pasek h2{font-size:22px}
select{font:16px inherit;font-family:inherit;height:44px;border:1px solid #b9bcc2;background:#fff;color:inherit;border-radius:4px;padding:0 8px;margin-left:6px}
.siatka{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px}
.k{display:flex;flex-direction:column;padding:16px;position:relative}.k:hover{border-color:#a9adb5}.k:target{outline:4px solid var(--zolty);outline-offset:-1px}
.fot{height:200px;display:flex;align-items:center;justify-content:center}.fot img{max-width:100%;max-height:100%;object-fit:contain}
.tr{display:flex;flex-direction:column;align-items:flex-start;flex:1;margin-top:12px}
.k h3{font-size:16px;line-height:1.35;font-weight:600}.meta{font-size:14px;color:var(--szary);margin-top:4px}
.ceny{display:flex;align-items:center;flex-wrap:wrap;gap:4px 12px;margin-top:14px}.siatka .ceny{margin-top:auto;padding-top:14px}
.cena{font-size:27px;font-weight:700;line-height:1;white-space:nowrap}.cena sup{font-size:.52em;vertical-align:top;position:relative;top:.1em;margin-left:2px}
.obn .cena{background:var(--zolty);padding:7px 10px 6px;border-radius:3px}.glowny .cena,.szeroki .cena{font-size:40px}
.ile{font-size:14px;color:var(--szary);line-height:1.35;margin-top:8px;min-height:19px}.ile strong{color:#b3200d}
.wyk{margin-top:14px;width:100%;max-width:340px;font-size:13px;color:var(--szary)}.wyk svg{display:block;width:100%;height:58px;margin-top:4px}
.kup{display:flex;align-items:center;justify-content:center;height:46px;padding:0 26px;border-radius:4px;text-decoration:none;margin-top:14px}.siatka .kup{width:100%;padding:0 6px;font-size:15px;white-space:nowrap}
.kod{margin-top:10px;padding:8px 10px;border:1px dashed #b9861f;border-radius:4px;background:#fff8e8;font-size:14px;line-height:1.35}.kod small{display:block;color:var(--szary);font-size:12.5px}
.okazje{margin:0 0 28px}.okazje h2{font-size:22px;margin-bottom:12px}#wiecej{margin:20px auto 0;background:#fff;color:var(--tusz);border:1px solid #b9bcc2}#wiecej:hover{background:#e6e8eb}
.brak-kup,.brak-kup:hover{background:#e6e8eb;color:#4a4d53;cursor:default}.pr .brak-kup{display:inline-flex}
.waskie .siatka{grid-template-columns:1fr}.k.szeroki{flex-direction:row;gap:28px;padding:20px 24px}.szeroki .fot{width:260px;height:240px;flex:none}
.szeroki .tr{margin:0;justify-content:center}.waskie .siatka .kup{width:auto}.waskie .siatka .ceny{margin-top:0}
.pusto{grid-column:1/-1;padding:40px 24px}
.fot img{mix-blend-mode:multiply}.filmy{margin:0 0 24px;padding:18px 20px}.filmy h2{margin:0 0 12px;font-size:20px}.filmy>div{display:flex;gap:14px;overflow-x:auto;padding-bottom:6px}.filmy figure{margin:0;flex:0 0 172px}.filmy video{width:172px;height:306px;border-radius:8px;background:#1c1c1e;object-fit:cover;display:block}.filmy figcaption{margin-top:6px;font-size:15px}.zest{margin:0 0 24px;padding:18px 20px}.zest h2{margin:0 0 8px;font-size:20px}.zest>div{display:flex;flex-wrap:wrap;gap:4px 24px}.zest a{padding:4px 0}.opis{display:grid;grid-template-columns:repeat(4,1fr);gap:16px 28px;padding:24px;margin:32px 0}.opis h2{font-size:16px;margin-bottom:4px}.opis p{font-size:15px;color:#3b3d42}
.prawo{max-width:820px;padding:20px 28px 32px;margin:24px 0 40px;background:#fff;border:1px solid var(--linia);border-radius:4px}.prawo h1{font-size:28px;margin:12px 0 4px}.prawo h2{font-size:18px;margin:26px 0 6px}.prawo p{margin:0 0 10px}
.data{color:var(--szary);font-size:14px}.brakdanych{background:#ff0}
footer{background:var(--tusz);color:#d3d5d9;font-size:15px;padding:32px 0 36px}footer a{color:#fff}footer .w{display:grid;grid-template-columns:2fr 1.5fr 1fr;gap:24px 48px}
footer p{margin:0 0 4px}footer b{display:block;margin-bottom:8px;color:#fff;font-size:16px}.prof a{display:inline-block;margin-right:18px;padding:10px 0}.lk a{display:block;padding:4px 0}
@media(max-width:1000px){.siatka{grid-template-columns:repeat(3,minmax(0,1fr))}.top{grid-template-columns:1fr}.opis{grid-template-columns:1fr 1fr}.social{display:none}}
@media(max-width:700px){.gora .w{flex-direction:column;align-items:stretch}.szukaj button{padding:0 16px}.siatka{grid-template-columns:1fr;gap:10px}
.k.glowny{grid-template-columns:1fr;gap:14px;padding:16px}.glowny .fot{height:230px}.glowny h2,.szeroki h3{font-size:20px}
.siatka .k:not(.szeroki){display:grid;grid-template-columns:112px 1fr;gap:14px}.siatka .k:not(.szeroki) .fot{height:130px}.siatka .k:not(.szeroki) .tr{margin:0}
.k.szeroki{flex-direction:column;gap:14px;padding:16px}.szeroki .fot{width:100%;height:220px}.waskie .siatka .kup,.glowny .kup{width:100%}.siatka .kup{font-size:14px;line-height:1.2;white-space:normal;text-align:center}
.opis{grid-template-columns:1fr;padding:18px 16px}footer .w{grid-template-columns:1fr}.lk a{padding:9px 0}.prawo{padding:12px 16px 24px}}
"""

JS = """
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
function temu(iso){const m=Math.round((Date.now()-new Date(iso+'Z'))/6e4);if(m<60)return m<=1?'przed chwilą':m+' min temu';
const h=Math.round(m/60);if(h<24)return h+' godz. temu';const d=Math.round(h/24);return d==1?'wczoraj':d+' dni temu'}
$$('[data-kiedy]').forEach(el=>el.textContent=temu(el.dataset.kiedy));
const bez=s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ł/g,'l');
let kat='',fraza='',caly=false;
function pokaz(){let n=0;const skrot=!(kat||fraza||caly);$$('main .k').forEach(k=>{const jest=!(kat&&k.dataset.kat!==kat)&&fraza.split(' ').every(f=>bez(k.textContent).includes(f));n+=jest;k.hidden=!jest||skrot&&n>24});
if($('#wiecej'))$('#wiecej').hidden=!skrot||n<=24;if($('.okazje'))$('.okazje').hidden=!!(kat||fraza);
if($('.top'))$('.top').hidden=!!(kat||fraza);$('#brak').hidden=n>0||!$('main .k');$('#brak').textContent='Nic nie znaleźliśmy. Spróbuj krótszej nazwy albo numeru z posta.'}
function szukaj(ev){ev.preventDefault();const v=$('#nr').value.trim(),m=v.match(/^(?:nr)?\\s*(\\d{1,5})$/i);kat='';fraza=m?'':bez(v);
$$('.chip').forEach(c=>c.setAttribute('aria-pressed',c.dataset.kat===''));pokaz();
if(m){const k=document.getElementById('p'+m[1]);if(k){caly=true;pokaz();location.hash='';location.hash='p'+m[1]}else{$('#brak').hidden=false;$('#brak').textContent='Nie mamy na liście produktu nr '+m[1]+'. Sprawdź numer w poście.'}}
else if(v)$('#lista').scrollIntoView()}
$$('.chip').forEach(c=>c.onclick=()=>{kat=c.dataset.kat;fraza='';$('#nr').value='';$$('.chip').forEach(x=>x.setAttribute('aria-pressed',x===c));pokaz()});
if($('#sort'))$('#sort').onchange=ev=>{const s=$('main.siatka'),k=$$('main .k'),t=ev.target.value;
k.sort((a,b)=>t==='rabat'?b.dataset.rabat-a.dataset.rabat:t==='cena'?a.dataset.cena-b.dataset.cena:b.dataset.nr-a.dataset.nr);
k.forEach(x=>s.appendChild(x));pokaz()};
function cel(){if(/^#p\\d+$/.test(location.hash)&&!caly){caly=true;pokaz();const k=$(location.hash);if(k)k.scrollIntoView()}}
if($('#wiecej'))$('#wiecej').onclick=()=>{caly=true;pokaz()};addEventListener('hashchange',cel);pokaz();cel();
"""


JAK = "jak-wybieramy.html"
NA_START = 24  # tyle produktów widać od razu, reszta po kliknięciu

LOGO = ('<svg viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="9" fill="#d9412b"/>'
        '<path d="M7 11l7 7 4-4 7 7" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M19 21h6v-6" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>')
FAVICON = ("data:image/svg+xml," + LOGO.replace('aria-hidden="true"', 'xmlns="http://www.w3.org/2000/svg"')
           .replace('"', "%22").replace("#", "%23").replace("<", "%3C").replace(">", "%3E"))
NAZWY_PROFILI = {"instagram": "Instagram", "tiktok": "TikTok", "facebook": "Facebook"}


def _firma(cfg: dict) -> dict:
    """Dane firmy; brakujące pola oznaczone na żółto, żeby od razu było widać, co uzupełnić."""
    f = cfg.get("firma", {}) or {}
    brak = '<span class="brakdanych">[uzupełnij w config.yaml]</span>'
    return {k: (e(str(f[k])) if f.get(k) else brak) for k in ("nazwa", "nip", "adres", "email")} | {
        "mail_link": (f'<a href="mailto:{e(f["email"])}">{e(f["email"])}</a>' if f.get("email") else brak)}


def _profile(cfg: dict) -> str:
    p = cfg.get("profile", {}) or {}
    return "".join(f'<a href="{e(p[k])}" rel="me noopener" target="_blank">{n}</a>' for k, n in NAZWY_PROFILI.items() if p.get(k))


def _naglowek(cfg: dict, z_szukajka: bool) -> str:
    nazwa = e(cfg.get("nazwa", "Okazje Dnia"))
    szukaj = ('<form class="szukaj" role="search" onsubmit="szukaj(event)">'
              '<input id="nr" type="search" placeholder="Nazwa albo numer z posta" autocomplete="off" aria-label="Nazwa albo numer produktu">'
              '<button>Szukaj</button></form>') if z_szukajka else ""
    prof = _profile(cfg)
    return (f'<header class="gora"><div class="w"><a class="logo" href="index.html">{LOGO}{nazwa}</a>{szukaj}'
            f'{f"""<div class="social">{prof}</div>""" if prof else ""}</div></header>')


def _stopka(cfg: dict, teraz: datetime) -> str:
    nazwa = e(cfg.get("nazwa", "Okazje Dnia"))
    f = _firma(cfg)
    prof = _profile(cfg)
    zest = '<a href="index.html#zestawienia">Zestawienia z cenami</a>' if cfg.get("tematy") else ""
    return f"""<footer><div class="w"><div><b>{nazwa}</b>
<p>Strona zawiera linki afiliacyjne (reklama). Ceny mogą się zmienić, obowiązuje cena w sklepie.</p>
<p>Ostatnia aktualizacja: {teraz.replace(tzinfo=timezone.utc).astimezone(ZoneInfo("Europe/Warsaw")):%d.%m.%Y, %H:%M}</p>{f'<div class="prof">{prof}</div>' if prof else ''}</div>
<div><b>Wydawca</b><p>{f['nazwa']}</p><p>NIP {f['nip']}</p><p>{f['adres']}</p><p>{f['mail_link']}</p></div>
<div class="lk"><b>Informacje</b><a href="informacje.html">Informacje prawne</a><a href="polityka-prywatnosci.html">Polityka prywatności</a>
<a href="{JAK}">Jak wybieramy produkty</a><a href="index.html#jak">Skąd są ceny</a>{zest}<a href="feed.xml">RSS</a></div></div></footer>"""


def _weryfikacja(cfg: dict) -> str:
    """Meta tagi potwierdzające własność strony (sieci afiliacyjne itp.), z config.yaml: strona.weryfikacja."""
    return "".join(f'<meta name="{e(str(k))}" content="{e(str(v))}">'
                   for k, v in (cfg.get("weryfikacja") or {}).items())


def _udostepnianie(cfg: dict) -> str:
    adres = e(cfg.get("adres_strony", "").rstrip("/"))
    return (f'<link rel="canonical" href="{adres}/"><meta property="og:type" content="website"><meta property="og:url" content="{adres}/">'
            f'<meta property="og:image" content="{adres}/og.png">') if adres else ""


# nazwy ze sklepów bywają reklamowe („Inteligentna kuchnia”) albo zbyt ogólne („Sprzęt AGD”),
# więc na stronie używamy zwykłych działów; pierwszy pasujący fragment wygrywa
DZIALY = [("oświetleni", "Lampy"), ("lampy", "Lampy"), ("świeże pranie", "Pranie"), ("żelazka", "Pranie"),
          ("parownic", "Pranie"), ("pielęgnacji ciała", "Uroda i zdrowie"), ("wagi", "Uroda i zdrowie"),
          ("czysty dom", "Sprzątanie"), ("odkurzacz", "Sprzątanie"), ("mopy", "Sprzątanie"),
          ("kuchni", "Kuchnia"), ("agd wolnostojące", "Kuchnia"), ("do zabudowy", "Kuchnia"),
          ("dla dziecka", "Dla dzieci"), ("rtv", "Elektronika"), ("telefon", "Elektronika"), ("stacje pogody", "Elektronika"),
          ("sprzęt agd", "Dom")]


def _kategoria(kat: str | None) -> str:
    male = (kat or "").lower()
    for fragment, dzial in DZIALY:
        if fragment in male:
            return dzial
    return (kat or "").split(">")[0].split("/")[0].strip() or "Inne"


def _wykres(punkty: list) -> str:
    """Schodkowy wykres ceny z naszych zapisów: [(dzień, cena), ...]. Oś ceny zaczyna się od zera, żeby nie wyolbrzymiać spadku."""
    if len(punkty) < 7:
        return ""
    ceny = [c for _, c in punkty]
    maks = max(ceny) * 1.08
    x = lambda n: n * 300 / (len(ceny) - 1)
    y = lambda c: 56 - 54 * c / maks
    linia = f"M0 {y(ceny[0]):.1f}" + "".join(f"H{x(n):.1f}V{y(c):.1f}" for n, c in enumerate(ceny) if n)
    return (f'<div class="wyk">Cena z {len(ceny)} dni naszych zapisów: od {zl(min(ceny))} do {zl(max(ceny))}'
            f'<svg viewBox="0 0 300 58" preserveAspectRatio="none" aria-hidden="true"><path d="{linia}V56H0Z" fill="#eceef1"/>'
            f'<path d="{linia}" fill="none" stroke="#1c1c1e" stroke-width="2" vector-effect="non-scaling-stroke"/>'
            f'<path d="M{x(len(ceny) - 1.6):.1f} {y(ceny[-1]):.1f}H300" stroke="#d23b26" stroke-width="5" vector-effect="non-scaling-stroke"/></svg></div>')


BRAK = '<span class="kup brak-kup">Chwilowo niedostępne</span>'


def kody(plik: str | Path, teraz: datetime) -> dict[str, dict]:
    """Ważne dziś kody rabatowe: {klucz produktu: wpis z kody.yaml}."""
    if not Path(plik).exists():
        return {}
    dzis = teraz.date()
    return {k: w for w in yaml.safe_load(Path(plik).read_text(encoding="utf-8")) or [] if w["do"] >= dzis for k in w["produkty"]}


def _kod(w: dict | None, cena: float | None = None) -> str:
    if not w:
        return ""
    ile = f": {zl(round(cena * (100 - w['procent']) / 100, 2))}" if cena else ""
    return f'<p class="kod">Z kodem <b>{e(w["kod"])}</b> taniej o {w["procent"]}%{ile}<small>kod wpisz w koszyku, ważny do {w["do"]:%d.%m}</small></p>'


def _karta(r, klasa: str, historia: dict, pelna: bool, id_: str = "", h: str = "h3", mini: dict = {}, kolej: int = 0, podstr: dict = {}, brak: bool = False, kod: dict | None = None) -> str:
    duze = klasa.startswith(("k glowny", "k biale szeroki"))
    adres = r["zdjecie"] if duze else mini.get(r["zdjecie"], r["zdjecie"])
    zdj = (f'<img src="{e(adres)}" alt="" loading="lazy" onerror="this.remove()">' if r["zdjecie"] else "")
    zlote, grosze = f"{r['cena']:.2f}".split(".")
    zlote = f"{int(zlote):,}".replace(",", "&nbsp;")
    if brak:
        ile = "cena z dnia, w którym go pokazaliśmy"
    elif r["rabat"]:
        ile = f'zwykle ok. {zl(r["cena_odniesienia"])}, <strong>{proc(round(r["rabat"]))}% taniej</strong>'
    else:
        ile = "<span>polecane</span>" if r["nr"] else "aktualna cena w sklepie"
    czas = f'<span data-kiedy="{e(r["kiedy"])}">{e(r["kiedy"][:10])}</span>'
    # produkty z katalogu nie mają numeru, bo nie miały posta
    meta = f"nr {r['nr']}, {e(r['sklep'] or '')}, {czas}" if r["nr"] else f"{e(r['sklep'] or '')}, cena sprawdzona {czas}"
    # opis tylko przy polecanych (bez obniżki); przy obniżkach mówi za nas wykres
    opis = "" if not pelna or r["rabat"] else (r["tekst"] or "").split("\n\n")[0].split(" Kosztuje ")[0].replace("?.", "?")
    opis = f'<p class="opis-p">{e(opis)}</p>' if len(opis) > 20 else ""
    wykres = _wykres(historia.get(r["klucz"], [])) if pelna and r["rabat"] else ""
    tytul = f'<a href="{podstr[r["klucz"]]}">{e(r["tytul"])}</a>' if r["klucz"] in podstr else e(r["tytul"])
    kup = (BRAK if brak else f'<a class="kup" href="{e(r["url"])}" rel="sponsored nofollow noopener" target="_blank" '
           f'aria-label="Sprawdź w {e(r["sklep"] or "sklepie")}: {e(r["tytul"])}">Sprawdź w {e(r["sklep"] or "sklepie")}</a>')
    return f"""<article class="{klasa}{' obn' if r['rabat'] and not brak else ''}"{id_} data-kat="{e(_kategoria(r['kategoria']))}" data-rabat="{r['rabat']}" data-cena="{r['cena']}" data-nr="{r['nr'] or -kolej}">
<div class="fot">{zdj}</div><div class="tr"><{h}>{tytul}</{h}>
<p class="meta">{meta}</p>{opis}
<div class="ceny"><div class="cena">{zlote}<sup>{grosze} zł</sup></div></div><p class="ile">{ile}</p>{"" if brak else _kod(kod)}{wykres}
{kup}</div></article>"""


def generuj(publikacje, cfg: dict, teraz: datetime) -> str:
    nazwa = cfg.get("nazwa", "Okazje Dnia")
    rows = [*publikacje, *cfg.get("katalog_produktow", [])]
    mini = cfg.get("miniatury", {})

    licznik = Counter(_kategoria(r["kategoria"]) for r in rows)
    # najpierw kategorie, które najlepiej działają na social media (analiza), potem najliczniejsze
    ranking = [k for k in cfg.get("ranking_kategorii", []) if k in licznik]
    kategorie = (ranking + [k for k, _ in licznik.most_common() if k not in ranking])[:8]
    chipy = '<button class="chip" data-kat="" aria-pressed="true">Wszystkie</button>' + "".join(
        f'<button class="chip" data-kat="{e(k)}" aria-pressed="false">{e(k)}</button>' for k in kategorie)

    historia, podstr = cfg.get("historia", {}), cfg.get("adresy_produktow", {})
    nie = cfg.get("niedostepne", ())
    malo = len(rows) < 4  # przy kilku produktach szerokie kafle z opisem zamiast pustej siatki
    karty = [_karta(r, "k biale szeroki" if malo else "k biale", historia, malo,
                    f' id="p{r["nr"]}"' if r["nr"] else "", mini=mini, kolej=n, podstr=podstr, brak=r["klucz"] in nie, kod=cfg.get("kody", {}).get(r["klucz"])) for n, r in enumerate(rows)]
    obnizki = sorted((r for r in rows if r["rabat"] and r["klucz"] not in nie), key=lambda r: r["rabat"], reverse=True)
    top = ""
    if not malo:
        jest = [r for r in rows if r["klucz"] not in nie] or rows
        glowny = next((r for r in jest if r["rabat"]), None) or next((r for r in jest if r["klucz"] in cfg.get("kody", {})), jest[0])  # obniżka, potem kod rabatowy, potem najnowszy
        lista = [r for r in obnizki if r is not glowny][:4]
        if len(lista) >= 3:
            bok = "<h2>Największe obniżki</h2>" + "".join(
                f'<a href="#p{r["nr"]}"><img src="{e(mini.get(r["zdjecie"], r["zdjecie"] or ""))}" alt="" loading="lazy"><div><span>{e(r["tytul"])}</span>'
                f'<b>{zl(r["cena"])}<em>−{proc(round(r["rabat"]))}%</em></b></div></a>' for r in lista)
        else:
            bok = ("<h2>Jak czytać ceny</h2><p><b>Cena na żółtym tle</b> to obniżka. Sprawdziliśmy ją we własnych zapisach cen.</p>"
                   "<p><b>Polecane</b> to produkty w zwykłej cenie sklepu, bez obniżki.</p>"
                   "<p><b>Numer</b> przy produkcie jest taki sam jak w naszym poście. Możesz go wpisać w wyszukiwarkę.</p>")
        top = f'<div class="top">{_karta(glowny, "k glowny biale", historia, True, "", "h2", podstr=podstr, brak=glowny["klucz"] in nie, kod=cfg.get("kody", {}).get(glowny["klucz"]))}<aside class="bok biale">{bok}</aside></div>'

    # prawdziwe obniżki i działające kody na samej górze; gdy ich nie ma, sekcja znika
    okazje = [] if malo else [r for r in [*obnizki, *(r for r in rows if not r["rabat"] and r["klucz"] not in nie and r["klucz"] in cfg.get("kody", {}))] if r is not glowny][:8]
    okazje = (f'<section class="okazje" aria-label="Obniżki i kody rabatowe"><h2>Obniżki i kody rabatowe</h2><div class="siatka">'
              + "".join(_karta(r, "k biale", historia, False, mini=mini, podstr=podstr, kod=cfg.get("kody", {}).get(r["klucz"])) for r in okazje)
              + "</div></section>") if len(okazje) >= 2 else ""

    filmy = "".join(
        f'<figure><video controls preload="none" playsinline poster="media/nr{r["nr"]}/okladka.jpg" src="media/nr{r["nr"]}/film.mp4" '
        f'aria-label="Film: {e(r["tytul"])}"></video><figcaption><a href="#p{r["nr"]}">nr {r["nr"]}, {zl(r["cena"])}</a></figcaption></figure>'
        for r in rows if r["nr"] in cfg.get("filmy", ()))
    if filmy:
        filmy = f'<section class="filmy biale" aria-label="Filmy"><h2>Ostatnie filmy</h2><div>{filmy}</div></section>'

    tematy = "".join(f'<a href="{a}">{e(n)}</a>' for a, n in cfg.get("tematy", []))
    if tematy:
        tematy = f'<nav class="zest biale" id="zestawienia" aria-label="Zestawienia"><h2>Zestawienia z cenami</h2><div>{tematy}</div></nav>'

    sort = ("""<label>Sortuj<select id="sort"><option value="nowe">od najnowszych</option><option value="rabat">od największej obniżki</option>
<option value="cena">od najtańszych</option></select></label>""" if not malo else "")
    pasek = f'<div class="pasek" id="lista"><h2>{"Ostatnio dodane" if malo else "Wszystkie produkty"}</h2>{sort}</div>'
    menu = f'<nav class="menu" aria-label="Kategorie"><div class="w">{chipy}</div></nav>' if rows else ""

    schema = json.dumps({"@context": "https://schema.org", "@type": "WebSite", "name": nazwa,
                         "url": cfg.get("adres_strony", "")}, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(nazwa)}: rzeczy do domu z cenami ze sklepów</title>
<meta name="description" content="Kuchnia, sprzątanie, pranie, lampy i elektronika. Ceny ze sklepów i obniżki, które sami sprawdzamy.">
{_udostepnianie(cfg)}<meta property="og:title" content="{e(nazwa)}"><meta property="og:description" content="Rzeczy do domu z cenami ze sklepów i sprawdzone obniżki.">
<meta name="theme-color" content="#1c1c1e"><link rel="alternate" type="application/rss+xml" href="feed.xml">{_weryfikacja(cfg)}
<link rel="icon" href="{FAVICON}">
<script type="application/ld+json">{schema}</script><style>{CSS}</style></head>
<body>
{_naglowek(cfg, True)}

{menu}
<div class="w{' waskie' if malo else ''}">
<h1 class="tyt">Rzeczy do domu z cenami ze sklepów</h1>
<p class="nota">Reklama. Linki do sklepów są <a href="informacje.html">afiliacyjne</a>.</p>
<p id="brak" role="status" hidden></p>
{top}{okazje}{tematy}{filmy}{pasek}
<main class="siatka">{''.join(karty) or '<p class="pusto biale">Na razie nic tu nie ma. Pierwsze produkty dodamy niedługo.</p>'}</main>
{f'<button class="kup" id="wiecej" type="button" hidden>Pokaż wszystkie produkty ({len(rows)})</button>' if len(rows) > NA_START else ''}

<section class="opis biale" id="jak">
<div><h2>Skąd wiemy, że coś potaniało</h2><p>Kilka razy dziennie zapisujemy ceny ze sklepów. Żółte tło ceny oznacza, że dzisiejsza cena jest najniższa z ostatnich 30 dni naszych zapisów (na początku z krótszego okresu, co najmniej tygodnia) i dużo niższa od tej, którą produkt miał zwykle.</p></div>
<div><h2>Co znaczy „polecane”</h2><p>Produkt wybraliśmy ręcznie i nie ma na niego obniżki. Podajemy zwykłą cenę ze sklepu z dnia, w którym go dodaliśmy. Produkty bez numeru nie miały jeszcze posta, a ich ceny odświeżamy kilka razy dziennie.</p></div>
<div><h2>Cena w sklepie jest inna</h2><p>Tak bywa, promocje kończą się bez zapowiedzi. Liczy się cena, którą widzisz w sklepie.</p></div>
<div><h2>Zakupy i zwroty</h2><p>Niczego sami nie sprzedajemy. Zamówienie, dostawę i zwrot załatwiasz ze sklepem, do którego prowadzi link.</p></div>
</section></div>

{_stopka(cfg, teraz)}
<script>{JS}</script></body></html>"""


# ---------- podstrony prawne ----------

def _podstrona(cfg: dict, teraz: datetime, tytul: str, tresc: str) -> str:
    nazwa = e(cfg.get("nazwa", "Okazje Dnia"))
    return f"""<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{tytul} | {nazwa}</title><meta name="theme-color" content="#1c1c1e"><link rel="icon" href="{FAVICON}">
<style>{CSS}</style></head><body>
{_naglowek(cfg, False)}
<main class="w"><article class="prawo"><a class="wroc" href="index.html">Wróć na stronę główną</a>
<h1>{tytul}</h1><p class="data">Obowiązuje od {teraz:%d.%m.%Y}</p>{tresc}</article></main>
{_stopka(cfg, teraz)}</body></html>"""


def podstrony(cfg: dict, teraz: datetime) -> dict[str, str]:
    """Zwraca {nazwa_pliku: html}. Wzory do sprawdzenia przez Ciebie / księgowego / prawnika."""
    nazwa = e(cfg.get("nazwa", "Okazje Dnia"))
    f = _firma(cfg)
    adres = e(cfg.get("adres_strony", "")) or "tej stronie"

    prywatnosc = f"""
<h2>1. Kto jest administratorem danych</h2>
<p>Administratorem danych jest {f['nazwa']}, {f['adres']}, NIP {f['nip']} (dalej: „my”). Serwis {nazwa} prowadzimy
w ramach naszej działalności gospodarczej. Kontakt w sprawach danych osobowych: {f['mail_link']}.</p>
<h2>2. Co dzieje się, gdy przeglądasz stronę</h2>
<p>Strona nie używa ciasteczek (cookies), narzędzi analitycznych ani pikseli reklamowych. Nie prowadzimy kont
użytkowników i nie zbieramy formularzy.</p>
<p>Strona jest utrzymywana na serwerach GitHub Pages (GitHub, Inc.). Jak każdy serwer, zapisuje on techniczne dane
połączenia, np. adres IP, w celu zapewnienia bezpieczeństwa i działania usługi. Zasady opisuje
<a href="https://docs.github.com/pl/site-policy/privacy-policies/github-general-privacy-statement" rel="noopener">polityka prywatności GitHub</a>.</p>
<h2>3. Linki do sklepów (afiliacyjne)</h2>
<p>Przyciski „Sprawdź w…” prowadzą do sklepów przez sieć afiliacyjną. Dopiero po kliknięciu sieć afiliacyjna
i sklep mogą zapisać ciasteczka, żeby rozpoznać, że zakup był z naszego linku. Odpowiadają za to one jako osobni
administratorzy. Zasady znajdziesz w ich politykach prywatności. Do nas trafia tylko zbiorcza informacja
o liczbie i wartości zamówień, bez Twoich danych.</p>
<h2>4. Kontakt mailowy</h2>
<p>Jeśli do nas napiszesz, przetwarzamy Twój adres e-mail i treść wiadomości, żeby odpowiedzieć (art. 6 ust. 1 lit. f RODO
– nasz prawnie uzasadniony interes). Korespondencję przechowujemy do zakończenia sprawy, a następnie maksymalnie
przez okres przedawnienia ewentualnych roszczeń.</p>
<h2>5. Nasze profile w mediach społecznościowych</h2>
<p>Prowadzimy profile na Facebooku, Instagramie i TikToku. Gdy je odwiedzasz lub komentujesz, Twoje dane przetwarza
także operator serwisu (Meta Platforms Ireland Ltd., TikTok Technology Ltd.) na zasadach swoich regulaminów. W zakresie
statystyk profilu Meta i my jesteśmy współadministratorami. Widzimy tylko to, co publicznie udostępnisz, oraz zbiorcze statystyki.</p>
<h2>6. Twoje prawa</h2>
<p>Masz prawo dostępu do danych, ich sprostowania, usunięcia, ograniczenia przetwarzania, sprzeciwu oraz skargi do
Prezesa Urzędu Ochrony Danych Osobowych (ul. Stawki 2, 00-193 Warszawa). Napisz na {f['mail_link']}.</p>
<h2>7. Zmiany</h2>
<p>Jeśli zmienimy sposób działania strony (np. dodamy newsletter), zaktualizujemy tę politykę na {adres}.</p>"""

    informacje = f"""
<h2>Wydawca serwisu</h2>
<p>{f['nazwa']}<br>{f['adres']}<br>NIP {f['nip']}<br>E-mail: {f['mail_link']}</p>
<h2>Czym jest {nazwa}</h2>
<p>{nazwa} to serwis informacyjny o obniżkach cen w sklepach internetowych. Nie sprzedajemy produktów.
Umowę kupna zawierasz zawsze bezpośrednio ze sklepem, który odpowiada za produkt, dostawę, zwroty i reklamacje.</p>
<h2>Linki afiliacyjne i oznaczenie reklamy</h2>
<p>Linki do sklepów są linkami afiliacyjnymi. Cena dla Ciebie
się nie zmienia. Współpracujemy ze sklepami przez sieć afiliacyjną, dlatego wszystkie wpisy na stronie i w mediach społecznościowych oznaczamy jako reklamę (#reklama).</p>
<h2>Jak wybieramy okazje i czym jest cena „zwykle”</h2>
<p>Ceny sprawdzamy automatycznie kilka razy dziennie. Pokazujemy produkt, gdy jego cena jest wyraźnie niższa od ceny typowej,
czyli mediany cen z naszego monitoringu z ostatnich 30 dni, i jest najniższa w tym okresie. Cena podana po słowie „zwykle” to właśnie ta
cena typowa. Wyjątkowo, przy produktach bez historii, może to być cena sprzed obniżki ze sklepu.</p>
<p>Produkty z napisem „polecane” wybieramy ręcznie. Nie mają obniżki, pokazujemy je z ceną ze sklepu z dnia publikacji.</p>
<h2>Aktualność cen</h2>
<p>Ceny i dostępność mogą się zmienić w każdej chwili. Wiążąca jest zawsze cena w sklepie w momencie zakupu.
Dokładamy starań, żeby informacje były aktualne, ale nie gwarantujemy, że promocja nadal trwa.</p>
<h2>Prawa do treści</h2>
<p>Nazwy produktów, zdjęcia i znaki towarowe należą do ich właścicieli i są używane wyłącznie w celu informacyjnym,
na podstawie materiałów udostępnionych przez sklepy w programach partnerskich.</p>
<h2>Kontakt i zgłoszenia</h2>
<p>Błąd w cenie, prośba o usunięcie materiału albo pytanie? Napisz: {f['mail_link']}. Odpowiadamy zwykle w ciągu 2 dni roboczych.</p>"""

    jak = f"""
<h2>Skąd są produkty</h2>
<p>Pokazujemy rzeczy do domu ze sklepów, z którymi współpracujemy przez sieć afiliacyjną. Nie porównujemy całego rynku,
więc ten sam produkt może być gdzie indziej tańszy.</p>
<h2>Jak powstają zestawienia</h2>
<p>Do zestawienia trafiają produkty jednego rodzaju, często do określonej kwoty. Układamy je od najtańszego.
O kolejności decyduje wyłącznie cena.</p>
<h2>Co znaczy „polecane”</h2>
<p>Te produkty wybraliśmy ręcznie. Mają zwykłą cenę sklepu, bez obniżki. Obniżki oznaczamy osobno, żółtym tłem ceny.</p>
<h2>Skąd wiemy, że coś potaniało</h2>
<p>Kilka razy dziennie zapisujemy ceny ze sklepów i porównujemy je z wcześniejszymi. Szczegóły są w <a href="informacje.html">informacjach prawnych</a>.</p>
<h2>Kody rabatowe</h2>
<p>Kod pokazujemy przy produktach, dla których zadziałał w koszyku sklepu. Podajemy też, do kiedy jest ważny.</p>
<h2>Czy testujemy produkty</h2>
<p>Nie. Opisy, parametry i podpowiedzi „dla kogo” przygotowujemy na podstawie danych ze sklepów. Gdy sklep czegoś nie podaje, wstawiamy kreskę.</p>
<h2>Jak zarabiamy</h2>
<p>Linki do sklepów są afiliacyjne. Gdy coś przez nie kupisz, możemy dostać wynagrodzenie od sklepu. Cena dla Ciebie się nie zmienia.</p>
<h2>Widzisz błąd?</h2>
<p>Napisz: {f['mail_link']}.</p>"""

    return {JAK: _podstrona(cfg, teraz, "Jak wybieramy produkty", jak).replace("Obowiązuje od", "Stan na"),
            "polityka-prywatnosci.html": _podstrona(cfg, teraz, "Polityka prywatności", prywatnosc),
            "informacje.html": _podstrona(cfg, teraz, "Informacje prawne", informacje)}
