/**
 * [INPUT]: 依赖 react 的 Component 与 ErrorInfo；依赖 lucide-react 的 AlertTriangle、RotateCcw
 * [OUTPUT]: 导出 ErrorBoundary 组件，隔离单页渲染异常并提供原地恢复能力
 * [POS]: desktop/src/components 的容错边界；由 App.tsx 按当前视图 key 包裹调用
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { ui } from '../appearance'
import { Component, type ErrorInfo, type ReactNode } from 'react'
import { AlertTriangle, RotateCcw } from 'lucide-react'

interface Props {
  scope?: string
  children: ReactNode
}

interface State {
  error: Error | null
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null }

  static getDerivedStateFromError(error: Error): State {
    return { error }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error(`[ErrorBoundary:${this.props.scope || 'view'}]`, error, info.componentStack)
  }

  private reset = () => {
    this.setState({ error: null })
  }

  render() {
    if (!this.state.error) return this.props.children

    return (
      <section className="page">
        <div className="error-boundary-panel" role="alert">
          <div className="error-boundary-icon">
            <AlertTriangle size={24} />
          </div>
          <h2>{this.props.scope ? `${ui("「", "“")}${this.props.scope}${ui("」页面渲染异常", "” failed to render")}` : ui("页面渲染异常", "Page unavailable")}</h2>
          <p>{ui("该模块遇到未捕获的界面错误，已隔离处理，其他页面不受影响。", "This view failed to render. Other pages are unaffected.")}</p>
          <details className="error-boundary-details">
            <summary>{ui("查看错误详情", "Show details")}</summary>
            <pre>{this.state.error.stack || this.state.error.message}</pre>
          </details>
          <button className="primary" onClick={this.reset}>
            <RotateCcw size={15} />
            {ui("重新加载此页面", "Reload view")}
          </button>
        </div>
      </section>
    )
  }
}
