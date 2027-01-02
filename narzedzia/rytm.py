"""Podkłady do szybkich filmów (automat/rytm/*.m4a), złożone z nagrań prawdziwych instrumentów z GarageBand.

Licencja Apple pozwala używać pętli we własnych utworach, też zarobkowo; nie wolno rozpowszechniać samych pętli,
dlatego w repozytorium są tylko gotowe miksy (https://support.apple.com/en-us/102034).
Działa na Macu z GarageBand: python narzedzia/rytm.py   (potrzebny ffmpeg w PATH)"""
import subprocess
import tempfile
from pathlib import Path

PETLE = Path("/Library/Audio/Apple Loops/Apple")
CEL = Path(__file__).parent.parent / "automat" / "rytm"
DL = 11  # s; 120 uderzeń na minutę, cena wchodzi w 8. sekundzie
# nazwa: (nagranie, głośność w LUFS)
UTWORY = {
    "gitara": [("Moving Pictures Acoustic Guitar", -17), ("Moving Pictures Rhythm Guitar", -22), ("Moving Pictures Bass", -20),
               ("Simple Steady Break", -19), ("Tambourine 03", -28)],
    "pianino": [("Disco Delight Piano", -18), ("Disco Delight Rhythm Guitar", -21), ("Disco Delight Bass", -20),
                ("Tempo Funk Break", -19), ("Tambourine 03", -28)],
    "lato": [("Summers End Acoustic Guitar", -17), ("Summers End Bass", -20), ("Simple Steady Break", -19), ("Remix Shaker 01", -28)],
    "melodia": [("Simple Melody Guitar", -17), ("Simple Melody Bass", -20), ("Tempo Funk Break", -19), ("Remix Shaker 02", -28)],
}


def zrob(sciezki, plik):
    with tempfile.TemporaryDirectory() as k:
        wej, filtr = [], ""
        for i, (nazwa, glosnosc) in enumerate(sciezki):
            zrodlo = next(PETLE.rglob(f"{nazwa}.caf"))
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@44100", "-c", "2", str(zrodlo), f"{k}/{i}.wav"], check=True)
            pomiar = subprocess.run(["ffmpeg", "-hide_banner", "-i", f"{k}/{i}.wav", "-af", "ebur128", "-f", "null", "-"],
                                    capture_output=True, text=True).stderr
            jest = float(pomiar.rsplit("I:", 1)[1].split()[0])
            wej += ["-stream_loop", "-1", "-i", f"{k}/{i}.wav"]
            filtr += f"[{i}:a]atrim=0:{DL},volume={glosnosc - jest:.1f}dB[s{i}];"
        n = len(sciezki)
        filtr += "".join(f"[s{i}]" for i in range(n)) + (
            f"amix=inputs={n}:normalize=0,acompressor=threshold=-16dB:ratio=2.5:attack=8:release=120,"
            f"afade=t=out:st={DL - .7}:d=0.7,volume=2dB,alimiter=limit=0.84:level=false[a]")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *wej, "-filter_complex", filtr, "-map", "[a]", "-t", str(DL),
                        "-ar", "44100", "-c:a", "aac", "-b:a", "192k", str(plik)], check=True)


if __name__ == "__main__":
    CEL.mkdir(exist_ok=True)
    for nazwa, sciezki in UTWORY.items():
        zrob(sciezki, CEL / f"{nazwa}.m4a")
