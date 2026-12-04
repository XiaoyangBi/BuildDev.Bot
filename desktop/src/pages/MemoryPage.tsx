/**
 * [INPUT]: 依赖记忆 RPC、档案导入与召回审计
 * [OUTPUT]: 导出 MemoryPage，按需读取个人档案、长期记忆、项目 Wiki 与记忆使用记录
 * [POS]: 个人记忆的阅读入口。任务进度由对话展示。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { ui } from '../appearance'
import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Review } from '../KnowledgeGovernance'
import { Brain, Layers } from 'lucide-react'
import { Empty, Page } from '../components/Primitives'
import { rpc } from '../rpc'
import type { MemoryItem } from '../types'
import { ProjectWiki } from './ProjectWiki'
import { MemoryRecallAudit } from './MemoryRecallAudit'
import {openForget} from '../components/ForgetDialog'

type MemoryTab = 'active' | 'candidates' | 'quarantined' | 'archived'

const memoryTabs = (): Array<{ id: MemoryTab; label: string; emptyTitle: string; emptyHint: string }> => [
  { id: 'active', label: ui("活跃", "Active"), emptyTitle: ui("没有活跃记忆", "No active memories"), emptyHint: ui("经审核通过的稳定偏好与长期事实会注入后续运行。", "Reviewed preferences and facts can be used in future runs.") },
  { id: 'candidates', label: ui("待审核", "In review"), emptyTitle: ui("没有待审核记忆", "Nothing to review"), emptyHint: ui("运行后反思提取的候选记忆会先进入此处，可以在这里查看来源并确认。", "Review sources and confirm candidates here.") },
  { id: 'quarantined', label: ui("已隔离", "Quarantined"), emptyTitle: ui("没有隔离记忆", "No quarantined memories"), emptyHint: ui("被人工隔离的记忆不会进入任何模型上下文。", "Quarantined memories stay out of model context.") },
  { id: 'archived', label: ui("归档", "Archived"), emptyTitle: ui("没有归档记忆", "No archived memories"), emptyHint: ui("超过容量上限或手动归档的记忆仍保留在 Markdown 文件中。", "Archived memories remain in local Markdown files.") },
]

export function MemoryPage() {
  const readView = () => {
    const path = window.location.hash
    if (path === '#memory/wiki') return 'wiki'
    if (path === '#memory/usage' || path === '#memory/recall') return 'recall'
    if (path === '#memory/long-term' || path === '#settings/knowledge') return 'long-term'
    return 'profile'
  }
  const [view, setView] = useState(readView)
  useEffect(() => {
    const update = () => setView(readView())
    window.addEventListener('hashchange',update)
    return () => window.removeEventListener('hashchange',update)
  }, [])
  const navigate = (next: ReturnType<typeof readView>) => {
    window.location.hash = 'memory/'+next
    setView(next)
  }
  return <Page title={ui("记忆", "Memory")} subtitle={ui("查看个人档案，审核长期记忆和项目知识。", "View your profile and review long-term memories and project knowledge.")}>
    <div className="memory-notebook">
      <nav className="memory-index" aria-label={ui("记忆视图", "Memory views")}>
        {([['profile',ui('个人档案','Profile')],['long-term',ui('长期记忆','Long-term memory')],['wiki',ui('项目 Wiki','Project Wiki')],['recall',ui('召回记录','Recall history')]] as const).map(([key,name]) =>
          <button key={key} aria-pressed={key===view} onClick={()=>navigate(key)}>{name}</button>)}
      </nav>
      {view==='profile' ? <StructuredProfilePanel/> : view==='wiki' ? <ProjectWiki/> : view==='recall' ? <MemoryRecallAudit/> : <MemoryLibrary/>}
      <button className="quiet" onClick={()=>openForget()}>{ui('遗忘一件事','Forget something')}</button>
    </div>
  </Page>
}

function MemoryLibrary() {
  const MEMORY_TABS = memoryTabs()
  const query = useQuery({ queryKey: ['memory'], queryFn: () => rpc.call<any>('memory.list', {}) })
  const [tab, setTab] = useState<MemoryTab>('active')
  const [approved, setApproved] = useState('')
  const editor = useRef<HTMLElement>(null)
  const [memoryDraft, setMemoryDraft] = useState({
    id: '',
    title: '',
    summary: '',
    content: '',
    source_ref: '',
    applicability: 'user',
  })

  useEffect(() => { if (memoryDraft.id) editor.current?.scrollIntoView({block:'nearest'}) }, [memoryDraft.id])
  const proposeMemory = useMutation({
    mutationFn: () =>
      rpc.call('memory.revise', {
        memory_id: memoryDraft.id,
        title: memoryDraft.title,
        summary: memoryDraft.summary,
        content: memoryDraft.content,
        source_ref: memoryDraft.source_ref,
        applicability: memoryDraft.applicability,
      }),
    onSuccess: () => {
      setMemoryDraft({ id: '', title: '', summary: '', content: '', source_ref: '', applicability: 'user' })
      setTab("candidates")
      void query.refetch()
    },
  })
  const memories: MemoryItem[] = query.data?.[tab] || []
  const currentTabMeta = MEMORY_TABS.find(item => item.id === tab) || MEMORY_TABS[0]

  const countFor = (id: MemoryTab): number => {
    if (id === 'active') return query.data?.active_count || 0
    return query.data?.[id]?.length || 0
  }

  return (
        <section className="memory-column">
          {memoryDraft.id && <section ref={editor} aria-label={ui('修订记忆','Revise memory')}>
          <div className="mini-form">
            <small>{ui("正在修订", "Editing")} · {memoryDraft.title}</small>
            <input
              placeholder={ui("标题", "Title")}
              value={memoryDraft.title}
              onChange={event => setMemoryDraft({ ...memoryDraft, title: event.target.value })}
            />
            <input
              placeholder={ui("摘要", "Summary")}
              value={memoryDraft.summary}
              onChange={event => setMemoryDraft({ ...memoryDraft, summary: event.target.value })}
            />
            <textarea
              placeholder={ui("长期事实或偏好", "Long-term fact or preference")}
              value={memoryDraft.content}
              onChange={event => setMemoryDraft({ ...memoryDraft, content: event.target.value })}
            />
            <input
              placeholder={ui("来源，例如用户明确说明", "Source, e.g. explicit user request")}
              value={memoryDraft.source_ref}
              onChange={event => setMemoryDraft({ ...memoryDraft, source_ref: event.target.value })}
            />
            <input
              placeholder={ui("适用范围", "Scope")}
              value={memoryDraft.applicability}
              onChange={event => setMemoryDraft({ ...memoryDraft, applicability: event.target.value })}
            />
            <button
              disabled={!memoryDraft.title || !memoryDraft.summary || !memoryDraft.content || !memoryDraft.source_ref || proposeMemory.isPending}
              onClick={() => proposeMemory.mutate()}
            >
              {ui("提交修订", "Submit revision")}
            </button>
            <button onClick={()=>{
              setMemoryDraft({id:'',title:'',summary:'',content:'',source_ref:'',applicability:'user'})
            }}>{ui('取消修订','Cancel revision')}</button>
            {proposeMemory.error && <p className="form-error">{String(proposeMemory.error)}</p>}
          </div>
          </section>}
          {query.data?.core_entries?.length > 0 && <div className="memory-panel">
            <div className="memory-title">
              <div>
                <h2>{ui("核心记忆", "Core memory")}</h2>
                <small className="tabular">
                  {ui("活跃容量", "Active capacity")} {query.data?.active_count || 0} / {query.data?.max_active || 50} {ui("· 最近维护：", "· Last maintenance:")}
                  {query.data?.maintenance?.last_run_at
                    ? new Date(query.data.maintenance.last_run_at).toLocaleString()
                    : ui("尚未运行", "Not run yet")}
                </small>
              </div>
              <span className="card-icon">
                <Layers size={16} />
              </span>
            </div>

              <dl className="core-entries">
                {query.data.core_entries.map((entry: any) => (
                  <div key={entry.key}>
                    <dt className="mono">{entry.key}</dt>
                    <dd>
                      <span>{entry.value}</span>
                      <small className="tabular">v{entry.revision}</small>
                    </dd>
                  </div>
                ))}
              </dl>
          </div>}

          <div className="memory-tabs segmented-bar" role="tablist" aria-label={ui("记忆状态筛选", "Filter memories")}>
            {MEMORY_TABS.map(item => (
              <button
                key={item.id}
                role="tab"
                aria-selected={tab === item.id}
                className={tab === item.id ? 'active' : ''}
                onClick={() => setTab(item.id)}
              >
                <span>{item.label}</span>
                <b className="tab-count tabular">{countFor(item.id)}</b>
              </button>
            ))}
          </div>

          {approved && <div className="memory-receipt" role="status"><span>{ui('已启用','Enabled')} · {approved}</span>
            {tab!=='active' && <button onClick={()=>setTab('active')}>{ui('查看活跃记忆','View active memories')}</button>}</div>}
          <div className="stack">
            {memories.map(item =>
              <Review key={item.id + ':' + item.revision} item={item} kind="memory" onApproved={setApproved} refresh={() => query.refetch()}>
                <button onClick={()=>openForget(item.content||item.summary||item.title)}>{ui('遗忘这条记忆…','Forget this memory…')}</button>
                {(item.status==='active' || item.status==='quarantined') && <button onClick={()=>{
                  setMemoryDraft({id:item.id,title:item.title,summary:item.summary,content:item.content || '',source_ref:'user_revision',applicability:item.applicability || 'user'})
                }}>{ui('修订为新版本','Save new version')}</button>}
              </Review>)}
          </div>

          {query.isPending ? <p role="status">{ui("正在读取记忆…", "Loading memories…")}</p> : query.error ? <p role="alert">{String(query.error)}</p> : !memories.length && (
            <Empty icon={Brain} title={currentTabMeta.emptyTitle} hint={currentTabMeta.emptyHint} />
          )}
        </section>

  )
}

function StructuredProfilePanel() {
  const query = useQuery({ queryKey: ['memory-structured'], queryFn: () => rpc.call<any>('memory.structured', {}) })
  const read = useMutation({
    mutationFn: (url:string) => rpc.call('memory.read_public_profiles', {links:[url]}),
    onSettled: () => { void query.refetch() },
  })
  const data = query.data
  if (!data) return <p role="status">{query.error ? String(query.error) : ui("正在读取个人档案…", "Loading profile…")}</p>
  const files = data.files || {}
  const fileLabels: Record<string, string> = { profile: ui("关于你", "About you"), preferences: ui("开发偏好", "Preferences"), projects: ui("进行中的项目", "Projects"),
    'external-watch': ui("外部观察", "External observations"), dreams: ui("夜间复盘", "Reflections"), 'implicit-goals': ui("待验证的目标假设", "Unverified goals") }

  return (
    <div className="memory-panel structured-profile">
      <div className="memory-title">
        <div>
          <h2>{ui("开发者档案", "Developer profile")}</h2>
          <small className="tabular">
            {data.bootstrapped ? ui("项目、偏好与个人记录", "Projects, preferences and notes") : ui("在主对话提供 GitHub 或个人主页，这里会显示读到的公开资料和来源。", "Share GitHub or your website in the main chat to see public findings and sources here.")}
          </small>
        </div>
        <span className="card-icon">
          <Brain size={16} />
        </span>
      </div>

      {!!data.social_links?.length && <div className="profile-links">
        <strong>{ui('公开主页','Public profiles')}</strong>
        <ul>{(data.social_links as string[]).map(url=>{
          const state = data.source_reads?.[url]?.status
          const fact = files.profile?.sections?.find((s:any) => s.title === 'Public source notes')
            ?.facts?.find((f:any) => f.ref === url && f.status === 'active')
          return <li key={url}>
            <a href={url} target="_blank" rel="noreferrer">{url}</a>
            {fact && <p>{fact.text}</p>}
            {state === 'reading' && <small role="status">{ui('正在读取公开资料…','Reading public profile…')}</small>}
            {state === 'failed' && <small>{ui('这次未能读取公开资料。','Could not read this profile.')}</small>}
            {state === 'excluded' && <small>{ui('已按遗忘要求停止读取此来源。','Reading this source was stopped after a forget request.')}</small>}
            {state !== 'reading' && state !== 'read' && state !== 'excluded' && <button type="button" disabled={read.isPending}
              onClick={() => read.mutate(url)}>{state === 'failed' ? ui('重新读取','Retry') : ui('读取资料','Read profile')}</button>}
            {read.isError && read.variables === url && <small role="alert">{ui('读取请求失败，请重试。','Request failed. Please retry.')}</small>}
          </li>
        })}</ul>
      </div>}
      {data.one_pager && (
        <details className="one-pager-preview">
          <summary>{ui("One-pager（每轮注入的摘要）", "Context summary")}</summary>
          <pre>{data.one_pager}</pre>
        </details>
      )}

      {!!data.revisions?.length && <details className="one-pager-preview">
        <summary>{ui("事实变更记录 ·", "Fact history ·")} {data.revisions?.length || 0} {ui("条", "entries")}</summary>
        {data.revisions?.map((f: any, i: number) => <p key={i}><del>{f.text}</del><br />{f.change} · {f.source} · {f.ref}</p>)}
      </details>}
      <div className="structured-files">
        {Object.keys(fileLabels).map(name => {
          const file = files[name]
          const sections = file?.sections || []
          const factCount = sections.reduce((n: number, s: any) => n + (s.facts?.length || 0), 0)
          if (!factCount) return null
          return (
            <details key={name} className="structured-file">
              <summary>{fileLabels[name]} · {factCount} {ui("条记录", "chats")}</summary>
                <ul className="structured-facts">
                  {sections.map((section: any) =>
                    section.facts?.map((fact: any) => (
                      <li key={fact.id} className={fact.status}>
                        <div className="fact-line">
                          <span className="fact-text">{fact.text}</span>{' '}
                          <button type="button" className="fact-forget" onClick={()=>openForget(fact.text)}>{ui('遗忘…','Forget…')}</button>
                        </div>
                        <span className="fact-meta">
                          {fact.date} · {fact.source} · {fact.status}
                        </span>
                      </li>
                    ))
                  )}
                </ul>
            </details>
          )
        })}
      </div>
    </div>
  )
}
