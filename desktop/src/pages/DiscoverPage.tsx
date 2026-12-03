import {useEffect,useRef,useState} from 'react'
import {useQuery,useMutation,useQueryClient} from '@tanstack/react-query'
import {Compass, ArrowUpRight, Share2,ChevronLeft,ChevronRight} from 'lucide-react'
import {rpc} from '../rpc'
import {MiniApp} from '../components/MiniApp'
import {DiscoverSources} from './DiscoverSources'
import {ui} from '../appearance'
import {Page,ErrorBox,useToast,openExternalUrl} from '../components/Primitives'

export type DiscoverCard={id:string;title:string;label:string;kind:string;why:string;body:string;chat:string;origin:string;element:string;at:string;priority:boolean;seen:boolean;decision?:string;source?:string;profile_source?:string;topic?:string;person?:string;prompt?:string;artifact?:string}

type Feed={cards:DiscoverCard[];news:DiscoverCard[];unavailable:string[]}
type Props={open:(card:DiscoverCard)=>void;connect:()=>void;discuss:(chat:string,draft?:string)=>void}

function ContactForm({saved}:{saved:()=>void}){
  const [name,setName]=useState(''),[last,setLast]=useState(''),[due,setDue]=useState('')
  const add=useMutation({mutationFn:()=>rpc.call('discover.contact',{name,last,due}),onSuccess:()=>{setName('');setLast('');setDue('');saved()}})
  return <details className="discovery-sources"><summary>{ui('管理关系跟进','Manage contact follow-ups')}</summary>
    <form onSubmit={e=>{e.preventDefault();add.mutate()}}>
      <label>{ui('联系人','Contact')}<input required maxLength={90} value={name} onChange={e=>setName(e.target.value)}/></label>
      <label>{ui('上次联系','Last in touch')}<input type="date" value={last} onChange={e=>setLast(e.target.value)}/></label>
      <label>{ui('约定跟进','Follow up on')}<input type="date" value={due} onChange={e=>setDue(e.target.value)}/></label>
      <button disabled={!name.trim()||(!last&&!due)||add.isPending}>{ui('保存跟进','Save follow-up')}</button>{add.error&&<ErrorBox error={add.error}/>}
    </form></details>
}

function Suggestions({cards,show}:{cards:DiscoverCard[];show:(card:DiscoverCard)=>void}){
  const rail=useRef<HTMLDivElement>(null)
  const [ends,setEnds]=useState({start:true,end:false})
  useEffect(()=>{
    const el=rail.current
    if(!el)return
    function measure(){if(el)setEnds({start:el.scrollLeft<=2,end:el.scrollLeft+el.clientWidth>=el.scrollWidth-2})}
    const observer=new ResizeObserver(measure)
    observer.observe(el);measure();el.addEventListener('scroll',measure,{passive:true})
    return ()=>{observer.disconnect();el.removeEventListener('scroll',measure)}
  },[cards.length])
  function move(direction:number){const el=rail.current;if(el)el.scrollBy({left:direction*((el.firstElementChild?.getBoundingClientRect().width||el.clientWidth)+12),
    behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})}
  return <section className="discovery-section"><div className="discovery-heading"><h2>{ui('为你整理','For you')}</h2>
    {!(ends.start&&ends.end)&&<div><button className="icon" aria-label={ui('上一张建议','Previous suggestion')} disabled={ends.start} onClick={()=>move(-1)}><ChevronLeft size={18}/></button>
    <button className="icon" aria-label={ui('下一张建议','Next suggestion')} disabled={ends.end} onClick={()=>move(1)}><ChevronRight size={18}/></button></div>}</div>
    <div className="suggestion-rail" ref={rail} tabIndex={0} role="region" aria-label={ui('横排建议','Suggestions carousel')} onKeyDown={e=>{
      if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();move(e.key==='ArrowRight'?1:-1)}
    }}>{cards.map(c=><button className="discover-card" key={c.id} onClick={()=>show(c)}>
      <small>{c.label} · {c.origin}{!c.seen&&<i aria-label={ui('未读','Unread')}/>}</small><strong>{c.title}</strong><span>{c.why}</span>
    </button>)}</div></section>
}

