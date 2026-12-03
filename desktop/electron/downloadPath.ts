/**
 * [INPUT]: 主进程提供系统下载目录和交付物文件名。
 * [OUTPUT]: reserveDownloadPath 返回已独占创建的目标路径。
 * [POS]: 同名下载顺序编号，不覆盖已有文件。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */
import { closeSync, openSync } from 'node:fs'
import path from 'node:path'

export function reserveDownloadPath(directory: string, filename: string): string {
  const leaf = path.basename(filename).replace(/[<>:"/\\|?*\x00-\x1f]/g, '_').replace(/[ .]+$/g, '')
  const { name, ext } = path.parse(leaf || 'artifact')
  const stem = /^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(name) ? `_${name}` : name
  for (let i = 0; i < 1000; i++) {
    const target = path.join(directory, `${stem}${i ? ` (${i})` : ''}${ext}`)
    try {
      closeSync(openSync(target, 'wx', 0o600))
      return target
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== 'EEXIST') throw error
    }
  }
  throw new Error('同名文件过多')
}
