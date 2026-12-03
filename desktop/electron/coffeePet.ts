import { BrowserWindow, ipcMain, screen } from 'electron'
import path from 'node:path'

/** One local companion per workspace window. Closing the owner always retires it. */
export function attachCoffeePet(owner:BrowserWindow, development:boolean) {
  const size = 116
  const place = screen.getDisplayMatching(owner.getBounds()).workArea
  const pet = new BrowserWindow({
    title:'BuildDev.Bot · 小博克', width:size, height:size,
    x:place.x + place.width - size - 20, y:place.y + place.height - size - 16,
    show:false, frame:false, transparent:true, hasShadow:false, resizable:false,
    alwaysOnTop:true, focusable:false, skipTaskbar:true, fullscreenable:false,
    webPreferences:{sandbox:true, contextIsolation:true, nodeIntegration:false,preload:path.join(__dirname,'coffeePreload.js')},
  })
  pet.setMenu(null)
  pet.webContents.setWindowOpenHandler(()=>({action:'deny'}))
  pet.webContents.on('will-navigate', event=>event.preventDefault())
  let drag: {x:number;y:number;left:number;top:number}|undefined
  function position(x:number,y:number,width:number,height:number,work:Electron.Rectangle) {
    pet.setBounds({x:Math.round(Math.max(work.x,Math.min(x,work.x+work.width-width))),
      y:Math.round(Math.max(work.y,Math.min(y,work.y+work.height-height))),width,height})
  }
  const interact = (event:Electron.IpcMainEvent, action:string) => {
    if(pet.isDestroyed() || event.sender!==pet.webContents || event.senderFrame!==pet.webContents.mainFrame) return
    const bounds=pet.getBounds()
    const cursor=screen.getCursorScreenPoint()
    if(action==='down') drag={...cursor,left:bounds.x,top:bounds.y}
    if(action==='move' && drag) position(drag.left+cursor.x-drag.x,drag.top+cursor.y-drag.y,bounds.width,bounds.height,screen.getDisplayNearestPoint(cursor).workArea)
    if(action==='up') drag=undefined
    if(action==='expand' || action==='fold') {
      const width=action==='expand' ? 210 : size, height=action==='expand' ? 210 : size
      position(bounds.x+bounds.width-width,bounds.y+bounds.height-height,width,height,screen.getDisplayMatching(bounds).workArea)
    }
  }
  ipcMain.on('coffee-interact',interact)
  pet.once('closed',()=>ipcMain.removeListener('coffee-interact',interact))
  let ready = false
  const show = () => {if(ready && !pet.isDestroyed() && !owner.isDestroyed()) pet.showInactive()}
  pet.once('ready-to-show',()=>{ready=true;if(owner.isVisible() || owner.isMinimized()) show()})
  owner.on('show',show)
  owner.once('closed',()=>{if(!pet.isDestroyed()) pet.destroy()})
  const folder = development ? 'public' : 'dist'
  void pet.loadFile(path.join(__dirname,'../..',folder,'coffee-pet.html')).catch(()=>{
    if(!pet.isDestroyed()) pet.destroy()
  })
}
