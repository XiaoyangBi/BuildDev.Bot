/**
 * [INPUT]: 项目内待决定事项、正式交付和这台设备上次离开主对话的时间。
 * [OUTPUT]: 带原任务入口的接续简报；仅显式标记消费一条交付。
 * [POS]: 项目主对话标题下方，沿用现有问题、计划与审批交互。
 */
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpen, ChevronDown } from 'lucide-react'
import { ui } from '../appearance'
import { rpc } from '../rpc'
import { ErrorBox, openExternalUrl } from '../components/Primitives'
import { ArtifactDownload } from '../components/ArtifactDownload'
import {MiniApp,isMiniApp} from '../components/MiniApp'

type Active = {kind:'blocked'|'question'|'running'|'progress'; title:string; evidence:string; session_id:string; run_id:string|null}
export type BriefDecision = {kind:'question'|'goal_question'|'approval'|'plan'; id:string; session_id:string; title:string; evidence:string}
type Delivery = {key:string; session_id:string; chat_title:string; title:string; evidence:string; delivered_at:string;
  run_id:string|null; message_id:number|null; artifact_id:string|null; artifact_kind:'file'|'url'|null; source_url:string|null;
  filename:string|null;project_key?:string}
type Brief = {items:Active[]; decisions:BriefDecision[]; deliveries:Delivery[]}

const departureKey = 'builddev:project-hub:last-departure'
function useLastDeparture() {
  const read = () => Number(localStorage.getItem(departureKey)) || 0
  const [departure, setDeparture] = useState(read)
  useEffect(() => {
    let active = false
    const leave = () => {
      if (active) localStorage.setItem(departureKey, String(Date.now()))
      active = false
    }
    const enter = () => {
      if (!active && !document.hidden && document.hasFocus()) {
        setDeparture(read())
        active = true
      }
    }
    const visibility = () => document.hidden ? leave() : enter()
    const frame = requestAnimationFrame(enter)
    window.addEventListener('focus', enter)
    window.addEventListener('blur', leave)
    window.addEventListener('pagehide', leave)
    document.addEventListener('visibilitychange', visibility)
    return () => {
      cancelAnimationFrame(frame)
      leave()
      window.removeEventListener('focus', enter)
      window.removeEventListener('blur', leave)
      window.removeEventListener('pagehide', leave)
      document.removeEventListener('visibilitychange', visibility)
    }
  }, [])
  return departure
}

function BriefGroup({title, children}: {title:string; children:ReactNode[]}) {
  const [all,setAll] = useState(false)
  if (!children.length) return null
  return <section className="brief-group"><h3>{title}</h3>
    {(all ? children : children.slice(0,3))}
    {children.length > 3 && <button className="brief-more" aria-expanded={all} onClick={() => setAll(!all)}>
      {all ? ui('收起','Show less') : ui(`再看 ${children.length-3} 条`,`Show ${children.length-3} more`)}
    </button>}
  </section>
}

