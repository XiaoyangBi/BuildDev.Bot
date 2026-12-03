import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query'
import {rpc} from '../rpc'
import {ui} from '../appearance'
import {ErrorBox} from './Primitives'

export type TrackedGoal = {id:string;revision:number;status:string;title:string;records?:Record<string,{
  key:string;title:string;status:string;action:string;instruction:string;submitted?:string
}>}

export function TrackingRecords({goal}:{goal:TrackedGoal}) {
  const cache=useQueryClient()
  const intent=useMutation({
    mutationFn:(key:string)=>rpc.call('goal.intent',{goal_id:goal.id,record:key,revision:goal.revision}),
    onSettled:()=>cache.invalidateQueries({queryKey:['goal-boards']}),
  })
  return <>{Object.values(goal.records||{}).map(row=><div className="tracking-row" key={row.key}>
    <strong>{row.title}</strong><span>{row.status}</span>
    {row.action && row.instruction && <button disabled={goal.status!=='active'||!!row.submitted||intent.isPending}
      onClick={()=>intent.mutate(row.key)}>{row.submitted?ui('已交给助手','Sent to agent'):row.action}</button>}
  </div>)}{intent.error && <ErrorBox error={intent.error}/>}</>
}

export function AppTracking({chat}:{chat:string}) {
  const boards=useQuery({queryKey:['goal-boards',chat],refetchInterval:15000,
    queryFn:()=>rpc.call<{goals:TrackedGoal[]}>('goal.boards',{conversation_id:chat})})
  const goals=boards.data?.goals.filter(g=>Object.keys(g.records||{}).length)
  return goals?.length ? <aside className="app-tracking">{goals.map(g=><section key={g.id}>
    <h3>{g.title}</h3><TrackingRecords goal={g}/></section>)}</aside> : null
}
