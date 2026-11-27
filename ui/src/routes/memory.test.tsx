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
});
