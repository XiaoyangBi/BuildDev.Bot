import { ui } from '../appearance'
import type { MemoryRecallReport } from '../types'

export function emptyRecallReason(report: MemoryRecallReport) {
  if (report.retrieval_error) return ui('检索失败，无法判断哪些记忆相关。','Search failed. Relevant memories could not be determined.')
  if (report.reviewed_active_count === 0) return ui('运行当时，这个会话没有可检索的已审核记忆。','At run time, this chat had no approved memories available to search.')
  if (report.matched_count === 0 && typeof report.reviewed_active_count !== 'number') return ui('没有匹配的条目，旧记录未保存检索范围。','No match. This older trace did not record the search scope.')
  if (report.matched_count === 0) return ui(`检索了 ${report.reviewed_active_count} 条已审核记忆，均未匹配这次请求。`,`Searched ${report.reviewed_active_count} approved memories. None matched this request.`)
  if (report.excluded_by_budget_count > 0) return ui('检索命中了记忆，本步的上下文预算未容纳这些条目。','Memories matched, but did not fit the context budget for this step.')
  return ui('检索命中了记忆，本步未选入条目。','Memories matched the search, but none were selected for this step.')
}
