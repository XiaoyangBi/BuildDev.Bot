import {useQuery} from '@tanstack/react-query'
import {rpc} from '../rpc'
import {ArrowRight, BookOpenCheck, GitBranch, ListChecks, UserRound} from 'lucide-react'
import {useAppearance,ui} from '../appearance'

export function NextReplies({chat,last,choose}:{chat:string;last?:number;choose:(prompt:string)=>void}) {
  const {language}=useAppearance()
  const res=useQuery({queryKey:['next-replies',chat,last,language],enabled:!!chat && !!last,
    queryFn:()=>rpc.call<{items:{label:string;prompt:string;source:string;intent:string}[];message_id:number}>('conversation.suggestions',{conversation_id:chat,language})})
  return <>{res.data?.message_id===last && res.data?.items.map(item=>{
    const Icon = item.source==='goal' ? ListChecks : item.source==='memory' ? UserRound : item.intent==='check' ? BookOpenCheck : item.intent==='explore' ? GitBranch : ArrowRight
    const origin = item.source==='goal' ? ui('未完成的目标','Open goal') : item.source==='memory' ? ui('已确认的偏好','Confirmed preference') : ui('本轮对话','This conversation')
    return <button type="button" key={item.intent} onClick={()=>choose(item.prompt)}
      title={origin+' · '+ui('填入草稿','Insert into draft')+'\n'+item.prompt}><Icon aria-hidden="true" size={13}/>{item.label}</button>
  })}</>
}
