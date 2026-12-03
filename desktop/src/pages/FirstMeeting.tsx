import {useState} from 'react'
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {ui} from '../appearance'
import {rpc} from '../rpc'
import {ErrorBox} from '../components/Primitives'

export function FirstMeeting() {
  const client=useQueryClient()
  const identity=useQuery({queryKey:['identity'],queryFn:()=>rpc.call<{user?:string;agent?:string}>('chat.identity')})
  const [user,setUser]=useState('')
  const [agent,setAgent]=useState('BuildDev.Bot')
  const save=useMutation({mutationFn:()=>rpc.call('chat.identity',{user:user.trim(),agent:agent.trim()}),
    onSuccess:value=>client.setQueryData(['identity'],value)})
  if(!identity.data) return null
  if(identity.data.user) return <p>{ui(`你好，${identity.data.user}。我是${identity.data.agent}。`,`Hi ${identity.data.user}, it's ${identity.data.agent}.`)}</p>
  return <details className="first-meeting-options"><summary>{ui('设置称呼','Set names')}</summary><form className="first-meeting" onSubmit={e=>{e.preventDefault();save.mutate()}}>
    <h3>{ui('你好，我是 BuildDev.Bot。','Hi, I’m BuildDev.Bot.')}</h3>
    <p>{ui('可以把一个项目交给我，过几天回来接着聊。先认识一下，我该怎么称呼你？你也可以给我起个名字。','Give me a project and we can pick it up together days later. What should I call you? You can name me, too.')}</p>
    <div><label>{ui('我叫','Call me')}<input value={user} onChange={e=>setUser(e.target.value)} required maxLength={32} autoComplete="nickname"/></label>
    <label>{ui('我叫你','I’ll call you')}<input value={agent} onChange={e=>setAgent(e.target.value)} required maxLength={32}/></label>
    <button disabled={save.isPending || !user.trim() || !agent.trim()}>{ui('就这么叫','Save names')}</button></div>
    {save.error && <ErrorBox error={save.error}/>}
  </form></details>
}
