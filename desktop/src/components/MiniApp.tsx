import {useEffect,useRef,useState} from 'react'
import {useQuery} from '@tanstack/react-query'
import {Play,X} from 'lucide-react'
import {ui} from '../appearance'
import {rpc} from '../rpc'
import type {Artifact} from '../types'
import {ErrorBox} from './Primitives'
import {AppTracking} from './TrackingRecords'
import {usePreview} from './PreviewHost'

type Preview = {kind:'static';document:string;storage_key:[string,string]} | {url:string;chat?:string}
export function isMiniApp(a:Pick<Artifact,'kind'|'filename'|'project_key'>) {
  return a.kind==='file' && (a.filename==='product-demo.zip' || (a.filename==='record-app.zip' && a.project_key?.startsWith('app:')))
}

// The opaque iframe receives only its project's own small storage snapshot.
function staticPage(html:string, key:string) {
  const saved=JSON.stringify(localStorage.getItem(key) || '{}').replaceAll('<','\\u003c')
  const policy="default-src 'none'; script-src 'unsafe-inline' data:; style-src 'unsafe-inline' data:; img-src data: blob:; font-src data:; connect-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'"
  return `<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${policy}">
    <script>(() => {
      function storage(initial,persist) {
        const values=new Map(Object.entries(JSON.parse(initial)));
        const save=()=>{if(persist)parent.postMessage({type:'miniapp-storage',values:Object.fromEntries(values)},'*')};
        const setItem=(k,v)=>{
          k=String(k);v=String(v);
          const next=new Map(values);next.set(k,v);
          if(JSON.stringify(Object.fromEntries(next)).length>262144) throw new DOMException('Mini app storage is full','QuotaExceededError');
          values.set(k,v);save();
        };
        return {get length(){return values.size},key:i=>Array.from(values.keys())[i]??null,
          getItem:k=>values.get(String(k))??null,setItem,
          removeItem:k=>{values.delete(String(k));save()},clear:()=>{values.clear();save()}};
      }
      Object.defineProperty(window,'localStorage',{value:storage(${saved},true)});
      Object.defineProperty(window,'sessionStorage',{value:storage('{}',false)});
    })();</script>${html}`
}

function StaticApp({app,title}:{app:Extract<Preview,{kind:'static'}>;title:string}) {
  const frame=useRef<HTMLIFrameElement>(null)
  const key='builddev:miniapp:'+JSON.stringify(app.storage_key)
  const [source]=useState(()=>staticPage(app.document,key))
  useEffect(()=>{
    function receive(event:MessageEvent) {
      if(event.source!==frame.current?.contentWindow || event.origin!=='null' || event.data?.type!=='miniapp-storage') return
      const values=event.data.values
      if(!values || typeof values!=='object' || Array.isArray(values) || !Object.values(values).every(v=>typeof v==='string')) return
      const json=JSON.stringify(values)
      if(json.length<=262144) {try {localStorage.setItem(key,json)} catch { /* Browser storage can be full. */ }}
    }
    window.addEventListener('message',receive)
    return ()=>window.removeEventListener('message',receive)
  },[key])
  return <iframe ref={frame} title={title} sandbox="allow-scripts allow-forms" referrerPolicy="no-referrer" srcDoc={source}/>
}

type AppProps={id:string;title:string;back?():void;label?:string}
export function MiniApp(props:AppProps) {
  const show=usePreview()
  return <button type="button" className="miniapp-open" onClick={()=>show({title:props.title,className:'miniapp-window',
    content:close=><AppContent {...props} close={close}/>})}><Play size={14}/>{props.label || ui('打开应用','Open app')}</button>
}

function AppContent({id,title,back,close}:AppProps & {close():void}) {
  const query=useQuery({queryKey:['miniapp-preview',id],staleTime:Infinity,gcTime:0,
    queryFn:()=>rpc.call<Preview>('app.preview',{artifact_id:id})})
  const preview=query.data
  return <>
      <header><strong>{title}</strong>
        {back && <button onClick={()=>{close();back()}}>{ui('回到对话','Back to chat')}</button>}
        <button aria-label={ui('关闭应用','Close app')} onClick={close}><X size={16}/></button>
      </header>
      {query.isLoading && <p role="status">{ui('正在打开应用…','Opening app…')}</p>}
      {query.error && <div><ErrorBox error={query.error}/><button onClick={()=>query.refetch()}>{ui('重新打开','Try again')}</button></div>}
      {preview && ('url' in preview ?
        <iframe title={title} src={preview.url} sandbox="allow-same-origin allow-scripts allow-forms" allow="microphone" referrerPolicy="no-referrer"/> :
        <StaticApp key={id} app={preview} title={title}/>)}
      {preview && ('url' in preview ? preview.chat && <AppTracking chat={preview.chat}/> :
        preview.storage_key[0] && <AppTracking chat={preview.storage_key[0]}/>)}
  </>
}
