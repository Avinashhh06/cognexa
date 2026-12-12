import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StudentTutorPage } from "../pages/student/StudentTutorPage";
import * as api from "../lib/api";

vi.mock("../lib/api", async () => {
  const actual = await vi.importActual<typeof import("../lib/api")>("../lib/api");
  return {
    ...actual,
    apiRequest: vi.fn(),
  };
});

function renderTutor() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <StudentTutorPage />
    </QueryClientProvider>
  );
}

describe("StudentTutorPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("creates sessions with custom title and falls back to Study Session", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    mockReq.mockResolvedValueOnce([]); // initial GET /ai/tutor/sessions
    mockReq.mockResolvedValueOnce({ id: "s1", student_id: "u1", topic_id: null, title: "Organic Chemistry", created_at: "2026-01-01T00:00:00Z", messages: [] });
    mockReq.mockResolvedValueOnce([]); // invalidated GET
    mockReq.mockResolvedValueOnce({ id: "s2", student_id: "u1", topic_id: null, title: "Study Session", created_at: "2026-01-01T00:00:00Z", messages: [] });
    mockReq.mockResolvedValueOnce([]); // invalidated GET

    renderTutor();
    const titleInput = await screen.findByLabelText("Session title");
    fireEvent.change(titleInput, { target: { value: "  Organic Chemistry  " } });
    fireEvent.click(screen.getByRole("button", { name: /^New$/i }));

    await waitFor(() => {
      expect(mockReq).toHaveBeenCalledWith(
        "/ai/tutor/sessions",
        expect.objectContaining({ method: "POST", body: JSON.stringify({ title: "Organic Chemistry" }) })
      );
    });

    fireEvent.click(screen.getByRole("button", { name: /^New$/i }));
    await waitFor(() => {
      expect(mockReq).toHaveBeenCalledWith(
        "/ai/tutor/sessions",
        expect.objectContaining({ method: "POST", body: JSON.stringify({ title: "Study Session" }) })
      );
    });
  });

  it("displays ErrorBanner when sending a tutor message fails", async () => {
    const mockReq = vi.mocked(api.apiRequest);
    mockReq.mockResolvedValueOnce([
      { id: "s1", student_id: "u1", topic_id: null, title: "Physics", created_at: "2026-01-01T00:00:00Z", messages: [] },
    ]);
    mockReq.mockRejectedValueOnce(new Error("Embedding failed after 6 attempts"));

    renderTutor();
    const input = await screen.findByPlaceholderText(/Ask a question about your course material/i);
    fireEvent.change(input, { target: { value: "What is inertia?" } });
    fireEvent.submit(input.closest("form")!);

    expect(await screen.findByRole("alert")).toHaveTextContent(/Embedding failed after 6 attempts/i);
  });
});
