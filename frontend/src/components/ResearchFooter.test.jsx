import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import ResearchFooter from "./ResearchFooter.jsx";
describe("research footer", () => {
  it("shows ChEMBL provenance and license link", () => {
    const markup = renderToStaticMarkup(<ResearchFooter />);
    expect(markup).toContain("ChEMBL source release and extraction date not recorded");
    
    expect(markup).toContain('href="https://creativecommons.org/licenses/by-sa/3.0/"');
    expect(markup).toContain("CC BY-SA 3.0");
  });
});
