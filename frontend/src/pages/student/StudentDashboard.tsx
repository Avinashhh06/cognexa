import React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { BookOpen, CheckCircle2, Sparkles, TrendingUp } from "lucide-react";
import { Link } from "react-router-dom";
import { CountUp } from "@/components/fx/CountUp";
import { Tilt } from "@/components/fx/Tilt";
import { Scene3D } from "@/components/fx/Scene3D";
import { apiRequest } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, EmptyState, Skeleton } from "@/components/ui/primitives";
import type { AdaptiveReport, Assignment, Evaluation, MasteryRecord, StudyPlan } from "@/types/api";

export function StudentDashboard() {
  const { user } = useAuth();
  const qc = useQueryClient();

  const { data: assignments = [], isLoading: loadingAsgn } = useQuery({
    queryKey: ["assignments"],
    queryFn: () => apiRequest<Assignment[]>("/assignments"),
  });
  const { data: results = [] } = useQuery({
    queryKey: ["my-results"],
    queryFn: () => apiRequest<Evaluation[]>("/learners/me/results"),
  });
  const { data: mastery = [] } = useQuery({
    queryKey: ["my-mastery"],
    queryFn: () => apiRequest<MasteryRecord[]>("/learners/me/mastery"),
  });
  const { data: plan } = useQuery({
    queryKey: ["active-study-plan"],
    queryFn: () => apiRequest<StudyPlan | null>("/study-plans/active"),
  });
  const { data: adaptive } = useQuery({
    queryKey: ["adaptive-report", user?.id],
    queryFn: () => apiRequest<AdaptiveReport>(`/learners/${user!.id}/adaptive-report`),
    enabled: Boolean(user?.id),
    retry: false,
  });

  const onboardMut = useMutation({
    mutationFn: () =>
      apiRequest("/ai/onboarding", {
        method: "POST",
        body: JSON.stringify({ grade_level: "HighSchool", weekly_study_minutes: 300, subject_interests: ["Core Foundations"] }),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["adaptive-report"] });
      void qc.invalidateQueries({ queryKey: ["active-study-plan"] });
    },
  });

  const avgScore = results.length
    ? Math.round((results.reduce((acc, r) => acc + (r.max_score > 0 ? r.score / r.max_score : 0), 0) / results.length) * 100)
    : null;

  return (
    <div className="space-y-6">
      {/* Welcome banner */}
      <motion.section
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="glass relative overflow-hidden rounded-3xl px-8 py-8"
      >
        <div className="relative z-10 max-w-xl">
          <h2 className="text-sheen text-3xl font-bold leading-tight">Welcome back, {user?.full_name?.split(" ")[0] ?? "learner"}.</h2>
          <p className="mt-2 text-sm text-slate-500">
            {adaptive ? "Your plan is up to date. Pick up where you left off." : "Set up your learning profile to get a personalised plan."}
          </p>
          <div className="mt-5 flex flex-wrap gap-3">
            <Link to="/student/planner"><Button>Open study planner</Button></Link>
            <Link to="/student/tutor"><Button variant="outline">Ask the AI tutor</Button></Link>
          </div>
        </div>
        <div className="pointer-events-none absolute -right-6 -top-8 hidden opacity-90 md:block">
          <Scene3D size={260} />
        </div>
      </motion.section>

      {/* KPI Row */}
      <motion.div
        initial="hidden"
        animate="show"
        variants={{ hidden: {}, show: { transition: { staggerChildren: 0.08, delayChildren: 0.15 } } }}
        className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
      >
        <motion.div variants={{ hidden: { opacity: 0, y: 14 }, show: { opacity: 1, y: 0 } }}><Tilt><Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-500">Published Assignments</p>
              <p className="mt-1 font-display text-3xl font-bold text-slate-900"><CountUp value={assignments.length} /></p>
            </div>
            <BookOpen className="h-9 w-9 text-brand-500 drop-shadow-[0_0_10px_rgba(139,123,255,.7)]" />
          </CardContent>
        </Card></Tilt></motion.div>
        <motion.div variants={{ hidden: { opacity: 0, y: 14 }, show: { opacity: 1, y: 0 } }}><Tilt><Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-500">Evaluated Submissions</p>
              <p className="mt-1 font-display text-3xl font-bold text-slate-900"><CountUp value={results.length} /></p>
            </div>
            <CheckCircle2 className="h-8 w-8 text-emerald-500" />
          </CardContent>
        </Card></Tilt></motion.div>
        <motion.div variants={{ hidden: { opacity: 0, y: 14 }, show: { opacity: 1, y: 0 } }}><Tilt><Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-500">Average Assessment Score</p>
              <p className="mt-1 font-display text-3xl font-bold text-slate-900">{avgScore !== null ? <CountUp value={avgScore} suffix="%" /> : "—"}</p>
            </div>
            <TrendingUp className="h-8 w-8 text-brand-600" />
          </CardContent>
        </Card></Tilt></motion.div>
        <motion.div variants={{ hidden: { opacity: 0, y: 14 }, show: { opacity: 1, y: 0 } }}><Tilt><Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-500">Topics with Mastery Evidence</p>
              <p className="mt-1 font-display text-3xl font-bold text-slate-900"><CountUp value={mastery.length} /></p>
            </div>
            <Sparkles className="h-8 w-8 text-amber-500" />
          </CardContent>
        </Card></Tilt></motion.div>
      </motion.div>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Adaptive Recommendations */}
        <Card>
          <CardHeader>
            <CardTitle>Adaptive Recommendations</CardTitle>
            {adaptive && <Badge tone={adaptive.risk.level === "high" ? "rose" : adaptive.risk.level === "moderate" ? "amber" : "emerald"}>{adaptive.risk.level} risk</Badge>}
          </CardHeader>
          <CardContent>
            {!adaptive ? (
              <EmptyState
                title="Initialize Your Learning Profile"
                description="Run onboarding to create your initial engagement baseline and personalized study recommendations."
                action={
                  <Button onClick={() => onboardMut.mutate()} disabled={onboardMut.isPending}>
                    {onboardMut.isPending ? "Initializing..." : "Start Learner Onboarding"}
                  </Button>
                }
              />
            ) : (
              <div className="space-y-3">
                {adaptive.recommendations.map((rec) => (
                  <div key={rec.code} className="rounded-xl border border-white/5 bg-white/[0.03] p-3 transition hover:border-brand-500/50 hover:bg-white/[0.06]">
                    <div className="flex items-center justify-between">
                      <p className="text-sm font-semibold text-slate-900">{rec.title}</p>
                      <Badge tone="blue">{rec.priority}</Badge>
                    </div>
                    <p className="mt-1 text-xs text-slate-600">{rec.action}</p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Active Study Plan & Assignments */}
        <Card>
          <CardHeader>
            <CardTitle>Upcoming Study Sessions</CardTitle>
            <Link to="/student/planner" className="text-xs font-medium text-brand-600 hover:underline">
              Open Planner
            </Link>
          </CardHeader>
          <CardContent>
            {loadingAsgn ? (
              <Skeleton className="h-32 w-full" />
            ) : !plan || plan.items.length === 0 ? (
              <EmptyState
                title="No active study plan"
                description="Generate an adaptive weekly study schedule tailored to your pace."
                action={
                  <Link to="/student/planner">
                    <Button variant="outline" size="sm">Create Study Plan</Button>
                  </Link>
                }
              />
            ) : (
              <ul className="space-y-2.5">
                {plan.items.slice(0, 5).map((item) => (
                  <li key={item.id} className="flex items-center justify-between rounded-xl border border-white/5 px-3 py-2 text-sm transition hover:border-brand-500/50 hover:bg-white/[0.04]">
                    <span className="truncate font-medium text-slate-800">{item.title}</span>
                    <Badge tone={item.status === "done" ? "emerald" : "slate"}>{item.status}</Badge>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
