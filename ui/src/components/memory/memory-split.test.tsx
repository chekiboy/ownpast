import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { useDetailWidth } from "./memory-split";

const split = { current: null };

describe("useDetailWidth", () => {
  beforeEach(() => localStorage.clear());

  it("starts at a width this browser kept under its whaat- key", () => {
    localStorage.setItem("whaat-detail-width", "400");

    expect(renderHook(() => useDetailWidth(split)).result.current.detail).toBe("400px");
  });

  it("after a reset, starts at the default share again", () => {
    localStorage.setItem("whaat-detail-width", "400");
    const { result } = renderHook(() => useDetailWidth(split));

    act(() => result.current.resetWidth());

    expect(renderHook(() => useDetailWidth(split)).result.current.detail).toBe(
      "min(max(320px, 65%), calc(100% - 380px))",
    );
  });
});
