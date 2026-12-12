import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, EmptyState, ErrorBanner, Input, Label } from "@/components/ui/primitives";
import type { Curriculum, StudyPlan, StudyPlanItem } from "@/types/api";

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const;

function extractActivityType(title: string): string | null {
  const m = /\(([^)]+)\)\s*$/.exec(title);
  return m ? m[1] : null;
}

export function StudentPlannerPage() {
  const qc = useQueryClient();
  const [hours, setHours] = useState(5);
  const [preferredDays, setPreferredDays] = useState<string[]>(["Mon", "Wed", "Fri"]);
  const [curriculumId, setCurriculumId] = useState<string>("");

  const { data: plan } = useQuery({
    queryKey: ["active-study-plan"],
    queryFn: () => apiRequest<StudyPlan | null>("/study-plans/active"),
  });

  const { data: curricula = [] } = useQuery({
    queryKey: ["curricula"],
    queryFn: () => apiRequest<Curriculum[]>("/curricula"),
  });

  const generateMut = useMutation({
    mutationFn: () =>
      apiRequest<StudyPlan>("/study-plans/generate", {
        method: "POST",
        body: JSON.stringify({
          available_hours_per_week: hours,
          preferred_days: preferredDays,
          curriculum_id: curriculumId || null,
        }),
      }),
    onSuccess: (created) => {
      qc.setQueryData(["active-study-plan"], created);
      void qc.invalidateQueries({ queryKey: ["active-study-plan"] });
    },
  });

  const statusMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiRequest<StudyPlanItem>(`/study-plans/items/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
    onSuccess: (updated) => {
      qc.setQueryData<StudyPlan | null>(["active-study-plan"], (prev) =>
        prev
          ? {
              ...prev,
              items: prev.items.map((item) =>
                item.id === updated.id ? { ...item, status: updated.status } : item
              ),
            }
          : prev
      );
      void qc.invalidateQueries({ queryKey: ["active-study-plan"] });
    },
  });

  const toggleDay = (day: string) => {
    setPreferredDays((prev) => {
      if (prev.includes(day)) {
        return prev.length > 1 ? prev.filter((d) => d !== day) : prev;
      }
      return WEEKDAYS.filter((d) => prev.includes(d) || d === day);
    });
  };

  const totalPlannedMinutes = (plan?.items ?? []).reduce((sum, item) => sum + (item.estimated_minutes ?? 0), 0);
  const budgetMinutes = Math.round(hours * 60);
  const actionError =
    (generateMut.isError ? (generateMut.error as Error)?.message || "Failed to generate study plan." : null) ||
    (statusMut.isError ? (statusMut.error as Error)?.message || "Failed to update study item." : null);

  return (
    <div className="space-y-6">
      {actionError && <ErrorBanner message={actionError} />}

      <Card>
        <CardHeader>
          <CardTitle>Generate Adaptive Study Plan</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-end gap-4">
            <div className="w-48">
              <Label htmlFor="hours">Weekly Hours Available</Label>
              <Input
                id="hours"
                type="number"
                min={1}
                max={40}
                value={hours}
                onChange={(e) => setHours(Math.max(1, Math.min(40, Number(e.target.value) || 1)))}
              />
            </div>
            {curricula.length > 0 && (
              <div className="min-w-[220px]">
                <Label htmlFor="planner-curriculum">Curriculum (optional)</Label>
                <select
                  id="planner-curriculum"
                  className="h-10 w-full rounded-lg border border-slate-300 bg-black/25 px-3 text-sm text-slate-900 transition hover:border-slate-400 focus:border-brand-500 focus:bg-black/40 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
                  value={curriculumId}
                  onChange={(e) => setCurriculumId(e.target.value)}
                >
                  <option className="bg-[#0e1129] text-slate-900" value="">All accessible curricula</option>
                  {curricula.map((c) => (
                    <option className="bg-[#0e1129] text-slate-900" key={c.id} value={c.id}>{c.title}</option>
                  ))}
                </select>
              </div>
            )}
            <Button onClick={() => generateMut.mutate()} disabled={generateMut.isPending}>
              {generateMut.isPending ? "Generating..." : "Generate Weekly Plan"}
            </Button>
          </div>

          <div>
            <Label>Preferred Study Days</Label>
            <div className="flex flex-wrap gap-2">
              {WEEKDAYS.map((day) => {
                const active = preferredDays.includes(day);
                return (
                  <button
                    key={day}
                    type="button"
                    aria-pressed={active}
                    onClick={() => toggleDay(day)}
                    className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                      active
                        ? "border-brand-500 bg-brand-500/20 text-brand-700"
                        : "border-slate-200 text-slate-600 hover:bg-slate-50"
                    }`}
                  >
                    {day}
                  </button>
                );
              })}
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Active Weekly Schedule</CardTitle>
          {plan && plan.items.length > 0 && (
            <Badge tone="blue">
              Planned: {totalPlannedMinutes} min / Budget: {budgetMinutes} min
            </Badge>
          )}
        </CardHeader>
        <CardContent>
          {!plan || plan.items.length === 0 ? (
            <EmptyState title="No study plan yet" description="Set your weekly hours and preferred days above to generate a personalized plan." />
          ) : (
            <div className="space-y-3">
              {plan.items.map((item) => {
                const activityType = extractActivityType(item.title);
                return (
                  <div key={item.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-3.5">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">{item.title}</p>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                        <span>{item.scheduled_for || "Flexible"} · {item.estimated_minutes ?? 25} min</span>
                        {activityType && <Badge tone="slate">{activityType}</Badge>}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge tone={item.status === "done" ? "emerald" : item.status === "in_progress" ? "blue" : "slate"}>{item.status}</Badge>
                      {item.status !== "done" && (
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={statusMut.isPending && statusMut.variables?.id === item.id}
                          onClick={() => statusMut.mutate({ id: item.id, status: "done" })}
                        >
                          Mark Done
                        </Button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
