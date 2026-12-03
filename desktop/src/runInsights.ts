/**
 * [INPUT]: Host 返回的 Trace 与当前界面语言
 * [OUTPUT]: 步骤、活动、流出分类、用量格式与本地下载文件
 * [POS]: RunExplorer 的展示边界；导出保留原始载荷。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */
import { ui } from './appearance'
import type { ContextSnapshot, TraceEvent, RunTracePayload } from './types'

export function traceDownload(snapshot: RunTracePayload) {
  return {
    filename: `BuildDev.Bot-trace-${snapshot.trace.run_id}.json`,
    blob: new Blob([JSON.stringify(snapshot, null, 2)], {type: 'application/json'}),
  }
}

export interface ContextStep {
  step:number
  context:ContextSnapshot
  eventTime:string
}

export type OutflowCategory = 'external' | 'local' | 'ambiguous'

export interface OutflowEntry {
  eventId:string
  step:number
  time:string
  toolName:string
  category:OutflowCategory
  destination:string
  payloadBytes:number
  hasSuspiciousContent:boolean
  arguments:Record<string, unknown>
  success:boolean
}

/**
 * 按工具名判断数据是否流出宿主。
 * external: 明确向公网发送数据（web_search、http_request、artifact_publish 的 url 分支）。
 * local: 仅读写本地文件、数据库或宿主状态。
 * ambiguous: 可能通过 shell/MCP 间接对外，需要人工确认。
 */
export function classifyOutflow(toolName: string, args: Record<string, unknown>): { category: OutflowCategory; destination: string } {
  switch (toolName) {
    case 'social_read':
      return {category:'external',destination:'api.tikhub.io'}
    case 'web_search':
      return { category: 'external', destination: ui("tavily.com / duckduckgo.com (搜索)", "tavily.com / duckduckgo.com (search)") }
    case 'web_fetch':
    case 'http_request':
      return { category: 'external', destination: String(args.url || ui("未知 URL", "Unknown URL")) }
    case 'artifact_publish':
      return args.url
        ? { category: 'external', destination: String(args.url) }
        : { category: 'local', destination: ui("本地工作区文件", "Local file") }
    case 'shell':
      return { category: 'ambiguous', destination: ui("Shell 命令（可能含 curl/wget）", "Shell command (may use curl or wget)") }
    default:
      if (toolName.startsWith('mcp__') || toolName.includes('mcp')) {
        return { category: 'ambiguous', destination: `${ui("MCP 工具: ", "MCP tool: ")}${toolName}` }
      }
      if (toolName.startsWith('computer_')) {
        return { category: 'local', destination: ui("本地桌面自动化", "Local desktop") }
      }
      return { category: 'local', destination: ui("本地（文件/数据库/状态）", "Local files, database or state") }
  }
}

/** 扫描工具参数中是否出现疑似密钥或令牌字段名。 */
export function hasSuspiciousFields(args: Record<string, unknown>): boolean {
  const flat = JSON.stringify(args).toLowerCase()
  return /api[_-]?key|secret|token|password|auth|credential|private[_-]?key/.test(flat)
}

export function outflowEntries(events: TraceEvent[]): OutflowEntry[] {
  const results = new Map<string, { success: boolean }>()
  for (const event of events) {
    if (event.type === 'tool_result' && event.tool_result?.tool_call_id) {
      results.set(event.tool_result.tool_call_id, { success: Boolean(event.tool_result.success) })
    }
  }
  const entries: OutflowEntry[] = []
  for (const event of events) {
    if (event.type !== 'tool_call' || !event.tool_call) continue
    const args = (event.tool_call.arguments || {}) as Record<string, unknown>
    const { category, destination } = classifyOutflow(event.tool_call.name, args)
    if (category === 'local') continue
    entries.push({
      eventId: event.event_id,
      step: traceStep(event),
      time: event.event_time,
      toolName: event.tool_call.name,
      category,
      destination,
      payloadBytes: JSON.stringify(args).length,
      hasSuspiciousContent: hasSuspiciousFields(args),
      arguments: args,
      success: results.get(event.tool_call.id || '')?.success ?? false,
    })
  }
  return entries
}

