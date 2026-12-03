/**
 * [INPUT]: 依赖 react、lucide-react 图标与 ../domain/status 的 statusLabel、statusTone
 * [OUTPUT]: 导出 Page、Empty、Busy、ErrorBox、StatusBadge、ToastTray、openExternalUrl、formatBytes 与 Toast 类型
 * [POS]: desktop/src/components 的基础 UI 原语库；所有业务页面共享此处的壳层与状态胶囊
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { ui } from '../appearance'
import { createContext, useContext, type ReactNode } from 'react'
import { AlertCircle, CircleCheck, RefreshCw, X, Zap } from 'lucide-react'
import { statusLabel, statusTone } from '../domain/status'

export type Toast = {
  id: number
  message: string
  tone: 'success' | 'danger' | 'info'
  detail?: {text:string; title?:string}
}

export type ShowToast = (message:string, tone:Toast['tone'], detail?:Toast['detail']) => void
export const ToastContext = createContext<ShowToast | null>(null)
export function useToast() {
  const show = useContext(ToastContext)
  if (!show) throw new Error('Toast provider is missing')
  return show
}

export function Page({
  title,
  subtitle,
  actions,
  bodyClassName,
  children,
}: {
  title: string
  subtitle: string
  actions?: ReactNode
  bodyClassName?: string
  children: ReactNode
}) {
  return (
    <section className="page">
      <header className="page-head">
        <div className="page-head-copy">
          <h1>{title}</h1>
          <p>{subtitle}</p>
        </div>
        {actions && <div className="page-head-actions">{actions}</div>}
      </header>
      <div className={bodyClassName ? `page-body ${bodyClassName}` : 'page-body'}>{children}</div>
    </section>
  )
}

export function Empty({
  icon: Icon = Zap,
  title,
  hint,
  action,
}: {
  icon?: typeof Zap
  title: string
  hint: string
  action?: ReactNode
}) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Icon size={22} />
      </div>
      <h3>{title}</h3>
      <p>{hint}</p>
      {action}
    </div>
  )
}

export function Busy({ label = ui("加载中", "Loading") }: { label?: string }) {
  return (
    <div className="busy" role="status">
      <RefreshCw size={16} />
      <span>{label}</span>
    </div>
  )
}

export function ErrorBox({ error }: { error: unknown }) {
  return (
    <div className="error-box" role="alert">
      <AlertCircle size={15} />
      <span>{error instanceof Error ? error.message : String(error)}</span>
    </div>
  )
}

export function StatusBadge({ value }: { value: string }) {
  const tone = statusTone(value)
  return (
    <span className={`status status-tone-${tone} ${value}`}>
      <i className="status-dot" aria-hidden="true" />
      {statusLabel(value)}
    </span>
  )
}

export function ToastTray({ items, dismiss }: { items: Toast[]; dismiss(id: number): void }) {
  if (!items.length) return null
  return (
    <div className="toast-viewport" aria-live="polite">
      {items.map(item => (
        <div className={`toast toast-${item.tone}`} role="status" key={item.id}>
          {item.tone === 'success' && item.detail
            ? <CircleCheck size={18} className="toast-check" aria-hidden="true"/>
            : <span className="toast-dot" aria-hidden="true" />}
          <div className="toast-text">
            <span>{item.message}</span>
            {item.detail && <span className="toast-detail" title={item.detail.title || item.detail.text}>{item.detail.text}</span>}
          </div>
          <button aria-label={ui("关闭通知", "Dismiss notification")} onClick={() => dismiss(item.id)}>
            <X size={14} />
          </button>
        </div>
      ))}
    </div>
  )
}

export function openExternalUrl(url: string): void {
  if (window.koreNext?.openExternal) window.koreNext.openExternal(url)
  else window.open(url, '_blank', 'noopener,noreferrer')
}

export function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`
  if (value < 1048576) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / 1048576).toFixed(1)} MB`
}
