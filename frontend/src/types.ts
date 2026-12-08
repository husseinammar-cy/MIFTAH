export type Role = "employee" | "approver" | "admin" | "auditor";
export interface Department { id: number; name: string; description: string }
export interface User { id: number; username: string; full_name: string; role: Role; linux_username: string | null; active: boolean; department: Department | null }
export interface Me { user: User; permissions: string[] }
export interface Host { id: number; name: string; tags: string[]; online: boolean; last_seen: string | null; agent_version: string | null; reported_grants: string[] }
export interface Template { id: number; key: string; title: string; description: string; run_as: string; commands: string[][]; risk: "low" | "medium" | "high"; max_minutes: number; active: boolean; departments: Department[] }
export interface Policy { id: number; name: string; template_id: number; requester_role: string; host_tag: string; max_minutes: number; approver_role: string; active: boolean }
export interface Req { id: number; requester: string; department: string | null; host: string; host_id: number; template: string; template_title: string; risk: string; commands: string[][]; justification: string; duration_minutes: number; status: string; created_at: string; expires_at: string; decided_by: string | null; decision_note: string }
export interface Grant { id: string; request_id: number; host: string; user: string; linux_username: string; template: string; template_title: string; risk: string; commands: string[][]; approver: string; status: string; issued_at: string; expires_at: string; applied_at: string | null; ended_at: string | null; revoke_reason: string | null; remaining_seconds: number }
export interface AuditEv { id: number; ts: number; type: string; severity: "info" | "warning" | "critical"; actor: string; host: string; target: string; details: Record<string, unknown>; hash: string; prev_hash: string }
export interface Drift { id: number; host: string; kind: string; file: string; detail: string; severity: string; remediated: boolean; status: string; count: number; first_seen: string; last_seen: string }
export interface Chain { ok: boolean; count: number; broken_at: number | null; head: string }
export interface Overview { hosts: Host[]; live_grants: Grant[]; open_drift: number; pending_requests: number; recent_events: AuditEv[]; chain: Chain | null }
export interface TimelineEv { ts: number; type: string; actor: string; host: string; details: Record<string, unknown> }
export interface Stats { requests_by_status: Record<string, number>; requests_by_department: Record<string, number>; top_templates: { key: string; title: string; count: number }[]; approval_rate: number | null; avg_approval_seconds: number | null; grants_per_day: { date: string; count: number }[]; open_drift: number }
