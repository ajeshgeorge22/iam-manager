export type Json = string | number | boolean | null | Json[] | { [key: string]: Json };
export type Me = { id: string; username: string; name: string; roles: string[]; organization: string; llm_mode: "scripted" | "live"; lab: boolean };

export type RequestSummary = {
  id: string; reference: string; title: string; status: string; stage: number; stage_label: string; requester: string; requester_id: string; high_risks: number; agents: string[];
  llm_mode: string; cost_usd: number; tokens: number; created_at: string; updated_at: string; completed_at: string | null; error: string | null;
};
export type TraceLink = { source_kind: string; source_id: string; relation: string; target_kind: string; target_id: string };
export type RequestDetail = RequestSummary & {
  text: string; domains: { domain: string; reason: string }[]; constraints: string[]; removed_data: string[]; questions: string[]; clarifications: { question: string; answer: string }[];
  requirements: { key: string; text: string; kind: string }[]; trace_links: TraceLink[]; is_requester: boolean;
};

export type Execution = {
  id: string; agent: string; task: string; reason: string; attempt: number; status: string; model: string; prompt_version: string; input_tokens: number; output_tokens: number; cost_usd: number;
  duration_ms: number | null; output_summary: string | null; trace_id: string | null; error: string | null; created_at: string; finished_at: string | null;
};
export type ToolCall = { id: string; execution_id: string | null; agent: string; tool: string; allowed: boolean; reasons: string[]; status: string; summary: string; duration_ms: number; created_at: string };
export type Evidence = { kind: "source" | "assumption"; source_id: string; section: string; note: string };
export type Finding = { execution_id: string; agent: string; key: string; statement: string; rationale: string; confidence: string; evidence: Evidence[]; requirement_keys: string[] };
export type AgentsView = { executions: Execution[]; tool_calls: ToolCall[]; findings: Finding[] };

export type VersionInfo = { version_id: string; artifact_id: string; name: string; kind: string; version: number; sha256: string; created_by: string; created_by_kind: string; created_at: string };
export type Check = { name: string; status: string; detail: string };
export type Approval = {
  id: string; purpose: "design" | "promotion"; status: string; checks: Check[]; expires_at: string; created_at: string; request_id: string; reference: string; title: string; requester: string; requester_id: string;
  version: VersionInfo; record: { decision: string; approver: string; comments: string; at: string; valid_until: string | null } | null;
};
export type Design = Record<string, Json>;
export type DesignView = { complete: boolean; version: VersionInfo | null; designs: Record<string, Design>; resolved_decisions: { key: string; value: string; reason: string }[] };
export type TestRun = { id: string; suite: string; status: string; passed: number; failed: number; details: { name: string; passed: boolean }[]; sha256: string; created_at: string };

export type Dashboard = {
  counts: Record<"running" | "needs_input" | "pending_approvals" | "completed" | "total" | "high_risks" | "critical_risks" | "registered_agents" | "tool_calls_24h" | "denied_24h" | "tests_passed" | "tests_failed", number>;
  statuses: Record<string, number>; severities: Record<string, number>;
  attention: { kind: string; title: string; reference: string; request_id: string | null; since: string; detail: string }[];
  agents: { name: string; title: string; runs: number; average_ms: number; failed: number; tokens: number; cost_usd: number; last_run: string | null; running: boolean; tool_calls: number; denied_calls: number }[];
  edges: { agent: string; target: string; allowed: boolean; count: number }[];
  daily: { day: string; requests: number; allowed: number; denied: number }[];
};
export type Integration = { name: string; key: string; use: string; status: "Live" | "Simulated" | "Offline" };
export type Evaluation = { id: string; suite: string; run_id: string; name: string; status: string; integration: string; detail: string; evidence: Record<string, Json>; duration_ms: number; created_at: string };
