/** Explicit conventions, human review and the memory snapshot attached to an answer. */
import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ui } from '../appearance'
import { ErrorBox } from '../components/Primitives'
import { statusLabel } from '../domain/status'
import { rpc } from '../rpc'
import { WikiRecall } from '../components/WikiRecall'
import type { MemoryItem, MemoryRecallEntry, WikiRecallReport } from '../types'

export function conventionText(input: string): string | null {
  const match = /^(?:记住\s*[:：]\s*|记住(?=这个仓库|这个项目)|remember\s*:\s*)([\s\S]*)$/i.exec(input.trim())
  return match ? match[1].trim() : null
}

export function ConventionReview({item, showOriginal}: {item: MemoryItem; showOriginal?:boolean}) {
  const cache = useQueryClient()
  const refresh = () => Promise.all(['memory','memory-governance','conversation'].map(key =>
    cache.invalidateQueries({queryKey:[key]})))
  const confirm = useMutation({mutationFn: () => rpc.call('memory.approve', {
    memory_id: item.id, checks: {source:true, relevance:true, applicability:true, sensitive_information:true, prompt_injection:true},
  }), onSuccess:refresh})
  const reject = useMutation({mutationFn: () => rpc.call('memory.quarantine', {
    memory_id:item.id, reason:ui('用户取消记住这条约定','Declined in chat'),
  }), onSuccess:refresh})
  if (item.status !== 'candidate') return <small className="convention-receipt">
    {item.status === 'active' ? ui('已记住', 'Remembered') : statusLabel(item.status)} · {item.applicability}
  </small>
  const flagged = Object.values(item.risk_flags || {}).some(Boolean)
  return <section className="chat-convention-review">
    {showOriginal && <blockquote>{item.content || item.summary}</blockquote>}
    <strong>{ui('记住这条约定？','Remember this convention?')}</strong>
    <p>{ui('适用范围','Applies to')} · {item.applicability}</p>
    <small>{flagged ? ui('检测到敏感内容或改变权限的指令，请重新编辑约定。','Sensitive content or permission instructions detected. Submit a revised convention.')
      : ui('确认即表示已核对上方原话和适用范围，适合长期使用，且不含敏感信息或改变权限的指令。',
        'Confirm that the source text and scope are correct, useful long-term, and free of sensitive data and permission-changing instructions.')}</small>
    <div className="row-actions">
      <button className="primary" disabled={flagged || confirm.isPending || reject.isPending} onClick={() => confirm.mutate()}>{ui('确认并记住','Confirm and remember')}</button>
      <button disabled={confirm.isPending || reject.isPending} onClick={() => reject.mutate()}>{ui('放弃','Discard')}</button>
    </div>
    {(confirm.error || reject.error) && <ErrorBox error={confirm.error || reject.error} />}
  </section>
}

type SourcesProps = {
  chat: string
  entries: MemoryRecallEntry[]
  wiki?: WikiRecallReport
  onSource(chat: string, message: string): void
  onRun(id: string): void
}
export function RecallSources({chat, entries, wiki, onSource, onRun}: SourcesProps) {
  const [editing, setEditing] = useState<MemoryRecallEntry | null>(null)
  const [draft, setDraft] = useState('')
  const [requestId, setRequestId] = useState('')
  const cache = useQueryClient()
  const revise = useMutation({
    mutationFn: () => rpc.call('memory.convention', {conversation_id: chat, revises: editing!.memory_id,
      text: draft.trim(), request_id: requestId, scope: 'workspace'}),
    onSuccess: async () => {
      setEditing(null)
      await Promise.all(['conversation','conversations','memory','memory-governance'].map(key =>
        cache.invalidateQueries({queryKey:[key]})))
    },
  })
  const source = useMutation({
    mutationFn: async ([id, message]: string[]) => {
      await rpc.call('conversation.get', {conversation_id:id})
      onSource(id, message)
    },
  })
  return <details className="recall-sources">
    <summary>{ui('本次提供给助手的记忆','Memory supplied for this answer')} · {entries.length + (wiki?.selected.length || 0)}</summary>
    {!!wiki?.selected.length && <WikiRecall report={wiki}/>}
    {entries.map(item => {
      const ref = /^chat:([^#]+)#(\d+)$/.exec(item.source_ref || '')
      return <section key={item.memory_id}>
        <strong>{item.title}</strong>
        {item.summary !== item.title && <p>{item.summary}</p>}
        <div className="row-actions">
          {ref ? <button onClick={() => source.mutate([ref[1], ref[2]])}>{ui('查看原话','Open source message')}</button>
            : item.source_type === 'run' && item.source_ref ? <button onClick={() => onRun(item.source_ref!)}>{ui('查看来源运行','Open source run')}</button>
            : <small>{item.source_ref || ui('未记录来源','Source unavailable')}</small>}
          <button onClick={() => { revise.reset(); setEditing(item); setDraft(item.summary)
            setRequestId(crypto.randomUUID().replaceAll('-', '')) }}>{ui('纠正约定','Correct memory')}</button>
        </div>
      </section>
    })}
    {source.error && <p role="alert">{ui('暂时无法打开来源会话。','Source chat unavailable.')}</p>}
    {editing && <form onSubmit={e => { e.preventDefault(); if (draft.trim()) revise.mutate() }}>
      <label>{ui('修订内容','Corrected text')}<textarea autoFocus maxLength={2000} value={draft} onChange={e => setDraft(e.target.value)} /></label>
      <button type="submit" disabled={!draft.trim() || revise.isPending}>{ui('提交修订供审核','Submit correction for review')}</button>
      <button type="button" onClick={() => setEditing(null)}>{ui('取消','Cancel')}</button>
      {revise.error && <ErrorBox error={revise.error}/>}
    </form>}
  </details>
}
