// Coverage for the thresholds preview (US-06): the preview follows the sliders only after the
// debounce, so dragging does not query on every step. Fake timers make the debounce deterministic.
import { afterEach, describe, expect, it, vi } from "vitest";
import { ThresholdsTab } from "../src/features/members/ProjectSettings";
import { act, fireEvent, mockApi, renderWithProviders, screen, waitFor } from "./test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const preview = {
  similarity: { threshold: 0.75, current: 0.75, pairs_above: 0, pairs_compared: 0, above: [], below: [], truncated: false },
  confidence: { threshold: 0.5, current: 0.5, confident: 0, low_confidence: 0 },
};

describe("ThresholdsTab preview", () => {
  it("previews the slider's value once the debounce has passed", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { calls } = mockApi({
      "GET /api/v1/projects/p1": { id: "p1", similarity_threshold: 0.75, confidence_threshold: 0.5 },
      "GET /api/v1/projects/p1/thresholds/preview": preview,
    });
    renderWithProviders(<ThresholdsTab projectId="p1" />);
    const slider = await screen.findByLabelText(/Similarity threshold/);
    act(() => {
      vi.advanceTimersByTime(400);
    });
    fireEvent.change(slider, { target: { value: "0.9" } });
    act(() => {
      vi.advanceTimersByTime(400);
    });
    await waitFor(() =>
      expect(calls.some((c) => c.path.includes("/thresholds/preview") && c.path.includes("similarity=0.9"))).toBe(true),
    );
  });
});
