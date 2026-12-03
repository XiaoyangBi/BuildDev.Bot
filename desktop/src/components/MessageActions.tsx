import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, Copy, Pencil, Undo2 } from 'lucide-react'
import { ui } from '../appearance'
import { useConfirmAction } from '../ConfirmDialog'
import { rpc, RpcError } from '../rpc'
import type { Message } from '../types'

async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    return
  } catch {
    // Embedded or non-secure web views may only support the selection-based API.
    const previous = document.activeElement
    const field = document.createElement('textarea')
    field.value = text
    field.style.cssText = 'position:fixed;left:-9999px;top:0'
    document.body.append(field)
    try {
      field.select()
      if (!document.execCommand('copy')) throw new Error('copy unavailable')
    } finally {
      field.remove()
      if (previous instanceof HTMLElement) previous.focus({preventScroll:true})
    }
  }
}

export function CopyMessage({text}: {text:string}) {
  const [state, setState] = useState<'idle'|'copied'|'error'>('idle')
  useEffect(() => {
    if (state === 'idle') return
    const timer = window.setTimeout(() => setState('idle'), 2400)
    return () => window.clearTimeout(timer)
  }, [state])
  const label = ui('复制消息','Copy message')
  return <>
    <button type="button" title={label} aria-label={label}
      onClick={async () => {try {await copyText(text); setState('copied')} catch {setState('error')}}}>
      {state === 'copied' ? <Check size={15}/> : <Copy size={15}/>}
    </button>
    {state !== 'idle' && <small role="status">{state === 'copied' ? ui('已复制','Copied') :
      ui('复制失败，请选中文字复制。','Select the text to copy it manually.')}</small>}
  </>
}

type Change = {action:'edit'|'withdraw'; revision:number; content?:string; confirmedStop?:string|null}

export function MessageActions({message, chat, activeRun, children}: {message:Message; chat?:string; activeRun?:string|null; children:ReactNode}) {
  const confirm = useConfirmAction()
  const cache = useQueryClient()
  const editButton = useRef<HTMLButtonElement>(null)
  const [editor, setEditor] = useState<{text:string; revision:number}|null>(null)
  function closeEditor() {
    setEditor(null)
    requestAnimationFrame(() => editButton.current?.focus({preventScroll:true}))
  }
  const change = useMutation({
    mutationFn: async ({confirmedStop, ...input}:Change) => {
      const save = () => rpc.call('conversation.message_change', {conversation_id:chat, message_id:message.id, ...input})
      try { return await save() }
      catch (error) {
        const details = error instanceof RpcError ? error.data : null
        const runId = details && typeof details === 'object' && 'active_run_id' in details && typeof details.active_run_id === 'string' && details.active_run_id
        if (!runId) throw error
        const proceed = runId === confirmedStop || await confirm({
          title:ui('停止当前回复？','Stop the current reply?'),
          message:ui('助手正在使用当前对话。停止后将应用这次更改，已经执行的操作会保留。','The assistant is using this chat. Stop this reply to apply your change. Completed actions will be kept.'),
          confirmLabel:input.action==='withdraw' ? ui('停止并撤回','Stop and withdraw') : ui('停止并保存','Stop and save'),
        })
        if (!proceed) return null
        await rpc.call('run.interrupt',{run_id:runId})
        return save()
      }
    },
    onSuccess: result => {if (result && editor) closeEditor()},
    onSettled: () => cache.invalidateQueries({queryKey:['conversation',chat]}),
  })
  async function withdraw() {
    const revision = message.revision || 0
    if (await confirm({title:activeRun ? ui('停止回复并撤回这条消息？','Stop the reply and withdraw this message?') : ui('撤回这条消息？','Withdraw this message?'),
      message:ui('这条消息和附件会从对话中撤回，已有回复和已执行的操作会保留。','Remove this message and its attachments from the chat. Earlier replies and completed actions will be kept.'),
      confirmLabel:activeRun ? ui('停止并撤回','Stop and withdraw') : ui('撤回','Withdraw'), destructive:true})) {
      change.mutate({action:'withdraw',revision,confirmedStop:activeRun})
    }
  }
  const editLabel = ui('修改消息','Edit message')
  const withdrawLabel = ui('撤回消息','Withdraw message')
  const own = !!chat && message.id != null && message.role === 'user' && !message.message_context
  return <div className="chat-message-group" data-author={message.role}>
    {editor ? <form className="message-editor" onSubmit={event=>{
      event.preventDefault()
      if (editor.text.trim() && !change.isPending) change.mutate({action:'edit',revision:editor.revision,content:editor.text})
    }}>
      <label>{editLabel}<textarea autoFocus value={editor.text} disabled={change.isPending} onChange={e=>setEditor({...editor,text:e.target.value})}
        onKeyDown={e=>{if(e.nativeEvent.isComposing)return
          if(e.key==='Escape' && !change.isPending) {e.preventDefault();closeEditor()}
          if(e.key==='Enter' && (e.ctrlKey||e.metaKey)){e.preventDefault();e.currentTarget.form?.requestSubmit()}
        }}/></label>
      <div><button type="button" disabled={change.isPending} onClick={closeEditor}>{ui('取消','Cancel')}</button>
        <button className="primary" disabled={change.isPending || !editor.text.trim()}>{ui('保存修改','Save changes')}</button></div>
    </form> : <>
      {children}
      <div className="chat-message-actions" role="group" aria-label={ui('消息操作','Message actions')}>
        {!!message.revision && <small className="edited-mark">{ui('已修改','Edited')}</small>}
        {message.content && <CopyMessage text={message.content}/>}
        {own && <>
          <button type="button" ref={editButton} aria-label={editLabel} title={editLabel} disabled={change.isPending}
            onClick={()=>{change.reset();setEditor({text:message.content || '',revision:message.revision || 0})}}><Pencil size={15}/></button>
          <button type="button" aria-label={withdrawLabel} title={withdrawLabel} disabled={change.isPending}
            onClick={()=>void withdraw()}><Undo2 size={15}/></button>
        </>}
      </div>
    </>}
    {change.error && <small role="alert" className="form-error">{change.error.message}</small>}
  </div>
}
