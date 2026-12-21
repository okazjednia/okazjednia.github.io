"""Strona główna (link w bio). Statyczny HTML bez zewnętrznych skryptów, fontów i ciasteczek."""
from __future__ import annotations

import html
import json
import statistics
from collections import Counter
from datetime import datetime, timedelta

from .writer import proc, zl

e = html.escape

CSS = """
:root{--tlo:#faf7f2;--karta:#fff;--tusz:#1d1b18;--szary:#6f6a63;--linia:#ebe5dc;--akcent:#d9412b;--akcent-j:#fdeee9;
--zielony:#1f7a4d;--r:16px;--cien:0 1px 2px rgba(29,27,24,.06),0 6px 24px -12px rgba(29,27,24,.18)}
*{box-sizing:border-box}html{scroll-behavior:smooth;-webkit-text-size-adjust:100%}
body{margin:0;background:var(--tlo);color:var(--tusz);font:16px/1.55 ui-sans-serif,-apple-system,BlinkMacSystemFont,"Segoe UI",
Roboto,"Helvetica Neue",Arial,sans-serif;-webkit-font-smoothing:antialiased}
a{color:inherit}.w{max-width:1120px;margin:0 auto;padding:0 20px}
.gora{border-bottom:1px solid var(--linia);background:rgba(250,247,242,.92);backdrop-filter:saturate(1.4) blur(8px);
position:sticky;top:0;z-index:10}.gora .w{display:flex;align-items:center;justify-content:space-between;height:62px;gap:12px}
.logo{display:flex;align-items:center;gap:10px;font-weight:800;font-size:19px;letter-spacing:-.02em;text-decoration:none}
.logo i{width:30px;height:30px;border-radius:9px;background:var(--akcent);display:grid;place-items:center;color:#fff;
font-style:normal;font-size:15px;transform:rotate(-6deg)}
.nrbox{display:flex;align-items:center;gap:6px;background:var(--karta);border:1px solid var(--linia);border-radius:999px;padding:4px 4px 4px 14px}
.nrbox label{font-size:13px;color:var(--szary);white-space:nowrap}
.nrbox input{width:64px;border:0;background:transparent;font:inherit;font-weight:700;font-size:16px;outline:none}
.nrbox button{border:0;background:var(--tusz);color:#fff;border-radius:999px;padding:7px 14px;font:inherit;font-size:14px;font-weight:600;cursor:pointer}
.hero{padding:56px 0 30px}.hero h1{font-size:clamp(32px,5.2vw,54px);line-height:1.05;letter-spacing:-.035em;margin:0 0 16px;max-width:760px}
.hero h1 em{font-style:normal;color:var(--akcent);background:linear-gradient(transparent 62%,var(--akcent-j) 62%)}
.hero p{font-size:18px;color:var(--szary);max-width:620px;margin:0}
.liczby{display:flex;gap:28px;flex-wrap:wrap;margin-top:28px}.liczby div{font-size:14px;color:var(--szary)}
.liczby b{display:block;font-size:26px;color:var(--tusz);letter-spacing:-.02em}
.pasek{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:26px 0 16px}
.chipy{display:flex;gap:8px;overflow-x:auto;padding-bottom:4px;scrollbar-width:none}
.chip{border:1px solid var(--linia);background:var(--karta);border-radius:999px;padding:7px 14px;font:inherit;font-size:14px;
cursor:pointer;white-space:nowrap;color:var(--tusz)}.chip[aria-pressed=true]{background:var(--tusz);color:#fff;border-color:var(--tusz)}
select{font:inherit;font-size:14px;border:1px solid var(--linia);background:var(--karta);border-radius:10px;padding:7px 10px;color:var(--tusz)}
.siatka{display:grid;gap:18px;grid-template-columns:repeat(auto-fill,minmax(258px,1fr));margin-bottom:64px}
.k{background:var(--karta);border-radius:var(--r);box-shadow:var(--cien);display:flex;flex-direction:column;overflow:hidden;
scroll-margin-top:90px;transition:transform .15s ease,box-shadow .15s ease}
.k:hover{transform:translateY(-2px);box-shadow:0 1px 2px rgba(29,27,24,.06),0 14px 32px -14px rgba(29,27,24,.28)}
.k:target{outline:3px solid var(--akcent);outline-offset:3px}
.fot{position:relative;aspect-ratio:4/3;background:#fff;border-bottom:1px solid var(--linia)}
.fot img{position:relative;width:100%;height:100%;object-fit:contain;padding:18px;background:#fff}
.fot .brak{position:absolute;inset:0;display:grid;place-items:center;font-size:44px;font-weight:800;color:var(--linia)}
.nr{position:absolute;left:12px;top:12px;background:var(--tusz);color:#fff;font-size:12px;font-weight:700;border-radius:7px;padding:3px 8px}
.rab{position:absolute;right:12px;top:12px;background:var(--akcent);color:#fff;font-size:14px;font-weight:800;border-radius:8px;padding:3px 9px}
.tr{padding:16px 16px 18px;display:flex;flex-direction:column;gap:8px;flex:1}
.sklep{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--szary)}
.tr h3{font-size:16px;line-height:1.35;margin:0;font-weight:600;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.ceny{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;margin-top:2px}
.ceny b{font-size:24px;letter-spacing:-.02em}.ceny s{color:var(--szary);font-size:14px}
.osz{font-size:13px;color:var(--zielony);font-weight:600}
.kiedy{font-size:12px;color:var(--szary)}
.kup{margin-top:auto;display:flex;justify-content:center;gap:8px;background:var(--tusz);color:#fff;text-decoration:none;
border-radius:12px;padding:12px;font-weight:600;font-size:15px}.kup:hover{background:var(--akcent)}
.kr{display:none}.pusto{grid-column:1/-1;text-align:center;color:var(--szary);padding:50px 0}
.sekcja{border-top:1px solid var(--linia);padding:56px 0}.sekcja h2{font-size:28px;letter-spacing:-.025em;margin:0 0 26px}
.kroki{display:grid;gap:18px;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));counter-reset:k}
.kroki div{background:var(--karta);border-radius:var(--r);padding:22px;box-shadow:var(--cien)}
.kroki div:before{counter-increment:k;content:counter(k);display:grid;place-items:center;width:32px;height:32px;border-radius:50%;
background:var(--akcent-j);color:var(--akcent);font-weight:800;margin-bottom:12px}
.kroki h3{margin:0 0 6px;font-size:17px}.kroki p{margin:0;color:var(--szary);font-size:15px}
details{background:var(--karta);border-radius:12px;padding:16px 18px;margin-bottom:10px;box-shadow:var(--cien)}
summary{font-weight:600;cursor:pointer;list-style:none;display:flex;justify-content:space-between;gap:12px}
summary::-webkit-details-marker{display:none}summary:after{content:"+";color:var(--akcent);font-size:20px;line-height:1}
details[open] summary:after{content:"–"}details p{margin:10px 0 0;color:var(--szary)}
footer{background:var(--tusz);color:#cfc8bd;font-size:14px;padding:40px 0}footer .w{display:grid;gap:20px;grid-template-columns:2fr 1fr}
footer b{color:#fff}footer p{margin:6px 0}footer a{color:#fff}
.logo svg{width:32px;height:32px;flex:none}
.prof{display:flex;gap:8px;flex-wrap:wrap}.prof a{border:1px solid #3a3631;border-radius:999px;padding:6px 12px;text-decoration:none;font-size:13px}
.prof a:hover{border-color:#fff}footer .w{grid-template-columns:1.6fr 1fr 1fr}footer h4{color:#fff;margin:0 0 8px;font-size:14px}
footer .lk a{display:block;margin:6px 0;text-decoration:none}footer .lk a:hover{text-decoration:underline}
.brakdanych{background:#fff3b0;color:#5a4a00;border-radius:4px;padding:0 4px}
.prawo{max-width:760px;padding:48px 0 72px}.prawo h1{font-size:clamp(28px,4vw,40px);letter-spacing:-.03em;margin:0 0 8px}
.prawo .data{color:var(--szary);margin:0 0 32px}.prawo h2{font-size:20px;margin:32px 0 8px}.prawo p,.prawo li{color:#3d3934}
.prawo a{color:var(--akcent)}.wroc{display:inline-block;margin-bottom:24px;color:var(--szary);text-decoration:none;font-size:14px}
@media(max-width:640px){.gora .w{height:58px}.nrbox label{display:none}.hero{padding:34px 0 18px}.hero p{font-size:16px}
.liczby{gap:20px}.siatka{grid-template-columns:1fr 1fr;gap:12px}.tr{padding:12px}.ceny b{font-size:19px}.tr h3{font-size:14px}
.kup{font-size:14px;padding:10px}.dl{display:none}.kr{display:inline}.osz{display:none}footer .w{grid-template-columns:1fr!important}}
@media(max-width:360px){.siatka{grid-template-columns:1fr}}
"""

