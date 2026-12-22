// Rechenkern, ohne Browser-Abhängigkeiten (gleiche Formel wie scripts/strompreis.py)
export const SCHRITT = 900;

export function zeitraum(tarife, tag) {
  return tarife.zeitraeume.find(z => z.ab <= tag && tag <= z.bis) ?? null;
}

// eigene = { netzentgelt_netto, konzessionsabgabe_netto, aufschlag_brutto }, leere Werte = Vorgabe
export function bestandteile(tarife, tag, eigene = {}) {
  const z = zeitraum(tarife, tag);
  if (!z) return null;
  const f = 1 + tarife.mwst;
  return [
    ["Netzentgelt", (eigene.netzentgelt_netto ?? z.netzentgelt_netto) * f],
    ["Umlagen", (z.kwkg_umlage_netto + z.offshore_umlage_netto + z.besondere_netznutzung_netto) * f],
    ["Stromsteuer", z.stromsteuer_netto * f],
    ["Konzessionsabgabe", (eigene.konzessionsabgabe_netto ?? tarife.konzessionsabgabe_netto) * f],
    ["Aufschlag Anbieter", eigene.aufschlag_brutto ?? tarife.aufschlag_brutto],
  ];
}

export const summe = teile => teile.reduce((s, [, v]) => s + v, 0);

export function endpreise(tarife, tag, preise, eigene) {
  const teile = bestandteile(tarife, tag, eigene);
  if (!teile) return null;
  const fix = summe(teile);
  return preise.map(p => (p / 10) * (1 + tarife.mwst) + fix);
}

export function fenster(werte, laenge, guenstig = true) {
  let bester = 0, wert = null;
  for (let i = 0; i + laenge <= werte.length; i++) {
    let s = 0;
    for (let j = i; j < i + laenge; j++) s += werte[j];
    if (wert === null || (guenstig ? s < wert : s > wert)) { wert = s; bester = i; }
  }
  return { index: bester, schnitt: wert / laenge };
}
