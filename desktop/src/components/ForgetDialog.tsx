import {useEffect,useRef,useState} from 'react'
import {ui} from '../appearance'
import {rpc} from '../rpc'

export function openForget(text='') {
  window.dispatchEvent(new CustomEvent('builddev:forget',{detail:text}))
}

type Preview={token:string;counts:Record<string,number>;examples:string[]}
const groups:Record<string,[string,string]>={
  chat:['会话记录','Chat records'],runs:['运行与摘要','Runs and summaries'],memory:['记忆与档案','Memory records'],
  discover:['发现与关系','Discover and contacts'],projects:['项目记录','Project records'],index:['检索索引','Search indexes'],
  files:['记忆文件','Memory files'],derived_files:['一页摘要与核心记忆文件','Summary and core memory files'],backups:['本机迁移备份','Local migration backups'],
  schedules:['将暂停的相关定时或监控任务','Affected schedules or monitors to pause'],
}

export function ForgetDialog(){
  const modal=useRef<HTMLDialogElement>(null)
  const [text,setText]=useState(''),[preview,setPreview]=useState<Preview|null>(null)
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[done,setDone]=useState(false)
  useEffect(()=>{
    function open(event:Event){
      if(modal.current?.open)return
      setText((event as CustomEvent<string>).detail||'');setPreview(null);setDone(false);setError('')
      modal.current?.showModal()
    }
    window.addEventListener('builddev:forget',open)
    return ()=>window.removeEventListener('builddev:forget',open)
  },[])
  function close(){modal.current?.close();setText('');setPreview(null);setError('')}
  async function apply(){
    if(busy)return
    const terms=text.split('\n').map(t=>t.trim()).filter(Boolean)
    setBusy(true);setError('')
    try {
      if(!preview){setPreview(await rpc.call<Preview>('memory.forget_preview',{terms}));return}
      const receipt=await rpc.call<{verified:boolean}>('memory.forget_confirm',{terms,token:preview.token})
      if(receipt.verified){
        const folded=terms.map(t=>t.toLowerCase())
        for(const key of Object.keys(localStorage)){
          if(key.startsWith('builddev:draft:')&&folded.some(t=>(localStorage.getItem(key)||'').toLowerCase().includes(t)))localStorage.removeItem(key)
        }
        window.dispatchEvent(new CustomEvent('builddev:clear-matching-drafts',{detail:terms}))
        setText('');setPreview(null);setDone(true)
      }
    } catch(e){setError(e instanceof Error?e.message:String(e));setPreview(null)}
    finally{setBusy(false)}
  }
  return <dialog className="forget-dialog" ref={modal} aria-labelledby="forget-title" onCancel={e=>{if(busy)e.preventDefault();else close()}}>
    <h2 id="forget-title">{ui('遗忘一件事','Forget something')}</h2>
    {done?<p role="status">{ui('清理完成。已复查本机记录，匹配项为 0。','Cleared and verified. No matches remain in the checked local records.')}</p>:<>
      <label>{ui('要遗忘的原文、名称或其他写法，每行一项','Text, names or alternate spellings to forget, one per line')}
        <textarea autoFocus rows={3} value={text} disabled={busy} onChange={e=>{setText(e.target.value);setPreview(null);setError('')}}/></label>
      <p>{ui('将清理匹配的本机记忆、会话原文、关联运行记录、发现卡片和应用的迁移备份。同一运行生成的回复也会移除。附件、工作区文件和外部平台由你单独管理。','Covers matching local memories, chat text, related run records, Discover and app migration backups. Replies generated in the affected run are removed as well. Attachments, workspace files and external platforms are managed separately.')}</p>
      {preview && (Object.keys(preview.counts).length?<><ul>{Object.entries(preview.counts).map(([key,count])=><li key={key}>{ui(...groups[key])} · {count}</li>)}</ul>
        {!!preview.examples.length&&<details><summary>{ui('查看匹配的对话片段','Show matching chat excerpts')}</summary>{preview.examples.map((sample,i)=><p key={i}>{sample}</p>)}</details>}
        <p>{ui('以后自动读取公开主页或资讯时，也会过滤这些写法。','These expressions will also be filtered from automatic public profile and feed imports.')}</p>
        <strong>{ui('确认后无法撤销。','This cannot be undone.')}</strong></>:<p role="status">{ui('没有匹配项，可换一种写法。','No matches. Try another wording.')}</p>)}
    </>}
    {error&&<p role="alert">{error}</p>}
    <div className="forget-actions"><button disabled={busy} onClick={close}>{done?ui('完成','Done'):ui('取消','Cancel')}</button>
      {!done&&<button className={preview?'danger':'primary'} disabled={busy||!text.trim()||!!preview&&!Object.keys(preview.counts).length} onClick={()=>void apply()}>
        {busy?ui('正在核对…','Checking…'):preview?ui('确认永久清理','Permanently clear'):ui('预览影响范围','Preview affected records')}</button>}</div>
  </dialog>
}
