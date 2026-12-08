import { afterEach, describe, expect, it, vi } from "vitest";
import { downloadCsv } from "./utils.js";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("downloadCsv", () => {
  it("quotes fields and neutralizes spreadsheet formulas", async () => {
    const link = { click: vi.fn(), remove: vi.fn() };
    const createObjectURL = vi.fn(() => "blob:test");
    const revokeObjectURL = vi.fn();
    vi.stubGlobal("URL", { createObjectURL, revokeObjectURL });
    vi.stubGlobal("document", {
      createElement: vi.fn(() => link),
      body: { appendChild: vi.fn() },
    });

    downloadCsv("records.csv", [
      ["Compound", "Value"],
      ['=HYPERLINK("https://example.test")', 2],
      [" text", "-formula"],
    ]);

    const [blob] = createObjectURL.mock.calls[0];
    const bytes = new Uint8Array(await blob.arrayBuffer());
    expect(Array.from(bytes.slice(0, 3))).toEqual([0xef, 0xbb, 0xbf]);
    expect(new TextDecoder().decode(bytes.slice(3))).toBe(
      '"Compound","Value"\r\n"\'=HYPERLINK(""https://example.test"")","2"\r\n" text","\'-formula"',
    );
    expect(link.download).toBe("records.csv");
    expect(link.click).toHaveBeenCalledOnce();
    expect(link.remove).toHaveBeenCalledOnce();
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:test");
  });
});
