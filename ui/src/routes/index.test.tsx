import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { IdentityMemory, MemoryCard } from "@/client";
import { client } from "@/client/client.gen";
import { ModuleBarProvider, ModuleBarSlot } from "@/components/shell/module-bar";
import { Route as HomeRoute } from "./index";
import { Route as MemoryRoute } from "./memory";

const card = (name: string, level: string): MemoryCard => ({
  path: `${name}.md`,
  body: "b",
  indexed: true,
  frontmatter: { name, description: name, type: "feedback" },
  validity: { level, score: 0.5 },
});
const browse: IdentityMemory[] = [
  {
    identity: "demo",
    layers: [
      {
        layer: "global",
        dir: ".",
        memories: [card("a_kept", "certain"), card("b_unsure", "uncertain"), card("c_old", "stale")],
      },
    ],
  },
];

function server(input: RequestInfo | URL): Promise<Response> {
  const url = new URL(input instanceof Request ? input.url : String(input));
  return Promise.resolve(
    url.pathname === "/api/v1/memory/browse"
      ? new Response(JSON.stringify(browse), { status: 200, headers: { "Content-Type": "application/json" } })
      : new Response("{}", { status: 404 }),
  );
}

afterEach(() => vi.restoreAllMocks());

function renderAt(path: string) {
  client.setConfig({ baseUrl: "http://localhost" });
  const root = createRootRoute();
  const routeTree = root.addChildren([
    HomeRoute.update({ id: "/", path: "/", getParentRoute: () => root } as never),
    MemoryRoute.update({ id: "/memory", path: "/memory", getParentRoute: () => root } as never),
  ]);
  const history = createMemoryHistory({ initialEntries: [path] });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ModuleBarProvider>
        <ModuleBarSlot />
        <RouterProvider router={createRouter({ routeTree, history })} />
      </ModuleBarProvider>
    </QueryClientProvider>,
  );
}

describe("Home", () => {
  it("opens as many memories to check as its tile counts, with their levels marked in the module bar", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(server);
    renderAt("/?identity=demo");

    const tile = (await screen.findByText("memories to check")).closest("a") as HTMLAnchorElement;
    expect(tile.querySelector("b")).toHaveTextContent("2");
    fireEvent.click(tile);

    expect(await screen.findByText("b_unsure")).toBeInTheDocument();
    expect(document.querySelectorAll("[data-path]")).toHaveLength(2);
    const marked = [...document.querySelectorAll(".sh-item.on")].map((item) => item.textContent);
    expect(marked).toEqual(
      expect.arrayContaining([expect.stringMatching(/^uncertain/), expect.stringMatching(/^stale/)]),
    );
  });

  it("takes a marked level out of a combined level filter when it is clicked in the module bar", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(server);
    renderAt("/memory?identity=demo&level=uncertain,stale");
    expect(await screen.findByText("b_unsure")).toBeInTheDocument();

    fireEvent.click(
      [...document.querySelectorAll(".sh-item.on")].find((item) =>
        item.textContent?.startsWith("uncertain"),
      ) as Element,
    );

    await act(() => new Promise((resolve) => setTimeout(resolve, 20)));

    expect(screen.queryByText("c_old")).toBeInTheDocument();
    expect(screen.queryByText("b_unsure")).not.toBeInTheDocument();
    const markedLevels = [...document.querySelectorAll(".sh-item.on")]
      .map((item) => item.textContent ?? "")
      .filter((text) => /^(certain|likely|uncertain|stale)/.test(text));
    expect(markedLevels).toEqual([expect.stringMatching(/^stale/)]);
  });

  it("lists every memory for an empty level filter", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(server);
    renderAt("/memory?identity=demo&level=");

    await waitFor(() => expect(document.querySelectorAll("[data-path]")).toHaveLength(3));
  });
});
