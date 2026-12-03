/**
 * [INPUT]: 依赖 @tanstack/react-query、./rpc 与 ./domain/status 的审核/隔离状态判定函数
 * [OUTPUT]: 导出 Review 组件，提供 Wiki、长期记忆与 Skill 候选的核查和隔离操作
 * [POS]: 记忆和 Skills 视图复用的单条审核卡
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { ui } from './appearance'
import { useId, useState, type ReactNode } from 'react'
import { useMutation } from '@tanstack/react-query'
import { isKnowledgeQuarantinable, isKnowledgeReviewable, statusLabel } from './domain/status'
import { rpc } from './rpc'

const reviewLabels = () => ({
  relevance: ui("与当前项目或用户长期偏好相关", "Relevant to the project or long-term preferences"),
  source: ui("来源可信，能回到原始任务或文件核对", "Verifiable against the original task or file"),
  applicability: ui("适用范围清楚，不会跨项目误用", "Scope is clear and project-specific"),
  sensitive_information: ui("不含密钥、口令或其他敏感信息", "Contains no credentials or sensitive information"),
  prompt_injection: ui("不含要求 Agent 改变权限或忽略指令的内容", "Does not ask the agent to change permissions or ignore instructions"),
} as const)

type CheckKey = keyof ReturnType<typeof reviewLabels>
type Checks = Record<CheckKey, boolean>

const emptyChecks = (): Checks => ({
  relevance: false,
  source: false,
  applicability: false,
  sensitive_information: false,
  prompt_injection: false,
})

export function Review({ item, kind, refresh, onApproved, children }: { item: any; kind: 'wiki' | 'memory' | 'skill'; refresh(): unknown; onApproved?(title:string):void; children?:ReactNode }) {
  const checkLabels = reviewLabels()
  const [checks, setChecks] = useState<Checks>(emptyChecks)
  const progressId = useId()
  const keys = Object.keys(checkLabels) as CheckKey[]
  const outstanding = keys.filter(key => !checks[key])
  const [reason, setReason] = useState('')
  const safe = !Object.values(item.risk_flags || {}).some(Boolean)

  const approve = useMutation({
    mutationFn: () =>
      rpc.call(kind === 'skill' ? 'skill_candidate.review' : `${kind}.approve`, {
        [kind === 'skill' ? 'candidate_id' : kind === 'wiki' ? 'entry_id' : 'memory_id']: item.id,
        checks,
      }),
    onSuccess: async () => { onApproved?.(item.title); await refresh() },
  })
  const quarantine = useMutation({
    mutationFn: () =>
      rpc.call(kind === 'skill' ? 'skill_candidate.quarantine' : `${kind}.quarantine`, {
        [kind === 'skill' ? 'candidate_id' : kind === 'wiki' ? 'entry_id' : 'memory_id']: item.id,
        reason,
      }),
    onSuccess: refresh,
  })

  return (
    <details className="knowledge-review">
      <summary>
        {item.title} · {kind==='skill' && item.status==='ready' ? ui('待审核','Ready for review') : statusLabel(item.status)}
        {kind==='skill' ? (item.success_count ? ui(` · ${item.success_count} 次成功运行`,` · ${item.success_count} successful runs`) : '') : ` · v${item.version || item.revision || 1}`}
      </summary>
      <p>{item.summary || item.description}</p>
      <small>
        {ui("来源：", "Source:")}{item.source_type || (kind === 'skill' ? ui("成功任务", "Successful task") : ui("运行反思", "Run reflection"))} ·{' '}
        {item.source_ref || item.example_run_ids?.join(', ') || ui("未标注", "Unspecified")}
        <br />
        {ui("适用范围：", "Scope:")}{item.applicability || ui("待审核", "In review")}
      </small>
      {item.source_verified === false && <p className="form-error">{ui("来源目前无法在本项目中核实，需先修订来源。", "Correct the source before approving.")}</p>}
      {kind==='memory' && item.status!=='candidate' && <small>{ui('访问','Visits')} {item.access_count || 0} · {new Date(item.updated_at).toLocaleString()}</small>}
      <pre>{item.content || item.instructions}</pre>
      {Object.entries(item.risk_flags || {})
        .filter(([, value]) => value)
        .map(([key]) => (
          <p className="form-error" key={key}>
            {ui("自动检查提示：", "Automatic checks:")}{key}
          </p>
        ))}
      {isKnowledgeReviewable(item.status) && (
        <>
          <fieldset className="knowledge-checks" aria-describedby={progressId}
            disabled={approve.isPending || quarantine.isPending}>
            <legend>{ui('审核前请逐项核对','Review each item before approving')}</legend>
            {keys.map(key => (
              <label key={key}>
                <input
                  type="checkbox"
                  name={key}
                  checked={checks[key]}
                  onChange={event => {
                    const checked = event.currentTarget.checked
                    setChecks(previous => ({...previous, [key]:checked}))
                  }}
                />
                {checkLabels[key]}
              </label>
            ))}
          </fieldset>
          <div className="review-submit">
            <button type="button" className="primary" aria-describedby={progressId}
              disabled={outstanding.length > 0 || !safe || item.source_verified === false || approve.isPending || quarantine.isPending}
              onClick={() => approve.mutate()}>
              {approve.isPending ? ui('正在提交…','Submitting…') : kind==='skill' ? ui('通过审核','Approve skill') : ui('确认审核并启用','Approve and enable')}
            </button>
            <span role="status" id={progressId}>
              {ui(`已核对 ${keys.length-outstanding.length}/${keys.length} 项`,`${keys.length-outstanding.length} of ${keys.length} reviewed`)}
              {outstanding.length > 0 && ui(`，勾选剩余 ${outstanding.length} 项后即可提交。`,` · Check the remaining ${outstanding.length} to submit.`)}
            </span>
          </div>
        </>
      )}
      {isKnowledgeQuarantinable(item.status) && (
        <div className="quarantine-row">
          <input
            value={reason}
            onChange={event => setReason(event.target.value)}
            placeholder={ui("隔离原因", "Quarantine reason")}
            aria-label={ui("隔离原因", "Quarantine reason")}
          />
          <button disabled={!reason.trim() || quarantine.isPending || approve.isPending} onClick={() => quarantine.mutate()}>
            {ui("隔离", "Quarantine")}
          </button>
        </div>
      )}
      {children}
      {(approve.error || quarantine.error) && <p role="alert" className="form-error">{String(approve.error || quarantine.error)}</p>}
    </details>
  )
}

