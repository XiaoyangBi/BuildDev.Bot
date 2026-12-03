import {useEffect,useRef,useState} from 'react'
import {Globe} from 'lucide-react'
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {ui} from '../appearance'
import {rpc} from '../rpc'
import {ErrorBox} from '../components/Primitives'

type Preview={open:boolean;title?:string;url?:string;image?:string}
export function ChatBrowser({chat,active,ask}:{chat:string;active:boolean;ask(text:string):void}) {
  const [open,setOpen]=useState(active)
  const dialog=useRef<HTMLDialogElement>(null)
  const cache=useQueryClient()
  useEffect(()=>{if(active)setOpen(true)},[active])
  const [url,setUrl]=useState('')
  const view=useQuery({queryKey:['browser',chat],enabled:open&&!!chat,queryFn:()=>rpc.call<Preview>('browser.preview',{conversation_id:chat})})
  const close=useMutation({mutationFn:()=>rpc.call('browser.close',{conversation_id:chat}),onSuccess:()=>{
    cache.setQueryData(['browser',chat],{open:false})
    void cache.invalidateQueries({queryKey:['chat-activity',chat]})
  }})
  useEffect(()=>rpc.on('browser.updated',e=>{if(e.conversation_id===chat){setOpen(true);void view.refetch()}}),[chat,view.refetch])
  return <details className="chat-browser" open={open} onToggle={e=>setOpen(e.currentTarget.open)}>
    <summary><Globe size={15}/> {ui('浏览器','Browser')}</summary>
    {open && <>{view.data?.open ? <>
      <strong>{view.data.title}</strong><small>{view.data.url}</small>
      <button className="snapshot-preview" aria-label={ui('放大网页快照','Enlarge snapshot')} onClick={()=>dialog.current?.showModal()}>
        <img src={'data:image/jpeg;base64,'+view.data.image} alt={ui('当前网页快照','Current browser snapshot')}/>
      </button>
      <small>{ui('快照时间','Captured at')} · {new Date(view.dataUpdatedAt).toLocaleTimeString()}</small>
      <dialog ref={dialog} className="file-preview" aria-label={ui('网页快照','Browser snapshot')}>
        <header><strong>{view.data.title}</strong><button onClick={()=>dialog.current?.close()}>{ui('关闭预览','Close preview')}</button></header>
        <img src={'data:image/jpeg;base64,'+view.data.image} alt={ui('放大的网页快照','Enlarged browser snapshot')}/>
      </dialog>
      <div className="reply-options"><button onClick={()=>view.refetch()}>{ui('刷新快照','Refresh')}</button><button onClick={()=>close.mutate()}>{ui('关闭网页','Close page')}</button></div>
    </>:<form onSubmit={e=>{e.preventDefault();ask(ui('请用浏览器打开并查看这个网页：','Open and inspect this page in the browser: ')+url)}}>
      <label>{ui('网页地址','Page address')}<input type="url" required value={url} onChange={e=>setUrl(e.target.value)} placeholder="https://"/></label>
      <button>{ui('交给助手查看','Inspect with agent')}</button></form>}
      {(view.error||close.error) && <ErrorBox error={view.error||close.error}/>}</>}
  </details>
}
