import { describe, expect, it, vi } from "vitest";
import { entriesQuery, findCompoundComplexes, ligandQuery } from "./pdbComplexes.js";

const reply = (ids) => ({ ok: true, status: 200, json: async () => ({ result_set: ids.map((identifier) => ({ identifier })) }) });

describe("findCompoundComplexes", () => {
  it("maps SMILES to a ligand ID and its PDB entries, skipping BIRD IDs", async () => {
    const fetchImpl = vi.fn()
      .mockResolvedValueOnce(reply(["PRD_000001", "SB2"]))
      .mockResolvedValueOnce(reply(["1a9u", "3gcp"]));
    const result = await findCompoundComplexes("CS(=O)c1ccc", fetchImpl);
    expect(result).toEqual({ ligandId: "SB2", entries: ["1A9U", "3GCP"] });
    expect(JSON.parse(fetchImpl.mock.calls[0][1].body)).toEqual(ligandQuery("CS(=O)c1ccc"));
    expect(JSON.parse(fetchImpl.mock.calls[1][1].body)).toEqual(entriesQuery("SB2"));
  });

  it("treats 204 No Content as no match", async () => {
    const fetchImpl = vi.fn().mockResolvedValue({ ok: true, status: 204 });
    await expect(findCompoundComplexes("CCO-unique", fetchImpl)).resolves.toEqual({ ligandId: null, entries: [] });
  });

  it("returns nothing without a SMILES", async () => {
    await expect(findCompoundComplexes("")).resolves.toEqual({ ligandId: null, entries: [] });
  });
});
