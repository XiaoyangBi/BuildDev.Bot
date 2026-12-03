/**
 * [INPUT]: 依赖 Host 的 memory.recall.list/feedback RPC 与记忆召回类型
 * [OUTPUT]: 导出 MemoryRecallAudit，呈现选中/排除原因并收集任务效果反馈
 * [POS]: 记忆页的召回质量审计面板；只读 Run Trace，不修改已完成运行
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { emptyRecallReason } from '../domain/recall'
import { ui } from '../appearance'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, CircleHelp, X } from 'lucide-react'
import { Empty } from '../components/Primitives'
import { rpc } from '../rpc'
import { WikiRecall } from '../components/WikiRecall'
import type { MemoryRecallReport, WikiRecallReport } from '../types'

interface RecallHistoryEntry {
  run_id: string
  event_time: string
  run_status: string
  prompt_preview: string
  report: MemoryRecallReport | null
  wiki_steps?: Array<WikiRecallReport & {step:number}>
  feedback: { helpful: boolean; note: string; created_at: string } | null
}

export function MemoryRecallAudit() {
  const client = useQueryClient()
  const query = useQuery({
    queryKey: ['memory-recall'],
    queryFn: () => rpc.call<{ reports: RecallHistoryEntry[] }>('memory.recall.list', {}).then(result => result.reports),
    refetchInterval: 30000,
  })
  const feedback = useMutation({
    mutationFn: ({ runId, helpful }: { runId: string; helpful: boolean }) =>
      rpc.call('memory.recall.feedback', { run_id: runId, helpful }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['memory-recall'] }),
  })

  return (
    <section className="memory-audit-panel">
      <div className="memory-import-heading">
        <div>
          <h2>{ui("召回记录", "Recall history")}</h2>
          <p>{ui("查看最近 30 次运行带入的长期记忆和项目 Wiki，以及它们与问题或执行步骤的关联。", "See which memories and project Wiki entries were retrieved in the latest 30 runs and what matched.")}</p>
        </div>
        <CircleHelp size={18} />
      </div>
      {query.error && <p className="form-error">{query.error.message}</p>}
      {query.isLoading && <p role="status">{ui("正在读取召回记录…","Loading recall history…")}</p>}
      {!query.error && !query.data?.length && !query.isLoading ? (
        <Empty icon={CircleHelp} title={ui("暂无使用记录", "No recall history")} hint={ui("运行 Agent 后，这里会显示选中的记忆及被排名或预算排除的数量。", "Selected memories and exclusions appear after a run.")} />
      ) : (
        <div className="memory-audit-list">
          {query.data?.map(item => (
            <article className="memory-audit-item" key={item.run_id}>
              <header>
                <div>
                  <strong>{new Date(item.event_time).toLocaleString()}</strong>
                  <small className="mono">Run {item.run_id.slice(0, 8)}</small>
                </div>
                {item.report && <span>{ui("长期记忆 · ","Long-term memory · ")}{item.report.selected.length} {ui("条入选 /", "selected /")} {item.report.matched_count} {ui("条命中", "matched")}</span>}
              </header>
              <p className="memory-audit-prompt">{item.prompt_preview}</p>
              {item.report && <>{item.report.retrieval_error && (
                <p className="form-error" role="alert">
                  {ui("长期记忆检索失败。原因代码：", "Library search failed. Reason: ")}{item.report.retrieval_error}
                </p>
              )}
              <div className="memory-audit-counts">
                <span>{ui("排名排除", "Below rank")} {item.report.excluded_by_rank_count}</span>
                <span>{ui("预算排除", "Over budget")} {item.report.excluded_by_budget_count}</span>
                <span>{ui("未命中", "No match")} {item.report.unmatched_count}</span>
              </div>
              {item.report.selected.length > 0 ? (
                <ul className="memory-audit-selected">
                  {item.report.selected.map(memory => (
                    <li key={memory.memory_id}>
                      <strong>{memory.title}</strong>
                      <small>
                        {memory.selection_reason} · {memory.freshness} {ui("· 来源", "· source")} {memory.source_type || ui("未知", "Unknown")}
                        {memory.source_ref ? ` (${memory.source_ref})` : ''}
                      </small>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="field-note">{emptyRecallReason(item.report)}</p>
              )}
              </>}
              {item.wiki_steps?.length ? <details open={item.wiki_steps.length === 1}>
                <summary>{ui(`项目 Wiki · ${item.wiki_steps.length} 个步骤`, `Project Wiki · ${item.wiki_steps.length} steps`)}</summary>
                {item.wiki_steps.map((report,index) => <WikiRecall key={index} report={report} step={report.step}/>)}
              </details> : <small className="field-note">{ui("此运行没有记录 Wiki 召回明细。","Wiki recall details were not recorded for this run.")}</small>}
              <footer>
                <span>{item.feedback ? `${ui("已反馈：", "Feedback: ")}${item.feedback.helpful ? ui("有帮助", "Helpful") : ui("没帮助", "Not helpful")}` : ui("这些记忆帮助完成任务了吗？", "Did these memories help?")}</span>
                <button
                  aria-label={ui("记忆有帮助", "Helpful memory")}
                  aria-pressed={item.feedback?.helpful === true}
                  disabled={feedback.isPending}
                  onClick={() => feedback.mutate({ runId: item.run_id, helpful: true })}
                >
                  <Check size={14} /> {ui("有帮助", "Helpful")}
                </button>
                <button
                  aria-label={ui("记忆没帮助", "Unhelpful memory")}
                  aria-pressed={item.feedback?.helpful === false}
                  disabled={feedback.isPending}
                  onClick={() => feedback.mutate({ runId: item.run_id, helpful: false })}
                >
                  <X size={14} /> {ui("没帮助", "Not helpful")}
                </button>
              </footer>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}