JS = """
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
function temu(iso){const m=Math.round((Date.now()-new Date(iso))/6e4);if(m<60)return m<=1?'przed chwilą':m+' min temu';
const h=Math.round(m/60);if(h<24)return h+' godz. temu';const d=Math.round(h/24);return d==1?'wczoraj':d+' dni temu'}
$$('[data-kiedy]').forEach(el=>el.textContent='Dodane '+temu(el.dataset.kiedy));
function szukaj(ev){ev.preventDefault();const n=$('#nr').value.replace(/\\D/g,''),k=document.getElementById('p'+n);
if(k){filtruj('');location.hash='p'+n}else alert('Produktu nr '+n+' już nie ma na liście. Okazja mogła się skończyć, zobacz inne poniżej.')}
function filtruj(kat){$$('.chip').forEach(c=>c.setAttribute('aria-pressed',c.dataset.kat===kat));
$$('.k').forEach(k=>k.hidden=kat&&k.dataset.kat!==kat)}
$$('.chip').forEach(c=>c.onclick=()=>filtruj(c.dataset.kat));
$('#sort').onchange=ev=>{const s=$('.siatka'),k=$$('.k'),t=ev.target.value;
k.sort((a,b)=>t==='rabat'?b.dataset.rabat-a.dataset.rabat:t==='cena'?a.dataset.cena-b.dataset.cena:b.dataset.nr-a.dataset.nr);
k.forEach(x=>s.appendChild(x))};
"""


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
    szukaj = ('<form class="nrbox" onsubmit="szukaj(event)"><label for="nr">Produkt z filmu?</label>'
              '<input id="nr" inputmode="numeric" placeholder="nr" autocomplete="off" aria-label="Numer produktu">'
              '<button>Pokaż</button></form>') if z_szukajka else ""
    return f'<div class="gora"><div class="w"><a class="logo" href="index.html">{LOGO}{nazwa}</a>{szukaj}</div></div>'


