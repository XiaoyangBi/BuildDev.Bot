import {useState} from 'react'
import {computerScreenshotUrl} from '../apiConfig'
import {ui} from '../appearance'
import type {Approval} from '../types'

export function ApprovalObservation({approval}:{approval:Approval}) {
  const [open,setOpen] = useState(false)
  const [failed,setFailed] = useState(false)
  const id = approval.arguments.observation_id
  if (!approval.tool_name.startsWith('computer') || typeof id!=='string' || !id) return null
  return <details className="approval-observation" onToggle={event=>setOpen(event.currentTarget.open)}>
    <summary>{ui('核对操作前截图','Inspect screen before action')}</summary>
    {open && (failed ? <p>{ui('这次观察没有可用截图。','No screenshot is available for this observation.')}</p> :
      <img src={computerScreenshotUrl(id)} onError={()=>setFailed(true)} alt={ui('此操作引用的桌面截图','Desktop observation referenced by this action')}/>)}
  </details>
}
