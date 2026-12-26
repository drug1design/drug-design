/* How each measured source is named and described in the interface.
 *
 * Every protein, compound and activity row carries the source it came from, so
 * a reader can tell a ChEMBL record from a DAVIS panel measurement without
 * leaving the table. */

export const SOURCE_LABELS = {
  chembl: "ChEMBL",
  davis: "DAVIS",
  bindingdb_kd: "BindingDB",
  kiba: "KIBA",
};

export const SOURCE_NOTES = {
  chembl: "Curated ChEMBL activity records loaded into this deployment.",
  davis: "DAVIS kinase panel: Kd measured for every compound against every target.",
  bindingdb_kd: "BindingDB curated dissociation constants.",
  kiba: "KIBA scores: Ki, Kd and IC50 fused onto one rescaled axis, not a -log10 molar affinity.",
};

export const sourceLabel = (value) => SOURCE_LABELS[value || "chembl"] || value || "ChEMBL";
export const sourceNote = (value) => SOURCE_NOTES[value || "chembl"] || "";
