# Automat promocji

Automat, który sam:
1. co 3 godziny pobiera ceny produktów ze sklepów (z feedów sieci afiliacyjnych),
2. zapamiętuje historię cen,
3. wyłapuje **prawdziwe** obniżki (cena wyraźnie niższa niż zwykle i najniższa od 30 dni),
4. pisze krótki post (przez Claude albo z gotowego szablonu),
5. publikuje go na stronie www, kanale Telegram i fanpage'u na Facebooku, zawsze z linkiem afiliacyjnym i oznaczeniem `#reklama`,
6. dla każdej okazji robi **grafikę do posta, grafikę do story i 8-sekundowy film** (Reels / TikTok) z numerem produktu,
   i sam publikuje je na Instagramie i Facebooku.

Ty raz w miesiącu wystawiasz sieci afiliacyjnej fakturę za prowizję z pośrednictwa w sprzedaży.

## Zakładanie kont
Otwórz **`START_TUTAJ.html`**: instrukcja krok po kroku z gotowymi tekstami do skopiowania. Logo, zdjęcie profilowe i okładka są w folderze `marka/` (`python -m automat.marka` robi je od nowa po zmianie nazwy).

## Pokaz bez zakładania kont

```bash
pip install -r requirements.txt
python demo.py
```

Demo udaje 20 dni zwykłych cen i jeden dzień z obniżkami. Posty pojawią się w konsoli, a strona w `demo_wynik/index.html`.

## Uruchomienie na stałe: krok po kroku

### 1. Sieć afiliacyjna (to jest Twój "klient" na fakturze)
- Załóż konto firmowe w sieci afiliacyjnej wyłącznie polskiej (Convertiser albo WebePartners), żeby faktury były krajowe. Podaj NIP, bo wypłaty idą na fakturę.
- Złóż wnioski do programów sklepów z wybranej kategorii (np. AGD, narzędzia, dom i ogród).
- W panelu sieci skopiuj adres **feedu produktowego** każdego sklepu i wpisz go w `config.yaml` w `feedy:`.

### 2. Kanały publikacji (wybierz, które chcesz)
- **Strona www:** darmowa, przez GitHub Pages (Settings → Pages → branch `main`, folder `/docs`).
- **Telegram:** napisz do @BotFather, utwórz bota, dodaj go jako administratora swojego kanału. Potrzebny będzie token bota i nazwa kanału (np. `@okazje_dnia`).
- **Facebook:** fanpage oraz token strony z uprawnieniem `pages_manage_posts` (z Meta for Developers).

### 3. GitHub (tu automat działa sam, za darmo)
- Wrzuć ten folder do repozytorium na GitHubie.
- Settings → Secrets and variables → Actions → dodaj sekrety (tylko te, których używasz):
  `ANTHROPIC_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `FB_PAGE_TOKEN`, `FB_PAGE_ID`.
- Actions → "Automat promocji" → **Run workflow**, żeby uruchomić pierwszy raz. Dalej automat chodzi sam co 3 godziny.

> Pierwsze okazje pojawią się mniej więcej po tygodniu, bo automat musi najpierw poznać zwykłe ceny (`min_dni_historii`).
> Żeby publikować od razu, ustaw `ufaj_cenom_sklepu: true`. Wtedy na start liczy się przekreślona cena podana przez sklep.

## Instagram, Facebook, TikTok: jak to działa

Na Instagramie i TikToku linki w postach nie są klikalne, dlatego:
- każdy produkt dostaje **numer** (np. „nr 12”), który widać na grafice i w filmie,
- w bio konta wstawiasz **jeden link do swojej strony** (`https://twoj-login.github.io/promo-automat/`),
- na górze strony jest pole „Produkt z filmu nr:”. Widz wpisuje numer i od razu widzi produkt z przyciskiem „Kup w sklepie”.

| Kanał | Co się dzieje |
|---|---|
| **Instagram** | Automat sam publikuje Reels (albo post ze zdjęciem). Wymaga konta firmowego połączonego z fanpage'em. |
| **Facebook** | Automat sam publikuje post z grafiką i **klikalnym** linkiem. |
| **TikTok** | Automatyczna publikacja przez TikTok wymaga zatwierdzonej aplikacji, więc film wrzucasz ręcznie. Wejdź na telefonie na `twoja-strona/social.html`, pobierz film i skopiuj opis. Zajmuje to około minuty na film. Przy publikacji dodaj muzykę z biblioteki TikToka i włącz przełącznik „treść komercyjna”. |

Wszystkie materiały (post, story, film, opis) są też w panelu `social.html`.

Sekrety potrzebne dla Instagrama i Facebooka: `FB_PAGE_TOKEN`, `FB_PAGE_ID`, `IG_USER_ID`.
W `config.yaml` uzupełnij `adres_strony`, bo Instagram pobiera film z Twojej strony.

## Ustawienia (`config.yaml`)
| Ustawienie | Co robi |
|---|---|
| `min_rabat_proc` | minimalna obniżka, żeby coś uznać za okazję (domyślnie 15%) |
| `max_postow_na_przebieg` | ile postów na raz (żeby nie spamować) |
| `filtry` | zakres cen, wykluczone słowa, wybrane kategorie |
| `social.instagram` | `film` (Reels), `zdjecie` albo `false` |
| `claude.wlaczony` | Claude pisze ciekawsze posty; bez klucza działa gotowy szablon |

## Ważne
- **Oznaczenie reklamy jest obowiązkowe** (wytyczne UOKiK). Automat dodaje je sam do każdego posta, a na stronie jest informacja o linkach afiliacyjnych. Nie usuwaj ich.
- Automat nie przepisuje "przekreślonych cen" sklepów jako faktu. Porównuje z cenami z własnego monitoringu, żeby posty nie wprowadzały w błąd.
- Sprawdź regulamin każdego programu partnerskiego: niektóre sklepy zabraniają np. promocji na Telegramie albo reklam w Google na swoją markę.
- Stawkę ryczałtu dla prowizji afiliacyjnych potwierdź z księgowym.

## Testy
```bash
python -m pytest tests
```
