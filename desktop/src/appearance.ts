/**
 * [INPUT]: localStorage、系统配色与同源窗口的 storage 事件
 * [OUTPUT]: 外观订阅、语言与主题设置、界面文案选择
 * [POS]: 两个渲染窗口共享偏好。仅界面文案调用 ui。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */
import { useSyncExternalStore } from 'react'

export type Theme = 'system' | 'light' | 'dark'
export type Language = 'zh' | 'en'
const themeKey = 'builddev:theme'
const languageKey = 'builddev:language'
const changes = new EventTarget()
function read(key: string) {
  return typeof window === 'undefined' ? null : window.localStorage.getItem(key)
}
function readTheme(): Theme {
  const saved = read(themeKey) ?? read('koreagent:theme')
  return saved === 'dark' || saved === 'light' ? saved : 'system'
}
let currentTheme = readTheme()
let currentLanguage: Language = read(languageKey) === 'en' ? 'en' : 'zh'
export function theme() { return currentTheme }
export function language() { return currentLanguage }
export function ui(zh: string, en: string) { return language() === 'en' ? en : zh }
export function setAppearance(value: Theme | Language) {
  localStorage.setItem(value === 'en' || value === 'zh' ? languageKey : themeKey, value)
  if (value === 'zh' || value === 'en') currentLanguage = value
  else currentTheme = value
  changes.dispatchEvent(new Event('change'))
}
function subscribe(callback: () => void) {
  changes.addEventListener('change', callback)
  return () => changes.removeEventListener('change', callback)
}
export function useAppearance() {
  useSyncExternalStore(subscribe, () => `${theme()}:${language()}`)
  return { theme: theme(), language: language() }
}
export function applyAppearance() {
  const system = matchMedia('(prefers-color-scheme: dark)')
  const sync = () => {
    document.documentElement.dataset.theme = theme() === 'system' ? system.matches ? 'dark' : 'light' : theme()
    document.documentElement.lang = language() === 'en' ? 'en' : 'zh-CN'
  }
  sync()
  const stop = subscribe(sync)
  const storage = (event: StorageEvent) => {
    if (event.key !== null && ![themeKey, languageKey, 'koreagent:theme'].includes(event.key)) return
    currentTheme = readTheme()
    currentLanguage = read(languageKey) === 'en' ? 'en' : 'zh'
    changes.dispatchEvent(new Event('change'))
  }
  window.addEventListener('storage', storage)
  system.addEventListener('change', sync)
  return () => { stop(); system.removeEventListener('change', sync); window.removeEventListener('storage', storage) }
}
