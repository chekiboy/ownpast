import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { IdentityMemory } from "@/client";
import { client } from "@/client/client.gen";
import { applyLanguage } from "@/i18n";
import { Route as MemoryRoute } from "./memory";

const browse: IdentityMemory[] = [
  {
    identity: "demo",
    layers: [
      {
        layer: "global",
        dir: ".",
        memories: [{ path: "a.md", body: "b", indexed: true, frontmatter: { name: "a", type: "feedback" } }],
      },
    ],
  },
];

afterEach(() => {
  applyLanguage("en");
  vi.restoreAllMocks();
});

describe("Memory page drawings", () => {
  it("drops a failed drawing's error once a later fetch of it succeeds", async () => {
    let brainCalls = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = new URL(input instanceof Request ? input.url : String(input), "http://localhost");
      if (url.pathname === "/api/v1/memory/browse")
        return Promise.resolve(
          new Response(JSON.stringify(browse), { headers: { "Content-Type": "application/json" } }),
        );
      if (url.pathname === "/api/v1/memory/brain") {
        brainCalls += 1;
        return Promise.resolve(brainCalls === 1 ? new Response("down", { status: 500 }) : new Response("<p>brain</p>"));
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });
    client.setConfig({ baseUrl: "http://localhost" });
    const root = createRootRoute();
    const routeTree = root.addChildren([
      MemoryRoute.update({ id: "/memory", path: "/memory", getParentRoute: () => root } as never),
    ]);
    const history = createMemoryHistory({ initialEntries: ["/memory?view=graph&identity=demo"] });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <RouterProvider router={createRouter({ routeTree, history })} />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/Could not load the brain: 500 down/)).toBeInTheDocument();

    act(() => applyLanguage("hu"));

    await waitFor(() => expect(brainCalls).toBe(2));
    await waitFor(() => expect(document.querySelector("iframe")).not.toBeNull());
  });

  it("leaves out the user's line of a phase that has none", async () => {
    renderAnalysis({ first: "2026-01-01", last: "2026-02-01" });

    expect(await screen.findByText("They asked.")).toBeInTheDocument();
    const phases = [...document.querySelectorAll(".an-phase")];
    expect(phases.map((phase) => phase.querySelectorAll(".who.user").length)).toEqual([0, 1]);
  });

  it("names no date in the analysis texts of a distillate without dates", async () => {
    renderAnalysis({ first: "", last: "" });

    expect(await screen.findByText("They asked.")).toBeInTheDocument();
    expect(document.querySelector(".an-kicker")).toHaveTextContent(/^Private · distillate$/);
    const texts = [...document.querySelectorAll(".an-sub, .an-foot")].map((node) => node.textContent ?? "");
    expect(texts.filter((text) => /As of|up to|→/.test(text))).toEqual([]);
  });
});

function renderAnalysis(dates: { first: string; last: string }) {
  const analysis = {
    ...dates,
    batches: [],
    changed: [],
    heat: [],
    hubs: [],
    ladder: [],
    reading: null,
    phases: [
      { span: "01-01", title: "Start", me: "I began.", user: null },
      { span: "02-01", title: "Later", me: "I went on.", user: "They asked." },
    ],
  };
  vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
    const url = new URL(input instanceof Request ? input.url : String(input), "http://localhost");
    const body = { "/api/v1/memory/browse": browse, "/api/v1/memory/analysis": analysis }[url.pathname];
    return Promise.resolve(
      body
        ? new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } })
        : new Response("{}", { status: 404 }),
    );
  });
  client.setConfig({ baseUrl: "http://localhost" });
  const root = createRootRoute();
  const routeTree = root.addChildren([
    MemoryRoute.update({ id: "/memory", path: "/memory", getParentRoute: () => root } as never),
  ]);
  const history = createMemoryHistory({ initialEntries: ["/memory?view=analysis&identity=demo"] });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={createRouter({ routeTree, history })} />
    </QueryClientProvider>,
  );
}
