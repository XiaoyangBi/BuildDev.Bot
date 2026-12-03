/**
 * [INPUT]: Electron 窗口、系统下载目录和 downloadPath 的文件名预留
 * [OUTPUT]: 主窗口、随主窗口关闭的咖啡桌宠与独立审批窗口
 * [POS]: 桌面启动入口；旧安装沿用原偏好目录。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */
import { app, BrowserWindow, Menu, Notification, ipcMain, shell, dialog, type DownloadItem, type WebContents } from 'electron'
import { randomUUID } from 'node:crypto'
import path from 'node:path'
import { existsSync, statSync, unlinkSync } from 'node:fs'
import { DesktopAttention } from './attention'
import { attachCoffeePet } from './coffeePet'
import {readPastedFiles} from './pastedFiles'
import type { Attention } from '../shared/attention'
import { reserveDownloadPath } from './downloadPath'

app.setName('BuildDev.Bot')
if (process.platform === 'win32' && !app.isPackaged) app.setAppUserModelId(process.execPath)
const oldProfile = path.join(app.getPath('appData'), 'KoreAgent Next')
const previousProfile = path.join(app.getPath('appData'), 'BuildDev.BOT')
if (existsSync(oldProfile)) app.setPath('userData', oldProfile)
else if (existsSync(previousProfile)) app.setPath('userData', previousProfile)
let mainWindow: BrowserWindow | null = null
const attention = new DesktopAttention()

function showMain() {
  if (!mainWindow || mainWindow.isDestroyed()) { createWindow(); return }
  if (mainWindow.isMinimized()) mainWindow.restore()
  mainWindow.show()
  mainWindow.focus()
}

let approvalWindow: BrowserWindow | null = null

function surfaceUrl(hash = '') {
  const developmentUrl = process.env.VITE_DEV_SERVER_URL || (process.argv.includes('--dev') ? 'http://127.0.0.1:5173' : '')
  return (developmentUrl || 'http://127.0.0.1:8765/') + hash
}

function openWebLink(url: string) {
  if (/^https?:\/\//i.test(url)) return shell.openExternal(url)
}

function limitNavigation(win: BrowserWindow) {
  win.webContents.setWindowOpenHandler(({ url }) => {
    void openWebLink(url)
    return { action: 'deny' }
  })
  win.webContents.on('will-navigate', (event, url) => {
    const destination = new URL(url)
    const workspace = new URL(surfaceUrl())
    if (destination.origin === workspace.origin && destination.pathname === workspace.pathname) return
    event.preventDefault()
    void openWebLink(url)
  })
}

async function openWorkspace(win: BrowserWindow) {
  const target = surfaceUrl()
  if (process.env.VITE_DEV_SERVER_URL || process.argv.includes('--dev')) { await win.loadURL(target); return }
  const standby = path.join(__dirname, '../../dist/desktop-start.html')
  await win.loadFile(standby)
  const previous = await win.webContents.executeJavaScript(`Object.entries(localStorage).filter(([k]) =>
    k.startsWith('builddev:') || k === 'koreagent:pinned-conversations' || k === 'eazo:focus')`)
  while (!win.isDestroyed()) {
    try {
      const migrationPage = target + 'desktop-start.html'
      await win.loadURL(migrationPage)
      if (win.webContents.getURL() !== migrationPage) throw new Error('Unexpected host')
      await win.webContents.executeJavaScript(`if (location.href === ${JSON.stringify(migrationPage)} && !localStorage.getItem('builddev:desktop-storage-v1')) {
        for (const [key,value] of ${JSON.stringify(previous)}) if (localStorage.getItem(key) === null) localStorage.setItem(key,value)
        localStorage.setItem('builddev:desktop-storage-v1','1')
      }`)
      await win.loadURL(target)
      return
    } catch {
      if (win.isDestroyed()) return
      await win.loadFile(standby)
      await new Promise(resolve => setTimeout(resolve, 1500))
    }
  }
}

function createWindow() {
  const win = new BrowserWindow({
    show: false, width: 1440, height: 900, minWidth: 980, minHeight: 650, title: 'BuildDev.Bot',
    backgroundColor: '#f6f5f1',
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false },
  })
  mainWindow = win
  win.webContents.on('context-menu', (_event, params) => {
    if (!params.isEditable) return
    Menu.buildFromTemplate([
      {role:'cut', enabled:params.editFlags.canCut}, {role:'copy', enabled:params.editFlags.canCopy},
      {label:app.getLocale().startsWith('zh') ? '粘贴' : 'Paste', click:()=>win.webContents.send('edit-paste')},
      {type:'separator'}, {role:'selectAll'},
    ]).popup({window:win})
  })
  attachCoffeePet(win,!!process.env.VITE_DEV_SERVER_URL || process.argv.includes('--dev'))
  limitNavigation(win)
  win.on('closed', () => { if (mainWindow === win) mainWindow = null })
  win.once('ready-to-show', () => {
    if (win.isMinimized()) win.restore()
    win.show()
    win.focus()
  })
  void openWorkspace(win)
}