def _stopka(cfg: dict, teraz: datetime) -> str:
    nazwa = e(cfg.get("nazwa", "Okazje Dnia"))
    f = _firma(cfg)
    prof = _profile(cfg)
    return f"""<footer><div class="w"><div><b>{nazwa}</b>
<p>Strona zawiera linki afiliacyjne (reklama). Ceny mogą się zmienić, obowiązuje cena w sklepie.</p>
<p>Ostatnia aktualizacja: {teraz:%d.%m.%Y, %H:%M}</p>{f'<div class="prof">{prof}</div>' if prof else ''}</div>
<div><h4>Wydawca</h4><p>{f['nazwa']}</p><p>NIP {f['nip']}</p><p>{f['adres']}</p><p>{f['mail_link']}</p></div>
<div class="lk"><h4>Informacje</h4><a href="informacje.html">Informacje prawne</a><a href="polityka-prywatnosci.html">Polityka prywatności</a>
<a href="index.html#jak">Jak to działa</a><a href="feed.xml">RSS</a></div></div></footer>"""


def _weryfikacja(cfg: dict) -> str:
    """Meta tagi potwierdzające własność strony (sieci afiliacyjne itp.), z config.yaml: strona.weryfikacja."""
    return "".join(f'<meta name="{e(str(k))}" content="{e(str(v))}">'
                   for k, v in (cfg.get("weryfikacja") or {}).items())


def _kategoria(kat: str | None) -> str:
    return (kat or "").split(">")[0].split("/")[0].strip() or "Inne"


