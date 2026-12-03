import {useEffect,useState} from 'react'
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {rpc} from '../rpc'
import {ui} from '../appearance'
import {ErrorBox} from '../components/Primitives'

type Sources={github:string;stack:string}
export function DiscoverSources({onSaved}:{onSaved?:()=>void}) {
  const cache=useQueryClient()
  const current=useQuery({queryKey:['discovery-sources'],queryFn:()=>rpc.call<Sources>('discover.sources')})
  const [github,setGithub]=useState('')
  const [stack,setStack]=useState('')
  const [connected,setConnected]=useState(false)
  useEffect(()=>{if(current.data){
    setGithub(current.data.github==='@connected'?'':current.data.github)
    setConnected(current.data.github==='@connected')
    setStack(current.data.stack)
  }},[current.data])
  const gh=useQuery({queryKey:['github-status'],queryFn:()=>rpc.call<{connected:boolean;count?:number}>('github.status'),staleTime:60000})
  const save=useMutation({mutationFn:()=>rpc.call('discover.configure',{github:connected?'@connected':github,stack}),
    onSuccess:async()=>{await cache.invalidateQueries({queryKey:['discovery-sources']});await cache.invalidateQueries({queryKey:['discover']})
      await rpc.call('discover.refresh');await cache.invalidateQueries({queryKey:['discover']});onSaved?.()}})
  return <details className="discovery-sources"><summary>{ui('个性化来源','Personalization sources')}</summary>
    <form onSubmit={e=>{e.preventDefault();save.mutate()}}>
      <p>{ui('选择允许发现页持续读取的公开账号。清空后保存即可停止使用该来源。','Choose public accounts for ongoing recommendations. Clear and save a source to disconnect it.')}</p>
      {((gh.data?.connected&&(gh.data.count??1)===1)||connected) && <label><input type="checkbox" checked={connected} onChange={e=>setConnected(e.target.checked)}/>{ui('使用已授权的 GitHub 账号','Use my connected GitHub account')}</label>}
      {!connected && <label>GitHub<input value={github} placeholder={ui('GitHub 用户名','GitHub username')} onChange={e=>setGithub(e.target.value)}/></label>}
      <label>Stack Overflow<input value={stack} placeholder={ui('公开主页链接或数字 ID','Public profile URL or numeric ID')} onChange={e=>setStack(e.target.value)}/></label>
      <button disabled={!current.data||save.isPending}>{save.isPending?ui('正在更新…','Updating…'):ui('保存来源授权','Save source permissions')}</button>
      {save.isSuccess && <small role="status">{ui('来源已更新','Sources updated')}</small>}
      {save.error && <ErrorBox error={save.error}/>}
    </form></details>
}