// 高风险桌面操作使用独立置顶窗口，避免审批提示被主窗口遮住。
function showApprovalWindow(id?:string) {
  const hash = id ? '#approval/' + encodeURIComponent(id) : '#approval'
  if (!approvalWindow) {
    approvalWindow = new BrowserWindow({
      width: 430, height: 390, minWidth: 380, minHeight: 330,
      title: 'BuildDev.Bot · 操作确认', alwaysOnTop: true, resizable: true,
      backgroundColor: '#f4f7fb', show: false,
      webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false },
    })
    limitNavigation(approvalWindow)
    approvalWindow.on('closed',()=>{approvalWindow=null})
  }
  if (!approvalWindow.webContents.getURL().endsWith(hash)) {
    void approvalWindow.loadURL(surfaceUrl(hash))
  }
  approvalWindow.show()
  approvalWindow.focus()
}

if (!app.requestSingleInstanceLock()) app.quit()
else {
app.on('second-instance', () => { if (app.isReady()) showMain() })
app.on('browser-window-focus', () => attention.focus())
app.whenReady().then(() => {
  ipcMain.on('edit-paste-ready', ({sender}) => {
    if (sender===mainWindow?.webContents && mainWindow.isFocused()) sender.paste()
  })
  ipcMain.handle('paste-attachments', ({sender}) => {
    if(sender!==mainWindow?.webContents || !mainWindow.isFocused() || new URL(sender.getURL()).origin!==new URL(surfaceUrl()).origin) return []
    return readPastedFiles()
  })
  ipcMain.handle('artifact-download', ({sender}, id: string, mode: string) => {
    if (!/^[a-f0-9]{32}$/.test(id) || !['download','saveAs'].includes(mode)) throw new Error('无效的下载请求')
    const url = `http://127.0.0.1:8765/artifacts/${id}/content?download=${randomUUID()}`
    return new Promise<string | null>((resolve, reject) => {
      const ses = sender.session
      const detach = () => { clearTimeout(timer); ses.removeListener('will-download', start) }
      const start = (event: Electron.Event, item: DownloadItem, source: WebContents) => {
        if (source !== sender || item.getURL() !== url) return
        detach()
        let reserved: string | undefined
        try {
          const directory = app.getPath('downloads')
          if (mode === 'saveAs') {
            const options = { title: '另存为', defaultPath: path.join(directory, path.basename(item.getFilename())) }
            const owner = BrowserWindow.fromWebContents(sender)
            // setSavePath 必须在 will-download 返回前调用。
            const chosen = owner ? dialog.showSaveDialogSync(owner, options) : dialog.showSaveDialogSync(options)
            if (!chosen) { event.preventDefault(); resolve(null); return }
            item.setSavePath(chosen)
          } else {
            reserved = reserveDownloadPath(directory, item.getFilename())
            item.setSavePath(reserved)
          }
        } catch (err) { event.preventDefault(); reject(err); return }
        item.once('done', (_, state) => {
          if (state === 'completed') { resolve(item.getSavePath()); return }
          try { if (reserved && statSync(reserved).size === 0) unlinkSync(reserved) } catch { /* 下载器已清理文件。 */ }
          if (state === 'cancelled') resolve(null)
          else reject(new Error('下载中断，请重试'))
        })
      }
      const timer = setTimeout(() => { detach(); reject(new Error('未收到交付物，请确认 Host 在线后重试')) }, 15000)
      ses.on('will-download', start)
      try { sender.downloadURL(url) } catch (err) { detach(); reject(err) }
    })
  })

  ipcMain.handle('open-external', (_e, url: string) => openWebLink(url))
  ipcMain.handle('attention-deliver', ({sender}, item: Attention) => {
    if (sender !== mainWindow?.webContents || !item || !['question','approval','goal'].includes(item.kind) ||
        typeof item.id !== 'string' || !item.id || typeof item.revision !== 'string' ||
        typeof item.title !== 'string' || typeof item.body !== 'string') return
    const emit = (event: string) => mainWindow?.webContents.send('attention-event', event, item)
    attention.deliver(item, !!BrowserWindow.getFocusedWindow(), () => emit('inline'), click => {
      if (!Notification.isSupported()) return () => {}
      const banner = new Notification({title:item.title.slice(0,100), body:item.body.slice(0,240)})
      banner.on('click', click)
      banner.once('failed', () => {
        // The durable question/approval stays available even if Windows rejects its banner.
        if (mainWindow?.isFocused()) emit('inline')
      })
      banner.show()
      return () => banner.close()
    }, () => { showMain(); emit('open') })
  })
  ipcMain.handle('attention-resolve', ({sender}, key: string) => {
    if (sender === mainWindow?.webContents && typeof key === 'string') attention.resolve(key)
  })
  ipcMain.handle('show-approval', (_event,id?:string) => showApprovalWindow(typeof id === 'string' ? id : undefined))
  ipcMain.handle('hide-approval', () => approvalWindow?.hide())
  createWindow(); app.on('activate', showMain)
})
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit() })
}
