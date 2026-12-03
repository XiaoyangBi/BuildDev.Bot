import { ui } from '../appearance'
import type { WikiRecallReport } from '../types'

export function WikiRecall({ report, step }: { report: WikiRecallReport; step?: number }) {
  const labels = {
    current_question: ui('当前问题', 'Current question'),
    recent_chat: ui('近期对话', 'Recent messages'),
    tool_trace: ui('工具执行轨迹', 'Tool activity'),
  }
  return <section className="run-memory-recall">
    <strong>{ui('项目 Wiki','Project Wiki')}{step != null && ui(` · 第 ${step} 步`, ` · Step ${step}`)}</strong>
    {report.selected.length ? <>
      <small> · {ui(`入选 ${report.selected.length} 条 / 命中 ${report.matched_count} 条`, `${report.selected.length} selected / ${report.matched_count} matched`)}</small>
      <ul className="memory-audit-selected">{report.selected.map(entry => <li key={entry.id}>
        <strong>{entry.title} · v{entry.version}</strong>
        <small>{entry.matched_by.map(key=>labels[key]).join(' · ')} · {entry.source_type} · {entry.source_ref}</small>
      </li>)}</ul>
    </> : <p className="field-note">{report.reviewed_active_count
      ? ui('本步没有命中已审核条目。','No reviewed entries matched this step.')
      : ui('本步执行时，项目还没有已审核的 Wiki 条目。','This project had no reviewed Wiki entries at this step.')}</p>}
  </section>
}
