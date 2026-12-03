const cup = document.getElementById('cup')
const panel = document.getElementById('panel')
const note = document.getElementById('note')
const stamp = document.getElementById('stamp')
const action = document.getElementById('action')
let until = 0
let finished = false
let timer
let press
let dragged = false

function showPanel(open) {
  panel.hidden = !open
  cup.setAttribute('aria-expanded',String(open))
  if(open) window.coffee.expand()
  else window.coffee.fold()
}
function paint() {
  const seconds = Math.max(0,Math.ceil((until-Date.now())/1000))
  if(until && !seconds) {
    until=0
    finished=true
    clearInterval(timer)
    showPanel(true)
  }
  stamp.hidden=!until && !finished
  stamp.textContent=until ? Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0') : '休息一下'
  note.textContent=until ? '这一杯陪你专注中。' : finished ? '这杯喝完啦，起身伸个懒腰？' : '喝口 Dirty，挑一件事开工。'
  action.textContent=until ? '结束专注' : finished ? '好，歇一会儿' : '专注 15 分钟'
  cup.setAttribute('aria-label',until ? '查看专注计时 '+stamp.textContent : '喝一口冰博克')
}
cup.addEventListener('pointerdown', e=>{
  if(e.button!==0 || !e.isPrimary) return
  dragged=false
  press={x:e.screenX,y:e.screenY}
  cup.setPointerCapture(e.pointerId)
  window.coffee.down()
})
cup.addEventListener('pointermove',e=>{
  if(!press) return
  if(Math.hypot(e.screenX-press.x,e.screenY-press.y)>4) dragged=true
  if(dragged) window.coffee.move()
})
cup.addEventListener('lostpointercapture',()=>{press=null;window.coffee.up()})
cup.addEventListener('click',()=>{
  if(dragged){dragged=false;return}
  if(!matchMedia('(prefers-reduced-motion: reduce)').matches)
    cup.animate([{transform:'rotate(0)'},{transform:'rotate(-7deg)'},{transform:'rotate(0)'}],{duration:360})
  paint()
  showPanel(panel.hidden)
})
action.addEventListener('click',()=>{
  clearInterval(timer)
  if(until || finished){until=0;finished=false}
  else {until=Date.now()+15*60*1000;timer=setInterval(paint,500)}
  paint()
  showPanel(false)
})
document.getElementById('close').addEventListener('click',()=>showPanel(false))
paint()
