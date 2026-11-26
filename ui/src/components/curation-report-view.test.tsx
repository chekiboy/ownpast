import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { CurationReportBody } from "@/client";
import { client } from "@/client/client.gen";
import { CurationReportView } from "./curation-report-view";

const report: CurationReportBody = {
  lint_summary: "",
  unchecked: "",
  rows: [
    {
      n: 1,
      actions: ["merge"],
      file: "feedback_a.md",
      reason: "Says the same as b.",
      target: "feedback_b.md",
      evidence: null,
    },
  ],
};

afterEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});

describe("CurationReportView", () => {
  it("picks up a draft this browser kept under its whaat- key", () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response('{"rows":[]}', { status: 200 }));
    client.setConfig({ baseUrl: "http://localhost" });
    localStorage.setItem("whaat-curation:r1", JSON.stringify({ sel: [1], disc: [], notes: {} }));

    render(
      <QueryClientProvider client={new QueryClient()}>
        <CurationReportView report={report} reportId="r1" identity="claude" />
      </QueryClientProvider>,
    );

    expect(screen.getByRole("checkbox")).toBeChecked();
  });
});
