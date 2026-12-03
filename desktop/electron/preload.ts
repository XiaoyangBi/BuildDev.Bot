/**
 * [INPUT]: Electron 隔离桥和本机 IPC。
 * [OUTPUT]: 暴露限定的桌面操作与交付物下载回执。
 * [POS]: 渲染进程只传交付物 ID，不指定写入路径。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */
import type { Attention } from '../shared/attention'
import { contextBridge, ipcRenderer } from 'electron'
ipcRenderer.on('edit-paste', () => {
  // Arm the file-list fallback before Chromium dispatches the ordinary paste event.
  window.dispatchEvent(new Event('builddev-menu-paste'))
  ipcRenderer.send('edit-paste-ready')
})
// 只向渲染进程暴露经过限定的系统能力，避免直接启用 Node 集成。
contextBridge.exposeInMainWorld('koreNext', {
  pasteAttachments: () => ipcRenderer.invoke('paste-attachments'),
  downloadArtifact: (id: string, mode: 'download' | 'saveAs') => ipcRenderer.invoke('artifact-download', id, mode),
  openExternal: (url: string) => ipcRenderer.invoke('open-external', url),
  deliverAttention: (notice: Attention) => ipcRenderer.invoke('attention-deliver', notice),
  resolveAttention: (key: string) => ipcRenderer.invoke('attention-resolve', key),
  onAttention: (handler: (event:string, notice:Attention) => void) => {
    const listener = (_:Electron.IpcRendererEvent, event:string, notice:Attention) => handler(event,notice)
    ipcRenderer.on('attention-event',listener)
    return () => { ipcRenderer.removeListener('attention-event',listener) }
  },
  showApproval: (id?:string) => ipcRenderer.invoke('show-approval',id),
  hideApproval: () => ipcRenderer.invoke('hide-approval'),
})
