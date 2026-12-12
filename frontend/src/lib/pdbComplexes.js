/* Finds RCSB PDB entries where a compound is bound, straight from the RCSB Search API
   (the same service the protein viewer already uses). Two searches:
   1. the compound's SMILES -> PDB chemical component IDs (e.g. SB2 for SB-203580),
   2. the component ID -> experimental entries that contain it, best resolution first. */

const RCSB_SEARCH = "https://search.rcsb.org/rcsbsearch/v2/query";
const cache = new Map();

async function search(body, fetchImpl) {
  const res = await fetchImpl(RCSB_SEARCH, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (res.status === 204) return []; // RCSB answers 204 No Content when nothing matches
  if (!res.ok) throw new Error(`RCSB search failed (${res.status})`);
  return ((await res.json()).result_set || []).map((r) => String(r.identifier));
}

export function ligandQuery(smiles) {
  return {
    query: {
      type: "terminal",
      service: "chemical",
      parameters: { value: smiles, type: "descriptor", descriptor_type: "SMILES", match_type: "graph-relaxed-stereo" },
    },
    return_type: "mol_definition",
    request_options: { paginate: { start: 0, rows: 5 } },
  };
}

export function entriesQuery(ligandId, rows = 6) {
  return {
    query: {
      type: "group",
      logical_operator: "and",
      nodes: [
        { type: "terminal", service: "text", parameters: { attribute: "rcsb_nonpolymer_entity_container_identifiers.nonpolymer_comp_id", operator: "exact_match", value: ligandId } },
        // The viewer downloads legacy .pdb files; some large entries exist only as mmCIF.
        { type: "terminal", service: "text", parameters: { attribute: "pdbx_database_status.pdb_format_compatible", operator: "exact_match", value: "Y" } },
      ],
    },
    return_type: "entry",
    request_options: {
      paginate: { start: 0, rows },
      results_content_type: ["experimental"],
      sort: [{ sort_by: "rcsb_entry_info.resolution_combined", direction: "asc" }],
    },
  };
}

/* ChEMBL writes sulfoxides charge-separated (C[S+]([O-])...); RCSB's graph search only matches
   the neutral S(=O) form. */
export const neutralSulfoxide = (smiles) => smiles.replace(/\[S\+\]\(\[O-\]\)/g, "S(=O)").replace(/\[S\+\]\[O-\]/g, "S(=O)");

/* Salts and solvents (e.g. erlotinib hydrochloride "...OC.Cl") are separate dot-separated
   fragments; PDB holds only the parent molecule, so search with the largest fragment. */
const heavyAtoms = (fragment) => (fragment.replace(/\[[^\]]*\]/g, "A").match(/Cl|Br|[BCNOPSFI]|[bcnops]|A/g) || []).length;
export const parentFragment = (smiles) => smiles.split(".").reduce((best, f) => (heavyAtoms(f) > heavyAtoms(best) ? f : best));

/* Resolves to { ligandId, entries: ["1A9U", ...] }, or { ligandId: null, entries: [] }. */
export function findCompoundComplexes(smiles, fetchImpl = fetch) {
  if (!smiles) return Promise.resolve({ ligandId: null, entries: [] });
  if (!cache.has(smiles)) {
    const job = (async () => {
      // BIRD entries (PRD_...) are peptide-like molecules, not single chemical components.
      const ligandIds = async (value) => (await search(ligandQuery(value), fetchImpl)).filter((id) => !id.startsWith("PRD_"));
      const parent = parentFragment(smiles);
      let ligands = await ligandIds(parent);
      const neutral = neutralSulfoxide(parent);
      if (!ligands.length && neutral !== parent) ligands = await ligandIds(neutral);
      // Several components can match one graph (e.g. stereo variants): keep the best-covered one.
      let best = { ligandId: ligands[0] || null, entries: [] };
      for (const ligandId of ligands) {
        const entries = (await search(entriesQuery(ligandId), fetchImpl)).map((id) => id.toUpperCase());
        if (entries.length > best.entries.length) best = { ligandId, entries };
      }
      return best;
    })();
    job.catch(() => cache.delete(smiles)); // let a later open try again
    cache.set(smiles, job);
  }
  return cache.get(smiles);
}

/* Protein name and resolution for each entry, in one RCSB Data API (GraphQL) request.
   Resolves to { "1A9U": { protein: "Mitogen-activated protein kinase 14", resolution: 2.5 }, ... }. */
const RCSB_GRAPHQL = "https://data.rcsb.org/graphql";
const ENTRY_FIELDS = "rcsb_id struct { title } rcsb_entry_info { resolution_combined } polymer_entities { rcsb_polymer_entity { pdbx_description } entity_poly { rcsb_sample_sequence_length } }";

export function summarizeEntries(payload) {
  const out = {};
  (payload?.data?.entries || []).forEach((entry) => {
    if (!entry?.rcsb_id) return;
    // The longest chain is the target protein; short ones are peptides or partners.
    const polymers = [...(entry.polymer_entities || [])].sort((a, b) =>
      (b?.entity_poly?.rcsb_sample_sequence_length || 0) - (a?.entity_poly?.rcsb_sample_sequence_length || 0));
    const protein = polymers[0]?.rcsb_polymer_entity?.pdbx_description || entry.struct?.title || null;
    const resolution = entry.rcsb_entry_info?.resolution_combined?.[0];
    out[entry.rcsb_id.toUpperCase()] = {
      protein: protein ? protein.charAt(0) + protein.slice(1).toLowerCase() : null,
      resolution: Number.isFinite(resolution) ? resolution : null,
    };
  });
  return out;
}

export async function fetchEntrySummaries(ids, fetchImpl = fetch) {
  if (!ids.length) return {};
  const query = `{ entries(entry_ids: ${JSON.stringify(ids)}) { ${ENTRY_FIELDS} } }`;
  const res = await fetchImpl(RCSB_GRAPHQL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });
  if (!res.ok) throw new Error(`RCSB data request failed (${res.status})`);
  return summarizeEntries(await res.json());
}
