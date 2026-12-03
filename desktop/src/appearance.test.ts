/**
 * [INPUT]: 模拟系统主题事件、窗口偏好存储与合成 Trace
 * [OUTPUT]: 验证实时配色、手动覆盖、语言持久化与原样导出
 * [POS]: 渲染偏好的回归测试；不读取用户数据。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */
import { afterEach, expect, it, vi } from 'vitest'
import { traceDownload } from './runInsights'
import type { RunTracePayload } from './types'

afterEach(() => { vi.unstubAllGlobals(); vi.resetModules() })

it('tracks the OS only in system mode and restores language on reload', async () => {
  const values = new Map<string, string>()
  const storage = {getItem: (k:string) => values.get(k) ?? null, setItem: (k:string,v:string) => values.set(k,v)}
  const media = Object.assign(new EventTarget(), {matches:false})
  const html = {dataset:{theme:''}, lang:''}
  vi.stubGlobal('window', Object.assign(new EventTarget(), {localStorage:storage}))
  vi.stubGlobal('localStorage', storage)
  vi.stubGlobal('document', {documentElement:html})
  vi.stubGlobal('matchMedia', () => media)
  const prefs = await import('./appearance')
  const stop = prefs.applyAppearance()
  try {
    expect(html.dataset.theme).toBe('light')
    media.matches = true
    media.dispatchEvent(new Event('change'))
    expect(html.dataset.theme).toBe('dark')
    prefs.setAppearance('light')
    media.dispatchEvent(new Event('change'))
    expect(html.dataset.theme).toBe('light')
    prefs.setAppearance('system')
    expect(html.dataset.theme).toBe('dark')
    prefs.setAppearance('en')
    expect(html.lang).toBe('en')
    vi.resetModules()
    expect((await import('./appearance')).language()).toBe('en')
  } finally { stop() }
})

it('exports the selected snapshot without translating or filtering evidence', async () => {
  const snapshot = {trace:{run_id:'sample'}, events:[{type:'tool_result', content:'原始输出'}],
    usage_summary:{main_agent:{total_tokens:20}}} as unknown as RunTracePayload
  const file = traceDownload(snapshot)
  expect(file.filename).toBe('BuildDev.Bot-trace-sample.json')
  expect(file.blob.type).toBe('application/json')
  expect(JSON.parse(await file.blob.text())).toEqual(snapshot)
})
