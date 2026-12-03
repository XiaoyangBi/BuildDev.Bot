/**
 * [INPUT]: 浏览器采音；通过同一个本机聊天 RPC 转写。
 * [OUTPUT]: 麦克风开关、端侧转写结果或错误提示
 * [POS]: 输入框的辅助控件。音频仅在本机 faster-whisper 转写，不上传云端；不发送消息。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */
import { useEffect, useRef, useState } from 'react'
import { Mic, Square } from 'lucide-react'
import { language, ui } from '../appearance'
import { rpcUrl } from '../apiConfig'
import { rpc } from '../rpc'

type Phase = 'idle' | 'requesting' | 'recording' | 'transcribing'

export function Dictation({ append, focus }: { append(text: string): void; focus(): void }) {
  const [phase, setPhase] = useState<Phase>('idle')
  const [notice, setNotice] = useState('')
  const mediaRef = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const chunksRef = useRef<Blob[]>([])
  const generation = useRef(0)

  // 组件卸载时释放麦克风与录音机
  useEffect(() => () => { generation.current++; cleanup() }, [])

  function cleanup() {
    const stream = streamRef.current
    if (stream) stream.getTracks().forEach(t => t.stop())
    streamRef.current = null
    mediaRef.current = null
    chunksRef.current = []
  }

  async function toggle() {
    if (phase === 'recording') {
      stopRecording()
      return
    }
    if (phase !== 'idle') return
    const id = ++generation.current
    setNotice('')
    focus()
    setPhase('requesting')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (generation.current !== id) { stream.getTracks().forEach(t => t.stop()); return }
      streamRef.current = stream
      chunksRef.current = []
      const mime = pickMime()
      const recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined)
      recorder.ondataavailable = e => { if (e.data.size > 0) chunksRef.current.push(e.data) }
      recorder.onstop = () => { if (generation.current === id) void transcribe(id) }
      mediaRef.current = recorder
      recorder.start()
      setPhase('recording')
    } catch (e) {
      if (generation.current === id) {
        cleanup()
        setPhase('idle')
        setNotice(ui('无法访问麦克风：', 'Microphone unavailable: ') + String(e))
      }
    }
  }

  function stopRecording() {
    const recorder = mediaRef.current
    if (recorder && recorder.state !== 'inactive') recorder.stop()
    const stream = streamRef.current
    if (stream) stream.getTracks().forEach(t => t.stop())
    streamRef.current = null
    setPhase('transcribing')
  }

  async function transcribe(id: number) {
    const blob = new Blob(chunksRef.current, { type: 'audio/webm' })
    chunksRef.current = []
    if (blob.size === 0) {
      if (generation.current === id) { setNotice(ui('没有录到音频。', 'No audio recorded.')); setPhase('idle') }
      return
    }
    const lang = language() === 'en' ? 'en' : 'zh'
    try {
      if (!['localhost','127.0.0.1','[::1]'].includes(new URL(rpcUrl()).hostname))
        throw new Error(ui('端侧听写仅支持本机 Host。', 'Dictation requires a local Host.'))
      if (blob.size > 3 * 1024 * 1024) throw new Error(ui('录音过长，请分段听写。','Recording too long. Dictate in shorter clips.'))
      const audio = await new Promise<string>((resolve,reject) => {
        const reader = new FileReader()
        reader.onload = () => resolve(String(reader.result).split(',')[1])
        reader.onerror = () => reject(reader.error)
        reader.readAsDataURL(blob)
      })
      if (generation.current !== id) return
      const data = await rpc.call<{text:string}>('dictation.transcribe', {audio, language:lang})
      const transcript: string = (data.text || '').trim()
      if (generation.current !== id) return
      if (transcript) {
        append(transcript)
        setNotice(ui('已填入草稿。', 'Added to draft.'))
      } else {
        setNotice(ui('未识别到语音内容。', 'No speech recognized.'))
      }
    } catch (e) {
      if (generation.current === id) setNotice(ui('转写失败：', 'Transcription failed: ') + String(e))
    } finally {
      if (generation.current === id) setPhase('idle')
    }
  }

  const label = phase === 'recording'
    ? ui('停止听写', 'Stop dictation')
    : phase === 'transcribing'
      ? ui('转写中…', 'Transcribing…')
      : ui('语音输入（仅填入草稿）', 'Dictate into draft')

  return (
    <div className="dictation">
      <button type="button" className="icon" aria-label={label} title={label} aria-pressed={phase === 'recording'}
        disabled={phase === 'transcribing' || phase === 'requesting'} onClick={() => void toggle()}>
        {phase === 'recording' ? <Square size={16} /> : <Mic size={17} />}
      </button>
      {notice && (
        <div className="dictation-notice" role="status">
          {notice}
          <button className="icon" aria-label={ui('关闭提示', 'Dismiss hint')}
            onClick={() => { setNotice(''); focus() }}>×</button>
        </div>
      )}
    </div>
  )
}

// 选择浏览器支持的音频格式，优先 webm/opus（Chromium 原生支持）
function pickMime(): string | undefined {
  const candidates = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4']
  for (const c of candidates) {
    if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(c)) return c
  }
  return undefined
}
