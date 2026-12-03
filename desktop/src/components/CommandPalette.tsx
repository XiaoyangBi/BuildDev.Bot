/**
 * [INPUT]: 依赖 react 的状态/焦点钩子与 lucide-react 图标
 * [OUTPUT]: 导出 CommandPalette 组件与 Command 类型
 * [POS]: desktop/src/components 的全局快捷命令面板；由 App.tsx 通过 Ctrl/Cmd+K 唤起
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { ui } from '../appearance'
import { useEffect, useRef, useState } from 'react'
import { CornerDownLeft, Search, X, Zap } from 'lucide-react'

export type Command = {
  id: string
  label: string
  hint: string
  run(): void
}

export function CommandPalette({ commands, close }: { commands: Command[]; close(): void }) {
  const [term, setTerm] = useState('')
  const [focused, setFocused] = useState(0)
  const input = useRef<HTMLInputElement>(null)
  const previousFocus = useRef<HTMLElement | null>(document.activeElement as HTMLElement | null)

  useEffect(() => {
    input.current?.focus()
    return () => previousFocus.current?.focus()
  }, [])

  const items = commands.filter(item =>
    `${item.label} ${item.hint}`.toLowerCase().includes(term.trim().toLowerCase()),
  )

  useEffect(() => setFocused(0), [term])

  const execute = (item: Command) => {
    item.run()
    close()
  }

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setFocused(value => (value + 1) % Math.max(1, items.length))
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setFocused(value => (value - 1 + items.length) % Math.max(1, items.length))
    } else if (event.key === 'Enter' && items[focused]) {
      event.preventDefault()
      execute(items[focused])
    } else if (event.key === 'Escape') {
      event.preventDefault()
      close()
    } else if (event.key === 'Tab') {
      const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('input,button'))
      const first = controls[0]
      const last = controls.at(-1)
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last?.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first?.focus()
      }
    }
  }

  return (
    <div
      className="modal-back"
      onMouseDown={event => {
        if (event.target === event.currentTarget) close()
      }}
    >
      <section
        className="command-palette"
        role="dialog"
        aria-modal="true"
        aria-labelledby="command-title"
        onKeyDown={onKeyDown}
      >
        <div className="command-palette-head">
          <label className="search-field">
            <Search size={16} />
            <input
              ref={input}
              id="command-title"
              value={term}
              onChange={event => setTerm(event.target.value)}
              placeholder={ui("搜索页面、模式或运行操作…", "Find a page, mode or action…")}
              aria-label={ui("搜索页面或操作", "Search commands")}
            />
          </label>
          <button className="close-palette" aria-label={ui("关闭", "Close")} onClick={close}>
            <X size={15} />
          </button>
        </div>

        <div className="command-listbox" role="listbox">
          {items.map((item, index) => (
            <button
              role="option"
              aria-selected={focused === index}
              key={item.id}
              className={focused === index ? 'active' : ''}
              onMouseEnter={() => setFocused(index)}
              onClick={() => execute(item)}
            >
              <Zap size={15} />
              <span>{item.label}</span>
              <small>{item.hint}</small>
            </button>
          ))}
          {items.length === 0 && <p className="palette-empty">{ui("没有匹配的操作", "No matching commands")}</p>}
        </div>

        <footer>
          <span><kbd>↑</kbd><kbd>↓</kbd> {ui("选择", "Select")}</span>
          <span><kbd><CornerDownLeft size={10} /></kbd> {ui("执行", "Execute")}</span>
          <span><kbd>Esc</kbd> {ui("关闭", "Close")}</span>
        </footer>
      </section>
    </div>
  )
}