export interface ActivityEntry {
  id:string
  time:string
  step:number
  title:string
  description:string
  tone:'normal'|'success'|'warning'|'danger'
}

// Run Trace 的纯展示映射放在这里，避免页面组件重复解释事件结构。
export function traceStep(event:TraceEvent):number {
  return typeof event.step==='number'&&event.step>0?event.step:0
}

export function contextSteps(events:TraceEvent[]):ContextStep[] {
  return events.filter(event=>event.type==='context_prepared'&&event.context)
    .map(event=>({step:traceStep(event),context:event.context!,eventTime:event.event_time}))
    .sort((left,right)=>left.step-right.step)
}

export function eventCategory(event:TraceEvent):'model'|'tools'|'approval'|'context'|'memory' {
  if(event.type.includes('approval'))return 'approval'
  if(event.type.includes('tool'))return 'tools'
  if(event.type.includes('context')||event.type.includes('budget'))return 'context'
  if(event.type.includes('memory')||event.type.includes('post_run')||event.type==='auxiliary_model_completed')return 'memory'
  return 'model'
}

export function eventTitle(event:TraceEvent):string {
  const labels:Record<string,string>={
    agent_started:ui("运行开始", "Run started"),agent_completed:ui("运行完成", "Run completed"),agent_failed:ui("运行失败", "Run failed"),run_recovered:ui("从检查点恢复", "Resumed from checkpoint"),
    context_prepared:ui("上下文已准备", "Context prepared"),assistant_message:ui("模型回复", "Model response"),
    tool_call:ui("调用工具", "Tool call"),tool_result:ui("工具返回", "Tool result"),
    approval_requested:ui("等待审批", "Awaiting approval"),approval_resolved:ui("审批已处理", "Approval resolved"),
    run_budget_warning:ui("接近运行预算", "Approaching budget"),run_budget_finalizing:ui("准备结束运行", "Finalizing run"),run_budget_exceeded:ui("运行预算超限", "Budget exceeded"),
    auxiliary_model_completed:ui("辅助模型完成", "Background model finished"),post_run_started:ui("运行后处理开始", "Post-run work started"),
    post_run_completed:ui("运行后处理完成", "Post-run work completed"),post_run_failed:ui("运行后处理失败", "Post-run work failed"),
  }
  return labels[event.type]||event.type.replaceAll('_',' ')
}

