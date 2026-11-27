import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ReportFrame } from "./report-frame";

describe("ReportFrame", () => {
  it("shows the report's title as the page heading", () => {
    render(
      <ReportFrame crumbs={[]} title="Design patterns, then the journal">
        <p>body</p>
      </ReportFrame>,
    );

    expect(screen.queryByRole("heading", { level: 1 })).toHaveTextContent("Design patterns, then the journal");
  });
});
