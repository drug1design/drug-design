/* Element names for labelling atoms in the 3D viewers (e.g. "Na" -> "Sodium"). */

const NAMES = {
  H: "Hydrogen", He: "Helium", Li: "Lithium", Be: "Beryllium", B: "Boron", C: "Carbon", N: "Nitrogen",
  O: "Oxygen", F: "Fluorine", Ne: "Neon", Na: "Sodium", Mg: "Magnesium", Al: "Aluminium", Si: "Silicon",
  P: "Phosphorus", S: "Sulfur", Cl: "Chlorine", Ar: "Argon", K: "Potassium", Ca: "Calcium", Ti: "Titanium",
  V: "Vanadium", Cr: "Chromium", Mn: "Manganese", Fe: "Iron", Co: "Cobalt", Ni: "Nickel", Cu: "Copper",
  Zn: "Zinc", Ga: "Gallium", Ge: "Germanium", As: "Arsenic", Se: "Selenium", Br: "Bromine", Kr: "Krypton",
  Rb: "Rubidium", Sr: "Strontium", Mo: "Molybdenum", Ru: "Ruthenium", Rh: "Rhodium", Pd: "Palladium",
  Ag: "Silver", Cd: "Cadmium", Sn: "Tin", Sb: "Antimony", Te: "Tellurium", I: "Iodine", Xe: "Xenon",
  Cs: "Caesium", Ba: "Barium", Gd: "Gadolinium", W: "Tungsten", Re: "Rhenium", Os: "Osmium", Ir: "Iridium",
  Pt: "Platinum", Au: "Gold", Hg: "Mercury", Tl: "Thallium", Pb: "Lead", Bi: "Bismuth",
};

/* Jmol colours, so the legend matches the colours 3Dmol draws with colorscheme "Jmol". */
const COLORS = {
  H: "#ffffff", C: "#909090", N: "#3050f8", O: "#ff0d0d", F: "#90e050", Na: "#ab5cf2", Mg: "#8aff00",
  P: "#ff8000", S: "#ffff30", Cl: "#1ff01f", K: "#8f40d4", Ca: "#3dff00", Mn: "#9c7ac7", Fe: "#e06633",
  Co: "#f090a0", Ni: "#50d050", Cu: "#c88033", Zn: "#7d80b0", Br: "#a62929", I: "#940094", B: "#ffb5b5",
  Se: "#ffa100", Si: "#f0c8a0", Li: "#cc80ff", Pt: "#d0d0e0", Hg: "#b8b8d0",
};

/* "NA", "na" or "Na" -> "Na". */
export function elementSymbol(raw) {
  const s = String(raw || "").trim().replace(/[^A-Za-z]/g, "");
  if (!s) return "";
  return s[0].toUpperCase() + s.slice(1, 2).toLowerCase();
}

export const elementName = (raw) => NAMES[elementSymbol(raw)] || elementSymbol(raw);
export const elementColor = (raw) => COLORS[elementSymbol(raw)] || "#ff1493";

/* Single-atom ions and metals as they appear in PDB files (residue name), with display names. */
export const PDB_IONS = {
  NA: "Sodium ion (Na⁺)", K: "Potassium ion (K⁺)", MG: "Magnesium ion (Mg²⁺)", CA: "Calcium ion (Ca²⁺)",
  ZN: "Zinc ion (Zn²⁺)", MN: "Manganese ion (Mn²⁺)", FE: "Iron ion (Fe³⁺)", FE2: "Iron ion (Fe²⁺)",
  CU: "Copper ion (Cu²⁺)", CO: "Cobalt ion (Co²⁺)", NI: "Nickel ion (Ni²⁺)", CD: "Cadmium ion (Cd²⁺)",
  CL: "Chloride ion (Cl⁻)", BR: "Bromide ion (Br⁻)", IOD: "Iodide ion (I⁻)", LI: "Lithium ion (Li⁺)",
  HG: "Mercury ion (Hg²⁺)", SR: "Strontium ion (Sr²⁺)", CS: "Caesium ion (Cs⁺)", RB: "Rubidium ion (Rb⁺)",
};

/* Elements present in a list of atoms (3Dmol atoms with `elem`), heaviest-first by count,
   carbon and hydrogen first so the legend reads like a formula. */
export function elementsPresent(atoms) {
  const counts = new Map();
  atoms.forEach((a) => {
    const sym = elementSymbol(a.elem);
    if (sym) counts.set(sym, (counts.get(sym) || 0) + 1);
  });
  const order = (s) => (s === "C" ? 0 : s === "H" ? 1 : 2);
  return [...counts.entries()]
    .sort((a, b) => order(a[0]) - order(b[0]) || a[0].localeCompare(b[0]))
    .map(([symbol, count]) => ({ symbol, count, name: elementName(symbol), color: elementColor(symbol) }));
}
