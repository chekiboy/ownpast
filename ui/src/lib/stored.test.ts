import { beforeEach, describe, expect, it } from "vitest";
import { readStored, removeStored } from "./stored";

describe("readStored", () => {
  beforeEach(() => localStorage.clear());

  it("reads the new key first", () => {
    localStorage.setItem("ownpast-lang", "en");
    localStorage.setItem("whaat-lang", "hu");
    expect(readStored("ownpast-lang")).toBe("en");
  });

  it("falls back to the key from before the rename", () => {
    localStorage.setItem("whaat-curation:r1", '{"sel":[1]}');
    expect(readStored("ownpast-curation:r1")).toBe('{"sel":[1]}');
  });

  it("is null when neither key holds a value", () => {
    expect(readStored("ownpast-detail-width")).toBeNull();
  });

  it("forgets the value under both keys, so the old one does not come back", () => {
    localStorage.setItem("ownpast-detail-width", "400");
    localStorage.setItem("whaat-detail-width", "300");
    removeStored("ownpast-detail-width");
    expect(readStored("ownpast-detail-width")).toBeNull();
  });
});