def generuj(publikacje, cfg: dict, teraz: datetime) -> str:
    nazwa = cfg.get("nazwa", "Okazje Dnia")
    rows = list(publikacje)

    tydzien = (teraz - timedelta(days=7)).isoformat()
    okazje = [r for r in rows if r["rabat"]]  # bez „polecanych”, które nie mają obniżki
    w_tygodniu = sum(1 for r in okazje if r["kiedy"] >= tydzien)
    sredni = statistics.mean(r["rabat"] for r in okazje) if okazje else 0
    zaoszczedzone = sum(r["cena_odniesienia"] - r["cena"] for r in rows if r["kiedy"] >= tydzien)

    licznik = Counter(_kategoria(r["kategoria"]) for r in rows)
    # najpierw kategorie, które najlepiej działają na social media (analiza), potem najliczniejsze
    ranking = [k for k in cfg.get("ranking_kategorii", []) if k in licznik]
    kategorie = (ranking + [k for k, _ in licznik.most_common() if k not in ranking])[:8]
    chipy = '<button class="chip" data-kat="" aria-pressed="true">Wszystko</button>' + "".join(
        f'<button class="chip" data-kat="{e(k)}" aria-pressed="false">{e(k)}</button>' for k in kategorie)

    liczby = f"""<div class="liczby"><div><b>{w_tygodniu}</b>okazji w tym tygodniu</div><div><b>−{proc(round(sredni))}%</b>średnia obniżka</div>
<div><b>{zl(zaoszczedzone).replace(',00', '')}</b>różnicy w cenach w 7 dni</div></div>""" if okazje else ""

    karty = []
    for r in rows:
        litera = e((r["tytul"] or "?")[0].upper())
        zdj = (f'<img src="{e(r["zdjecie"])}" alt="{e(r["tytul"])}" loading="lazy" '
               f'onerror="this.remove()">' if r["zdjecie"] else "")
        if r["rabat"]:
            znaczek = f'<span class="rab">−{proc(round(r["rabat"]))}%</span>'
            ceny = (f'<div class="ceny"><b>{zl(r["cena"])}</b><s>{zl(r["cena_odniesienia"])}</s></div>\n'
                    f'<span class="osz">Taniej o {zl(r["cena_odniesienia"] - r["cena"])}</span>')
        else:
            znaczek = '<span class="rab" style="background:var(--szary)">polecane</span>'
            ceny = f'<div class="ceny"><b>{zl(r["cena"])}</b></div>'
        karty.append(f"""<article class="k" id="p{r['nr']}" data-kat="{e(_kategoria(r['kategoria']))}" data-rabat="{r['rabat']}" data-cena="{r['cena']}" data-nr="{r['nr']}">
<div class="fot"><span class="brak">{litera}</span>{zdj}<span class="nr">nr {r['nr']}</span>{znaczek}</div>
<div class="tr"><span class="sklep">{e(r['sklep'] or '')}</span><h3>{e(r['tytul'])}</h3>
{ceny}
<span class="kiedy" data-kiedy="{e(r['kiedy'])}"></span>
<a class="kup" href="{e(r['url'])}" rel="sponsored nofollow noopener" target="_blank"><span class="dl">Zobacz w sklepie</span><span class="kr">Do sklepu</span> <span aria-hidden="true">→</span></a></div></article>""")

    schema = json.dumps({"@context": "https://schema.org", "@type": "WebSite", "name": nazwa,
                         "url": cfg.get("adres_strony", "")}, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(nazwa)}: sprawdzone obniżki cen</title>
<meta name="description" content="Codziennie sprawdzamy ceny w sklepach i pokazujemy tylko te produkty, które naprawdę potaniały.">
<meta property="og:title" content="{e(nazwa)}"><meta property="og:description" content="Produkty, które kosztują wyraźnie mniej niż zwykle. Ceny sprawdzamy kilka razy dziennie.">
<meta name="theme-color" content="#faf7f2"><link rel="alternate" type="application/rss+xml" href="feed.xml">{_weryfikacja(cfg)}
<link rel="icon" href="{FAVICON}">
<script type="application/ld+json">{schema}</script><style>{CSS}</style></head>
<body>
{_naglowek(cfg, True)}

<div class="w">
<section class="hero"><h1>Ceny, które naprawdę <em>spadły</em>.</h1>
<p>Kilka razy dziennie sprawdzamy ceny w sklepach internetowych. Produkt trafia tutaj, gdy kosztuje wyraźnie mniej
niż zwykle w ostatnich 30 dniach. Zwykłą cenę liczymy z własnych pomiarów.
Produkty z napisem „polecane” pokazujemy bez obniżki, w aktualnej cenie sklepu.</p>
{liczby}</section>

