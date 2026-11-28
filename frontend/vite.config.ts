import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: true, // needed so the dev server is reachable from outside the Docker container
    port: 5173,
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./tests/setup.ts"],
    include: ["tests/**/*.{test,spec}.{ts,tsx}"],
    css: false,
    coverage: {
      provider: "v8",
      reporter: ["text", "html"],
      include: ["src/**/*.{ts,tsx}"],
      exclude: [
        "src/main.tsx",
        // Developer-only pages that no user can reach from the product.
        "src/features/prototypes/MapSpike.tsx",
        "src/features/prototypes/Prototypes.tsx",
        "src/features/kit/KitPage.tsx",
        // Type-only modules: no runtime code, so v8 reports them as 0%.
        "src/types.ts",
        "src/api/types.ts",
      ],
    },
  },
});