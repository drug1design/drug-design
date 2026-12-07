import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import Tox21Screen from "./Tox21Screen.jsx";

describe("optional screening panel", () => {
  it("renders no feature controls when disabled", () => {
    const markup = renderToStaticMarkup(
      <Tox21Screen enabled={false} smiles="CC" />,
    );

    expect(markup).toBe("");
  });

  it("renders the panel only when explicitly enabled", () => {
    const markup = renderToStaticMarkup(
      <Tox21Screen enabled available smiles="CC" />,
    );

    expect(markup).toContain("Run Tox21 screen");
    expect(markup).not.toContain("disabled=\"\"");
  });

  it("reports unavailable model dependencies and disables screening", () => {
    const markup = renderToStaticMarkup(
      <Tox21Screen enabled available={false} smiles="CC" />,
    );

    expect(markup).toContain("model or runtime dependencies are unavailable");
    expect(markup).toContain("disabled=\"\"");
  });
});
