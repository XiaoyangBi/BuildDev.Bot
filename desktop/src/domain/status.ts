/**
 * [INPUT]: 依赖界面语言。状态值与颜色不随语言改变。
 * [OUTPUT]: 导出实体状态联合类型、statusLabel、statusTone、budgetStatusLabel 及状态判定函数
 * [POS]: desktop/src/domain 的唯一状态单一事实来源；被 types.ts、Primitives.tsx 及所有业务页面消费
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { ui } from '../appearance'
export type RunStatus = 'pending' | 'running' | 'completed' | 'failed' | 'interrupted' | 'cancelled'
export type TaskStatus = 'pending' | 'active' | 'running' | 'blocked' | 'completed' | 'failed' | 'cancelled'
export type ApprovalStatus = 'pending' | 'approved' | 'denied' | 'cancelled'
export type AutomationStatus = 'active' | 'paused' | 'cancelled' | 'completed'
export type MemoryStatus = 'candidate' | 'active' | 'archived' | 'quarantined' | 'superseded'
export type KnowledgeStatus =
  | 'candidate'
  | 'observing'
  | 'ready'
  | 'approved'
  | 'promoted'
  | 'active'
  | 'quarantined'
  | 'superseded'
export type RuntimeStatus = 'available' | 'unavailable' | 'enabled' | 'disabled' | 'restart_required' | 'starting'
export type BudgetStatus = 'normal' | 'warning' | 'finalizing' | 'exceeded'

export type EntityStatus =
  | RunStatus
  | TaskStatus
  | ApprovalStatus
  | AutomationStatus
  | MemoryStatus
  | KnowledgeStatus
  | RuntimeStatus

export type StatusTone = 'success' | 'info' | 'warning' | 'danger' | 'neutral'

/* -------------------------------------------------------------------------- */
/* 状态语义映射表                                                              */
/* -------------------------------------------------------------------------- */

const STATUS_LABELS: Record<string, string> = {
  stopped: '已停止',
  disconnected: '未连接',
  pending: '待处理',
  starting: '启动中',
  active: '进行中',
  running: '运行中',
  observing: '观察中',
  blocked: '受阻',
  completed: '已完成',
  approved: '已允许',
  promoted: '已安装',
  available: '可用',
  enabled: '已启用',
  failed: '失败',
  denied: '已拒绝',
  cancelled: '已取消',
  unavailable: '不可用',
  quarantined: '已隔离',
  paused: '已暂停',
  interrupted: '已中断',
  restart_required: '需重启',
  candidate: '待审核',
  ready: '待审核',
  disabled: '已停用',
  archived: '已归档',
  superseded: '已替代',
}

const STATUS_TONES: Record<string, StatusTone> = {
  completed: 'success',
  approved: 'success',
  promoted: 'success',
  active: 'success',
  available: 'success',
  enabled: 'success',
  running: 'info',
  pending: 'info',
  starting: 'info',
  observing: 'info',
  candidate: 'warning',
  ready: 'warning',
  paused: 'warning',
  interrupted: 'warning',
  blocked: 'warning',
  restart_required: 'warning',
  failed: 'danger',
  denied: 'danger',
  cancelled: 'danger',
  unavailable: 'danger',
  quarantined: 'danger',
  disabled: 'neutral',
  archived: 'neutral',
  superseded: 'neutral',
}

const BUDGET_LABELS: Record<string, string> = {
  normal: '正常',
  warning: '接近上限',
  finalizing: '收尾中',
  exceeded: '已超限',
}

export function statusLabel(value: string | null | undefined): string {
  if (!value) return ui('未知', 'Unknown')
  return ui(STATUS_LABELS[value] ?? value, value.replaceAll('_', ' '))
}

export function statusTone(value: string | null | undefined): StatusTone {
  if (!value) return 'neutral'
  return STATUS_TONES[value] ?? 'neutral'
}

export function budgetStatusLabel(value: string | null | undefined): string {
  if (!value) return ui('未知', 'Unknown')
  return ui(BUDGET_LABELS[value] ?? value, value)
}

/* -------------------------------------------------------------------------- */
/* 状态分组判定（消除散落的字符串数组）                                        */
/* -------------------------------------------------------------------------- */

export function isRunActive(status: string | null | undefined): boolean {
  return status === 'pending' || status === 'running'
}

export function isRunRecoverable(status: string | null | undefined): boolean {
  return status === 'failed' || status === 'interrupted' || status === 'cancelled'
}

export function isTaskActive(status: string | null | undefined): boolean {
  return status === 'active' || status === 'blocked' || status === 'pending'
}

export function isTaskStepInProgress(status: string | null | undefined): boolean {
  return status === 'active' || status === 'running' || status === 'blocked'
}

export function isKnowledgeReviewable(status: string | null | undefined): boolean {
  return status === 'candidate' || status === 'ready'
}

export function isKnowledgeQuarantinable(status: string | null | undefined): boolean {
  return (
    status === 'candidate' ||
    status === 'observing' ||
    status === 'ready' ||
    status === 'active' ||
    status === 'approved' ||
    status === 'promoted'
  )
}
