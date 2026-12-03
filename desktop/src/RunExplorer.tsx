/**
 * [INPUT]: 依赖 @tanstack/react-query、./rpc、./runInsights、./domain/status、./components/Primitives
 * [OUTPUT]: 默认导出 RunExplorer 组件（运行列表、用量/预算/上下文/活动/交付物/Trace 详情）
 * [POS]: desktop/src 的运行可观测性工作台；由 App.tsx 挂载，可双向跳转回 ChatPage
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import {
  Archive,
  Download,
  ArrowLeft,
  ChevronRight,
  ExternalLink,
  FileOutput,
  Filter,
  MessageSquare,
  RefreshCw,
  RotateCcw,
  Square,
} from 'lucide-react'
import { WikiRecall } from './components/WikiRecall'
import { emptyRecallReason } from './domain/recall'
import { ArtifactDownload } from './components/ArtifactDownload'
import { Page, StatusBadge, formatBytes, openExternalUrl } from './components/Primitives'
import { budgetStatusLabel, isRunActive, isRunRecoverable, statusLabel } from './domain/status'
import { activityEntries, contextSteps, eventCategory, eventTitle, formatTokens, outflowEntries, traceStep, traceDownload } from './runInsights'
import { rpc } from './rpc'
import { ui, language } from './appearance'
import { useConfirmAction } from './ConfirmDialog'
import type { Artifact, ModelUsage, Run, RunTracePayload, TraceEvent } from './types'
import './runExplorer.css'

type RunFilter = 'all' | 'active' | 'attention'
type TraceFilter = 'all' | 'model' | 'tools' | 'approval' | 'context' | 'memory'

const traceFilters = (): Array<[TraceFilter, string]> => [
  ['all', ui("全部", "All")],
  ['model', ui("模型", "Model")],
  ['tools', ui("工具", "Tools")],
  ['approval', ui("审批", "Approvals")],
  ['context', ui("上下文", "Context")],
  ['memory', ui("后台处理", "Background")],
]

function when(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

function elapsed(start: string | undefined, end: string | null | undefined): string {
  if (!start || !end) return '—'
  const ms = new Date(end).getTime() - new Date(start).getTime()
  if (!Number.isFinite(ms) || ms < 0) return '—'
  return ms < 60_000 ? `${(ms / 1000).toFixed(1)}${ui(" 秒", " s")}` : `${Math.floor(ms / 60_000)}${ui(" 分 ", " min ")}${Math.round((ms % 60_000) / 1000)}${ui(" 秒", " s")}`
}

function EmptyRun({ title, hint }: { title: string; hint: string }) {
  return (
    <div className="run-empty">
      <div className="empty-icon">
        <Archive size={20} />
      </div>
      <strong>{title}</strong>
      <p>{hint}</p>
    </div>
  )
}

function Section({ id, title, hint, children }: { id: string; title: string; hint?: string; children: React.ReactNode }) {
  return (
    <section id={id} className="run-section">
      <div className="run-section-head">
        <div>
          <h3>{title}</h3>
          {hint && <p>{hint}</p>}
        </div>
      </div>
      {children}
    </section>
  )
}

function UsageCell({ label, usage }: { label: string; usage: ModelUsage | undefined }) {
  return (
    <div className="run-usage-cell">
      <span>{label}</span>
      <strong>{usage ? formatTokens(usage.total_tokens) : ui("未提供", "Not reported")}</strong>
      <small>
        {usage
          ? `${usage.model_calls}${ui(" 次调用 · 输入 ", " calls · input ")}${formatTokens(usage.input_tokens)}${ui(" · 输出 ", " · output ")}${formatTokens(usage.output_tokens)}`
          : ui("等待运行记录", "Waiting for trace")}
      </small>
    </div>
  )
}

function UsagePanel({ data }: { data: RunTracePayload }) {
  const summary = data.usage_summary
  if (!summary?.main_agent) return <p className="run-muted">{ui("当前 Host 尚未提供分类用量。", "Usage breakdown unavailable.")}</p>
  const main = summary.main_agent
  const auxiliary = [summary.context_summary, summary.memory_reflection, summary.memory_maintenance, summary.skill_learning]
  const auxiliaryCalls = auxiliary.reduce((count, usage) => count + (usage?.model_calls || 0), 0)

  return (
    <>
      <div className="run-usage-main">
        <div className="run-usage-hero">
          <span>{ui("主 Agent 总用量", "Main agent usage")}</span>
          <strong>
            {formatTokens(main.total_tokens)} <small>tokens</small>
          </strong>
          <em>{main.model_calls} {ui("次模型调用", "model calls")}</em>
        </div>
        <dl>
          <div>
            <dt>{ui("输入", "Input")}</dt>
            <dd>{formatTokens(main.input_tokens)}</dd>
          </div>
          <div>
            <dt>{ui("缓存输入", "Cached input")}</dt>
            <dd>{formatTokens(main.cached_input_tokens)}</dd>
          </div>
          <div>
            <dt>{ui("未缓存输入", "Uncached input")}</dt>
            <dd>{formatTokens(main.uncached_input_tokens)}</dd>
          </div>
          <div>
            <dt>{ui("输出", "Output")}</dt>
            <dd>{formatTokens(main.output_tokens)}</dd>
          </div>
          <div>
            <dt>{ui("缓存读取", "Cache read")}</dt>
            <dd>{formatTokens(main.cache_read_input_tokens)}</dd>
          </div>
          <div>
            <dt>{ui("缓存写入", "Cache write")}</dt>
            <dd>{formatTokens(main.cache_write_input_tokens)}</dd>
          </div>
        </dl>
      </div>
      {main.cached_input_tokens === null && (
        <p className="run-footnote">{ui("提供商未返回缓存明细；“未提供”不代表 0。", "Missing cache statistics do not imply zero usage.")}</p>
      )}
      <div className="run-usage-grid">
        <UsageCell label={ui("上下文摘要", "Context summary")} usage={summary.context_summary} />
        <UsageCell label={ui("记忆反思", "Memory reflection")} usage={summary.memory_reflection} />
        <UsageCell label={ui("记忆维护", "Memory maintenance")} usage={summary.memory_maintenance} />
        <UsageCell label={ui("技能学习", "Skill learning")} usage={summary.skill_learning} />
      </div>
      <div className="run-total">
        <span>
          {ui("提供商总用量", "Provider total")} <small>{ui("主 Agent + 辅助模型", "Main and background models")}</small>
        </span>
        <strong>{formatTokens(summary.provider_total?.total_tokens)} tokens</strong>
      </div>
      {auxiliaryCalls === 0 && (
        <p className="run-footnote">{ui("本次运行没有记录辅助模型调用。旧运行在升级前产生的辅助用量无法补算。", "No background calls recorded. Usage from older runs cannot be reconstructed.")}</p>
      )}
    </>
  )
}

function BudgetPanel({ data }: { data: RunTracePayload }) {
  const budget = data.usage_summary?.budget
  if (!budget) return <p className="run-muted">{ui("暂无运行预算数据。", "No budget data available.")}</p>
  const used = budget.run_budget_chargeable_tokens
  const hard = Math.max(1, budget.run_budget_hard_tokens)
  const reason =
    budget.run_budget_reason === 'model_calls'
      ? ui("模型调用次数", "Model calls")
      : budget.run_budget_reason === 'tokens'
        ? ui("Token 用量", "Token usage")
        : null

  return (
    <>
      <div className="run-budget-heading">
        <span className={`run-budget-state ${budget.run_budget_status}`}>
          {budgetStatusLabel(budget.run_budget_status)}
        </span>
        <strong>
          {formatTokens(used)} / {formatTokens(hard)} tokens
        </strong>
      </div>
      <progress className="run-budget-progress" max={hard} value={Math.min(used, hard)} aria-label={ui("运行 Token 预算占用", "Run token usage")} />
      <dl className="run-budget-thresholds">
        <div>
          <dt>{ui("提醒阈值", "Warning threshold")}</dt>
          <dd>
            {formatTokens(budget.run_budget_warning_tokens)} tokens · {budget.run_budget_warning_model_calls} {ui("次调用", "calls")}
          </dd>
        </div>
        <div>
          <dt>{ui("收尾阈值", "Finalization threshold")}</dt>
          <dd>
            {formatTokens(budget.run_budget_finalization_tokens)} tokens · {budget.run_budget_finalization_model_calls} {ui("次调用", "calls")}
          </dd>
        </div>
        <div>
          <dt>{ui("硬上限", "Hard limit")}</dt>
          <dd>
            {formatTokens(budget.run_budget_hard_tokens)} tokens · {budget.run_budget_hard_model_calls} {ui("次调用", "calls")}
          </dd>
        </div>
      </dl>
      <p className="run-footnote">
        {ui("本次已调用", "Used")} {budget.run_budget_model_calls} {ui("次模型", "model calls")}{reason ? `${ui("；阈值由", " · threshold: ")}${reason}${ui("触发。", ".")}` : ui("；尚未触发阈值。", ". No threshold reached.")}
      </p>
    </>
  )
}

function ContextPanel({ events }: { events: TraceEvent[] }) {
  const steps = useMemo(() => contextSteps(events), [events])
  const [selected, setSelected] = useState<number | null>(null)
  useEffect(() => {
    if (steps.length && !steps.some(item => item.step === selected)) setSelected(steps.at(-1)!.step)
  }, [steps, selected])
  const current = steps.find(item => item.step === selected) || steps.at(-1)
  if (!current) return <p className="run-muted">{ui("模型开始请求后，会显示各步骤的上下文构成。", "Context appears after the first model request.")}</p>
  const context = current.context
  const rows: Array<[string, number]> = [
    [ui("系统指令", "System"), context.breakdown.system],
    [ui("会话消息", "Messages"), context.breakdown.messages],
    [ui("工具结果", "Tool results"), context.breakdown.tool_results],
    [ui("工具定义", "Tool schemas"), context.breakdown.tool_schemas],
  ]
  const total = Math.max(1, context.prepared_input_tokens)
  const maxTotal = Math.max(...steps.map(s => s.context.prepared_input_tokens), 1)
  const recall = context.memory_recall

  return (
    <>
      {/* 跨步骤上下文时间线：每步一根堆叠柱，点击切换，hover 显示详情 */}
      <div className="run-context-timeline" aria-label={ui("上下文跨步骤时间线", "Context timeline")}>
        {steps.map(item => {
          const c = item.context
          const stepTotal = Math.max(1, c.prepared_input_tokens)
          const heightPct = (c.prepared_input_tokens / maxTotal) * 100
          const isActive = item.step === current.step
          return (
            <button
              key={item.step}
              className={`run-context-timeline-col${isActive ? ' active' : ''}`}
              onClick={() => setSelected(item.step)}
              title={`${ui("步骤 ", "Step ")}${item.step} · ${formatTokens(c.prepared_input_tokens)} tokens`}
            >
              <div className="run-context-timeline-bar" style={{ height: `${heightPct}%` }}>
                {(['system', 'messages', 'tool_results', 'tool_schemas'] as const).map(seg => {
                  const val = c.breakdown[seg]
                  const pct = (val / stepTotal) * 100
                  if (pct < 0.5) return null
                  return <div key={seg} className={`run-context-seg run-context-seg-${seg}`} style={{ height: `${pct}%` }} />
                })}
              </div>
              <span className="run-context-timeline-label">#{item.step}</span>
              {c.compacted && <em className="run-context-timeline-compact">{ui("压缩", "Compacted")}</em>}
            </button>
          )
        })}
      </div>
      <div className="run-context-legend">
        <span><i className="run-context-seg run-context-seg-system" /> {ui("系统指令", "System")}</span>
        <span><i className="run-context-seg run-context-seg-messages" /> {ui("会话消息", "Messages")}</span>
        <span><i className="run-context-seg run-context-seg-tool_results" /> {ui("工具结果", "Tool results")}</span>
        <span><i className="run-context-seg run-context-seg-tool_schemas" /> {ui("工具定义", "Tool schemas")}</span>
      </div>

      <div className="run-context-stats">
        <div>
          <span>{ui("压缩前", "Before compaction")}</span>
          <strong>{formatTokens(context.original_estimated_tokens)}</strong>
        </div>
        <div>
          <span>{ui("模型输入", "Model input")}</span>
          <strong>{formatTokens(context.prepared_input_tokens)}</strong>
        </div>
        <div>
          <span>{ui("输入上限", "Input limit")}</span>
          <strong>{formatTokens(context.max_input_tokens)}</strong>
        </div>
        <div>
          <span>{ui("上下文窗口", "Context window")}</span>
          <strong>{formatTokens(context.context_window)}</strong>
        </div>
      </div>
      <div className="run-context-bars">
        {rows.map(([label, value]) => (
          <div key={label} className="run-context-bar">
            <span>{label}</span>
            <progress max={total} value={Math.min(value, total)} aria-label={`${label}${ui("占用", " usage")}`} />
            <strong>{formatTokens(value)}</strong>
            <small>{Math.round((value / total) * 100)}%</small>
          </div>
        ))}
      </div>
      <div className="run-context-note">
        <strong>{context.compacted ? ui("已压缩上下文", "Compacted") : ui("未触发历史压缩", "Not compacted")}</strong>
        <span>
          {context.compacted
            ? `${ui("阶段 ", "Stage ")}${context.compaction_stage}${ui(" · 移除 ", " · dropped ")}${context.dropped_messages}${ui(" 条消息", " messages")}${context.summary_updated ? ui("· 摘要已更新", "· summary updated") : ''}`
            : ui("当前步骤直接使用已准备的消息。", "This step uses the prepared messages.")}
        </span>
        <span>
          {ui("工具结果：", "Tool results:")}{formatTokens(context.tool_result_tokens_before)} → {formatTokens(context.tool_result_tokens_after)} tokens
        </span>
      </div>

      {/* 记忆召回并入上下文面板 */}
      {recall && (
        <div className="run-memory-recall">
          <div className="run-memory-recall-head">
            <strong>{ui("已审核记忆检索", "Approved memory search")}</strong>
            <span>
              {ui("选中", "Selected")} {recall.selected.length} {ui("/ 命中", "/ matched")} {recall.matched_count} {ui("· 排名排除", "· below rank")} {recall.excluded_by_rank_count} {ui("· 预算排除", "· over budget")} {recall.excluded_by_budget_count}
            </span>
          </div>
          {recall.selected.length > 0 ? (
            <ul className="run-memory-recall-list">
              {recall.selected.map(m => (
                <li key={m.memory_id}>
                  <div>
                    <strong>{m.title}</strong>
                    <small>{ui("排名 #", "Rank #")}{m.rank} {ui("· 分数", "· score")} {m.score.toFixed(2)} · {m.matched_by.join(' + ')}</small>
                  </div>
                  <p>{m.summary}</p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="run-muted">{emptyRecallReason(recall)}</p>
          )}
        </div>
      )}

      {context.wiki_recall && <WikiRecall report={context.wiki_recall}/>}
      {context.context_sources && <section className="run-memory-recall">
        <strong>{ui('本步模型输入','Model input for this step')}</strong>
        <dl className="context-source-list">
          {Object.entries({system:ui('基础系统指令','System instructions'),core:ui('已审核核心记忆','Reviewed core memory'),
            long_term:ui('活跃长期记忆索引','Active memory index'),wiki:ui('已审核项目 Wiki 索引','Reviewed project Wiki index'),
            tasks:ui('当前会话活跃任务','Active tasks for this chat'),skills:ui('可用 Skills','Available skills'),summary:ui('会话滚动摘要','Rolling chat summary')}).map(([key,label])=>
              <div key={key}><dt>{label}</dt><dd>{{included:ui('已载入','Included'),empty:ui('本次为空','Empty'),absent:ui('请求中未见','Absent from request'),
                legacy_combined:ui('旧记录合并了个人档案','Legacy combined profile'),recall_only:ui('仅含相关召回','Relevant hits only')}[context.context_sources![key]]}</dd></div>)}
        </dl>
      </section>}
      {!context.context_sources && context.core_memory_included === true && <p className="run-muted">{ui("本步另已载入核心记忆（稳定事实与个人档案）。", "This step also included core memory from stable facts and the personal profile.")}</p>}
      <p className="run-footnote">{ui("上下文和工具定义的 Token 数为本地估算；实际用量以提供商返回值为准。", "Context and schema tokens are local estimates. The provider reports actual usage.")}</p>
    </>
  )
}

function ActivityPanel({ events }: { events: TraceEvent[] }) {
  const locale = language()
  const entries = useMemo(() => activityEntries(events), [events, locale])
  if (!entries.length) return <p className="run-muted">{ui("暂无活动记录。", "No activity yet.")}</p>
  return (
    <ol className="run-activity">
      {entries.map(entry => (
        <li key={entry.id} className={`run-activity-${entry.tone}`}>
          <time>{when(entry.time)}</time>
          <div>
            <strong>{entry.title}</strong>
            <p>{entry.description}</p>
          </div>
          {entry.step > 0 && <span>{ui("步骤", "Step")} {entry.step}</span>}
        </li>
      ))}
    </ol>
  )
}

function OutflowPanel({ events }: { events: TraceEvent[] }) {
  const locale = language()
  const entries = useMemo(() => outflowEntries(events), [events, locale])
  const externalCount = entries.filter(e => e.category === 'external').length
  const ambiguousCount = entries.filter(e => e.category === 'ambiguous').length
  const suspiciousCount = entries.filter(e => e.hasSuspiciousContent).length
  const totalBytes = entries.reduce((sum, e) => sum + e.payloadBytes, 0)

  if (!entries.length) {
    return (
      <div className="run-outflow-clean">
        <strong>{ui("未识别到对外工具调用", "No outbound tool calls identified")}</strong>
        <p>{ui("按工具名分类，不能据此证明没有网络流量。", "Static tool classification does not verify actual network traffic.")}</p>
      </div>
    )
  }

  return (
    <>
      <div className="run-outflow-summary">
        <div>
          <span>{ui("对外发送", "Outbound")}</span>
          <strong>{externalCount}</strong>
          <small>{ui("次明确流出", "outbound calls")}</small>
        </div>
        <div>
          <span>{ui("待确认", "Unverified")}</span>
          <strong>{ambiguousCount}</strong>
          <small>{ui("次可能间接流出", "possible outbound calls")}</small>
        </div>
        <div>
          <span>{ui("疑似敏感", "Potentially sensitive")}</span>
          <strong>{suspiciousCount}</strong>
          <small>{ui("次含密钥字段名", "key-like fields")}</small>
        </div>
        <div>
          <span>{ui("流出总量", "Estimated volume")}</span>
          <strong>{formatBytes(totalBytes)}</strong>
          <small>{ui("payload 估算", "payload estimate")}</small>
        </div>
      </div>
      <ol className="run-outflow-list">
        {entries.map(entry => (
          <li key={entry.eventId} className={`run-outflow-${entry.category}`}>
            <header>
              <span className={`run-outflow-badge run-outflow-badge-${entry.category}`}>
                {entry.category === 'external' ? ui("对外", "Outbound") : ui("待确认", "Unverified")}
              </span>
              <strong>{entry.toolName}</strong>
              <time>{when(entry.time)}</time>
              {entry.hasSuspiciousContent && <span className="run-outflow-warn">{ui("⚠ 疑似敏感", "Potentially sensitive")}</span>}
            </header>
            <dl>
              <div>
                <dt>{ui("目的地", "Destination")}</dt>
                <dd>{entry.destination}</dd>
              </div>
              <div>
                <dt>Payload</dt>
                <dd>{formatBytes(entry.payloadBytes)}</dd>
              </div>
              <div>
                <dt>{ui("步骤", "Step")}</dt>
                <dd>#{entry.step || '—'}</dd>
              </div>
              <div>
                <dt>{ui("结果", "Result")}</dt>
                <dd>{entry.success ? ui("成功", "Success") : ui("失败/未确认", "Failed or unverified")}</dd>
              </div>
            </dl>
          </li>
        ))}
      </ol>
      <p className="run-footnote">
        {ui("分类基于工具名静态判断；shell 与 MCP 工具的实际对外行为需人工复核。敏感检测仅匹配字段名，不判断值的真实性。", "Classification uses tool names. Review shell and MCP traffic manually. Field-name matches do not verify secrets.")}
      </p>
    </>
  )
}

function ArtifactPanel({ runId }: { runId: string }) {
  const query = useQuery({
    queryKey: ['artifacts', 'run', runId],
    queryFn: () => rpc.call<{ artifacts: Artifact[] }>('artifact.list', { run_id: runId, limit: 500 }).then(result => result.artifacts),
  })
  if (query.isPending) return <p className="run-muted">{ui("正在读取交付物…", "Loading artifacts…")}</p>
  if (query.isError) {
    return (
      <div className="run-query-error" role="alert">
        {ui("交付物加载失败。", "Could not load artifacts.")}<button onClick={() => query.refetch()}>{ui("重试", "Retry")}</button>
      </div>
    )
  }
  if (!query.data?.length) return <p className="run-muted">{ui("当前 Run 没有发布交付物。", "No artifacts in this run.")}</p>
  return (
    <div className="run-artifacts">
      {query.data.map(artifact => (
        <article key={artifact.id}>
          <FileOutput size={17} />
          <div>
            <strong>{artifact.title}{artifact.version && ` · v${artifact.version}`}</strong>
            <small>{artifact.description || artifact.filename || when(artifact.created_at)}</small>
          </div>
          {artifact.kind === 'file' ? (
            <ArtifactDownload id={artifact.id} />
          ) : artifact.source_url ? (
            <button onClick={() => openExternalUrl(artifact.source_url!)}>
              <ExternalLink size={14} />
              {ui("打开", "Open")}
            </button>
          ) : null}
        </article>
      ))}
    </div>
  )
}

function TracePanel({ events }: { events: TraceEvent[] }) {
  const [filter, setFilter] = useState<TraceFilter>('all')
  const filtered = events.filter(event => filter === 'all' || eventCategory(event) === filter)
  const groups = new Map<number, TraceEvent[]>()
  for (const event of filtered) {
    const step = traceStep(event)
    groups.set(step, [...(groups.get(step) || []), event])
  }
  return (
    <>
      <div className="run-trace-filters" aria-label={ui("Trace 筛选", "Trace filter")}>
        <Filter size={14} />
        {traceFilters().map(([id, label]) => (
          <button key={id} className={filter === id ? 'active' : ''} aria-pressed={filter === id} onClick={() => setFilter(id)}>
            {label}
          </button>
        ))}
      </div>
      {!filtered.length ? (
        <p className="run-muted">{ui("该筛选下没有事件。", "No matching events.")}</p>
      ) : (
        <div className="run-trace-groups">
          {[...groups].map(([step, items]) => (
            <section key={step}>
              <h4>{step === 0 ? ui("运行准备", "Preparation") : `${ui("模型步骤 ", "Model step ")}${step}`}</h4>
              {items.map(event => (
                <details key={event.event_id} className="run-raw-event">
                  <summary>
                    <time>{new Date(event.event_time).toLocaleTimeString()}</time>
                    <strong>{eventTitle(event)}</strong>
                    <span>{event.tool_call?.name || event.tool_result?.tool_name || event.role || ''}</span>
                  </summary>
                  <pre>{JSON.stringify(event, null, 2)}</pre>
                </details>
              ))}
            </section>
          ))}
        </div>
      )}
    </>
  )
}

export default function RunExplorer({
  onOpenConversation,
  initialRunId,
}: {
  onOpenConversation(id: string): void
  initialRunId?: string | null
}) {
  const [selected, setSelected] = useState('')
  const side=useMutation({mutationFn:(run_id:string)=>rpc.call<{chat:string}>('run.side_chat',{run_id}),onSuccess:r=>onOpenConversation(r.chat)})
  const confirmExport = useConfirmAction()
  async function exportTrace(snapshot: RunTracePayload) {
    if (!await confirmExport({
      title: ui('导出此运行的 Trace？', 'Export this run trace?'),
      message: ui('JSON 包含当前快照的原始事件，可能含消息、路径或工具参数。请先检查再分享。', 'This JSON snapshot can contain messages, paths and tool arguments. Review it before sharing.'),
      confirmLabel: ui('下载 JSON', 'Download JSON'),
    })) return
    const {filename, blob} = traceDownload(snapshot)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  useEffect(() => {
    if (initialRunId) setSelected(initialRunId)
  }, [initialRunId])
  const [filter, setFilter] = useState<RunFilter>('all')

  const runs = useQuery({
    queryKey: ['runs'],
    queryFn: () => rpc.call<{ runs: Run[] }>('run.list', { limit: 200 }).then(result => result.runs),
    refetchInterval: 15000,
  })

  const visible = useMemo(
    () =>
      runs.data?.filter(
        run => filter === 'all' || (filter === 'active' ? isRunActive(run.status) : isRunRecoverable(run.status)),
      ) || [],
    [runs.data, filter],
  )

  useEffect(() => {
    if (!selected && runs.data?.[0]) setSelected(runs.data[0].id)
  }, [runs.data, selected])

  const trace = useQuery({
    queryKey: ['trace', selected],
    enabled: !!selected,
    queryFn: () => rpc.call<RunTracePayload>('trace.get', { run_id: selected }),
    refetchInterval: query => (isRunActive(query.state.data?.trace.status) ? 2500 : false),
  })
  const interrupt = useMutation({
    mutationFn: (id: string) => rpc.call('run.interrupt', { run_id: id }),
    onSuccess: () => {
      runs.refetch()
      trace.refetch()
    },
  })
  const recover = useMutation({
    mutationFn: (id: string) => rpc.call<{ run: Run }>('run.recover', { run_id: id }),
    onSuccess: result => {
      setSelected(result.run.id)
      runs.refetch()
    },
  })

  const current = trace.data
  const run = runs.data?.find(item => item.id === selected)

  return (
    <Page
      title={ui("运行记录", "Run history")}
      subtitle={ui("审查每次执行的模型用量、预算占用、上下文构成、活动时间线和完整事件轨迹。", "Inspect model usage, context and events for each run.")}
      bodyClassName="run-explorer-body"
      actions={
        <button
          onClick={() => {
            runs.refetch()
            trace.refetch()
          }}
        >
          <RefreshCw size={14} />
          {ui("刷新", "Refresh")}
        </button>
      }
    >
      <div className="run-toolbar segmented-bar" aria-label={ui("运行筛选", "Filter runs")}>
        {(['all', 'active', 'attention'] as RunFilter[]).map(item => (
          <button
            key={item}
            className={filter === item ? 'active' : ''}
            aria-pressed={filter === item}
            onClick={() => setFilter(item)}
          >
            {item === 'all' ? ui("全部", "All") : item === 'active' ? ui("进行中", "Active") : ui("需处理", "Needs attention")}
          </button>
        ))}
      </div>

      <div className="run-layout">
        <aside className="run-list" aria-label={ui("运行列表", "Runs")}>
          {runs.isPending ? (
            <p className="run-muted">{ui("正在读取运行记录…", "Loading runs…")}</p>
          ) : runs.isError ? (
            <div className="run-query-error" role="alert">
              {ui("运行列表加载失败。", "Could not load runs.")}<button onClick={() => runs.refetch()}>{ui("重试", "Retry")}</button>
            </div>
          ) : visible.length ? (
            visible.map(item => (
              <button
                key={item.id}
                className={selected === item.id ? 'active' : ''}
                aria-current={selected === item.id ? 'true' : undefined}
                onClick={() => setSelected(item.id)}
              >
                <span className={`run-state-dot ${item.status}`} />
                <span className="run-list-copy">
                  <strong>{item.user_message || `Run ${item.id.slice(0, 8)}`}</strong>
                  <small className="tabular">
                    {statusLabel(item.status)} · {when(item.created_at)}
                  </small>
                </span>
                <ChevronRight size={14} />
              </button>
            ))
          ) : (
            <EmptyRun title={ui("没有匹配的运行", "No matching runs")} hint={ui("切换筛选条件，或从对话中发起新任务。", "Change the filter or start a task in chat.")} />
          )}
        </aside>

        <div className="run-detail">
          {!selected ? (
            <EmptyRun title={ui("选择一次运行", "Select a run")} hint={ui("从左侧列表选择任意 Run，查看用量、预算与完整 Trace。", "Select a run to inspect usage, budget and trace.")} />
          ) : trace.isPending ? (
            <p className="run-muted">{ui("正在读取运行详情…", "Loading details…")}</p>
          ) : trace.isError || !current ? (
            <div className="run-query-error" role="alert">
              {ui("运行详情加载失败。", "Could not load run details.")}<button onClick={() => trace.refetch()}>{ui("重试", "Retry")}</button>
            </div>
          ) : (
            <>
              <div className="run-detail-header">
                <div>
                  <StatusBadge value={current.trace.status} />
                  <h2>{run?.user_message || `Run ${selected.slice(0, 8)}`}</h2>
                  <p className="tabular">
                    {current.trace.provider} / {current.trace.model} {ui("· 开始", "· Started")} {when(current.trace.started_at)} {ui("· 耗时", "· Duration")}{' '}
                    {elapsed(current.trace.started_at, current.trace.completed_at)}
                  </p>
                </div>
                <div className="run-detail-actions">
                  {run && (/周|长期|持续|weeks?|monitor/i.test(run.user_message) || (Date.parse(current.trace.completed_at || new Date().toISOString())-Date.parse(current.trace.started_at || ''))>300000) &&
                    <button onClick={()=>side.mutate(selected)} disabled={side.isPending}>{ui('建议单开 Side chat 跟进','Track this in a side chat')}</button>}
                  <details><summary>{ui('更多','More')}</summary><button disabled={side.isPending} onClick={()=>side.mutate(selected)}>{ui('开 Side chat 聊这个任务','Discuss task in a side chat')}</button></details>
                  {side.error && <small role="alert">{String(side.error)}</small>}
                  <button onClick={() => void exportTrace(current)}><Download size={14}/>{ui('导出 Trace', 'Export trace')}</button>
                  {current.trace.conversation_id && (
                    <button onClick={() => onOpenConversation(current.trace.conversation_id!)}>
                      <ArrowLeft size={14} />
                      <MessageSquare size={14} />
                      {ui("返回会话", "Back to chat")}
                    </button>
                  )}
                  {current.trace.status === 'running' && (
                    <button className="danger" disabled={interrupt.isPending} onClick={() => interrupt.mutate(selected)}>
                      <Square size={13} />
                      {ui("中断", "Interrupt")}
                    </button>
                  )}
                  {isRunRecoverable(current.trace.status) && (
                    <button disabled={recover.isPending} onClick={() => recover.mutate(selected)}>
                      <RotateCcw size={13} />
                      {ui("恢复运行", "Resume run")}
                    </button>
                  )}
                </div>
              </div>

              {(run?.error || (current.trace.stop_reason && current.trace.stop_reason !== 'completed')) && (
                <div className="run-stop-note" role="status">
                  <strong>{ui("结束原因：", "Stop reason:")}{current.trace.stop_reason || ui("错误", "Error")}</strong>
                  {run?.error && <p>{run.error}</p>}
                </div>
              )}
              {(interrupt.error || recover.error) && (
                <div className="run-query-error" role="alert">
                  {String(interrupt.error || recover.error)}
                </div>
              )}

              <nav className="run-section-nav" aria-label={ui("运行详情章节", "Run sections")}>
                <a href="#run-usage">{ui("用量", "Usage")}</a>
                <a href="#run-budget">{ui("预算", "Budget")}</a>
                <a href="#run-context">{ui("上下文", "Context")}</a>
                <a href="#run-outflow">{ui("数据流出", "Outflow")}</a>
                <a href="#run-activity">{ui("活动", "Activity")}</a>
                <a href="#run-artifacts">{ui("交付物", "Artifacts")}</a>
                <a href="#run-trace">Trace</a>
              </nav>

              <Section id="run-usage" title={ui("模型用量", "Model usage")} hint={ui("提供商返回的实际用量，按主 Agent 与后台模型分开显示。", "Provider-reported usage for main and background models.")}>
                <UsagePanel data={current} />
              </Section>
              <Section id="run-budget" title={ui("运行预算", "Run budget")} hint={ui("Token 与模型调用次数均可触发提醒、收尾或上限。", "Token usage and model calls have separate limits.")}>
                <BudgetPanel data={current} />
              </Section>
              <Section id="run-context" title={ui("上下文", "Context")} hint={ui("逐步检查模型输入构成、历史压缩与记忆召回。", "Inspect inputs, compaction and recall by step.")}>
                <ContextPanel events={current.events} />
              </Section>
              <Section id="run-outflow" title={ui("数据流出审计", "Outbound tools")} hint={ui("标记向公网发送数据的工具调用，识别潜在泄露风险。", "Review tool calls that may send data off-device.")}>
                <OutflowPanel events={current.events} />
              </Section>
              <Section id="run-activity" title={ui("活动时间线", "Timeline")} hint={ui("按发生顺序概括模型、工具、审批和运行状态。", "Model calls, tools and approvals in order.")}>
                <ActivityPanel events={current.events} />
              </Section>
              <Section id="run-artifacts" title={ui("本次交付物", "Run artifacts")} hint={ui("只显示当前 Run 发布的文件和链接。", "Files and links published by this run.")}>
                <ArtifactPanel runId={selected} />
              </Section>
              <Section id="run-trace" title={ui("原始 Trace", "Raw trace")} hint={ui("按步骤展开所有底层事件载荷。", "Expand a step to inspect event payloads.")}>
                <TracePanel events={current.events} />
              </Section>

              <footer className="run-technical-footer">
                <span>Run ID</span>
                <code className="mono">{current.trace.run_id}</code>
                <span>{ui("步骤", "Step")}</span>
                <strong className="tabular">{current.trace.steps}</strong>
                <span>{ui("事件数", "Events")}</span>
                <strong className="tabular">{current.trace.event_count}</strong>
              </footer>
            </>
          )}
        </div>
      </div>
    </Page>
  )
}