export function activityEntries(events:TraceEvent[]):ActivityEntry[] {
  const toolNames=new Map<string,string>()
  for(const event of events){
    if(event.tool_call?.id)toolNames.set(event.tool_call.id,event.tool_call.name)
  }
  const entries:ActivityEntry[]=[]
  for(const event of events){
    let description=''
    let tone:ActivityEntry['tone']='normal'
    let title=eventTitle(event)
    switch(event.type){
      case 'agent_started':description=ui("Agent 已接收任务。", "Task received.");break
      case 'run_recovered':description=`${ui("沿用之前 ", "Resumed with ")}${event.inherited_model_calls||0}${ui(" 次模型调用与 ", " calls and ")}${formatTokens((event.inherited_usage as {total_tokens?:number}|undefined)?.total_tokens)}${ui(" tokens 的运行预算。", " tokens used.")}`;break
      case 'context_prepared':
        if(!event.context?.compacted)continue
        description=`${ui("输入从 ", "Input compacted from ")}${formatTokens(event.context.original_estimated_tokens)}${ui(" 压缩到 ", " to ")}${formatTokens(event.context.prepared_input_tokens)}${ui(" tokens；移除 ", " tokens; dropped ")}${event.context.dropped_messages}${ui(" 条较早消息。", " earlier messages.")}`
        tone='warning';break
      case 'assistant_message':
        description=event.message?.tool_calls?.length
          ?`${ui("模型选择了 ", "Selected ")}${event.message.tool_calls.length}${ui(" 个工具；本步使用 ", " tools; used ")}${formatTokens(event.usage?.total_tokens)}${ui(" tokens。", " tokens.")}`
          :`${ui("模型给出回复；本步使用 ", "Model replied; used ")}${formatTokens(event.usage?.total_tokens)}${ui(" tokens。", " tokens.")}`
        break
      case 'tool_call':title=`${ui("调用 ", "Call ")}${event.tool_call?.name||ui("工具", "Tools")}`;description=ui("正在执行工具操作。", "Executing tool.");break
      case 'tool_result':{
        const result=event.tool_result
        title=`${result?.success?ui("完成", "Completed"):ui("失败", "Failed")} · ${result?.tool_name||toolNames.get(result?.tool_call_id||'')||ui("工具", "Tools")}`
        description=`${ui("耗时 ", "Duration: ")}${formatDuration(result?.duration_ms)}${result?.success?'':`；${result?.error||ui("执行失败", "Execution failed")}`}`
        tone=result?.success?'success':'danger';break
      }
      case 'approval_requested':description=`${String(event.tool_name||ui("工具", "Tools"))}${ui(" 需要用户允许。", " requires approval.")}`;tone='warning';break
      case 'approval_resolved':description=`${String(event.tool_name||ui("工具", "Tools"))}：${String(event.approval_status||ui("已处理", "Resolved"))}。`;tone=event.approval_status==='approved'?'success':'warning';break
      case 'run_budget_warning':case 'run_budget_finalizing':case 'run_budget_exceeded':
        description=`${ui("原因：", "Reason: ")}${event.run_budget_reason==='model_calls'?ui("模型调用次数", "Model calls"):ui("Token 用量", "Token usage")}${ui("；已用 ", "; used ")}${formatTokens(event.run_budget_chargeable_tokens as number)}${ui(" tokens、", " tokens, ")}${event.run_budget_model_calls}${ui(" 次调用。", " calls.")}`
        tone=event.type==='run_budget_exceeded'?'danger':'warning';break
      case 'auxiliary_model_completed':
        description=`${roleLabel(event.role)}${ui("使用 ", " used ")}${formatTokens(event.usage?.total_tokens)}${ui(" tokens。", " tokens.")}`;break
      case 'agent_completed':description=ui("任务已完成。", "Task complete.");tone='success';break
      case 'agent_failed':description=typeof event.error==='object'?event.error?.message||ui("运行失败。", "Run failed."):String(event.error||ui("运行失败。", "Run failed."));tone='danger';break
      case 'post_run_started':description=ui("正在整理记忆和可复用经验。", "Reviewing memories and reusable lessons.");break
      case 'post_run_completed':description=ui("运行后处理已完成。", "Post-run work complete.");tone='success';break
      case 'post_run_failed':description=typeof event.error==='object'?event.error?.message||ui("运行后处理失败。", "Post-run work failed."):String(event.error||ui("运行后处理失败。", "Post-run work failed."));tone='danger';break
      default:continue
    }
    entries.push({id:event.event_id,time:event.event_time,step:traceStep(event),title,description,tone})
  }
  return entries
}

export function roleLabel(role?:string):string {
  return ({context_summary:ui("上下文摘要", "Context summary"),memory_reflection:ui("记忆反思", "Memory reflection"),skill_learning:ui("技能学习", "Skill learning")} as Record<string,string>)[role||'']||ui("辅助模型", "Background model")
}

export function formatTokens(value:number|null|undefined):string {
  return value===null||value===undefined?ui("未提供", "Not reported"):new Intl.NumberFormat('zh-CN').format(value)
}

export function formatDuration(milliseconds:number|null|undefined):string {
  if(milliseconds===null||milliseconds===undefined)return ui("未知", "Unknown")
  return milliseconds<1000?`${milliseconds} ms`:`${(milliseconds/1000).toFixed(1)} s`
}
