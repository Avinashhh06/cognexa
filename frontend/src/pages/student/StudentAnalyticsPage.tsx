import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Card, CardContent, CardHeader, CardTitle, EmptyState } from "@/components/ui/primitives";
import type { AdaptiveReport } from "@/types/api";

export function StudentAnalyticsPage() {
  const { user } = useAuth();
  const { data: report } = useQuery({
    queryKey: ["adaptive-report", user?.id],
    queryFn: () => apiRequest<AdaptiveReport>(`/learners/${user!.id}/adaptive-report`),
    enabled: Boolean(user?.id),
    retry: false,
  });

  if (!report) {
    return (
      <EmptyState
        title="No Adaptive Analytics Yet"
        description="Complete learner onboarding on your dashboard to initialize engagement and progress analytics."
      />
    );
  }

  const chartData = report.engagement.indicators.map((ind) => ({
    name: ind.name.replace(/_/g, " "),
    percentile: Math.round(ind.percentile),
  }));

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Engagement Percentiles vs. Reference Cohort</CardTitle>
            <Badge tone="blue">{report.engagement.level}</Badge>
          </CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#262b57" />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#98a1cf" }} stroke="#363d73" />
                <YAxis domain={[0, 100]} tick={{ fill: "#98a1cf", fontSize: 11 }} stroke="#363d73" />
                <Tooltip cursor={{ fill: "rgba(139,123,255,.10)" }} contentStyle={{ background: "#11142d", border: "1px solid #363d73", borderRadius: 12, color: "#f3f4ff" }} />
                <Bar dataKey="percentile" fill="#8b7bff" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Topic Mastery (Assessment-Backed Only)</CardTitle>
            <Badge tone="slate">Difficulty: {report.difficulty.level}</Badge>
          </CardHeader>
          <CardContent>
            {report.topic_progress.length === 0 ? (
              <EmptyState title="No topic assessments yet" description="Topic mastery is computed only from graded assessment attempts." />
            ) : (
              <div className="space-y-3">
                {report.topic_progress.map((tp) => (
                  <div key={tp.topic_id} className="rounded-lg border border-slate-200 p-3">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-medium text-slate-800">Topic {tp.topic_id.slice(0, 8)}</span>
                      <Badge tone={tp.status === "established" ? "emerald" : "amber"}>{tp.status}</Badge>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      Attempts: {tp.attempts}
                      {(tp.status === "developing" || tp.status === "established") && tp.mastery_estimate !== null
                        ? ` · Mastery Estimate: ${Math.round(tp.mastery_estimate * 100)}%`
                        : " · Insufficient attempts for mastery estimate"}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Honest Model Caveats & Limitations */}
      <Card>
        <CardHeader>
          <CardTitle>Model Transparency & Limitations</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-xs text-slate-600">
          {report.risk.model_estimate && (
            <p className="rounded-lg bg-amber-50 p-3 text-amber-900">
              <strong>Advisory Band Estimate ({report.risk.model_estimate.most_likely_band}):</strong>{" "}
              {report.risk.model_estimate.caveat}
            </p>
          )}
          <ul className="list-disc space-y-1 pl-5">
            {report.limitations.map((lim, i) => (
              <li key={i}>{lim}</li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}
