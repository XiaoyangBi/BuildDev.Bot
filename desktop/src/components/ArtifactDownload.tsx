/**
 * [INPUT]: 交付物 ID、桌面下载桥与浏览器下载地址。
 * [OUTPUT]: 下载或另存为，在工作台提示文件名，按钮保留上次保存路径。
 * [POS]: 聊天、运行记录与交付物列表共用此入口。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */
import { useState } from 'react'
import { ui } from '../appearance'
import { artifactContentUrl } from '../apiConfig'
import { useToast } from './Primitives'

export function ArtifactDownload({ id }: { id: string }) {
  const notify = useToast()
  const [busy, setBusy] = useState<'download'|'saveAs'|null>(null)
  const [lastSaved, setLastSaved] = useState('')
  const download = window.koreNext?.downloadArtifact
  if (!download) return <a className="button" href={artifactContentUrl(id)}>{ui('下载', 'Download')}</a>
  async function save(mode: 'download' | 'saveAs') {
    setBusy(mode)
    try {
      const path = await download!(id, mode)
      if (path) {
        setLastSaved(path)
        const filename = path.split(/[\\/]/).pop() || path
        notify(ui('下载完成', 'Download complete'), 'success', {text:filename, title:path})
      } else {
        notify(ui('已取消保存', 'Save canceled'), 'info')
      }
    } catch (err) {
      const reason = err instanceof Error ? err.message : String(err)
      notify(ui('下载失败', 'Download failed'), 'danger', {text:reason.replace(/^Error invoking remote method 'artifact-download': (?:Error: )?/, '')})
    } finally {
      setBusy(null)
    }
  }
  const location = lastSaved ? ui(`上次保存至 ${lastSaved}`, `Last saved to ${lastSaved}`) : undefined
  return <div className="artifact-download-actions" aria-busy={!!busy}>
    <button type="button" title={location} aria-description={location} disabled={!!busy} onClick={() => void save('download')}>
      {busy === 'download' ? ui('下载中…','Downloading…') : ui('下载', 'Download')}
    </button>
    <button type="button" disabled={!!busy} onClick={() => void save('saveAs')}>
      {busy === 'saveAs' ? ui('选择位置…','Choose location…') : ui('另存为…', 'Save as…')}
    </button>
  </div>
}
