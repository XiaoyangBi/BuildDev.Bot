import {useLayoutEffect, useRef, useState} from 'react'
import {ui} from '../appearance'

type Side = 'left' | 'right'
const key = (side:Side) => 'builddev:chat-pane:'+side
const clamp = (n:number,min:number,max:number) => Math.max(min,Math.min(max,n))

export function useChatPanes(docked:boolean, historyVisible:boolean, activityVisible:boolean, reviewing:boolean) {
  const layout = useRef<HTMLDivElement>(null)
  const [width,setWidth] = useState(window.innerWidth)
  const [sizes,setSizes] = useState(()=>({
    left:Number(localStorage.getItem(key('left'))) || 0,
    right:Number(localStorage.getItem(key('right'))) || 0,
  }))
  useLayoutEffect(()=>{
    const element = layout.current
    if (!element) return
    const observe = () => setWidth(element.clientWidth)
    observe()
    const observer = new ResizeObserver(observe)
    observer.observe(element)
    return ()=>observer.disconnect()
  },[])
  const drawer = window.matchMedia('(max-width:760px)').matches
  const both = docked && historyVisible && activityVisible
  const room = Math.max(0,width-380)
  const leftDefault = drawer ? 300 : 216
  const rightDefault = reviewing ? 350 : docked ? clamp(window.innerWidth*.17,215,290) : 320
  const leftMax = Math.max(180,Math.min(500,drawer ? width-12 : room-(both ? 210 : 0)))
  const left = clamp(sizes.left || leftDefault,180,leftMax)
  const rightMax = Math.max(210,Math.min(560,docked ? room-(both ? left : 0) : width-12))
  const right = clamp(sizes.right || rightDefault,210,rightMax)
  const update = (side:Side,value:number,save:boolean) => {
    setSizes(prev=>({...prev,[side]:value}))
    if (save) localStorage.setItem(key(side),String(value))
  }
  return {layout,
    left:{side:'left' as const,width:left,min:180,max:both ? Math.min(leftMax,room-right) : leftMax,initial:leftDefault,update},
    right:{side:'right' as const,width:right,min:210,max:rightMax,initial:rightDefault,update}}
}

export function PaneDivider({side,width,min,max,initial,update}:{
  side:Side;width:number;min:number;max:number;initial:number;update(side:Side,value:number,save:boolean):void
}) {
  const drag = useRef<{id:number;x:number;width:number}|null>(null)
  const direction = side==='left' ? 1 : -1
  const resize = (value:number,save:boolean) => update(side,clamp(Math.round(value),min,max),save)
  const label = side==='left' ? ui('调整会话侧栏宽度','Resize chat history') : ui('调整任务栏宽度','Resize activity panel')
  return <div className={'pane-divider '+side} role="separator" aria-label={label} aria-orientation="vertical"
    aria-controls={side==='left'?'chat-history':'chat-activity'} aria-valuemin={min} aria-valuemax={max}
    aria-valuenow={width} tabIndex={0} title={label}
    onPointerDown={e=>{
      if(e.button!==0 || !e.isPrimary) return
      e.preventDefault()
      e.currentTarget.focus()
      e.currentTarget.setPointerCapture(e.pointerId)
      drag.current={id:e.pointerId,x:e.clientX,width}
    }}
    onPointerMove={e=>{
      const start=drag.current
      if(start?.id===e.pointerId) resize(start.width+direction*(e.clientX-start.x),false)
    }}
    onPointerUp={e=>{
      const start=drag.current
      if(start?.id===e.pointerId) resize(start.width+direction*(e.clientX-start.x),true)
      drag.current=null
    }}
    onLostPointerCapture={()=>{drag.current=null}}
    onDoubleClick={()=>resize(initial,true)}
    onKeyDown={e=>{
      if(e.key==='ArrowLeft' || e.key==='ArrowRight') {
        e.preventDefault()
        resize(width+direction*(e.key==='ArrowRight'?16:-16),true)
      } else if(e.key==='Home' || e.key==='End') {
        e.preventDefault()
        resize(e.key==='Home'?min:max,true)
      }
    }}/>
}
