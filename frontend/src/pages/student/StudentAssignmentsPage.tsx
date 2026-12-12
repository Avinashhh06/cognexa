import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, EmptyState, ErrorBanner, Skeleton } from "@/components/ui/primitives";
import type { Assignment, Evaluation, Submission } from "@/types/api";

export function StudentAssignmentsPage() {
  const qc = useQueryClient();
  const [activeId, setActiveId] = useState<string | null>(null);
  const [selectedOpts, setSelectedOpts] = useState<Record<string, string[]>>({});
  const [textAnswers, setTextAnswers] = useState<Record<string, string>>({});
  const [err, setErr] = useState<string | null>(null);

  const { data: assignments = [], isLoading } = useQuery({
    queryKey: ["assignments"],
    queryFn: () => apiRequest<Assignment[]>("/assignments"),
  });

  const { data: activeAssignment } = useQuery({
    queryKey: ["assignment", activeId],
    queryFn: () => apiRequest<Assignment>(`/assignments/${activeId}`),
    enabled: Boolean(activeId),
  });

  const { data: results = [] } = useQuery({
    queryKey: ["my-results"],
    queryFn: () => apiRequest<Evaluation[]>("/learners/me/results"),
  });

  const submitMut = useMutation({
    mutationFn: async (assignment: Assignment) => {
      const answers = assignment.questions.map((q) => {
        if (q.question_type === "short_answer" || q.question_type === "essay") {
          return { question_id: q.id, answer_text: textAnswers[q.id] || "" };
        }
        return { question_id: q.id, selected_option_ids: selectedOpts[q.id] || [] };
      });
      const sub = await apiRequest<Submission>(`/assignments/${assignment.id}/submit`, {
        method: "POST",
        body: JSON.stringify({ answers }),
      });
      // Trigger evaluation immediately so student receives feedback
      return apiRequest<Evaluation>(`/submissions/${sub.id}/evaluate`, { method: "POST" });
    },
    onSuccess: () => {
      setErr(null);
      setActiveId(null);
      void qc.invalidateQueries({ queryKey: ["my-results"] });
      void qc.invalidateQueries({ queryKey: ["my-mastery"] });
    },
    onError: (e) => setErr(e instanceof Error ? e.message : "Submission failed"),
  });

  const toggleOption = (qid: string, oid: string, multi: boolean) => {
    setSelectedOpts((prev) => {
      const cur = prev[qid] || [];
      if (!multi) return { ...prev, [qid]: [oid] };
      return { ...prev, [qid]: cur.includes(oid) ? cur.filter((x) => x !== oid) : [...cur, oid] };
    });
  };

  return (
    <div className="space-y-6">
      {err && <ErrorBanner message={err} />}

      {activeAssignment ? (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>{activeAssignment.title}</CardTitle>
              {activeAssignment.instructions && <p className="mt-1 text-xs text-slate-500">{activeAssignment.instructions}</p>}
            </div>
            <Button variant="outline" size="sm" onClick={() => setActiveId(null)}>Back to List</Button>
          </CardHeader>
          <CardContent className="space-y-5">
            {activeAssignment.questions.map((q, idx) => (
              <div key={q.id} className="rounded-lg border border-slate-200 p-4">
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-500">Question {idx + 1} ({q.question_type})</span>
                  <Badge tone="blue">{q.points} pts</Badge>
                </div>
                <p className="mb-3 text-sm font-medium text-slate-900">{q.prompt}</p>
                {q.options.length > 0 ? (
                  <div className="space-y-2">
                    {q.options.map((opt) => {
                      const checked = (selectedOpts[q.id] || []).includes(opt.id);
                      return (
                        <label
                          key={opt.id}
                          className={`flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2 text-sm ${
                            checked ? "border-brand-500 bg-brand-50" : "border-slate-200 hover:bg-slate-50"
                          }`}
                        >
                          <input
                            type={q.question_type === "multi_select" ? "checkbox" : "radio"}
                            name={`q-${q.id}`}
                            checked={checked}
                            onChange={() => toggleOption(q.id, opt.id, q.question_type === "multi_select")}
                          />
                          <span>{opt.text}</span>
                        </label>
                      );
                    })}
                  </div>
                ) : (
                  <textarea
                    rows={3}
                    className="w-full rounded-lg border border-slate-300 p-2.5 text-sm focus:border-brand-500 focus:outline-none"
                    placeholder="Write your answer..."
                    value={textAnswers[q.id] || ""}
                    onChange={(e) => setTextAnswers((p) => ({ ...p, [q.id]: e.target.value }))}
                  />
                )}
              </div>
            ))}
            <div className="flex justify-end">
              <Button onClick={() => submitMut.mutate(activeAssignment)} disabled={submitMut.isPending}>
                {submitMut.isPending ? "Submitting & Grading..." : "Submit Assignment"}
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Available Assignments</CardTitle>
            </CardHeader>
            <CardContent>
              {isLoading ? (
                <Skeleton className="h-32 w-full" />
              ) : assignments.length === 0 ? (
                <EmptyState title="No published assignments" description="Published assignments from your classes will appear here." />
              ) : (
                <div className="space-y-3">
                  {assignments.map((a) => (
                    <div key={a.id} className="flex items-center justify-between rounded-lg border border-slate-200 p-3.5">
                      <div>
                        <p className="text-sm font-semibold text-slate-900">{a.title}</p>
                        <p className="text-xs text-slate-500">Difficulty: {a.difficulty}</p>
                      </div>
                      <Button size="sm" onClick={() => setActiveId(a.id)}>Start</Button>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Assessment Results</CardTitle>
            </CardHeader>
            <CardContent>
              {results.length === 0 ? (
                <EmptyState title="No results yet" description="Submit an assignment to view your score and question-level feedback." />
              ) : (
                <div className="space-y-3">
                  {results.map((ev) => (
                    <div key={ev.id} className="rounded-lg border border-slate-200 p-3.5">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-semibold text-slate-900">
                            {ev.assignment_title || "Untitled Assessment"}
                          </p>
                          <p className="mt-0.5 text-xs font-medium text-slate-700">
                            {ev.score} / {ev.max_score} pts
                          </p>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <Badge tone="blue">{ev.submission_status || "evaluated"}</Badge>
                          <Badge tone="emerald">{ev.evaluator}</Badge>
                        </div>
                      </div>
                      <p className="mt-1 text-xs text-slate-500">
                        Submitted: {ev.submitted_at ? new Date(ev.submitted_at).toLocaleString() : "Date unavailable"}
                      </p>
                      {ev.summary && <p className="mt-1 text-xs text-slate-600">{ev.summary}</p>}
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
