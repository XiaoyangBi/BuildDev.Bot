import {clipboard} from 'electron'
import {open} from 'node:fs/promises'
import {execFile} from 'node:child_process'
import {promisify} from 'node:util'
import {fileURLToPath} from 'node:url'
import path from 'node:path'

const limit = 8 * 1024 * 1024
const run = promisify(execFile)

async function copiedPaths():Promise<string[]> {
  if (process.platform==='win32') {
    // Explorer copies CF_HDROP, including all selected names. FileNameW only holds the first.
    const executable = path.join(process.env.SystemRoot || 'C:\\Windows','System32','WindowsPowerShell','v1.0','powershell.exe')
    const {stdout} = await run(executable,['-NoProfile','-NonInteractive','-STA','-Command',
      '[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); Add-Type -AssemblyName System.Windows.Forms; ConvertTo-Json -Compress -InputObject @([Windows.Forms.Clipboard]::GetFileDropList())'],
      {windowsHide:true,encoding:'utf8',timeout:15000,maxBuffer:128*1024})
    return JSON.parse(stdout.trim())
  }
  const uriList = clipboard.read('text/uri-list') || clipboard.read('public.file-url')
  return uriList.split(/\r?\n/).filter(uri=>uri.startsWith('file://')).map(uri=>fileURLToPath(uri))
}

function copiedImage() {
  const picture = clipboard.readImage()
  if (picture.isEmpty()) return []
  const bytes = picture.toPNG()
  if (bytes.length>limit) throw new Error('attachment-limit')
  return [{name:'clipboard.png',bytes}]
}

/** A user paste may reach Chromium without usable file or image data. */
export async function readPastedFiles() {
  let paths:string[]
  try {paths = await copiedPaths()} catch (error) {
    const images = copiedImage()
    if (images.length) return images
    throw error
  }
  if (!paths.length) return copiedImage()
  if (paths.length>8) throw new Error('attachment-limit')
  const files:{name:string;bytes:Uint8Array}[] = []
  let remaining = limit
  for (const filePath of paths) {
    const handle = await open(filePath,'r')
    try {
      const info = await handle.stat()
      if (!info.isFile()) throw new Error('not-a-file')
      if (info.size>remaining) throw new Error('attachment-limit')
      const bytes = await handle.readFile()
      remaining -= bytes.length
      if (remaining<0) throw new Error('attachment-limit')
      files.push({name:path.basename(filePath),bytes})
    } finally {await handle.close()}
  }
  return files
}
