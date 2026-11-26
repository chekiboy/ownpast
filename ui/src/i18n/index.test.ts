import i18n from "i18next";
import { afterEach, describe, expect, it } from "vitest";
import { setupI18n } from "@/i18n";

afterEach(() => {
  localStorage.clear();
  void i18n.changeLanguage("en");
});

describe("setupI18n", () => {
  it("starts in the language this browser kept under its whaat- key", () => {
    localStorage.setItem("whaat-lang", "hu");

    expect(setupI18n().language).toBe("hu");
    expect(document.documentElement.lang).toBe("hu");
  });
});
