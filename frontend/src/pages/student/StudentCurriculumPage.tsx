import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api";
import { Badge, Card, CardContent, CardHeader, CardTitle, EmptyState, Skeleton } from "@/components/ui/primitives";
import type { Curriculum, Subject, Topic } from "@/types/api";

export function StudentCurriculumPage() {
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const { data: subjects = [] } = useQuery({
    queryKey: ["subjects"],
    queryFn: () => apiRequest<Subject[]>("/subjects"),
  });

  const { data: curricula = [], isLoading } = useQuery({
    queryKey: ["curricula"],
    queryFn: () => apiRequest<Curriculum[]>("/curricula"),
  });

  const { data: topics = [] } = useQuery({
    queryKey: ["curriculum-topics", selectedId],
    queryFn: () => apiRequest<Topic[]>(`/curricula/${selectedId}/topics`),
    enabled: Boolean(selectedId),
  });

  const subjectMap = new Map(subjects.map((s) => [s.id, s.name]));

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <Card className="lg:col-span-1">
        <CardHeader>
          <CardTitle>Approved Curricula</CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <Skeleton className="h-40 w-full" />
          ) : curricula.length === 0 ? (
            <EmptyState title="No curricula available" description="Approved curricula from your teachers will appear here." />
          ) : (
            <div className="space-y-2">
              {curricula.map((c) => (
                <button
                  key={c.id}
                  onClick={() => setSelectedId(c.id)}
                  className={`w-full rounded-lg border p-3 text-left transition-colors ${
                    selectedId === c.id ? "border-brand-500 bg-brand-50/50" : "border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-slate-900">{c.title}</p>
                    <Badge tone={c.status === "approved" ? "emerald" : "slate"}>{c.status}</Badge>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">{subjectMap.get(c.subject_id) || "Subject"}</p>
                </button>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Card className="lg:col-span-2">
        <CardHeader>
          <CardTitle>Topic Explorer</CardTitle>
        </CardHeader>
        <CardContent>
          {!selectedId ? (
            <EmptyState title="Select a curriculum" description="Choose a curriculum on the left to explore its topics and difficulty levels." />
          ) : topics.length === 0 ? (
            <EmptyState title="No topics found" description="This curriculum does not have topics yet." />
          ) : (
            <div className="space-y-3">
              {topics.map((t) => (
                <div key={t.id} className="rounded-lg border border-slate-200 p-4">
                  <div className="flex items-center justify-between">
                    <h4 className="text-sm font-semibold text-slate-900">{t.title}</h4>
                    <div className="flex items-center gap-2">
                      {t.estimated_minutes && <Badge tone="slate">{t.estimated_minutes} min</Badge>}
                      <Badge tone="blue">{t.difficulty}</Badge>
                    </div>
                  </div>
                  {t.description && <p className="mt-1.5 text-xs text-slate-600">{t.description}</p>}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
