import type { RouteObject } from "react-router-dom";

const prototypes = () => import("./Prototypes");

/** Throwaway prototype routes (no sign-in, no data) for usability sessions and the map spike.
 *  Loaded only when visited: the map spike alone brings in React Flow. */
export const prototypeRoutes: RouteObject[] = [
  { path: "/prototypes", lazy: async () => ({ Component: (await prototypes()).PrototypeIndex }) },
  {
    path: "/prototypes/join",
    lazy: async () => ({ Component: (await prototypes()).JoinPrototype }),
  },
  {
    path: "/prototypes/composer",
    lazy: async () => ({ Component: (await prototypes()).ComposerPrototype }),
  },
  {
    path: "/prototypes/findings",
    lazy: async () => ({ Component: (await import("./FindingsPrototype")).FindingsPrototype }),
  },
  {
    path: "/prototypes/issue",
    lazy: async () => ({ Component: (await prototypes()).IssuePrototype }),
  },
  {
    path: "/prototypes/change-request",
    lazy: async () => ({ Component: (await prototypes()).ChangeRequestPrototype }),
  },
  {
    path: "/prototypes/map-spike",
    lazy: async () => ({ Component: (await import("./MapSpike")).MapSpike }),
  },
];
