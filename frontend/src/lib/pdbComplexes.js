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
      type: "terminal",
      service: "text",
      parameters: { attribute: "rcsb_nonpolymer_entity_container_identifiers.nonpolymer_comp_id", operator: "exact_match", value: ligandId },
    },
    return_type: "entry",
    request_options: {
      paginate: { start: 0, rows },
      results_content_type: ["experimental"],
      sort: [{ sort_by: "rcsb_entry_info.resolution_combined", direction: "asc" }],
    },
  };
}

/* Resolves to { ligandId, entries: ["1A9U", ...] }, or { ligandId: null, entries: [] }. */
export function findCompoundComplexes(smiles, fetchImpl = fetch) {
  if (!smiles) return Promise.resolve({ ligandId: null, entries: [] });
  if (!cache.has(smiles)) {
    const job = (async () => {
      // BIRD entries (PRD_...) are peptide-like molecules, not single chemical components.
      const ligands = (await search(ligandQuery(smiles), fetchImpl)).filter((id) => !id.startsWith("PRD_"));
      for (const ligandId of ligands) {
        const entries = (await search(entriesQuery(ligandId), fetchImpl)).map((id) => id.toUpperCase());
        if (entries.length) return { ligandId, entries };
      }
      return { ligandId: ligands[0] || null, entries: [] };
    })();
    job.catch(() => cache.delete(smiles)); // let a later open try again
    cache.set(smiles, job);
  }
  return cache.get(smiles);
}
