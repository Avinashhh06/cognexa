import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Send } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, EmptyState, ErrorBanner, Input } from "@/components/ui/primitives";
import type { TutorMessage, TutorSession } from "@/types/api";

export function StudentTutorPage() {
  const qc = useQueryClient();
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [sessionTitle, setSessionTitle] = useState("");
  const [question, setQuestion] = useState("");

  const { data: sessions = [] } = useQuery({
    queryKey: ["tutor-sessions"],
    queryFn: () => apiRequest<TutorSession[]>("/ai/tutor/sessions"),
  });

  const createSessionMut = useMutation({
    mutationFn: (title?: string) => {
      const cleaned = (title ?? sessionTitle).trim() || "Study Session";
      return apiRequest<TutorSession>("/ai/tutor/sessions", {
        method: "POST",
        body: JSON.stringify({ title: cleaned }),
      });
    },
    onSuccess: (s) => {
      setActiveSessionId(s.id);
      setSessionTitle("");
      void qc.invalidateQueries({ queryKey: ["tutor-sessions"] });
    },
  });

  const sendMut = useMutation({
    mutationFn: ({ sessionId, q }: { sessionId: string; q: string }) =>
      apiRequest<TutorMessage>(`/ai/tutor/sessions/${sessionId}/messages`, {
        method: "POST",
        body: JSON.stringify({ question: q }),
      }),
    onSuccess: () => {
      setQuestion("");
      void qc.invalidateQueries({ queryKey: ["tutor-sessions"] });
    },
  });

  const current = sessions.find((s) => s.id === activeSessionId) || sessions[0];

  const handleSend = (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim() || !current) return;
    if (!activeSessionId) setActiveSessionId(current.id);
    sendMut.mutate({ sessionId: current.id, q: question.trim() });
  };

  return (
    <div className="grid gap-6 lg:grid-cols-4">
      <Card className="lg:col-span-1">
        <CardHeader>
          <CardTitle>Sessions</CardTitle>
          <Button size="sm" disabled={createSessionMut.isPending} onClick={() => createSessionMut.mutate(sessionTitle)}>
            {createSessionMut.isPending ? "Creating..." : "New"}
          </Button>
        </CardHeader>
        <CardContent className="space-y-2">
          <Input
            aria-label="Session title"
            placeholder="Session title (optional)"
            value={sessionTitle}
            maxLength={250}
            onChange={(e) => setSessionTitle(e.target.value)}
          />
          {createSessionMut.isError && (
            <ErrorBanner message={(createSessionMut.error as Error)?.message || "Failed to create study session."} />
          )}
          {sessions.length === 0 ? (
            <p className="text-xs text-slate-500">Enter an optional title and click New to start a grounded tutoring session.</p>
          ) : (
            sessions.map((s) => (
              <button
                key={s.id}
                onClick={() => setActiveSessionId(s.id)}
                className={`w-full rounded-lg border px-3 py-2 text-left text-sm ${
                  current?.id === s.id ? "border-brand-500 bg-brand-50 font-medium" : "border-slate-200 hover:bg-slate-50"
                }`}
              >
                {s.title || "Study Session"}
              </button>
            ))
          )}
        </CardContent>
      </Card>

      <Card className="lg:col-span-3 flex flex-col">
        <CardHeader>
          <CardTitle>Evidence-Grounded AI Tutor</CardTitle>
          <Badge tone="blue">RAG + Citation Verified</Badge>
        </CardHeader>
        <CardContent className="flex flex-1 flex-col justify-between space-y-4">
          {!current ? (
            <EmptyState
              title="Start a Tutor Session"
              description="Ask questions about your uploaded course materials. Answers include verifiable citations and refuse unsupported claims."
              action={
                <div className="flex flex-col items-center gap-2 sm:flex-row">
                  <Input
                    aria-label="New session title"
                    placeholder="Session title (optional)"
                    value={sessionTitle}
                    maxLength={250}
                    onChange={(e) => setSessionTitle(e.target.value)}
                  />
                  <Button disabled={createSessionMut.isPending} onClick={() => createSessionMut.mutate(sessionTitle)}>
                    {createSessionMut.isPending ? "Starting..." : "Start Session"}
                  </Button>
                </div>
              }
            />
          ) : (
            <>
              <div className="max-h-[420px] space-y-3 overflow-y-auto pr-1">
                {current.messages.map((m) => (
                  <div
                    key={m.id}
                    className={`rounded-xl p-3.5 text-sm ${
                      m.role === "user" ? "ml-10 bg-brand-600 text-white" : "mr-10 border border-slate-200 bg-slate-50 text-slate-900"
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{m.content}</p>
                    {m.citations && m.citations.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-slate-200 pt-2">
                        {m.citations.map((c, i) => (
                          <Badge key={c.chunk_id} tone="blue">
                            [{i + 1}] {c.source_name}{c.page_number ? ` p.${c.page_number}` : ""}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              {sendMut.isError && (
                <ErrorBanner message={(sendMut.error as Error)?.message || "Failed to send message to AI Tutor."} />
              )}

              <form onSubmit={handleSend} className="flex gap-2">
                <Input
                  placeholder="Ask a question about your course material..."
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                />
                <Button type="submit" disabled={sendMut.isPending || !question.trim()}>
                  <Send className="h-4 w-4" />
                </Button>
              </form>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
