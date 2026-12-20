"""Pisanie treści posta: przez Claude (jeśli są dane dostępowe) albo z gotowego szablonu."""
from __future__ import annotations

import os

from .deals import Okazja

OZNACZENIE = "Link afiliacyjny, #reklama"

SYSTEM = """Piszesz krótkie posty o okazjach cenowych na polski kanał z promocjami.
Zasady:
- 2–3 krótkie zdania, zwykły, rzeczowy polski, jak wiadomość od znajomego. Maksymalnie 1 emoji, nigdy na początku zdania.
- Bez myślników (– i —) w zdaniach: zamiast nich kropka albo przecinek.
- Bez konstrukcji „nie tylko… ale też”, „to nie X, to Y”, „X, a nie Y” i bez wyliczanek po trzy przymiotniki.
- Bez słów reklamowych i nadęć: „hit”, „perełka”, „must-have”, „wyjątkowy”, „idealny”, „niesamowity”, „nie przegap”, „gratka”.
- Bez wstępów i podsumowań („Oto…”, „Podsumowując…”) i bez pytań do czytelnika na końcu.
- Używaj WYŁĄCZNIE faktów z danych produktu. Nie wymyślaj parametrów, opinii ani terminu końca promocji.
- Ceny podawaj dokładnie tak, jak w danych. Nie pisz "najniższa cena w historii" ani "najtaniej w Polsce".
- Porównanie ceny opisuj tak, jak podano w polu "porównanie".
- Bez linku, bez hashtagów i bez oznaczenia reklamy – dodamy je sami.
Zwróć tylko treść posta."""


def zl(kwota: float) -> str:
    return f"{kwota:,.2f}".replace(",", " ").replace(".", ",") + " zł"


def proc(x: float) -> str:
    return f"{x:g}".replace(".", ",")


def opis_porownania(o: Okazja) -> str:
    if o.zrodlo == "monitoring":
        return (f"zwykle ok. {zl(o.cena_odniesienia)} (mediana z {o.dni_historii} dni naszego "
                f"monitoringu), teraz najtaniej w tym okresie")
    return f"cena przed obniżką wg sklepu: {zl(o.cena_odniesienia)}"


def tekst_z_szablonu(o: Okazja) -> str:
    p = o.produkt
    if o.zrodlo == "monitoring":
        porownanie = (f"Zwykle kosztuje ok. {zl(o.cena_odniesienia)} (mediana z {o.dni_historii} dni naszego "
                      f"monitoringu). Teraz jest najtaniej w tym okresie.")
    else:
        porownanie = f"Cena przed obniżką według sklepu: {zl(o.cena_odniesienia)}."
    return (f"{p.tytul}\n"
            f"Teraz {zl(p.cena)} zamiast {zl(o.cena_odniesienia)} (−{proc(o.rabat)}%) w sklepie {p.sklep}.\n"
            f"{porownanie}")


def _dane_dostepowe_claude() -> bool:
    return any(os.environ.get(k) for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"))


def tekst_z_claude(o: Okazja, model: str) -> str | None:
    import anthropic

    p = o.produkt
    dane = (f"produkt: {p.tytul}\nmarka: {p.marka or '-'}\nkategoria: {p.kategoria or '-'}\n"
            f"sklep: {p.sklep}\ncena teraz: {zl(p.cena)}\nrabat: {proc(o.rabat)}%\n"
            f"oszczędność: {zl(o.oszczednosc)}\nporównanie: {opis_porownania(o)}")
    client = anthropic.Anthropic()
    try:
        odp = client.beta.messages.create(
            model=model,
            max_tokens=2000,
            system=SYSTEM,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": dane}],
        )
    except anthropic.AuthenticationError:
        print("  ! Claude: nieprawidłowy klucz API – używam szablonu")
        return None
    except anthropic.RateLimitError:
        print("  ! Claude: limit zapytań – używam szablonu")
        return None
    except anthropic.APIStatusError as e:
        print(f"  ! Claude: błąd API ({e.status_code}) – używam szablonu")
        return None
    except anthropic.APIConnectionError:
        print("  ! Claude: brak połączenia – używam szablonu")
        return None

    if odp.stop_reason not in ("end_turn", "stop_sequence"):
        return None
    tekst = "".join(b.text for b in odp.content if b.type == "text").strip()
    return tekst or None


def napisz_post(o: Okazja, cfg: dict) -> str:
    tresc = None
    if cfg.get("claude", {}).get("wlaczony", True) and _dane_dostepowe_claude():
        tresc = tekst_z_claude(o, cfg.get("claude", {}).get("model", "claude-opus-5-5"))
    if not tresc:
        tresc = tekst_z_szablonu(o)
    return f"{tresc}\n\nDo sklepu: {o.produkt.url}\n{OZNACZENIE}"
