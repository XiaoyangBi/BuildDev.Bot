import {contextBridge,ipcRenderer} from 'electron'
contextBridge.exposeInMainWorld('coffee',{
  down:()=>ipcRenderer.send('coffee-interact','down'),
  move:()=>ipcRenderer.send('coffee-interact','move'),
  up:()=>ipcRenderer.send('coffee-interact','up'),
  expand:()=>ipcRenderer.send('coffee-interact','expand'),
  fold:()=>ipcRenderer.send('coffee-interact','fold'),
})
