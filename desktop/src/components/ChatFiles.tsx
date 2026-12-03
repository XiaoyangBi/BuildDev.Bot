import {useEffect, useRef, useState} from 'react'
import {Paperclip, FileText, X} from 'lucide-react'
import {useQuery} from '@tanstack/react-query'
import {rpc} from '../rpc'
import {ui} from '../appearance'
import {formatBytes, ErrorBox} from './Primitives'
import {httpBaseUrl, artifactContentUrl} from '../apiConfig'
import {usePreview} from './PreviewHost'

export function encodeFile(file: File): Promise<{name:string; data:string}> {
  return new Promise((resolve,reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(reader.error)
    reader.onload = () => resolve({name:file.name, data:String(reader.result).split(',')[1]})
    reader.readAsDataURL(file)
  })
}

export function FilePicker({disabled, add}:{disabled:boolean;add(files:File[]):void}) {
  const input = useRef<HTMLInputElement>(null)
  return <>
    <input hidden type="file" multiple ref={input} aria-label={ui('选择附件','Choose files')} onChange={e=>{
      const next = Array.from(e.target.files || [])
      e.target.value=''
      if(next.length) add(next)
    }}/>
    <button type="button" disabled={disabled} title={ui('添加附件','Attach files')} aria-label={ui('添加附件','Attach files')} onClick={()=>input.current?.click()}><Paperclip size={16}/></button>
  </>
}

type Preview = {kind:'image'|'pdf'|'text'|'file';text?:string;truncated?:boolean;size:number;mime?:string;data?:string}

export function DraftAttachment({file,remove,disabled}:{file:File;remove():void;disabled:boolean}) {
  const [url,setUrl] = useState('')
  useEffect(()=>{
    if(!/^image\/(png|jpeg|webp|gif|bmp|avif)$/i.test(file.type) && !/\.(png|jpe?g|webp|gif|bmp|avif)$/i.test(file.name)) return
    const objectUrl = URL.createObjectURL(file)
    setUrl(objectUrl)
    return ()=>URL.revokeObjectURL(objectUrl)
  },[file])
  return <button type="button" disabled={disabled} onClick={remove} aria-label={ui('移除附件 ','Remove attachment ')+file.name}>
    {url ? <img src={url} alt={file.name}/> : <FileText size={16} aria-hidden="true"/>}
    <span>{file.name}</span><X size={13} aria-hidden="true"/>
  </button>
}

export function FilePreview({id,name,chat}:{id:string;name:string;chat?:string}) {
  const show=usePreview()
  const url=chat?httpBaseUrl()+'/chat-files/'+encodeURIComponent(chat)+'/'+encodeURIComponent(id):artifactContentUrl(id)
  const image=/\.(png|jpe?g|webp|gif)$/i.test(name)
  return <button className="attachment-link" aria-label={ui('预览 ','Preview ')+name} onClick={()=>show({
    title:name,className:'file-preview',content:close=><FileContent id={id} name={name} chat={chat} url={url} close={close}/>,
  })}>
    {image?<img loading="lazy" src={url} alt={name}/>:<FileText size={15}/>}
    {chat?name:ui('预览','Preview')}
  </button>
}

function FileContent({id,name,chat,url,close}:{id:string;name:string;chat?:string;url:string;close():void}) {
  const preview=useQuery({queryKey:['file-preview',chat,id],gcTime:0,
    queryFn:()=>rpc.call<Preview>('chat.preview',chat?{id,conversation_id:chat}:{artifact_id:id})})
  const [pdfUrl,setPdfUrl]=useState('')
  useEffect(()=>{
    if(preview.data?.kind!=='pdf' || !preview.data.data)return
    const bytes=Uint8Array.from(atob(preview.data.data),c=>c.charCodeAt(0))
    const value=URL.createObjectURL(new Blob([bytes],{type:'application/pdf'}))
    setPdfUrl(value)
    return ()=>URL.revokeObjectURL(value)
  },[preview.data])
  return <>
      <header><strong>{name}</strong><button aria-label={ui('关闭预览','Close preview')} onClick={close}><X size={16} aria-hidden="true"/></button></header>
      {preview.isLoading && <p>{ui('正在读取文件…','Opening file…')}</p>}
      {preview.error && <ErrorBox error={preview.error}/>}
      {preview.data && <>
        {preview.data.kind==='image' && <img src={url} alt={name}/>}
        {preview.data.kind==='pdf' && pdfUrl && <iframe title={name} src={pdfUrl}/>}
        {preview.data.kind==='text' && <pre>{preview.data.text}{preview.data.truncated && '…'}</pre>}
        {preview.data.kind==='file' && <p>{ui('此格式可下载后打开','Download this format to open it')} · {formatBytes(preview.data.size)}</p>}
        <a href={url} download={name}>{ui('下载原件','Download original')}</a>
      </>}
  </>
}
