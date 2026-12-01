import "@testing-library/jest-dom/vitest";
import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";

// Node 24's native Request rejects jsdom's AbortSignal.
// Ignore the signal in tests to keep React Router's requests compatible.
const NativeRequest = globalThis.Request;

globalThis.Request = class extends NativeRequest {
  constructor(input: RequestInfo | URL, init?: RequestInit) {
    const { signal: _signal, ...compatibleInit } = init ?? {};
    super(input, compatibleInit);
  }
};

// Unmount rendered trees between tests.
afterEach(() => cleanup());
