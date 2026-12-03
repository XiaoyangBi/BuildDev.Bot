import { describe, expect, it } from 'vitest'
import { queueDesktopApproval, reduceAgentEvent, resolveApproval, showsLiveReply, visibleChatMessage } from './liveState'
import type { Approval } from './types'

const approval=(id:string,tool_name='computer_click'):Approval=>({id,run_id:'run',tool_name,arguments:{},reason:'test',status:'pending',created_at:'now'})

describe('live run state',()=>{
  it('shows one answer during history/stream handoff, not internal rows',()=>{
    const live=reduceAgentEvent(null,{run_id:'r',type:'assistant_delta',delta:'answer'})!
    expect(visibleChatMessage({role:'tool',content:'raw JSON'})).toBe(false)
    expect(visibleChatMessage({role:'assistant',content:null,reasoning:'debug'})).toBe(false)
    expect(showsLiveReply(live,[{role:'assistant',content:'answer',run_id:'previous'}])).toBe(true)
    expect(showsLiveReply(live,[{role:'assistant',content:'answer',run_id:'r'}])).toBe(false)
    expect(showsLiveReply({...live,status:'completed'})).toBe(false)
  })
  it('hands old text to history while a steering message starts a new segment',()=>{
    const old = reduceAgentEvent(null,{run_id:'r',type:'assistant_delta',delta:'first'})!
    const redirected = reduceAgentEvent(old,{run_id:'r',type:'steer_applied'})!
    expect(redirected.content).toBe('')
    expect(showsLiveReply(redirected,[{role:'assistant',run_id:'r',content:'first'},
      {role:'user',run_id:'r',content:'change direction'}])).toBe(true)
  })
  it('assembles streamed text, reasoning and tool activity',()=>{
    let state=reduceAgentEvent(null,{run_id:'run',type:'assistant_delta',delta:'你'})
    state=reduceAgentEvent(state,{run_id:'run',type:'assistant_delta',delta:'好'})
    state=reduceAgentEvent(state,{run_id:'run',type:'reasoning_delta',delta:'分析'})
    expect(state).toMatchObject({content:'你好',reasoning:'分析'})
    state=reduceAgentEvent(state,{run_id:'run',type:'tool_call',tool_call:{name:'read_file'}})
    expect(state).toMatchObject({content:'',reasoning:'',tools:['read_file'],toolActivity:[{name:'read_file',status:'running'}],status:'running'})
    state=reduceAgentEvent(state,{run_id:'run',type:'assistant_delta',delta:'最终结论'})
    expect(state?.content).toBe('最终结论')
  })

  it('keeps the final text visible until the saved answer reaches the chat',()=>{
    const live=reduceAgentEvent(null,{run_id:'r',type:'assistant_delta',delta:'Nearly'})!
    const end=reduceAgentEvent(live,{run_id:'r',type:'agent_completed',message:{content:'Done'}})!
    expect(showsLiveReply(end,[])).toBe(true)
    expect(end.content).toBe('Done')
    expect(showsLiveReply(end,[{role:'assistant',content:'Done',run_id:'r'}])).toBe(false)
  })
  it('does not mix deltas from different runs',()=>{
    const first=reduceAgentEvent(null,{run_id:'one',type:'assistant_delta',delta:'old'})
    const second=reduceAgentEvent(first,{run_id:'two',type:'assistant_delta',delta:'new'})
    expect(second).toMatchObject({runId:'two',content:'new'})
  })

  it('does not restart the reply for events after completion',()=>{
    const running=reduceAgentEvent(null,{run_id:'run',type:'agent_started'})
    const completed=reduceAgentEvent(running,{run_id:'run',type:'agent_completed'})
    expect(completed).toMatchObject({runId:'run',status:'completed'})
    expect(reduceAgentEvent(completed,{run_id:'run',type:'post_run_started'})).toBe(completed)
    expect(reduceAgentEvent(null,{run_id:'run',type:'post_run_completed'})).toBeNull()
    expect(reduceAgentEvent(null,{run_id:'run',type:'agent_completed'})).toBeNull()
    expect(reduceAgentEvent(completed,{run_id:'run',type:'assistant_delta',delta:'late'})).toBe(completed)
  })
})

describe('desktop approval queue',()=>{
  it('keeps only unique desktop-scoped approvals',()=>{
    const computer=approval('a')
    const sandbox=approval('b','shell')
    expect(queueDesktopApproval([],sandbox)).toEqual([])
    expect(queueDesktopApproval(queueDesktopApproval([],computer),computer)).toEqual([computer])
  })

  it('removes resolved approvals',()=>{
    expect(resolveApproval([approval('a'),approval('b')],'a').map(item=>item.id)).toEqual(['b'])
  })
})
