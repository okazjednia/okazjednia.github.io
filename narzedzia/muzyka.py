"""Własne spokojne podkłady do filmów (miękkie pianino i ciche tło, bez perkusji). Uruchamiane ręcznie, wymaga numpy i ffmpeg:
    python narzedzia/muzyka.py [katalog]
Wynik: automat/muzyka/*.m4a, 6 taktów po 64 klatki (30 kl./s), więc zmiany akordów trafiają w cięcia filmu.
Melodie są napisane tutaj, bez cudzych nagrań i próbek.
"""
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

SR = 44100
CW = 16 / 30  # ćwierćnuta = 16 klatek
TAKT = 4 * CW
DL = 6 * TAKT
rng = np.random.default_rng(11)


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def pianino(m, dl=3.2):
    """Miękkie pianino: mało wysokich składowych, łagodne uderzenie, wyższe tony gasną szybciej."""
    t = np.arange(int(SR * dl)) / SR
    f = hz(m)
    y = np.zeros_like(t)
    for k, a in enumerate((1, .32, .10, .035, .012), 1):
        fk = f * k * (1 + .00025 * k * k)
        zanik = (1.0 + .55 * k) * (f / 262) ** .35
        for rozstroj in (-.35, .35):
            y += .5 * a * np.sin(2 * np.pi * (fk + rozstroj) * t + rng.uniform(0, .6)) * np.exp(-zanik * t)
    atak = np.sin(np.pi / 2 * np.minimum(1, t / .018)) ** 2
    return y * atak * np.minimum(1, (dl - t) / .4)


def tlo(m, dl):
    """Ciche smyczkowe tło z powolnym narastaniem."""
    t = np.arange(int(SR * dl)) / SR
    f = hz(m)
    y = sum(np.sin(2 * np.pi * f * r * t + p) + .18 * np.sin(4 * np.pi * f * r * t + p)
            for r, p in ((.9985, .3), (1, 1.7), (1.0015, 4.1))) / 3
    return y * np.sin(np.pi / 2 * np.minimum(1, t / .9)) ** 2 * np.sin(np.pi / 2 * np.minimum(1, (dl - t) / .9)) ** 2


def utwor(akordy, melodia, wzor):
    buf = np.zeros((2, int(SR * (DL + 4))))

    def dodaj(y, t, glos, pan=0.):
        i = int(max(0, t) * SR)
        y = y[: buf.shape[1] - i]
        buf[0, i:i + len(y)] += y * glos * np.cos((pan + 1) * np.pi / 4)
        buf[1, i:i + len(y)] += y * glos * np.sin((pan + 1) * np.pi / 4)

    for t, (b, nuty) in enumerate(akordy):
        t0 = t * TAKT
        dodaj(pianino(b, 3.6), t0, .30, -.15)
        for k, m in enumerate(nuty):
            dodaj(tlo(m, TAKT + .9), max(0, t0 - .25), .050, (-.5, .5, -.2, .2)[k % 4])
        if t == 5:  # zakończenie: akord grany powoli od dołu
            for k, m in enumerate(nuty):
                dodaj(pianino(m, 3.4), t0 + .09 * k, .17, -.1)
            continue
        for k, st in enumerate(wzor):
            if st is not None:
                dodaj(pianino(nuty[st]), t0 + k * CW + rng.normal(0, .006), .15 * rng.uniform(.88, 1.05), -.2)
    for cw, m in melodia:
        dodaj(pianino(m, 3.4), cw * CW + rng.normal(0, .006), .21 * rng.uniform(.92, 1.04), .15)

    # długi, ciemny pogłos i łagodne ścięcie góry
    n = int(2.4 * SR)
    N = buf.shape[1] + n
    f = np.fft.rfftfreq(N, 1 / SR)
    gora = 1 / np.sqrt(1 + (f / 3200) ** 4)
    dol = f ** 2 / (f ** 2 + 45 ** 2)
    wynik = []
    for k in range(2):
        ir = rng.normal(0, 1, n) * np.exp(-2.6 * np.arange(n) / SR) * np.minimum(1, np.arange(n) / (.02 * SR))
        R = np.fft.rfft(ir, N) / np.sqrt(1 + (f / 1800) ** 4)
        R /= np.sqrt((np.abs(R[f < 1800]) ** 2).mean())
        wynik.append(np.fft.irfft(np.fft.rfft(buf[k], N) * (1 + .30 * R) * gora * dol, N))
    y = np.array(wynik)[:, : int(SR * DL)]
    k = int(1.1 * SR)
    y[:, -k:] *= np.cos(np.linspace(0, np.pi / 2, k)) ** 2
    return y / np.abs(y).max() * .7


# (bas, akord) na takt, potem melodia: (ćwierćnuta od początku, nuta), na końcu kolejność nut akordu w takcie
UTWORY = {
    "poranek": ([(48, (60, 64, 67, 71)), (45, (57, 60, 64, 67)), (41, (57, 60, 65, 67)), (43, (59, 62, 64, 67)), (41, (57, 60, 64, 65)), (48, (60, 64, 67, 74))],
                [(2, 76), (4, 72), (7, 74), (8, 72), (12, 71), (14, 74), (16, 72), (18, 69)],
                (0, 2, 1, 2)),
    "spacer": ([(43, (59, 62, 66, 69)), (40, (59, 62, 64, 67)), (48, (60, 64, 67, 71)), (38, (57, 62, 64, 66)), (48, (60, 64, 67, 69)), (43, (59, 62, 67, 69))],
               [(1, 74), (3, 71), (6, 71), (8, 72), (11, 71), (12, 69), (15, 66), (16, 67), (18, 69)],
               (0, None, 2, 1)),
    "kuchnia": ([(50, (57, 62, 64, 66)), (43, (59, 62, 66, 67)), (47, (59, 62, 66, 69)), (43, (59, 62, 64, 67)), (45, (57, 61, 64, 71)), (50, (57, 62, 66, 69))],
                [(2, 73), (4, 71), (6, 74), (9, 73), (10, 69), (12, 71), (15, 67), (16, 69), (18, 73)],
                (0, 1, 2, None)),
    "okno": ([(41, (57, 60, 64, 67)), (48, (60, 64, 67, 71)), (46, (58, 62, 65, 69)), (45, (57, 60, 64, 67)), (46, (58, 62, 65, 67)), (41, (57, 60, 65, 67))],
             [(1.5, 72), (4, 71), (6, 67), (8, 69), (11, 65), (12, 67), (14, 72), (16, 70), (18, 69)],
             (0, 2, 3, 1)),
}

if __name__ == "__main__":
    kat = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "automat" / "muzyka"
    kat.mkdir(exist_ok=True)
    for nazwa, dane in UTWORY.items():
        wav = kat / f"{nazwa}.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((utwor(*dane).T * 32000).astype("<i2").tobytes())
        # ciszej niż typowe -16 LUFS, bo to ma być tło; stałe wzmocnienie, żeby głośność nie falowała
        pomiar = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(wav), "-af", "ebur128", "-f", "null", "-"],
                                capture_output=True, text=True).stderr
        glosnosc = float(pomiar.rsplit("I:", 1)[1].split()[0])
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-af", f"volume={-19 - glosnosc:.2f}dB",
                        "-ar", "44100", "-c:a", "aac", "-b:a", "160k", str(kat / f"{nazwa}.m4a")], check=True)
        wav.unlink()
        print(nazwa)
