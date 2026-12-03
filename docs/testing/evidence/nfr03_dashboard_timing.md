# NFR-03: dashboard load time on the live site (2 Dec 2026)

**NFR-03:** the dashboard shall load and render initial results within 3 s on a standard broadband connection.

* **Site.** https://rcd-demo.indiasouthcentral.cloudapp.azure.com, running `main` at `9018402`. Measured at
  09:16–09:17 UTC.
* **Page.** The project's Insights dashboard (`/w/<workspace>/p/<project>/insights`, US-13, PR #90).
* **Timer.** Starts at navigation and stops when the first result tile (`h2.tile-title`) is visible. All 7
  tiles had rendered each time.
* **Browser and network.** Headless Chromium (Playwright 1.48.2), signed in as a real member, on one
  home broadband connection in India. One run per row. Scripts: `nfr03.cjs`, `nfr03_warm.cjs`.

| Run | Cold cache (fresh browser context: downloads the app bundle, sign-in state kept) | Warm cache (same context, app already cached) |
|---|---|---|
| 1 | 3,005 ms | 971 ms |
| 2 | 2,669 ms | 482 ms |
| 3 | 3,169 ms | 453 ms |
| 4 | 3,576 ms | 326 ms |
| 5 | 3,358 ms | 468 ms |
| 6 | 5,706 ms | 495 ms |
| **Median** | **3,264 ms** | **475 ms** |
| Within 3 s | 1 of 6 | 6 of 6 |

**Result.** Warm loads, the normal case for a returning user, **pass** in every run. A first visit with an
empty cache **does not meet** 3 s: 5 of 6 runs took 3.0–5.7 s.

An earlier attempt a minute before these runs did not render a tile within 30 s on its first cold load and
was stopped. The cause was not investigated.

**Not measured.** Throttled network profiles, several locations, and a larger sample.
