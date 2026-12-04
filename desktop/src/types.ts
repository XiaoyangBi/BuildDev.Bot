/**
 * [INPUT]: 依赖 ./domain/status 的各业务实体状态联合类型
 * [OUTPUT]: 导出与 Host JSON-RPC 协议对齐的 TypeScript 数据模型接口
 * [POS]: desktop/src 的前端契约层；字段名与后端 snake_case 保持一致
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import type {
  ApprovalStatus,
  AutomationStatus,
  BudgetStatus,
  MemoryStatus,
  RunStatus,
  TaskStatus,
} from './domain/status'

export type PermissionScope = 'once' | 'run' | 'conversation' | 'global'

export interface Conversation {
  progress?: {run_status:RunStatus|null; approval_tool:string|null; needs_reply:number; needs_plan:number; running_tool:string|null; delivery:string|null}
  is_main?: boolean
  id: string
  title: string
  created_at: string
  updated_at: string
  message_count: number
}

export interface Message {
  public_profiles?: string[]
  revision?: number
  withdrawn?: boolean
  files?: {id:string;name:string;size:number;path?:string}[]
  reaction?:string
  receipt?:string|null
  id?: number
  run_id?: string | null
  display_message?: string | null
  message_context?: {kind: string; version: number; data?: {session_id?:string;card?:string;feedback?:string;expired?:boolean}} | null
  role: 'system' | 'user' | 'assistant' | 'tool'
  content: string | null
  name?: string | null
  reasoning?: string | null
  tool_call_id?: string | null
  tool_calls?: Array<{ id: string; name: string; arguments: Record<string, unknown> }>
}

export interface Run {
  id: string
  conversation_id: string | null
  status: RunStatus
  user_message: string
  created_at: string
  updated_at: string
  error: string | null
  stop_reason?: string | null
  mode: 'normal' | 'plan'
  source?: string | null
  source_id?: string | null
  recovered_from_run_id?: string | null
}

export interface RunQuestion {
  mode?:'normal'|'plan'
  chat_title?:string
  id: string
  run_id: string
  conversation_id: string
  question: string
}
export interface Approval {
  id: string
  run_id: string | null
  conversation_id?: string | null
  tool_name: string
  arguments: Record<string, unknown>
  reason: string
  status: ApprovalStatus
  created_at: string
  resolved_at?: string | null
  resolution_scope?: PermissionScope
  ui_scope?: string
  available_scopes?: PermissionScope[]
  needs_tikhub_key?: boolean
}

export interface Automation {
  id: string
  title: string
  prompt: string
  status: AutomationStatus
  schedule: {
    kind: string
    run_at: string | null
    interval_seconds: number | null
    cron_expr: string | null
    timezone: string
  }
  next_run_at: string | null
  last_run_at: string | null
  last_run_id?: string | null
}

export interface Artifact {
  project_key?: string
  version?: number
  id: string
  kind: 'file' | 'url'
  title: string
  description: string | null
  filename: string | null
  mime_type: string | null
  size_bytes: number
  created_at: string
  source_url?: string | null
  run_id?: string | null
  conversation_id?: string | null
}

export interface TaskStep {
  id: string
  title: string
  description?: string
  status: TaskStatus
}

export interface Task {
  id: string
  title: string
  description: string | null
  goal?: string | null
  status: TaskStatus
  steps: TaskStep[]
  updated_at: string
}

export interface ModelUsage {
  input_tokens: number
  output_tokens: number
  total_tokens: number
  model_calls: number
  cached_input_tokens: number | null
  uncached_input_tokens: number | null
  cache_read_input_tokens: number | null
  cache_write_input_tokens: number | null
}

export interface RunBudgetSummary {
  run_budget_status: BudgetStatus
  run_budget_reason: string | null
  run_budget_chargeable_tokens: number
  run_budget_model_calls: number
  run_budget_warning_tokens: number
  run_budget_finalization_tokens: number
  run_budget_hard_tokens: number
  run_budget_warning_model_calls: number
  run_budget_finalization_model_calls: number
  run_budget_hard_model_calls: number
}

export interface RunUsageSummary {
  main_agent: ModelUsage
  context_summary: ModelUsage
  memory_reflection: ModelUsage
  memory_maintenance?: ModelUsage
  skill_learning: ModelUsage
  provider_total: ModelUsage
  budget: RunBudgetSummary
}

export interface ContextSnapshot {
  estimated_tokens: number
  original_estimated_tokens: number
  prepared_input_tokens: number
  context_window: number | null
  max_input_tokens: number | null
  working_input_budget: number | null
  tool_result_budget_tokens: number | null
  tool_schema_tokens_estimated: number
  tool_result_tokens_before: number
  tool_result_tokens_after: number
  breakdown: { system: number; messages: number; tool_results: number; tool_schemas: number }
  compacted: boolean
  compaction_stage: string
  summary_validated: boolean
  summary_updated: boolean
  dropped_messages: number
  context_sources?: Record<string,'included'|'empty'|'absent'|'legacy_combined'|'recall_only'> | null
  core_memory_included?: boolean | null
  wiki_recall?: WikiRecallReport | null
  memory_recall?: MemoryRecallReport | null
}

export interface WikiRecallReport {
  reviewed_active_count: number
  matched_count: number
  selected: Array<{
    id: string
    title: string
    version: number
    source_type: string
    source_ref: string
    matched_by: Array<'current_question' | 'recent_chat' | 'tool_trace'>
  }>
}

export interface MemoryRecallEntry {
  memory_id: string
  title: string
  summary: string
  rank: number
  score: number
  matched_by: string[]
  selection_reason: string
  source_ref: string | null
  source_type: string | null
  updated_at: string | null
  freshness: 'fresh' | 'aging' | 'old' | 'unknown'
  age_days: number | null
}

export interface MemoryRecallReport {
  selected: MemoryRecallEntry[]
  matched_count: number
  reviewed_active_count: number
  unmatched_count: number
  fts_match_count: number
  vector_match_count: number
  excluded_by_rank_count: number
  excluded_by_budget_count: number
  budget_chars: number
  retrieval_error?: string
}

export interface ProactiveObservation {
  id: string
  goal_id: string
  key: string
  value: number
  source: string
  observed_at: string
  valid_until: string
}

export interface ProactiveDecision {
  id: string
  goal_id: string
  goal_title: string
  observation_id: string
  action: 'notify' | 'silence'
  action_type: 'reminder' | 'none'
  requires_approval: boolean
  outcome?: 'wait' | 'act' | 'silence'
  next_check_at?: string | null
  intervention?: 'none' | 'notify' | 'suggest' | 'ask' | 'create_task'
  trigger?: {kind: string; parent_decision_id?: string | null; due_at?: string | null}
  memory?: {title: string; summary: string; revision: number} | null
  policy?: Pick<ProactiveGoal, 'rule' | 'quiet_hours' | 'timezone' | 'cooldown_minutes' | 'max_per_day'> & {grace_minutes?: number}
  task_id?: string
  conversation_id?: string
  reason: string
  message: string
  detail: string
  observation: ProactiveObservation
  created_at: string
}

export interface ProactiveGoal {
  id: string
  title: string
  observation_key: string
  rule: { operator: 'lt' | 'lte' | 'gt' | 'gte' | 'eq'; target: number; unit: string }
  timezone: string
  quiet_hours: { start: string; end: string }
  cooldown_minutes: number
  max_per_day: number
  notification_mode: 'read_only_reminder' | 'ask' | 'create_task'
  pending_check?: {due_at: string}
  status: 'active' | 'paused' | 'stopped'
  watch?:{url:string;field:string;condition:string;target:string}
  poll_error?:string
  poll_at?:number
  conversation_id?:string
  created_at: string
  updated_at: string
  latest_observation?: ProactiveObservation | null
  latest_decision?: ProactiveDecision | null
}

export interface TraceEvent {
  event_id: string
  run_id: string
  type: string
  event_time: string
  sequence: number
  step?: number | null
  provider?: string
  model?: string
  role?: string
  usage?: Partial<ModelUsage> | null
  context?: ContextSnapshot
  tool_call?: { id?: string; name: string; arguments?: Record<string, unknown> } | null
  tool_result?: {
    tool_call_id?: string
    tool_name?: string
    success?: boolean
    output?: string
    error?: string
    duration_ms?: number
  } | null
  message?: { role?: string; content?: string | null; tool_calls?: unknown[] } | null
  error?: { type?: string; message?: string } | string | null
  [key: string]: unknown
}

export interface RunTracePayload {
  trace: {
    run_id: string
    conversation_id: string | null
    status: RunStatus
    started_at: string
    completed_at: string | null
    provider: string
    model: string
    steps: number
    stop_reason: string | null
    input_tokens: number
    output_tokens: number
    total_tokens: number
    event_count: number
  }
  events: TraceEvent[]
  usage_summary: RunUsageSummary
}

export interface MemoryItem {
  id: string
  title: string
  summary: string
  content?: string
  status: MemoryStatus
  access_count: number
  revision: number
  created_at: string
  updated_at: string
  source_ref?: string
  applicability?: string
  risk_flags?: Record<string, boolean>
  quarantine_reason?: string
}