<div class="pasek"><div class="chipy">{chipy}</div>
<label>Sortuj: <select id="sort"><option value="nowe">najnowsze</option><option value="rabat">największy rabat</option>
<option value="cena">najniższa cena</option></select></label></div>

<main class="siatka">{''.join(karty) or '<p class="pusto">Właśnie zbieramy historię cen. Pierwsze okazje pojawią się w ciągu kilku dni.</p>'}</main>
</div>

<section class="sekcja" id="jak"><div class="w"><h2>Jak to działa</h2><div class="kroki">
<div><h3>Śledzimy ceny</h3><p>Co kilka godzin zapisujemy ceny produktów z wybranych sklepów.</p></div>
<div><h3>Sprawdzamy obniżkę</h3><p>Obniżkę pokazujemy tylko wtedy, gdy produkt kosztuje wyraźnie mniej niż zwykle w ostatnich tygodniach.</p></div>
<div><h3>Kupujesz w sklepie</h3><p>Przycisk prowadzi prosto do sklepu. Płacisz tyle samo, a my dostajemy niewielką prowizję.</p></div>
</div></div></section>

<section class="sekcja"><div class="w"><h2>Pytania</h2>
<details><summary>Skąd te numery przy produktach?</summary><p>Każdy produkt z naszych filmów na Instagramie, TikToku i Facebooku ma swój numer. Wpisz go w polu na górze strony, a od razu go zobaczysz.</p></details>
<details><summary>Czy przez Was zapłacę więcej?</summary><p>Nie. Cena w sklepie jest dokładnie taka sama. Linki na tej stronie są afiliacyjne. Jeśli coś kupisz, sklep płaci nam prowizję. Dzięki temu strona może działać.</p></details>
<details><summary>Co oznacza przekreślona cena?</summary><p>To typowa cena tego produktu z naszego monitoringu w ostatnich tygodniach (mediana). Wyjątkowo może to być cena sprzed obniżki podana przez sklep.</p></details>
<details><summary>Cena w sklepie jest inna niż tutaj. Dlaczego?</summary><p>Promocje potrafią się skończyć w kilka godzin, a my sprawdzamy ceny co jakiś czas. Zawsze obowiązuje cena widoczna w sklepie.</p></details>
<details><summary>Czy zbieracie moje dane?</summary><p>Nie. Strona nie używa ciasteczek ani narzędzi śledzących. Dane zbiera dopiero sklep, do którego przejdziesz.</p></details>
</div></section>

{_stopka(cfg, teraz)}
<script>{JS}</script></body></html>"""


# ---------- podstrony prawne ----------

def _podstrona(cfg: dict, teraz: datetime, tytul: str, tresc: str) -> str:
    nazwa = e(cfg.get("nazwa", "Okazje Dnia"))
    return f"""<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{tytul} | {nazwa}</title><meta name="theme-color" content="#faf7f2"><link rel="icon" href="{FAVICON}">
<style>{CSS}</style></head><body>
{_naglowek(cfg, False)}
<main class="w"><article class="prawo"><a class="wroc" href="index.html">← Wróć do okazji</a>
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
<p>Przyciski „Zobacz w sklepie” prowadzą do sklepów przez sieć afiliacyjną. Dopiero po kliknięciu sieć afiliacyjna
i sklep mogą zapisać ciasteczka, żeby przypisać nam ewentualną prowizję. Odpowiadają za to one jako osobni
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
<p>Linki do sklepów są linkami afiliacyjnymi. Jeśli po kliknięciu coś kupisz, sklep płaci nam prowizję. Cena dla Ciebie
się nie zmienia. Dlatego wszystkie wpisy na stronie i w mediach społecznościowych oznaczamy jako reklamę (#reklama).</p>
<h2>Jak wybieramy okazje i czym jest przekreślona cena</h2>
<p>Ceny sprawdzamy automatycznie kilka razy dziennie. Pokazujemy produkt, gdy jego cena jest wyraźnie niższa od ceny typowej,
czyli mediany cen z naszego monitoringu z ostatnich 30 dni, i jest najniższa w tym okresie. Przekreślona cena to właśnie ta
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

    return {"polityka-prywatnosci.html": _podstrona(cfg, teraz, "Polityka prywatności", prywatnosc),
            "informacje.html": _podstrona(cfg, teraz, "Informacje prawne", informacje)}
