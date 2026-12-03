/**
 * [INPUT]: 原始工具参数、授权范围与界面语言
 * [OUTPUT]: 可读审批标题、字段与授权范围
 * [POS]: 只翻译操作标签，不改变参数内容。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */
import { ui } from './appearance'
import type { Approval, PermissionScope } from './types'

const toolLabels: Record<string, string> = {
  computer_click: '点击界面元素',
  computer_type: '向应用输入文字',
  computer_key: '发送键盘按键',
  computer_open_app: '打开应用',
  computer_focus_window: '切换窗口',
  write_file: '写入工作区文件',
  shell_execute: '运行命令',
  shell: '运行命令',
  github_comment: '发表评论',
  browser_use: '操作网页',
  mcp_connect: '添加 MCP 连接',
}

const scopeLabels: Record<PermissionScope, string> = {
  once: '仅本次',
  run: '本次运行',
  conversation: '当前会话',
  global: '始终允许',
}

// 将工具名和目标整理成人能直接核对的审批标题。
export function approvalTitle(approval: Pick<Approval, 'tool_name'|'arguments'>): string {
  const base = toolLabels[approval.tool_name] || approval.tool_name.replaceAll('_', ' ')
  const args = approval.arguments
  const target = (approval.tool_name === 'mcp_connect' && args.name) ||
    (approval.tool_name === 'github_comment' && args.repo && `${args.repo} #${args.number}`) ||
    args.path || args.app || args.host || args.url_origin || args.ref || args.element_ref || args.window_ref
  const label = ui(base, approval.tool_name.replaceAll('_', ' '))
  return target ? `${label}${ui('：', ': ')}${String(target)}` : label
}

export function approvalFacts(argumentsValue: Record<string, unknown>): Array<[string, string]> {
  const friendly: Record<string, string> = { path:'路径', app:'应用', host:'主机', method:'方式', text:'输入内容', key:'按键', url:'网址', url_origin:'来源', server_name:'服务', name:'名称', transport:'传输协议', command:'启动命令', args:'启动参数', call_timeout_seconds:'调用超时（秒）', description:'说明' }
  return Object.entries(argumentsValue)
    .filter(([key,value]) => ['string','number','boolean'].includes(typeof value) || (key === 'args' && Array.isArray(value)))
    .slice(0, 8)
    .map(([key,value]) => [ui(friendly[key] || key, key), key === 'text' ? redactText(String(value)) : Array.isArray(value) ? JSON.stringify(value) : String(value)])
}

export function approvalReason(approval:Approval) {
  const reason=approval.reason?.trim()
  return reason && reason!==toolLabels[approval.tool_name] && !approvalTitle(approval).includes(reason) ? reason : ''
}

export function permissionScopeLabel(scope: PermissionScope): string {
  return ui(scopeLabels[scope], {once:'Just once', run:'This run', conversation:'This chat', global:'Always allow'}[scope])
}

function redactText(value: string): string {
  if (value.length <= 80) return value
  return `${value.slice(0, 77)}…`
}
