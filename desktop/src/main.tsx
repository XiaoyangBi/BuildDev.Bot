/**
 * [INPUT]: 依赖 react 与 react-dom/client 挂载组件；依赖 @tanstack/react-query 提供查询上下文；依赖 ./App、./ApprovalWindow、./components/ErrorBoundary 与 ./styles.css
 * [OUTPUT]: 创建 React 根节点，按 URL hash 挂载主应用或审批窗
 * [POS]: 桌面渲染进程的唯一入口。它在业务视图外包裹根级错误边界，防止启动异常退化为白屏。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import React from 'react'
import ReactDOM from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './App'
import ApprovalWindow from './ApprovalWindow'
import { applyAppearance, useAppearance } from './appearance'
import { ErrorBoundary } from './components/ErrorBoundary'
import {PreviewHost} from './components/PreviewHost'
import './styles.css'

const client = new QueryClient({ defaultOptions: { queries: { retry: 1, staleTime: 1500 } } })
const Surface = /^#approval(?:\/|$)/.test(window.location.hash) ? ApprovalWindow : App
const disposeAppearance = applyAppearance()
if (import.meta.hot) import.meta.hot.dispose(disposeAppearance)
function LocalSurface() {
  useAppearance()
  return <Surface />
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ErrorBoundary scope="应用启动">
      <QueryClientProvider client={client}>
        <PreviewHost><LocalSurface /></PreviewHost>
      </QueryClientProvider>
    </ErrorBoundary>
  </React.StrictMode>,
)
