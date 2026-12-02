import { describe, expect, it } from "vitest";
import { RouterProvider, createMemoryRouter, type RouteObject } from "react-router-dom";
import { routes } from "../src/app/routes";
import { render, screen } from "./test-utils";

// Pages are code-split (routes.tsx): each route's `lazy` loader imports its module on first
// visit. A wrong export name would only fail when someone opens that page, so resolve them all.
function lazyRoutes(list: RouteObject[]): RouteObject[] {
  return list.flatMap((route) => [
    ...(route.lazy ? [route] : []),
    ...lazyRoutes(route.children ?? []),
  ]);
}

describe("code-split routes", () => {
  it("every lazy route resolves to something it can render", async () => {
    const lazy = lazyRoutes(routes);
    expect(lazy.length).toBeGreaterThan(25);
    for (const route of lazy) {
      const loaded = await route.lazy!();
      const label = route.path ?? (route.index ? "index" : "?");
      expect(loaded.Component ?? loaded.element, label).toBeTruthy();
    }
  });

  it("the sign-in page needs no extra chunk", () => {
    const login = routes.find((route) => route.path === "/login");
    expect(login?.element).toBeTruthy();
    expect(login?.lazy).toBeUndefined();
  });

  it("opens a lazily loaded page through the real router", async () => {
    const router = createMemoryRouter(routes, { initialEntries: ["/prototypes"] });
    render(<RouterProvider router={router} fallbackElement={<p>Loading…</p>} />);
    expect(await screen.findByText("Prototypes")).toBeInTheDocument();
  });
});