export function ProjectBrief({chat, trace, decide, message, busy, resume, library}:{
  chat(id:string):void; trace(id:string):void; decide(item:BriefDecision):void; message(id:number):void; busy:boolean
  resume?():void; library?():void
}) {
  const departure = useLastDeparture()
  const cache = useQueryClient()
  const query = useQuery({queryKey:['project-brief'], queryFn:() => rpc.call<Brief>('project.brief'),
    refetchInterval:30000, refetchOnMount:'always', refetchOnWindowFocus:'always'})
  const [open,setOpen] = useState(false)
  const initialized = useRef(false)
  useEffect(() => {
    if (!initialized.current && query.data && !query.isFetching) {
      initialized.current = true
      if (!busy && (query.data.decisions.length || query.data.deliveries.length)) setOpen(true)
    }
  }, [query.data,query.isFetching,busy])

  const read = useMutation({mutationFn:(key:string) => rpc.call('project.brief.read',{key}),
    onSettled:() => cache.invalidateQueries({queryKey:['project-brief']})})
  const data = query.data
  const decisions = data?.decisions || []
  const deliveries = data?.deliveries || []
  const recent = deliveries.filter(d => !departure || Date.parse(d.delivered_at) >= departure)
  const older = deliveries.filter(d => departure && Date.parse(d.delivered_at) < departure)
  const active = data?.items || []
  const verbs = {question:ui('答复','Reply'),goal_question:ui('去答复','Reply in task'),approval:ui('核对操作','Review action'),plan:ui('查看计划','Review plan')}
  const status = {blocked:ui('受阻','Blocked'),question:ui('待答复','Needs reply'),running:ui('执行中','Running'),progress:ui('进行中','In progress')}
  const decisionCount = ui(`${decisions.length} 项待决定`,`${decisions.length} need your decision`)
  const deliveryCount = ui(`${deliveries.length} 项待查看`,`${deliveries.length} to review`)

  function deliveryRow(d:Delivery) {
    const stamp = new Date(d.delivered_at)
    return <article key={d.key} className="brief-row">
      <small>{d.chat_title} · <time dateTime={d.delivered_at}>{stamp.toLocaleString(undefined,{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})}</time></small>
      {d.artifact_id && <strong>{d.title}</strong>}
      {d.evidence && <p>{d.evidence}</p>}
      <div className="brief-actions">
        {d.artifact_id && d.artifact_kind && isMiniApp({kind:d.artifact_kind,filename:d.filename,project_key:d.project_key}) &&
          <MiniApp id={d.artifact_id} title={d.title} back={()=>chat(d.session_id)}/>}
        {d.message_id !== null && <button onClick={() => {setOpen(false); message(d.message_id!)}}>{ui('查看原文','Read result')}</button>}
        {d.artifact_kind === 'file' && d.artifact_id && <ArtifactDownload id={d.artifact_id}/>}
        {d.source_url && <button onClick={() => openExternalUrl(d.source_url!)}>{ui('打开交付物','Open delivery')}</button>}
        <button onClick={() => d.run_id ? trace(d.run_id) : chat(d.session_id)}>{ui('查看原任务','Open original task')}</button>
        <button className="brief-read" disabled={read.isPending && read.variables===d.key} onClick={() => read.mutate(d.key)}>{ui('标为已看','Mark as seen')}</button>
      </div>
    </article>
  }

  return <section className="return-brief" aria-label={ui('项目接续简报','Project briefing')}>
    <button className="brief-toggle" aria-expanded={open} aria-controls="project-brief-body" onClick={() => {initialized.current=true; setOpen(!open)}}>
      <BookOpen size={15} aria-hidden="true"/><strong>{ui('项目接续简报','Project briefing')}</strong>
      <span>{[decisions.length ? decisionCount : '',deliveries.length ? deliveryCount : ''].filter(Boolean).join(' · ')}</span>
      <ChevronDown size={14} className={open?'expanded':''} aria-hidden="true"/>
    </button>
    {open && <div id="project-brief-body">
      {query.isLoading && <p>{ui('正在读取项目记录…','Reading project records…')}</p>}
      {query.error && <ErrorBox error={query.error}/>}
      {read.error && <ErrorBox error={read.error}/>}
      {data && !decisions.length && !deliveries.length && <p className="brief-empty">{ui('没有待决定的事项，交付也都看完了。','No decisions or unread deliveries.')}</p>}
      {data && (resume || (library && !decisions.length && !deliveries.length)) && <div className="brief-actions">
        {resume && <button onClick={resume}>{ui('接着开发','Pick up this project')}</button>}
        {library && !decisions.length && !deliveries.length && <button onClick={library}>{ui('打开应用库','Open app library')}</button>}
      </div>}
      <BriefGroup title={ui('需要你决定','Needs your decision')}>{decisions.map(item =>
        <article className="brief-row" key={item.kind+'/'+item.id}><small>{item.title}</small><p>{item.evidence}</p>
          <div className="brief-actions"><button onClick={() => {setOpen(false); decide(item)}}>{verbs[item.kind]}</button></div></article>)}</BriefGroup>
      <BriefGroup title={departure ? ui('离开后的新交付','Delivered since you left') : ui('待查看的交付','Deliveries to review')}>{recent.map(deliveryRow)}</BriefGroup>
      <BriefGroup title={ui('此前待查看','Earlier unread deliveries')}>{older.map(deliveryRow)}</BriefGroup>
      {!!active.length && <details className="brief-active"><summary>{ui('活动目标','Active goals')} · {active.length}</summary>
        {active.map(item=><article className="brief-row" key={item.session_id}><small>{status[item.kind]}</small><strong>{item.title}</strong><p>{item.evidence}</p>
          <div className="brief-actions"><button onClick={() => chat(item.session_id)}>{ui('打开任务对话','Open task chat')}</button>
            {item.run_id && <button onClick={() => trace(item.run_id!)}>{ui('查看运行记录','View trace')}</button>}</div></article>)}
      </details>}
    </div>}
  </section>
}
