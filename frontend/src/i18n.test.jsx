import { describe, expect, it } from "vitest";
import { LANGUAGES } from "./i18n.jsx";

describe("language selector", () => {
  it("includes all required languages", () => {
    expect(LANGUAGES.map((language) => language.code)).toEqual([
      "en", "ar", "es", "zh", "hi", "fr", "de",
      "pt", "ru", "ja", "ko", "tr", "id",
    ]);
  });

  it("marks Arabic as RTL", () => {
    expect(LANGUAGES.find((language) => language.code === "ar")?.dir).toBe("rtl");
  });
});
