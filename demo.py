"""Pokaz działania bez żadnych kont: udaje 20 dni zwykłych cen, a potem jeden dzień z obniżkami.

Uruchom:  python demo.py
Wynik:    posty w konsoli + strona w demo_wynik/index.html
"""
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from automat.db import Baza
from automat.feeds import Produkt
from automat.main import uruchom

ZWYKLE_CENY = {"A100": 1349.0, "B200": 749.0, "C300": 319.0, "D400": 449.0, "E500": 279.0, "F600": 9.99}

cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
cfg["baza"] = "dane/demo.db"
cfg["strona"]["katalog"] = "demo_wynik"
Path(cfg["baza"]).unlink(missing_ok=True)

dzis = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
baza = Baza(cfg["baza"])
for d in range(20, 0, -1):
    baza.zapisz_ceny([Produkt("Sklep Demo", k, k, "", c) for k, c in ZWYKLE_CENY.items()], dzis - timedelta(days=d))

uruchom(cfg, dzis, na_sucho=True)
print("\nGotowe. Otwórz demo_wynik/index.html")
