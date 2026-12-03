/**
 * [INPUT]: Host 的待审批查询与缺钥标记。
 * [OUTPUT]: 单次允许或拒绝；密钥不进入查询缓存或聊天草稿。
 * [POS]: 聊天和审批中心共享的 TikHub 授权表单。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */
import {useRef,useState} from 'react'
import {useQueryClient} from '@tanstack/react-query'
import {ui} from '../appearance'
import {rpc} from '../rpc'
import {openExternalUrl} from '../components/Primitives'
import type {Approval} from '../types'

export function SocialApproval({item}:{item:Approval}){
  const field=useRef<HTMLInputElement>(null)
  const [replace,setReplace]=useState(false)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const qc=useQueryClient()
  async function decide(yes:boolean){
    setBusy(true);setError('')
    try {
      await rpc.call(yes?'approval.approve':'approval.deny',{approval_id:item.id,scope:'once',
        ...(yes && field.current ? {tikhub_key:field.current.value.trim()} : {})})
      if(field.current)field.current.value=''
      await qc.invalidateQueries({queryKey:['approvals']})
    } catch(e){setError(String(e))} finally {setBusy(false)}
  }
  return <form className="developer-intro" onSubmit={e=>{e.preventDefault();void decide(true)}}>
    <strong>{ui('使用 TikHub 查询公开内容','Search public content with TikHub')}</strong>
    <p>{[item.arguments.platform,item.arguments.action,item.arguments.value].map(String).join(' · ')}</p>
    {item.needs_tikhub_key || replace ? <>
      <label>TikHub API Key <input ref={field} type="password" autoComplete="off" required maxLength={4096} spellCheck={false}/></label>
      <button type="button" onClick={()=>openExternalUrl('https://user.tikhub.io/')}>{ui('打开 TikHub 控制台','Open TikHub dashboard')}</button>
      <p>{ui('请在 TikHub 控制台创建 API Key，填在这里，不要发到聊天里。仅在本次 Host 运行期间保留。','Create an API key in the TikHub dashboard and enter it here, not in chat. It stays in memory until the host stops.')}</p>
    </> : <button type="button" onClick={()=>setReplace(true)}>{ui('更换密钥','Change API key')}</button>}
    <p>{ui('允许后将发送上方查询，TikHub 可能按次计费。','Allowing sends the query above. TikHub may charge per request.')}</p>
    <button disabled={busy} type="button" onClick={()=>void decide(false)}>{ui('拒绝','Deny')}</button>
    <button disabled={busy} className="primary">{ui('允许本次查询','Allow this query')}</button>
    {error && <p role="alert">{error}</p>}
  </form>
}
