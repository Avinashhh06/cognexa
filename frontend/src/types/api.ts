export type RoleName = "student" | "teacher" | "institution_admin" | "platform_admin";

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  roles: RoleName[];
  created_at: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface Subject {
  id: string;
  name: string;
  code: string | null;
  description: string | null;
}

export interface Topic {
  id: string;
  chapter_id?: string;
  title: string;
  description: string | null;
  position?: number;
  estimated_minutes: number | null;
  difficulty: string;
  outcomes?: string[];
}

export interface Chapter {
  id: string;
  title: string;
  summary: string | null;
  position: number;
  topics: Topic[];
}

export interface Curriculum {
  id: string;
  subject_id: string;
  owner_id: string;
  title: string;
  description: string | null;
  status: "draft" | "in_review" | "approved" | "archived";
  current_version_id?: string | null;
  version_number?: number | null;
  chapters?: Chapter[];
  created_at: string;
}

export interface ModuleSummaryResponse {
  module_id: string;
  summary: string | null;
  status: "success" | "insufficient_context" | "failed";
  source: string;
  citations: {
    source_name: string;
    document_id: string;
    chunk_id: string;
    excerpt: string;
    page_number?: number | null;
    slide_number?: number | null;
    sheet_name?: number | null;
    section_heading?: string | null;
  }[];
  reason?: string | null;
}

export interface QuestionOption {
  id: string;
  text: string;
  position: number;
}

export interface AssignmentQuestion {
  id: string;
  question_type: "mcq" | "multi_select" | "true_false" | "short_answer" | "essay";
  prompt: string;
  points: number;
  position: number;
  options: QuestionOption[];
}

export interface Assignment {
  id: string;
  title: string;
  instructions: string | null;
  difficulty: string;
  status: "draft" | "published" | "archived";
  topic_id: string | null;
  curriculum_id: string | null;
  created_at: string;
  questions: AssignmentQuestion[];
}

export interface Submission {
  id: string;
  assignment_id: string;
  student_id: string;
  attempt_number: number;
  status: string;
  submitted_at: string | null;
}

export interface EvaluationFeedback {
  id: string;
  question_id: string | null;
  points_awarded: number;
  is_correct: boolean | null;
  comment: string | null;
}

export interface Evaluation {
  id: string;
  submission_id: string;
  assignment_id?: string | null;
  assignment_title?: string | null;
  submitted_at?: string | null;
  submission_status?: string | null;
  score: number;
  max_score: number;
  evaluator: string;
  summary: string | null;
  created_at: string;
  feedback: EvaluationFeedback[];
}

export interface MasteryRecord {
  id: string;
  topic_id: string;
  mastery: number;
  confidence: number;
  attempts: number;
  last_assessed_at: string | null;
}

export interface DocumentVersion {
  id: string;
  version_number: number;
  filename: string;
  mime_type: string;
  size_bytes: number;
  created_at: string;
}

export interface KnowledgeDocument {
  id: string;
  title: string;
  doc_type: string;
  status: string;
  subject_id: string | null;
  created_at: string;
  versions: DocumentVersion[];
}

export interface Citation {
  source_name: string;
  document_id: string;
  chunk_id: string;
  excerpt: string;
  page_number?: number | null;
  slide_number?: number | null;
  sheet_name?: string | null;
  section_heading?: string | null;
}

export interface TutorMessage {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  created_at: string;
}

export interface TutorSession {
  id: string;
  title: string | null;
  created_at: string;
  messages: TutorMessage[];
}

export interface StudyPlanItem {
  id: string;
  title: string;
  scheduled_for: string | null;
  estimated_minutes: number | null;
  status: "pending" | "in_progress" | "done" | "skipped";
}

export interface StudyPlan {
  id: string;
  is_active: boolean;
  created_at: string;
  items: StudyPlanItem[];
}

export interface AdaptiveReport {
  learner_id: string;
  origin: string;
  engagement: {
    complete: boolean;
    composite_percentile: number | null;
    level: string;
    pattern: string;
    indicators: Array<{ name: string; value: number; percentile: number }>;
  };
  risk: {
    level: string;
    score: number;
    flags: Array<{ code: string; evidence: string }>;
    model_estimate: {
      most_likely_band: string;
      band_probabilities: Record<string, number>;
      caveat: string;
    } | null;
    notes: string[];
  };
  pace: {
    pace: string;
    suggested_sessions_per_week: number | null;
    rationale: string;
  };
  difficulty: {
    level: string;
    scaffolding: string;
    basis: string;
    rationale: string;
  };
  recommendations: Array<{
    code: string;
    title: string;
    action: string;
    rationale: string;
    priority: string;
  }>;
  topic_progress: Array<{
    topic_id: string;
    attempts: number;
    mastery_estimate: number | null;
    status: string;
    trend: string | null;
  }>;
  limitations: string[];
}

export interface NotificationItem {
  id: string;
  kind: string;
  title: string;
  body: string;
  is_read: boolean;
  created_at: string;
}

export interface AgentRun {
  id: string;
  agent_name: string;
  status: string;
  model: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  error: string | null;
  created_at: string;
}

export interface PlatformOverview {
  counts: Record<string, number>;
  rag_status: { ok: boolean; collection?: string; points?: number; error?: string };
  llm_provider: string;
}
