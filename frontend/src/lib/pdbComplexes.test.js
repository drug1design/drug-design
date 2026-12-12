import { describe, expect, it, vi } from "vitest";
import { entriesQuery, findCompoundComplexes, ligandQuery, neutralSulfoxide } from "./pdbComplexes.js";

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

  it("retries charge-separated sulfoxides as S(=O) and keeps the ligand with most entries", async () => {
    const fetchImpl = vi.fn()
      .mockResolvedValueOnce({ ok: true, status: 204 })
      .mockResolvedValueOnce(reply(["IIM", "SB2"]))
      .mockResolvedValueOnce(reply(["7Z6I"]))
      .mockResolvedValueOnce(reply(["3ZS5", "1PME", "1A9U"]));
    const result = await findCompoundComplexes("C[S+]([O-])c1ccc(-c2nc[nH]c2)cc1", fetchImpl);
    expect(JSON.parse(fetchImpl.mock.calls[1][1].body)).toEqual(ligandQuery("CS(=O)c1ccc(-c2nc[nH]c2)cc1"));
    expect(result).toEqual({ ligandId: "SB2", entries: ["3ZS5", "1PME", "1A9U"] });
  });

  it("neutralises only sulfoxide charges", () => {
    expect(neutralSulfoxide("C[S+]([O-])c1ccccc1")).toBe("CS(=O)c1ccccc1");
    expect(neutralSulfoxide("C[N+](C)(C)C")).toBe("C[N+](C)(C)C");
  });

  it("treats 204 No Content as no match", async () => {
    const fetchImpl = vi.fn().mockResolvedValue({ ok: true, status: 204 });
    await expect(findCompoundComplexes("CCO-unique", fetchImpl)).resolves.toEqual({ ligandId: null, entries: [] });
  });

  it("returns nothing without a SMILES", async () => {
    await expect(findCompoundComplexes("")).resolves.toEqual({ ligandId: null, entries: [] });
  });
});
