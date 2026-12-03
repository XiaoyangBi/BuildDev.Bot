import {ui} from '../appearance'
import {statusLabel} from '../domain/status'
import type {Conversation, Message} from '../types'

export type BackgroundJob = {id:string; run_id:string; call_id?:string; name:string; status:string; output:string}

export function toolLabel(name:string) {
  const labels: Record<string,string> = {
    read_file:ui('读取文件','Read file'), list_files:ui('浏览目录','List files'),
    shell:ui('运行命令','Run command'), web_fetch:ui('读取网页','Read page'),
    web_search:ui('搜索网页','Search web'), write_file:ui('写入文件','Write file'),
    browser_use:ui('操作网页','Use browser'), github_comment:ui('发表评论','Post comment'),
  }
  return labels[name] || name.replaceAll('_',' ')
}

export function conversationProgress(chat:Conversation) {
  const p = chat.progress
  if (p?.approval_tool) return ui('等你确认 · ','Review · ') + toolLabel(p.approval_tool)
  if (p?.needs_reply) return ui('等你答复','Needs your reply')
  if (p?.needs_plan) return ui('等你确认计划','Review plan')
  if (p?.running_tool) return ui('进行中 · ','Working · ') + toolLabel(p.running_tool)
  if (p?.run_status === 'completed' && p.delivery) return ui('已交付 · ','Delivered · ') + p.delivery
  if (p?.run_status) return statusLabel(p.run_status)
  return chat.message_count ? ui('可接着聊','Continue conversation') : ui('尚未开始','New conversation')
}

type ReadRecord = {path:string; output:string}
// Older tool messages carry a call ID but no run ID. Only pair them with an
// earlier call in this chat, then attach the reads to the next answer in that run.
export function readsByAnswer(messages:Message[], jobs:BackgroundJob[]) {
  const calls = new Map<string,{run:string;path:string}>()
  const byRun = new Map<string,ReadRecord[]>()
  const answers = new Map<number,ReadRecord[]>()
  const detached = new Map(jobs.map(job=>[job.run_id+'/'+job.call_id,job]))
  const filenames = new Map<string,string>()
  for (const message of messages) {
    if (message.withdrawn) continue
    for (const file of message.files || []) if (file.path) filenames.set(file.path,file.name)
    const run = message.run_id
    if (run && message.role==='assistant') {
      for (const call of message.tool_calls || []) {
        if (call.name==='read_file') {
          const path = String(call.arguments?.path || '')
          calls.set(call.id,{run,path:filenames.get(path) || path})
        }
      }
      if (!message.tool_calls?.length && message.content?.trim() && message.id && byRun.has(run)) {
        answers.set(message.id,byRun.get(run)!)
        byRun.delete(run)
      }
    }
    if (message.role!=='tool' || message.name!=='read_file' || !message.tool_call_id) continue
    const call = calls.get(message.tool_call_id)
    if (!call || (run && run!==call.run)) continue
    calls.delete(message.tool_call_id)
    const job = detached.get(call.run+'/'+message.tool_call_id)
    const output = job ? job.output : message.content
    if (!output || output.startsWith('Background job ') || output.startsWith('Skipped before execution')) continue
    const records = byRun.get(call.run) || []
    records.push({path:call.path,output})
    byRun.set(call.run,records)
  }
  return answers
}
