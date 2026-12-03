/**
 * [INPUT]: 已登记的公开主页、本机跳过偏好、用户填写的账号与 Composio 连接状态。
 * [OUTPUT]: 用户提交时先登记公开主页，再发起开发者资料调研；可一键打开 GitHub 授权链接。
 * [POS]: 主对话首次引导；沿用聊天审批，不接收登录凭据。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */
import {useState} from 'react'
import {ErrorBox} from '../components/Primitives'
import {useQuery,useQueryClient} from '@tanstack/react-query'
import {rpc} from '../rpc'
import {ui} from '../appearance'
import type {DiscoverCard} from './DiscoverPage'

type ProfileFinding = {source:string;summary:string;project:string;action:[string,string,string,string]}
type PublicProfileState = {social_links:string[];public_findings?:ProfileFinding[];source_reads?:Record<string,{status:string}>}

export function FirstProfileFindings({links,choose}:{links:string[];choose:(text:string)=>void}){
  const profile=useQuery({queryKey:['memory-structured'],queryFn:()=>rpc.call<PublicProfileState>('memory.structured',{})})
  const data=profile.data
  const findings=(data?.public_findings??[]).filter(item=>links.includes(item.source))
  const feed=useQuery({queryKey:['discover'],enabled:findings.length>0,queryFn:()=>rpc.call<{news:DiscoverCard[]}>('discover.list')})
  if (!data) return null
  const sources=links.filter(url=>data.social_links.includes(url))
  const reading=feed.data?.news.find(item=>item.profile_source && findings.some(f=>f.source===item.profile_source) && item.source)
  const next=findings[0]?.action
  const waiting=sources.filter(url=>!data.source_reads?.[url] || data.source_reads[url].status==='reading')
  const failed=sources.filter(url=>data.source_reads?.[url]?.status==='failed')
  if (!findings.length && !waiting.length && !failed.length) return null
  return <section className="first-profile-findings" aria-label={ui('从公开主页认识你','From your public profiles')} aria-live="polite">
    {findings.map(f=><p key={f.source}>{f.summary} <a href={f.source} target="_blank" rel="noreferrer">{ui('来源','Source')}</a></p>)}
    {!!waiting.length && <small>{ui('正在读取','Reading')} {new URL(waiting[0]).hostname}…</small>}
    {!!failed.length && <small>{failed.map(url=>new URL(url).hostname).join('、')} · {ui('读取失败，可在个人档案重试。','Could not read. Retry in your profile.')}</small>}
    {next && <button onClick={()=>choose(ui(next[2],next[3]))}>{ui(next[0],next[1])}</button>}
    {reading && <p>{ui('相关读物','Related reading')} · <a href={reading.source} target="_blank" rel="noreferrer">{reading.title}</a></p>}
  </section>
}

