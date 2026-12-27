#!/usr/bin/env python3
"""Strompreise in 15-Minuten-Auflösung: abrufen, Endpreis rechnen, Chart zeichnen.

  python scripts/strompreis.py abruf             Preise für heute und morgen holen
  python scripts/strompreis.py chart -o bild.png Chart und Kurzfassung erzeugen

"abruf" braucht nur die Standardbibliothek, "chart" zusätzlich matplotlib.
"""
import argparse
import json
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Berlin")
DATEN = Path(__file__).resolve().parent.parent / "web" / "data"
API = "https://api.energy-charts.info/price?bzn=DE-LU&start={}&end={}"
# 4169 = Großhandelspreis der Gebotszone Deutschland/Luxemburg
SMARD = "https://www.smard.de/app/chart_data/4169/DE/4169_DE_quarterhour_{}.json"
QUELLE = "Bundesnetzagentur | SMARD.de über Energy-Charts (Fraunhofer ISE), CC BY 4.0"
QUELLE_SMARD = "Bundesnetzagentur | SMARD.de, CC BY 4.0"
SCHRITT = 900
WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


# ---------- Daten ----------
def tagesgrenzen(tag):
    """Unix-Zeit von Mitternacht bis Mitternacht (23, 24 oder 25 Stunden)."""
    a = datetime(tag.year, tag.month, tag.day, tzinfo=TZ)
    n = tag + timedelta(days=1)
    b = datetime(n.year, n.month, n.day, tzinfo=TZ)
    return int(a.timestamp()), int(b.timestamp())


def pruefe(roh):
    """Wandelt die API-Antwort in {unix: EUR/MWh} um und lehnt Unplausibles ab."""
    zeiten, preise = roh["unix_seconds"], roh["price"]
    if len(zeiten) != len(preise):
        raise ValueError("Zeitstempel und Preise sind unterschiedlich lang")
    if "MWh" not in roh.get("unit", ""):
        raise ValueError(f"Unerwartete Einheit: {roh.get('unit')}")
    reihe = {int(t): float(p) for t, p in zip(zeiten, plausible(preise)) if p is not None}
    return reihe


def plausible(preise):
    for p in preise:
        if p is not None and not -1000 <= p <= 5000:
            raise ValueError(f"Preis außerhalb des plausiblen Bereichs: {p}")
        yield p


def tag_vollstaendig(reihe, tag):
    a, b = tagesgrenzen(tag)
    return all(t in reihe for t in range(a, b, SCHRITT))


def lade(url, versuche=3):
    for i in range(versuche):
        try:
            anfrage = urllib.request.Request(url, headers={"User-Agent": "Dyna.Strom"})
            with urllib.request.urlopen(anfrage, timeout=30) as antwort:
                return json.load(antwort)
        except Exception as fehler:
            if i == versuche - 1:
                raise
            print(f"Versuch {i + 1} fehlgeschlagen: {fehler}", file=sys.stderr)
            time.sleep(10 * (i + 1))


def von_energy_charts(heute):
    return pruefe(lade(API.format(heute.isoformat(), (heute + timedelta(days=1)).isoformat())))


