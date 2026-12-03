/**
 * [INPUT]: 依赖 ./status 导出的标签、语义色与状态判定函数
 * [OUTPUT]: Vitest 单元测试套件，验证状态域映射与判定边界
 * [POS]: desktop/src/domain 的测试文件，保护状态单一事实来源不回退
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { describe, expect, it } from 'vitest'
import {
  budgetStatusLabel,
  isKnowledgeQuarantinable,
  isKnowledgeReviewable,
  isRunActive,
  isRunRecoverable,
  isTaskActive,
  statusLabel,
  statusTone,
} from './status'

describe('domain/status', () => {
  it('maps core entity statuses to Chinese labels and falls back safely', () => {
    expect(statusLabel('running')).toBe('运行中')
    expect(statusLabel('interrupted')).toBe('已中断')
    expect(statusLabel('archived')).toBe('已归档')
    expect(statusLabel('quarantined')).toBe('已隔离')
    expect(statusLabel('restart_required')).toBe('需重启')
    expect(statusLabel('custom_state')).toBe('custom_state')
    expect(statusLabel(undefined)).toBe('未知')
  })

  it('classifies semantic tones consistently', () => {
    expect(statusTone('completed')).toBe('success')
    expect(statusTone('running')).toBe('info')
    expect(statusTone('interrupted')).toBe('warning')
    expect(statusTone('failed')).toBe('danger')
    expect(statusTone('archived')).toBe('neutral')
  })

  it('evaluates run, task, and knowledge predicates accurately', () => {
    expect(isRunActive('running')).toBe(true)
    expect(isRunActive('pending')).toBe(true)
    expect(isRunActive('completed')).toBe(false)
    expect(isRunRecoverable('interrupted')).toBe(true)
    expect(isRunRecoverable('failed')).toBe(true)
    expect(isRunRecoverable('completed')).toBe(false)
    expect(isTaskActive('blocked')).toBe(true)
    expect(isTaskActive('completed')).toBe(false)
    expect(isKnowledgeReviewable('candidate')).toBe(true)
    expect(isKnowledgeReviewable('ready')).toBe(true)
    expect(isKnowledgeReviewable('active')).toBe(false)
    expect(isKnowledgeQuarantinable('promoted')).toBe(true)
    expect(isKnowledgeQuarantinable('superseded')).toBe(false)
    expect(budgetStatusLabel('finalizing')).toBe('收尾中')
  })
})
