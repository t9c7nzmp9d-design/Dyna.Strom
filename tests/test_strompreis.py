import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "scripts"))
import strompreis as s  # noqa: E402

TARIFE = json.loads((WURZEL / "web/data/tarife.json").read_text("utf-8"))


class Endpreis(unittest.TestCase):
    def test_fixanteil_von_hand_gerechnet(self):
        # 2026: (5,48 + 0,446 + 0,941 + 1,559 + 2,05 + 1,32) * 1,19 + 2,15
        self.assertAlmostEqual(s.fixanteil(TARIFE, "2026-12-31"), 16.18724)
        # 2027: (5,45 + 0,451 + 1,143 + 2,027 + 0,10 + 1,32) * 1,19 + 2,15
        self.assertAlmostEqual(s.fixanteil(TARIFE, "2027-01-01"), 14.63429)

    def test_boersenpreis_mit_mwst_auch_negativ(self):
        w = s.endpreise(TARIFE, "2026-12-22", [100, -50])
        self.assertAlmostEqual(w[0], 11.9 + 16.18724)
        self.assertAlmostEqual(w[1], -5.95 + 16.18724)

    def test_unbekanntes_jahr_meldet_fehler(self):
        with self.assertRaises(ValueError):
            s.fixanteil(TARIFE, "2030-01-01")

    def test_browser_rechnet_gleich(self):
        if not shutil.which("node"):
            self.skipTest("node fehlt")
        js = (f"import('{(WURZEL / 'web/preis.js').as_uri()}').then(m=>{{const t={json.dumps(TARIFE)};"
              "console.log(JSON.stringify(['2026-12-31','2027-01-01'].map(d=>m.endpreise(t,d,[145.58,-20]))))})")
        aus = json.loads(subprocess.check_output(["node", "-e", js]))
        for tag, werte in zip(("2026-12-31", "2027-01-01"), aus):
            for a, b in zip(werte, s.endpreise(TARIFE, tag, [145.58, -20])):
                self.assertAlmostEqual(a, b)


class Tage(unittest.TestCase):
    def laenge(self, tag):
        a, b = s.tagesgrenzen(tag)
        return (b - a) // s.SCHRITT

    def test_zeitumstellung(self):
        self.assertEqual(self.laenge(date(2027, 1, 1)), 96)
        self.assertEqual(self.laenge(date(2027, 3, 28)), 92)
        self.assertEqual(self.laenge(date(2027, 10, 31)), 100)

    def test_unvollstaendiger_tag_wird_verworfen(self):
        a, _ = s.tagesgrenzen(date(2027, 1, 1))
        reihe = {a + i * 900: 1.0 for i in range(96 + 40)}
        with tempfile.TemporaryDirectory() as o:
            p = Path(o) / "p.json"
            self.assertTrue(s.speichere(reihe, p))
            self.assertEqual(list(json.loads(p.read_text())["tage"]), ["2027-01-01"])
            self.assertFalse(s.speichere(reihe, p))

    def test_guenstigstes_fenster(self):
        self.assertEqual(s.fenster([5, 1, 1, 5, 9, 9], 2), 1)
        self.assertEqual(s.fenster([5, 1, 1, 5, 9, 9], 2, False), 4)


class Ersatzquelle(unittest.TestCase):
    SONNTAG = date(2026, 12, 27)

    def netz(self, neue_woche):
        """Energy-Charts gestört; SMARD liefert Wochendateien ab dem 21. und 28.12."""
        def lade(url, versuche=3):
            if "energy-charts" in url:
                raise OSError("HTTP Error 503")
            montag = int(url.rsplit("_", 1)[1].split(".")[0])
            if montag == 1797807600000:
                return {"series": [[montag + i * 900000, float(i)] for i in range(7 * 96)]}
            if montag == 1798412400000 and neue_woche:
                return {"series": [[montag + i * 900000, 5.0 if i < 96 else None] for i in range(7 * 96)]}
            raise OSError("HTTP Error 404")
        return mock.patch.object(s, "lade", lade)

    def test_smard_springt_ein_auch_ueber_wochenwechsel(self):
        with self.netz(True):
            reihe, quelle = s.abruf(self.SONNTAG)
        self.assertEqual(quelle, s.QUELLE_SMARD)
        self.assertEqual(len(reihe), 192)
        self.assertEqual(reihe[s.tagesgrenzen(self.SONNTAG)[0]], 576.0)

    def test_neue_woche_fehlt_noch(self):
        with self.netz(False):
            self.assertEqual(len(s.abruf(self.SONNTAG)[0]), 96)

    def test_leere_preise_sind_ein_fehler(self):
        with mock.patch.object(s, "von_energy_charts", return_value={}), \
             mock.patch.object(s, "von_smard", return_value={}), self.assertRaises(RuntimeError):
            s.abruf(self.SONNTAG)

    def test_gespeicherter_morgen_bleibt_erhalten(self):
        a, m = s.tagesgrenzen(self.SONNTAG)
        with tempfile.TemporaryDirectory() as o:
            p = Path(o) / "p.json"
            s.speichere({t: 1.0 for t in range(a, m + 96 * 900, 900)}, p)
            self.assertFalse(s.speichere({t: 1.0 for t in range(a, m, 900)}, p))
            self.assertEqual(len(json.loads(p.read_text())["tage"]), 2)


if __name__ == "__main__":
    unittest.main()