export function DiscoverPage({open,connect,discuss}:Props){
  const notify=useToast(), cache=useQueryClient()
  const feed=useQuery({queryKey:['discover'],queryFn:()=>rpc.call<Feed>('discover.list'),refetchOnMount:'always',refetchInterval:45000})
  const [selected,setSelected]=useState(''),[filter,setFilter]=useState('all')
  const [snapshot,setSnapshot]=useState<DiscoverCard|null>(null)
  const reload=()=>cache.invalidateQueries({queryKey:['discover']})
  useEffect(()=>{let alive=true;void rpc.call('discover.refresh').then(()=>{if(alive)void cache.invalidateQueries({queryKey:['discover']})}).catch(()=>{})
    return ()=>{alive=false}},[cache])
  const cards=feed.data?.cards||[], news=feed.data?.news||[]
  const current=selected ? [...cards,...news].find(c=>c.id===selected)||
    (snapshot?.kind==='profile'||snapshot?.profile_source ? null : snapshot):null
  const read=useMutation({mutationFn:(id:string)=>rpc.call('discover.open',{id}),onSuccess:reload,onError:reload})
  const less=useMutation({mutationFn:(c:DiscoverCard)=>rpc.call('discover.less',{id:c.id}),onSuccess:async()=>{setSelected('');await reload();notify(ui('已减少同类推荐','You’ll see fewer like this'),'success')}})
  const ask=useMutation({mutationFn:(c:DiscoverCard)=>rpc.call<{chat:string}>('discover.discuss',{id:c.id}),
    onSuccess:(res,c)=>{void cache.invalidateQueries({queryKey:['conversations']});discuss(res.chat,c.prompt)}})
  const useApp=useMutation({mutationFn:(id:string)=>rpc.call<{chat:string}>('discover.use_template',{id}),onSuccess:r=>{for(const key of ['conversations','goal-boards','discover'])void cache.invalidateQueries({queryKey:[key]});discuss(r.chat)}})
  const contacted=useMutation({mutationFn:(c:DiscoverCard)=>rpc.call('discover.contacted',{id:c.id}),onSuccess:()=>{setSelected('');void reload();notify(ui('已记录本次联系','Contact recorded'),'success')}})
  function show(c:DiscoverCard){setSnapshot(c);setSelected(c.id);if(!c.seen)read.mutate(c.id)}
  async function share(c:DiscoverCard){
    const text=[c.title,c.body,c.source].filter(Boolean).join('\n')
    try {if(navigator.share)await navigator.share({title:c.title,text})
      else {await navigator.clipboard.writeText(text);notify(ui('已复制','Copied'),'success')}}catch(e){if(!(e instanceof DOMException && e.name==='AbortError'))notify(String(e),'danger')}
  }
  const askLabel=ui('就此问 BuildDev.Bot','Ask BuildDev.Bot about this'), lessLabel=ui('少推荐此类内容','Show less like this')
  const filters=[['all',ui('全部','All')],['news',ui('资讯','Articles')],['app_update',ui('我的应用','My apps')],['template',ui('推荐应用','App ideas')]]
  const visible=news.filter(c=>filter==='all'||c.kind===filter||(filter==='news'&&['stack','guide'].includes(c.kind)))
  return <Page title={ui('发现','Discover')} subtitle={ui('与你正在做的事有关。','Updates from the work you care about.')}>
    {feed.error&&<ErrorBox error={feed.error}/>}
    {(less.error||ask.error||contacted.error||useApp.error)&&<ErrorBox error={less.error||ask.error||contacted.error||useApp.error}/>}
    {feed.isLoading&&<p>{ui('正在整理…','Loading…')}</p>}
    {current ? <article className="discover-detail"><button onClick={()=>{setSelected('');void reload()}}>{ui('返回卡片流','Back to feed')}</button>
      <small>{current.label} · {current.origin}{current.at?' · '+new Date(current.at).toLocaleDateString():''}</small>
      <h2>{current.title}</h2><p>{current.why}</p><div className="discover-body">{current.body}</div>
      {current.profile_source && <a href={current.profile_source} target="_blank" rel="noreferrer">{ui('推荐所依据的主页','Profile behind this recommendation')} <ArrowUpRight size={14}/></a>}
      {current.source?.startsWith('https://')&&<a href={current.source} target="_blank" rel="noreferrer" onClick={e=>{e.preventDefault();openExternalUrl(current.source!)}}>{ui('查看原文','Read source')} <ArrowUpRight size={14}/></a>}
      <div className="reply-options">
        {current.kind==='profile' && current.prompt && <button className="primary" onClick={()=>discuss(current.chat,current.prompt)}>{ui('把这一步放进对话框','Draft this next step')}</button>}
        {cards.some(c=>c.id===current.id) && !['profile','person','connector','reconnect','followup'].includes(current.kind) && <button className="primary" onClick={()=>open(current)}>{ui('回到原对话','Open in chat')}</button>}
        {current.kind==='app_update' && (current.artifact ? <MiniApp id={current.artifact} title={current.title} label={ui('打开我的应用','Open my app')} back={()=>open(current)}/>
          : <button onClick={()=>open(current)}>{ui('打开我的应用','Open my app')}</button>)}
        {current.kind==='template'&&<button disabled={useApp.isPending} onClick={()=>useApp.mutate(current.id)}>{ui('使用这个应用','Use this app')}</button>}
        <button disabled={ask.isPending} onClick={()=>ask.mutate(current)}>{askLabel}</button>
        {current.person&&<button disabled={contacted.isPending} onClick={()=>contacted.mutate(current)}>{ui('记录今天已联系','Mark contacted today')}</button>}
        {!current.priority&&<button disabled={less.isPending} onClick={()=>less.mutate(current)}>{lessLabel}</button>}
        <button onClick={()=>void share(current)}><Share2 size={14}/>{ui('分享','Share')}</button>
      </div></article> : feed.data && <>
      {cards.length>0?<Suggestions cards={cards} show={show}/>:<section className="discover-empty"><Compass size={23}/><h2>{ui('暂时没有待处理的建议','No suggestions need your attention')}</h2>
        <p>{ui('有待决定的事、项目进展或关注的人有新动态时，会出现在这里。你可以继续浏览下面的资讯。','Decisions, project updates and news from people you follow appear here. You can browse News below.')}</p>
        <button onClick={connect}>{ui('从 GitHub 或个人主页开始','Start with GitHub or your website')}</button></section>}
      <section className="discovery-section"><div className="discovery-heading"><h2>News</h2><div className="news-filters" aria-label={ui('筛选 News','Filter News')}>{filters.map(([id,label])=><button key={id} aria-pressed={filter===id} onClick={()=>setFilter(id)}>{label}</button>)}</div></div>
        <div className="news-list">{visible.map(c=><article key={c.id} className="news-item"><small>{c.label} · {c.origin}{c.at?' · '+new Date(c.at).toLocaleDateString():''}</small>
          <h3><button onClick={()=>show(c)}>{c.title}</button></h3><p>{c.body}</p>
          <div className="news-actions">{c.kind==='template'&&<button disabled={useApp.isPending} onClick={()=>useApp.mutate(c.id)}>{ui('使用这个应用','Use this app')}</button>}<button disabled={ask.isPending} onClick={()=>ask.mutate(c)}>{askLabel}</button>
          <button disabled={less.isPending} onClick={()=>less.mutate(c)}>{lessLabel}</button></div></article>)}</div>
        {!visible.length&&<p className="field-note">{ui('这个分类暂时没有新内容。','No items in this category yet.')}</p>}
        {!!feed.data.unavailable.length&&<small className="field-note">{ui('暂未更新的来源','Sources awaiting refresh')} · {feed.data.unavailable.join('、')}</small>}
      </section>
      <DiscoverSources/><ContactForm saved={()=>void reload()}/>
    </>}
  </Page>
}
