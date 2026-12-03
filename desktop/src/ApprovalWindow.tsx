/**
 * [INPUT]: 本地化界面文案与 Host 审批队列
 * [OUTPUT]: 独立审批窗；仅在用户确认后回传授权决定
 * [POS]: 与主窗口共享语言和主题，不翻译工具参数。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */
import { ui } from './appearance'
import { useEffect, useMemo, useState } from 'react'
import { CheckCircle2, ShieldAlert, XCircle } from 'lucide-react'
import { approvalFacts, approvalTitle, permissionScopeLabel } from './approvalPresentation'
import {ApprovalObservation} from './components/ApprovalObservation'
import { rpc } from './rpc'
import type { Approval, PermissionScope } from './types'
import { queueDesktopApproval, resolveApproval } from './liveState'

// 独立窗口只处理桌面范围审批，队列按到达顺序逐项展示。
export default function ApprovalWindow() {
  const [queue, setQueue] = useState<Approval[]>([])
  const [busy, setBusy] = useState(false)
  const [scope, setScope] = useState<PermissionScope>('once')
  const target = decodeURIComponent(window.location.hash.split('/')[1] || '')
  const current = target ? queue.find(item => item.id === target) : queue[0]

  useEffect(() => {
    rpc.connect()
    const load = () => rpc.call<{approvals:Approval[]}>('approval.list',{status:'pending',limit:50})
      .then(result=>setQueue(result.approvals.filter(item=>item.ui_scope==='desktop'||item.tool_name.startsWith('computer_'))))
      .catch(()=>setQueue([]))
    void load()
    const required = rpc.on('approval.required',(approval:Approval)=>setQueue(items=>queueDesktopApproval(items,approval)))
    const resolved = rpc.on('approval.resolved',(approval:Approval)=>setQueue(items=>resolveApproval(items,approval.id)))
    return()=>{required();resolved()}
  },[])

  const summary=useMemo(()=>current?JSON.stringify(current.arguments,null,2):'', [current])
  const decide=async(yes:boolean)=>{
    if(!current||busy)return
    setBusy(true)
    try{await rpc.call(yes?'approval.approve':'approval.deny',{approval_id:current.id,scope:yes?scope:'once'});setQueue(items=>resolveApproval(items,current.id));setScope('once')}
    finally{setBusy(false)}
  }
  if(!current)return <main className="approval-window empty-window"><CheckCircle2/><strong>{ui("没有待处理的电脑操作", "No pending computer actions")}</strong><p>{ui("窗口可以安全关闭。", "You can close this window.")}</p></main>
  return <main className="approval-window">
    <header><span><ShieldAlert size={19}/></span><div><strong>{ui("允许 BuildDev.Bot 操作这台电脑？", "Allow BuildDev.Bot to control this computer?")}</strong><small>{queue.length>1?`${ui("另有 ", "Plus ")}${queue.length-1}${ui(" 项等待处理", " waiting")}`:ui("请检查本次操作", "Review this action")}</small></div></header>
    <section><h1>{approvalTitle(current)}</h1><p>{current.reason}</p><p>{ui("记住授权仅适用于工具和完整参数都相同的操作；换一个命令或内容需要重新审批。", "Saved approval applies only to this tool with these exact arguments. Changed commands require approval.")}</p><code>{current.tool_name}</code><dl className="approval-facts">{approvalFacts(current.arguments).map(([key,value])=><div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl><details><summary>{ui("查看原始参数", "Show raw arguments")}</summary><pre>{summary}</pre></details></section>
    <ApprovalObservation key={current.id} approval={current}/>
    <footer><select value={scope} onChange={event=>setScope(event.target.value as PermissionScope)} aria-label={ui("允许范围", "Permission scope")}>{(current.available_scopes||['once']).map(item=><option key={item} value={item}>{permissionScopeLabel(item)}</option>)}</select><button disabled={busy} onClick={()=>decide(false)}><XCircle size={15}/>{ui("拒绝", "Deny")}</button><button className="primary" disabled={busy} onClick={()=>decide(true)}><CheckCircle2 size={15}/>{ui("允许", "Allow")}</button></footer>
  </main>
}
