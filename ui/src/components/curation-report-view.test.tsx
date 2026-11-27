import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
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
const withAnAppliedRow: CurationReportBody = {
  ...report,
  rows: [
    ...report.rows,
    {
      n: 2,
      actions: ["verify"],
      file: "feedback_c.md",
      target: null,
      reason: "Still true?",
      evidence: null,
      applied: "checked",
    },
  ],
};

function renderView() {
  client.setConfig({ baseUrl: "http://localhost" });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <CurationReportView report={withAnAppliedRow} reportId="r1" identity="claude" />
    </QueryClientProvider>,
  );
}

function serverThatNeverAnswersAPost() {
  return vi
    .spyOn(globalThis, "fetch")
    .mockImplementation((input) =>
      (input as Request).method === "POST"
        ? new Promise<Response>(() => {})
        : Promise.resolve(new Response('{"rows":[]}', { status: 200 })),
    );
}

const primary = () => screen.getByRole("dialog").querySelector("button.primary") as HTMLButtonElement;

const posts = (fetch: ReturnType<typeof serverThatNeverAnswersAPost>) =>
  fetch.mock.calls.filter(([input]) => (input as Request).method === "POST").length;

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

  it.each([
    ["Send", "Send to session", "Send to session"],
    ["Done", "Done, nothing more to do", "Done, send it"],
    ["Revert", "Revert applied row 2", "Send to session"],
  ])("sends %s once when its confirm button is clicked twice", async (_, open, confirm) => {
    localStorage.setItem("ownpast-curation:r1", JSON.stringify({ sel: [1], disc: [], notes: {} }));
    const fetch = serverThatNeverAnswersAPost();
    renderView();

    fireEvent.click(screen.getAllByText(open)[0] as HTMLElement);
    const button = within(screen.getByRole("dialog")).getByRole("button", { name: confirm });
    fireEvent.click(button);
    fireEvent.click(button);
    await act(() => new Promise((resolve) => setTimeout(resolve, 20)));

    expect(posts(fetch)).toBe(1);
    expect(within(screen.getByRole("dialog")).getByRole("button", { name: "Sending…" })).toBeDisabled();
  });

  it.each([
    ["Send", "Send to session", "Send to session"],
    ["Done", "Done, nothing more to do", "Done, send it"],
    ["Revert", "Revert applied row 2", "Send to session"],
  ])("keeps %s's confirm disabled when the modal is closed and opened again mid-send", async (_, open, confirm) => {
    localStorage.setItem("ownpast-curation:r1", JSON.stringify({ sel: [1], disc: [], notes: {} }));
    const fetch = serverThatNeverAnswersAPost();
    renderView();

    fireEvent.click(screen.getAllByText(open)[0] as HTMLElement);
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: confirm }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getAllByText(open)[0] as HTMLElement);
    await act(() => new Promise((resolve) => setTimeout(resolve, 20)));
    expect(primary()).toHaveTextContent("Sending…");
    expect(primary()).toBeDisabled();
    fireEvent.click(primary());
    await act(() => new Promise((resolve) => setTimeout(resolve, 20)));

    expect(posts(fetch)).toBe(1);
  });
});
