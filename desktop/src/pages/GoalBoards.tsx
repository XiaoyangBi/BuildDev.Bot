import {useState} from 'react'
import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query'
import {rpc} from '../rpc'
import {ui} from '../appearance'
import {ErrorBox} from '../components/Primitives'
import {FilePreview} from '../components/ChatFiles'
import {MiniApp,isMiniApp} from '../components/MiniApp'
import {TrackingRecords,type TrackedGoal} from '../components/TrackingRecords'
import {ArtifactDownload} from '../components/ArtifactDownload'
import {useConfirmAction} from '../ConfirmDialog'
import type {Artifact,Approval,RunQuestion} from '../types'

type Stage={title:string;due:string;done:boolean}
type Goal=TrackedGoal & {template?:string;handoff?:Record<string,string>;session_id:string;instruction:string;next_run_at?:string;cadence_days?:number;stages?:Stage[];history:{kind:string;content:string;at:string}[]}

export function GoalBoards({chat,openChat}:{chat?:string;openChat(id:string):void}) {
  const query=useQuery({queryKey:['goal-boards',chat||'all'],queryFn:()=>rpc.call<{goals:Goal[]}>('goal.boards',chat?{conversation_id:chat}:{}),refetchInterval:30000})
  if(query.error)return <ErrorBox error={query.error}/>
  if(!query.data?.goals.length)return null
  return <section className={chat?'output-strip':'boards-list'}>{query.data.goals.map(g=><GoalDetail key={g.id} goal={g} chat={chat} openChat={openChat}/>)}</section>
}

function GoalDetail({goal:g,chat,openChat}:{goal:Goal;chat?:string;openChat(id:string):void}) {
  const [expanded,setExpanded]=useState(!!chat && !!g.template)
  const [entry,setEntry]=useState(''),[detail,setDetail]=useState(''),[requestKey,setRequestKey]=useState(()=>crypto.randomUUID())
  const cache=useQueryClient()
  const confirm=useConfirmAction()
  const refresh=()=>{void cache.invalidateQueries({queryKey:['goal-boards']});void cache.invalidateQueries({queryKey:['automations']})}
  const stop=useMutation({mutationFn:()=>rpc.call('goal.stop',{goal_id:g.id}),onSettled:refresh})
  const info=useQuery({queryKey:['goal-details',g.session_id],enabled:expanded,refetchInterval:15000,queryFn:async()=>{
    const [questions,approvals,files]=await Promise.all([
      rpc.call<{questions:RunQuestion[]}>('question.list',{conversation_id:g.session_id}),
      rpc.call<{approvals:Approval[]}>('approval.list',{status:'pending',limit:500}),
      rpc.call<{artifacts:Artifact[]}>('artifact.list',{conversation_id:g.session_id,limit:100})])
    return {decisions:[...questions.questions.map(q=>q.question),...approvals.approvals.filter(a=>a.conversation_id===g.session_id).map(a=>a.reason)],files:files.artifacts}
  }})
  const add=useMutation({mutationFn:()=>rpc.call('goal.add_record',{conversation_id:g.session_id,title:entry,detail,request_id:requestKey}),
    onSuccess:()=>{setEntry('');setDetail('');setRequestKey(crypto.randomUUID());refresh();void cache.invalidateQueries({queryKey:['discover']})}})
  const stages=g.stages||[]
  const done=stages.filter(s=>s.done).length
  const overdue=stages.find(s=>!s.done && new Date(s.due+'T23:59:59')<new Date())
  const current=stages.find(s=>!s.done)
  const status=g.status==='stopped'?ui('已停止','Stopped'):g.status==='completed'?ui('已完成','Completed'):ui('跟进中','Active')
  return <details open={expanded} onToggle={e=>setExpanded(e.currentTarget.open)}><summary>{chat?ui('项目进展与产物','Project progress and outputs'):g.title} · {status}</summary>
    {expanded && <article className="goal-board"><h3>{g.title}</h3><p>{g.instruction}</p>
      {g.handoff && <details><summary>{ui('任务交接单','Task handoff')}</summary><dl>{Object.entries(g.handoff).map(([k,v])=><div key={k}><dt>{{inputs:ui('输入','Inputs'),scope:ui('工作范围','Scope'),exclusions:ui('排除项','Exclusions'),deliverable:ui('交付内容','Deliverable'),acceptance:ui('验收标准','Acceptance')}[k]}</dt><dd>{v}</dd></div>)}</dl></details>}
      {stages.length>0 && <><strong>{ui('阶段进度','Milestones')} · {done}/{stages.length}</strong><progress max={stages.length} value={done}/>
        {overdue && g.status==='active' && <small>{ui('已晚于计划','Behind plan')} · {overdue.title}</small>}
        {current && <small>{ui('当前阶段','Current stage')} · {current.title}</small>}
        <ol>{stages.map((s,i)=><li key={i}>{s.done?'✓ ':''}{s.title} · {s.due}</li>)}</ol></>}
      {g.next_run_at && <small>{ui('下次汇报','Next report')} · {new Date(g.next_run_at).toLocaleString()}</small>}
      {g.history.slice(-3).map((h,i)=><p key={i}>{h.content}</p>)}
      {info.data?.decisions.map((d,i)=><button key={i} onClick={()=>openChat(g.session_id)}>{ui('等你决定','Your decision')} · {d}</button>)}
      {info.data?.files.map(f=><div key={f.id}>{f.kind==='file'?<>{isMiniApp(f)?<MiniApp id={f.id} title={f.title} label={f.title} back={()=>openChat(g.session_id)}/>:<><FilePreview id={f.id} name={f.filename||f.title}/>{f.title}</>}<ArtifactDownload id={f.id}/></>:<a href={f.source_url||undefined} target="_blank" rel="noreferrer">{f.title}</a>}</div>)}
      {g.template && g.status==='active' && <form className="discovery-sources" onSubmit={e=>{e.preventDefault();add.mutate()}}>
        <label>{g.template==='job-tracker'?ui('职位','Role'):g.template==='contact-log'?ui('联系人','Contact'):ui('文章','Article')} <input required maxLength={180} value={entry} onChange={e=>setEntry(e.target.value)}/></label>
        <label>{ui('进展或笔记','Status or note')} <input maxLength={500} value={detail} onChange={e=>setDetail(e.target.value)}/></label>
        <button disabled={!entry.trim()||add.isPending}>{ui('添加记录','Add record')}</button>{add.error&&<ErrorBox error={add.error}/>}
      </form>}
      <TrackingRecords goal={g}/>
      <div className="reply-options"><button onClick={()=>openChat(g.session_id)}>{ui('在对话里发指令','Message this project')}</button>
        {g.status==='active' && <button disabled={stop.isPending} onClick={()=>void confirm({title:ui('停止跟进这个目标？','Stop this goal?'),message:ui('当前跟进和后续周报会停止，已有记录可继续查阅。','Current work and future reviews will stop. Your records stay available.'),confirmLabel:ui('停止目标','Stop goal'),destructive:true}).then(yes=>yes&&stop.mutate())}>{ui('停止目标','Stop goal')}</button>}</div>
      {(stop.error||info.error) && <ErrorBox error={stop.error||info.error}/>}
    </article>}
  </details>
}
