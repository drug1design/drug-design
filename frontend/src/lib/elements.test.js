import { describe, expect, it } from "vitest";
import { elementName, elementSymbol, elementsPresent } from "./elements.js";

describe("element names", () => {
  it("names elements however the file writes the symbol", () => {
    expect(elementSymbol("NA")).toBe("Na");
    expect(elementName("Na")).toBe("Sodium");
    expect(elementName("CL")).toBe("Chlorine");
    expect(elementName("n")).toBe("Nitrogen");
  });
  it("lists the elements of a molecule with counts, carbon first", () => {
    const list = elementsPresent([{ elem: "O" }, { elem: "C" }, { elem: "Na" }, { elem: "C" }]);
    expect(list.map((e) => [e.symbol, e.count])).toEqual([["C", 2], ["Na", 1], ["O", 1]]);
    expect(list[1].name).toBe("Sodium");
  });
});