export function DeveloperIntro({busy,start,expanded=false,force=false}:{busy:boolean;start(text:string):void;expanded?:boolean;force?:boolean}){
  const key='builddev:developer-intro:v1'
  const [hidden,hide]=useState(()=>localStorage.getItem(key)==='done')
  const [account,setAccount]=useState('')
  const [follow,setFollow]=useState(false)
  const [site,setSite]=useState('')
  const [stack,setStack]=useState('')
  const [saving,setSaving]=useState(false),[failure,setFailure]=useState<Error|null>(null)
  const cache=useQueryClient()
  const profile=useQuery({queryKey:['memory-structured'],enabled:!hidden,
    queryFn:()=>rpc.call<{social_links:string[]}>('memory.structured',{})})
  const gh=useQuery({queryKey:['github-status'],enabled:!hidden,
    queryFn:()=>rpc.call<{available:boolean;connected:boolean;count?:number}>('github.status',{}),staleTime:60_000})
  function dismiss(){localStorage.setItem(key,'done');hide(true)}
  if(!force && (hidden || !profile.data || (profile.data.social_links?.length && !saving && !failure))) return null
  const ghReady = gh.data?.connected && (gh.data.count??1)===1
  const ghComposio = gh.data?.available
  async function connectGitHub(){
    try {
      const r = await rpc.call<{url:string;available:boolean}>('github.connect',{})
      if(r.url) window.open(r.url,'_blank','noopener')
    } catch { /* 忽略，用户可手动填写用户名 */ }
  }
  return <details id="public-profile" tabIndex={-1} className="project-brief" open={expanded || force || undefined}><summary>{ui('从公开开发者资料认识你', 'Import a public developer profile')}</summary>
    <form className="developer-intro" onSubmit={async e=>{
    e.preventDefault()
    if(busy||saving)return
    setFailure(null)
    const stackId=stack.trim().match(/^(?:https:\/\/stackoverflow\.com\/users\/)?([1-9]\d{0,11})(?:\/[^/?#]*)?\/?$/)?.[1]
    if(stack.trim()&&!stackId){setFailure(new Error(ui("请填写 Stack Overflow 公开主页或数字 ID","Enter a Stack Overflow profile URL or numeric ID")));return}
    setSaving(true)
    const github = account.trim() || (ghReady ? '@connected' : '')
    let links: string
    try {
      const saved = await rpc.call<{links:string[];github:string}>('memory.register_public_profiles',{
        github, website:site.trim(), stack:stackId,
      })
      links = saved.links.join('\n')
      if(follow && (saved.github || stackId)){
        await rpc.call('discover.configure',{
          ...(saved.github ? {github:github==='@connected' ? github : saved.github} : {}),
          ...(stackId ? {stack:stackId} : {}),
        })
        void cache.invalidateQueries({queryKey:['discovery-sources']})
        void cache.invalidateQueries({queryKey:['discover']})
      }
    } catch(error) {
      setFailure(error instanceof Error ? error : new Error(String(error)))
      setSaving(false)
      return
    }
    setSaving(false)
    start(ui(`请读取我已登记的公开开发者主页：\n${links}\n根据公开仓库和作品总结我的项目与技术方向，附来源。基于一个有来源的具体发现，推荐恰好一件现在就能做的事。让我选择开始或纠正你的理解，核对前不要写入长期记忆。`,
      `Read the public profiles I added to my developer profile:\n${links}\nSummarize projects and technologies with sources. Suggest exactly one immediately useful action tied to a specific finding. Invite me to start it or correct you before remembering anything.`)+(follow?ui(ghReady?' 我也授权你每天复盘我已连接的 GitHub 公开项目，更新带来源的记忆。':' 我也授权你每天复盘上述公开主页，更新带来源的记忆。',ghReady?' Review my connected GitHub projects daily and update sourced memory.':' Review these public profiles daily and update sourced memory.'):''))
    dismiss()
  }}>
    <strong>{ui('从你的公开项目认识你','Start with your public projects')}</strong>
    <p>{ui('我会先读 GitHub，再读你的个人主页，把公开项目和主页自述连同来源记入开发者档案。你可以在对话里核对我的理解。','I’ll read GitHub first, then your website, and save what I find with sources in your developer profile. You can review my understanding here in chat.')}</p>
    {ghComposio && !ghReady && (
      <p>
        <button type="button" className="primary" onClick={connectGitHub} disabled={busy}>
          {ui('一键连接 GitHub（推荐）','Connect GitHub (recommended)')}
        </button>
        <span style={{marginLeft:8,color:'var(--muted)',fontSize:12}}>
          {ui('通过已连接的 GitHub 账户读取公开项目','Read public projects through the connected GitHub account')}
        </span>
      </p>
    )}
    {ghReady && <p style={{color:'var(--success)',fontSize:12}}>{ui('GitHub 已连接','GitHub connected')}</p>}
    <label>GitHub <input required={!site.trim()&&!stack.trim()&&!ghReady} maxLength={120} placeholder={ui("用户名或 GitHub 主页","Username or GitHub profile URL")} value={account} onChange={e=>setAccount(e.target.value)}/></label>
    <label>Stack Overflow <input placeholder={ui('公开主页或数字 ID（可选）','Profile URL or numeric ID (optional)')} value={stack} onChange={e=>setStack(e.target.value)}/></label>
    <label>{ui('其他公开主页（可选）','Other public profile (optional)')} <input type="url" pattern="https://.+" placeholder="https://" value={site} onChange={e=>setSite(e.target.value)}/></label>
    <label><input type="checkbox" checked={follow} onChange={e=>setFollow(e.target.checked)}/>{ui('在发现页用这些公开账号生成推荐，并定期复盘重要变化','Use these public accounts for Discover recommendations and regular reviews')}</label>
    <button className="primary" disabled={busy || saving || (!account.trim() && !site.trim() && !stack.trim() && !ghReady)}>{ui('读取公开资料','Read public profiles')}</button>
    <button type="button" onClick={dismiss}>{ui('跳过','Skip')}</button>
  {failure&&<ErrorBox error={failure}/>}
  </form></details>
}