def von_smard(heute):
    """SMARD liefert je Kalenderwoche eine Datei, benannt nach Montag 0 Uhr (Millisekunden)."""
    morgen = heute + timedelta(days=1)
    montag = lambda tag: tag - timedelta(days=tag.weekday())
    paare = lade(SMARD.format(tagesgrenzen(montag(heute))[0] * 1000))["series"]
    if montag(morgen) != montag(heute):
        try:
            paare = paare + lade(SMARD.format(tagesgrenzen(montag(morgen))[0] * 1000), 1)["series"]
        except Exception as fehler:  # neue Woche ist oft noch nicht veröffentlicht
            print(f"SMARD: Woche von morgen fehlt noch: {fehler}", file=sys.stderr)
    a, b = tagesgrenzen(heute)[0], tagesgrenzen(morgen)[1]
    paare = [(t // 1000, p) for t, p in paare if a <= t // 1000 < b]
    return pruefe({"unit": "EUR / MWh", "unix_seconds": [t for t, _ in paare], "price": [p for _, p in paare]})


def abruf(heute):
    """Holt die Preise bei Energy-Charts, ersatzweise bei SMARD. Ergebnis: (Reihe, Quellenangabe)."""
    for name, hole, quelle in (("Energy-Charts", von_energy_charts, QUELLE), ("SMARD", von_smard, QUELLE_SMARD)):
        try:
            reihe = hole(heute)
            if tag_vollstaendig(reihe, heute):
                return reihe, quelle
            fehler = "Preise für heute unvollständig"
        except Exception as e:
            fehler = e
        print(f"{name} nicht nutzbar: {fehler}", file=sys.stderr)
    raise RuntimeError("Weder Energy-Charts noch SMARD liefern Preise für heute")


def speichere(reihe, pfad, quelle=QUELLE):
    """Schreibt nur vollständige Tage und nur bei Änderungen. True = geändert."""
    tage = sorted({datetime.fromtimestamp(t, TZ).date() for t in reihe})
    voll = {}
    for tag in tage:
        if tag_vollstaendig(reihe, tag):
            a, b = tagesgrenzen(tag)
            voll[tag.isoformat()] = {"start": a, "preise": [reihe[t] for t in range(a, b, SCHRITT)]}
    if not voll:
        raise ValueError("Kein vollständiger Tag in der Antwort")
    alt = json.loads(pfad.read_text("utf-8")) if pfad.exists() else {}
    # Schon gespeicherte spätere Tage behalten, falls die Quelle sie (noch) nicht liefert
    voll.update({t: e for t, e in alt.get("tage", {}).items() if t > max(voll)})
    if alt.get("tage") == voll:
        return False
    pfad.write_text(json.dumps({
        "quelle": quelle,
        "gebotszone": "DE-LU",
        "einheit": "EUR/MWh",
        "schritt_sekunden": SCHRITT,
        "aktualisiert": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tage": voll,
    }, ensure_ascii=False) + "\n", "utf-8")
    return True


# ---------- Endpreis (gleiche Formel wie in web/preis.js) ----------
def fixanteil(tarife, tag):
    """Fester Anteil des Endpreises in ct/kWh brutto an einem Tag (JJJJ-MM-TT)."""
    for z in tarife["zeitraeume"]:
        if z["ab"] <= tag <= z["bis"]:
            netto = tarife["konzessionsabgabe_netto"] + sum(v for k, v in z.items() if k.endswith("_netto"))
            return netto * (1 + tarife["mwst"]) + tarife["aufschlag_brutto"]
    raise ValueError(f"Für {tag} sind keine Tarife hinterlegt (web/data/tarife.json)")


def endpreise(tarife, tag, preise):
    fix = fixanteil(tarife, tag)
    return [p / 10 * (1 + tarife["mwst"]) + fix for p in preise]


def fenster(werte, laenge, guenstig=True):
    """Startindex des günstigsten (oder teuersten) zusammenhängenden Zeitraums."""
    summen = [sum(werte[i:i + laenge]) for i in range(len(werte) - laenge + 1)]
    return summen.index(min(summen) if guenstig else max(summen))


# ---------- Ausgabe ----------
def ct(wert):
    return f"{wert:.1f}".replace(".", ",")


def uhr(start, index):
    return datetime.fromtimestamp(start + index * SCHRITT, TZ).strftime("%H:%M")


def spanne(start, i, n):
    ende = uhr(start, i + n)
    return f"{uhr(start, i)}–{'24:00' if ende == '00:00' else ende}"


def auswertung(tarife, tag, eintrag, laenge):
    w = endpreise(tarife, tag, eintrag["preise"])
    s = eintrag["start"]
    g, t = fenster(w, laenge), fenster(w, laenge, False)
    mittel = lambda i: sum(w[i:i + laenge]) / laenge
    return {"werte": w, "start": s, "fix": fixanteil(tarife, tag), "schnitt": sum(w) / len(w),
            "min": min(w), "min_um": uhr(s, w.index(min(w))), "max": max(w), "max_um": uhr(s, w.index(max(w))),
            "g": g, "t": t, "g_text": spanne(s, g, laenge), "t_text": spanne(s, t, laenge),
            "g_preis": mittel(g), "t_preis": mittel(t)}


def zeichne(tarife, tage, laenge, ziel, quelle=QUELLE):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    tinte, leise, blau, gruen, rot = "#191919", "#666666", "#257de0", "#0aac23", "#dc3c3d"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 13, "text.color": tinte})
    n = len(tage)
    fig, achsen = plt.subplots(n, 1, figsize=(10.8, 1.4 + 5.2 * n), dpi=110, squeeze=False)
    daten = [(name, tag, auswertung(tarife, tag, e, laenge)) for name, tag, e in tage]
    oben = max(d["max"] for *_, d in daten) * 1.22
    unten = min(0, min(d["min"] for *_, d in daten) * 1.1)
    for ax, (name, tag, d) in zip(achsen[:, 0], daten):
        w, m = d["werte"], len(d["werte"])
        basis = max(unten, 0)
        ax.stairs(w, range(m + 1), baseline=basis, fill=True, color=blau, alpha=.16, lw=0)
        ax.stairs(w, range(m + 1), baseline=None, color=blau, lw=2)
        for i, preis, farbe, text in ((d["g"], d["g_preis"], gruen, f"günstig {d['g_text']}"),
                                      (d["t"], d["t_preis"], rot, f"teuer {d['t_text']}")):
            ax.stairs(w[i:i + laenge], range(i, i + laenge + 1), baseline=basis, fill=True, color=farbe, alpha=.32, lw=0)
            x = min(max(i + laenge / 2, 11), m - 11)
            ax.text(x, max(w[max(0, int(x) - 11):int(x) + 11]) + oben * .025, f"{text}\nØ {ct(preis)} ct",
                    ha="center", va="bottom", fontsize=12.5, fontweight="bold", linespacing=1.25)
        ax.axhline(d["fix"], color=leise, lw=1, ls=(0, (4, 3)))
        ax.text(m - .5, d["fix"] - oben * .015, f"fester Anteil {ct(d['fix'])} ct", ha="right", va="top", fontsize=11, color=leise)
        datum = date.fromisoformat(tag)
        ax.set_title(f"{name}, {WOCHENTAGE[datum.weekday()]} {datum:%d.%m.}", loc="left", fontsize=17, fontweight="bold", pad=10)
        ax.set_title(f"Ø {ct(d['schnitt'])}  ·  min {ct(d['min'])}  ·  max {ct(d['max'])} ct/kWh", loc="right", fontsize=12.5, color=leise, pad=10)
        stellen = [i for i in range(m) if uhr(d["start"], i).endswith(":00") and int(uhr(d["start"], i)[:2]) % 3 == 0]
        ax.set_xticks(stellen + [m], [uhr(d["start"], i)[:2] for i in stellen] + ["24"])
        ax.set_xlim(0, m)
        ax.set_ylim(unten, oben)
        ax.grid(axis="y", color="#e6e6e6", lw=.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, colors=leise, pad=8)
        for seite in ax.spines.values():
            seite.set_visible(False)
        ax.set_ylabel("ct/kWh brutto", color=leise, fontsize=11.5)
    fig.text(.012, .008, f"Endpreis inkl. Netzentgelt, Abgaben, Umlagen, Steuern und Aufschlag, ohne Grundpreis. {tarife['profil']}.\n"
             f"Daten: {quelle}", fontsize=9.5, color=leise, va="bottom", linespacing=1.5)
    fig.tight_layout(rect=(0, .055 if n > 1 else .09, 1, 1), h_pad=2.2)
    fig.savefig(ziel, facecolor="white")
    return daten


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("befehl", choices=["abruf", "chart"])
    p.add_argument("--daten", type=Path, default=DATEN / "prices.json")
    p.add_argument("--tarife", type=Path, default=DATEN / "tarife.json")
    p.add_argument("--roh", type=Path, help="gespeicherte API-Antwort statt Netzabruf verwenden")
    p.add_argument("--heute", type=date.fromisoformat, default=datetime.now(TZ).date())
    p.add_argument("--stunden", type=float, default=3, help="Länge des günstigen Zeitfensters")
    p.add_argument("-o", "--ausgabe", type=Path, default=Path("strompreis.png"))
    a = p.parse_args()

    if a.befehl == "abruf":
        reihe, quelle = (pruefe(json.loads(a.roh.read_text("utf-8"))), QUELLE) if a.roh else abruf(a.heute)
        geaendert = speichere(reihe, a.daten, quelle)
        print("geändert" if geaendert else "unverändert")
        return

    tarife = json.loads(a.tarife.read_text("utf-8"))
    daten = json.loads(a.daten.read_text("utf-8"))
    alle = daten["tage"]
    tage = []
    for name, tag in (("Heute", a.heute), ("Morgen", a.heute + timedelta(days=1))):
        if tag.isoformat() in alle:
            tage.append((name, tag.isoformat(), alle[tag.isoformat()]))
        else:
            print(f"FEHLT: {name} ({tag})")
    if not tage:
        sys.exit("Keine Preise für heute oder morgen vorhanden")
    for name, tag, d in zeichne(tarife, tage, round(a.stunden * 4), a.ausgabe, daten.get("quelle", QUELLE)):
        print(f"{name} {tag}: Ø {ct(d['schnitt'])} ct | min {ct(d['min'])} um {d['min_um']} | max {ct(d['max'])} um {d['max_um']}"
              f" | günstigste {a.stunden:g} h {d['g_text']} (Ø {ct(d['g_preis'])}) | teuerste {a.stunden:g} h {d['t_text']} (Ø {ct(d['t_preis'])})")


if __name__ == "__main__":
    main()
