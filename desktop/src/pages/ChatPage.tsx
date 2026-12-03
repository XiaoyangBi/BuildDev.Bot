/**
 * [INPUT]: 依赖 @tanstack/react-query、react-markdown、../rpc、../liveState、../domain/status、../components/Primitives
 * [OUTPUT]: 会话进展、可核对的读取记录、按需任务栏与日志分析入口
 * [POS]: desktop/src/pages 的核心对话工作区；由 App.tsx 挂载，并通过回调跳转至 RunExplorer
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { stripInlineMarkdown } from '../text'
import {
  ArrowUp,
  CircleAlert,
  Bot,
  ChevronRight,
  Compass,
  FileOutput,
  Menu,
  PauseCircle,
  Pencil,
  Pin,
  PinOff,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  PanelLeft,
  PanelRight,
  Trash2,
  X,
  Zap,
} from 'lucide-react'
import { DraftAttachment, FilePicker, FilePreview, encodeFile } from '../components/ChatFiles'
import { CopyMessage, MessageActions } from '../components/MessageActions'
import { ArtifactDownload } from '../components/ArtifactDownload'
import {ApprovalObservation} from '../components/ApprovalObservation'
import {PaneDivider,useChatPanes} from '../components/PaneDivider'
import {MiniApp,isMiniApp} from '../components/MiniApp'
import { approvalFacts, approvalReason, approvalTitle, permissionScopeLabel } from '../approvalPresentation'
import { useConfirmAction } from '../ConfirmDialog'
import { Busy, ErrorBox, StatusBadge, openExternalUrl } from '../components/Primitives'
import {NextReplies} from './NextReplies'
import { ConventionReview, RecallSources, conventionText } from './ChatMemory'
import { Dictation } from '../components/Dictation'
import { ProjectBrief, type BriefDecision } from './ProjectBrief'
import { ChatBrowser } from './ChatBrowser'
import {conversationProgress, readsByAnswer, toolLabel, type BackgroundJob} from './chatProgress'
import { GoalBoards } from './GoalBoards'
import { FirstMeeting } from './FirstMeeting'
import { DeveloperIntro, FirstProfileFindings } from './DeveloperIntro'
import {openForget} from '../components/ForgetDialog'
import { SocialApproval } from './SocialApproval'
import { isRunActive, isRunRecoverable, isTaskActive, isTaskStepInProgress, statusLabel } from '../domain/status'
import { reduceAgentEvent, showsLiveReply, visibleChatMessage, type LiveRunState } from '../liveState'
import type { Attention } from '../../shared/attention'
import { rpc } from '../rpc'
import { ui } from '../appearance'
import type { Approval, Artifact, Conversation, MemoryItem, MemoryRecallEntry, WikiRecallReport, Message, PermissionScope, Run, RunQuestion, Task } from '../types'

type ChatActivity = {
  jobs: BackgroundJob[]
  browser_open?: boolean
  steers: {request_id:string; run_id:string; content:string; status:string}[]
}

const draftChanges = new EventTarget()
const volatileDrafts = new Map<string, string>()
window.addEventListener('builddev:clear-matching-drafts',event=>{
  const terms=(event as CustomEvent<string[]>).detail.map(t=>t.toLowerCase())
  for(const [id,text] of volatileDrafts)if(terms.some(t=>text.toLowerCase().includes(t)))volatileDrafts.delete(id)
  draftChanges.dispatchEvent(new Event('change'))
})
function readDraft(id: string) {
  if (volatileDrafts.has(id)) return volatileDrafts.get(id)!
  try { return localStorage.getItem('builddev:draft:' + id) || '' } catch { return '' }
}
function writeDraft(id: string, text: string) {
  try {
    if (text) localStorage.setItem('builddev:draft:' + id, text)
    else localStorage.removeItem('builddev:draft:' + id)
    volatileDrafts.delete(id)
  } catch { volatileDrafts.set(id, text) }
  draftChanges.dispatchEvent(new Event('change'))
}
function subscribeDraft(listener: () => void) {
  draftChanges.addEventListener('change', listener)
  window.addEventListener('storage', listener)
  return () => {
    draftChanges.removeEventListener('change', listener)
    window.removeEventListener('storage', listener)
  }
}

const resumePrompt = () => ui("上次这个项目做到哪了？从已有记录里找出下一步。", "Where did we leave this project? Find the next step in our notes.")
const starterPrompts = () => [
  { label: ui("记住约定", "Remember a convention"), text: ui("记住：这个仓库用 pnpm，提交前先跑类型检查。", "Remember: use pnpm in this repo and typecheck before committing.") },
  { label: ui("例行检查", "Schedule a review"), text: ui("每周一北京时间 9 点汇总这个仓库上周的提交，发回这里。", "Every Monday at 9 am Beijing time, send last week's commit summary here.") },
]

function ComposerNotice({error,dismiss}:{error:Error;dismiss:()=>void}) {
  const message = error.message || String(error)
  const cancelled = /^(?:(?:request|run|operation|task)(?: was)? cancel(?:l)?ed|请求已取消|已取消)[.!。]?$/i.test(message.trim())
  useEffect(() => {
    if (!cancelled) return
    const timeout = window.setTimeout(dismiss, 5000)
    return () => window.clearTimeout(timeout)
  }, [cancelled, dismiss])
  return <div className={'composer-notice'+(cancelled?' neutral':'')} role={cancelled?'status':'alert'}>
    {cancelled ? <PauseCircle size={14}/> : <CircleAlert size={14}/>}
    {cancelled ? <span>{ui('已取消请求','Request cancelled')}</span> : message.length<=90 ? <span>{message}</span> :
      <details><summary>{ui('操作失败，查看详情','Action failed · View details')}</summary><p>{message}</p></details>}
    <button type="button" onClick={dismiss} aria-label={ui('关闭提示','Dismiss notice')}><X size={13}/></button>
  </div>
}

export function ChatPage({
  selected, setSelected, notify, destination, openAttention,
  requestedMode, feedTarget, consumedTarget,
  onOpenRun,onOpenApps,
}: {
  feedTarget:{chat:string;element:string;draft?:string}|null
  consumedTarget():void
  destination?:Attention | null
  openAttention(item:Attention):void
  selected:string
  setSelected(id:string):void
  notify(message:string):void
  requestedMode: 'normal' | 'plan' | null
  onOpenRun(id: string): void
  onOpenApps():void
}) {
  const confirmAction = useConfirmAction()
  const qc = useQueryClient()
  const [attachments,setAttachments] = useState<Record<string,File[]>>({})
  const files = attachments[selected] || []
  const [searchTerm, setSearchTerm] = useState('')
  const questions = useQuery({queryKey:['questions'], refetchInterval:15000,
    queryFn:() => rpc.call<{questions:RunQuestion[]}>('question.list',{}).then(r => r.questions)})
  const chatQuestions = questions.data?.filter(q => q.conversation_id === selected) || []
  const [chosenQuestion,setChosenQuestion] = useState('')
  const question = chatQuestions.find(q => q.id === chosenQuestion) || chatQuestions[0]
  const draftKey = question ? selected + '/question/' + question.id : selected
  const input = useSyncExternalStore(subscribeDraft, () => readDraft(draftKey))
  const setInput = (next: string | ((previous: string) => string)) =>
    writeDraft(draftKey, typeof next === 'string' ? next : next(readDraft(draftKey)))
  const [profileRequested,requestProfile]=useState(false)
  const [sourceTarget, setSourceTarget] = useState<{chat:string; element:string} | null>(null)
  useEffect(()=>{
    if(feedTarget && selected===feedTarget.chat){
      if(feedTarget.draft){
        const current=readDraft(selected)
        if(!current.endsWith(feedTarget.draft))writeDraft(selected,current.trim()?current+'\n'+feedTarget.draft:feedTarget.draft)
      }
      if(feedTarget.element==='public-profile')requestProfile(true)
      setSourceTarget(feedTarget);consumedTarget()
    }
  },[feedTarget,selected,consumedTarget])
  const [scopeByChat, setScopeByChat] = useState<Record<string, string>>({})
  const request = useRef({signature: '', id: ''})
  const currentChat = useRef(selected)
  const sentRun = useRef('')
  currentChat.current = selected
  const [mode, setMode] = useState<'normal' | 'plan'>('normal')
  const [replyModes,setReplyModes] = useState<Record<string,'normal'|'plan'>>({})
  const chosenMode = question ? replyModes[question.id] ?? question.mode ?? mode : mode
  function chooseMode(next:'normal'|'plan') {
    if(question) setReplyModes(prev=>({...prev,[question.id]:next}))
    setMode(next)
  }
  const [live, setLive] = useState<LiveRunState | null>(null)
  const [drawer, setDrawer] = useState(false)
  const [wide, setWide] = useState(() => window.matchMedia('(min-width:1180px)').matches)
  const [railPinned,setRailPinned] = useState(()=>localStorage.getItem('builddev:activity-pinned')==='on')
  const [railOverride,setRailOverride] = useState<{context:string;open:boolean}|null>(null)
  useEffect(() => {
    const media = window.matchMedia('(min-width:1180px)')
    const resize = () => {setWide(media.matches);setRailOverride(null)}
    media.addEventListener('change', resize)
    return () => media.removeEventListener('change', resize)
  }, [])
  const steerRequest = useRef({signature:'', id:''})
  const submittingSteer = useRef(false)
  const [focusMode, setFocusMode] = useState(false)
  const [quietView,setQuietView]=useState(()=>{
    const current = localStorage.getItem('builddev:focus')
    if (current !== null) return current === 'on'
    const previous = localStorage.getItem('eazo:focus')
    if (previous !== null) {
      localStorage.setItem('builddev:focus', previous)
      localStorage.removeItem('eazo:focus')
    }
    return previous === 'on'
  })
  const [awayFromTail,setAwayFromTail]=useState(false)
  function toggleQuietView(){
    setQuietView(v=>{localStorage.setItem('builddev:focus',v?'off':'on');return !v})
  }
  const [renaming, setRenaming] = useState(false)
  const [pinned, setPinned] = useState<string[]>(() =>
    JSON.parse(localStorage.getItem('koreagent:pinned-conversations') || '[]'),
  )
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const followTail = useRef(true)
  useEffect(() => {
    if (destination?.chat === selected && destination.kind === 'question') setChosenQuestion(destination.id)
  }, [destination,selected])
  const composerInput = useRef<HTMLTextAreaElement>(null)
  const pickedSuggestion = useRef<{key:string; draft:string; original:string} | null>(null)
  function fillSuggestion(prompt: string) {
    const current = readDraft(draftKey)
    const previous = pickedSuggestion.current
    const original = previous?.key === draftKey && current === previous.draft ? previous.original : current
    const draft = original.trim() ? original + '\n' + prompt : prompt
    pickedSuggestion.current = {key:draftKey, draft, original}
    setInput(draft)
    const editor = composerInput.current
    editor?.focus()
    requestAnimationFrame(() => editor?.setSelectionRange(draft.length, draft.length))
  }
  useEffect(() => { followTail.current = true;setAwayFromTail(false) }, [selected])
  useEffect(() => { setLive(null) }, [selected])

  useEffect(() => {
    if (requestedMode) setMode(requestedMode)
  }, [requestedMode])

  const conversations = useQuery({
    queryKey: ['conversations','workspace',searchTerm.trim()],
    queryFn: () => rpc.call<{ conversations: Conversation[] }>('conversation.list', { limit: 200,workspace_only:true,title_query:searchTerm.trim() }).then(x => x.conversations),
  })

  const ordered = useMemo(() => {
    const query = searchTerm.trim().toLowerCase()
    const base = [...(conversations.data || [])].sort(
      (a, b) => Number(!!b.is_main) - Number(!!a.is_main) || Number(pinned.includes(b.id)) - Number(pinned.includes(a.id)),
    )
    if (!query) return base
    return base.filter(item => item.title.toLowerCase().includes(query))
  }, [conversations.data, pinned, searchTerm])

  useEffect(() => {
    if (!selected && ordered[0]) setSelected(ordered[0].id)
  }, [ordered, selected, setSelected])

  const detail = useQuery({
    queryKey: ['conversation', selected],
    enabled: !!selected,
    queryFn: () => rpc.call<{ conversation: Conversation; origin_run?:string; messages: Message[]; answers?: {run_id:string;call_id:string;question:string;answer:string}[]; workspace: string; conventions: MemoryItem[]; recalls: Record<string,MemoryRecallEntry[]>; wiki_recalls?: Record<string,WikiRecallReport> }>('conversation.get', { conversation_id: selected, with_memory: true }),
  })
  const tasks = useQuery({
    queryKey: ['tasks', selected],
    enabled: !!selected,
    queryFn: () => rpc.call<{ tasks: Task[] }>('task.list', { conversation_id: selected, limit: 100 }).then(x => x.tasks),
  })
  const runs = useQuery({
    queryKey: ['runs', selected],
    enabled: !!selected,
    queryFn: () => rpc.call<{ runs: Run[] }>('run.list', { conversation_id: selected, limit: 20 }).then(x => x.runs),
  })
  const activity = useQuery({
    queryKey: ['chat-activity', selected], enabled: !!selected,
    queryFn: () => rpc.call<ChatActivity>('conversation.activity', {conversation_id:selected}),
  })
  useEffect(() => rpc.on('browser.updated', (e: {conversation_id:string}) => {
    void qc.invalidateQueries({queryKey:['chat-activity', e.conversation_id]})
  }), [qc])
  useEffect(() => rpc.on('activity.updated', (e: {conversation_id:string}) => {
    void qc.invalidateQueries({queryKey:['chat-activity', e.conversation_id]})
  }), [qc])
  const steer = useMutation({
    mutationFn: (args:{conversation_id:string; run_id:string; content:string; request_id:string}) =>
      rpc.call('run.steer', args),
    onSuccess: (_, args) => {
      if (readDraft(args.conversation_id).trim() === args.content) writeDraft(args.conversation_id, '')
      steerRequest.current = {signature:'', id:''}
      void qc.invalidateQueries({queryKey:['chat-activity',args.conversation_id]})
    },
    onSettled: () => { submittingSteer.current = false },
  })
  const artifacts = useQuery({
    queryKey: ['artifacts', selected],
    enabled: !!selected,
    queryFn: () => rpc.call<{ artifacts: Artifact[] }>('artifact.list', { conversation_id: selected, limit: 50 }).then(x => x.artifacts),
  })
  const approvals = useQuery({
    queryKey: ['approvals', 'chat'],
    queryFn: () => rpc.call<{ approvals: Approval[] }>('approval.list', { status: 'pending', limit: 50 }).then(x => x.approvals),
    refetchInterval: 15000,
  })

  const create = useMutation({
    mutationFn: () => rpc.call<{ conversation: Conversation;reused:boolean }>('conversation.create', {reuse_latest_empty:true,side:true}),
    onSuccess: result => {
      setSelected(result.conversation.id)
      setSearchTerm('')
      if(result.reused) notify(ui('最新会话还是空的，请在这里发送第一条消息。','Your latest chat is empty. Send your first message here.'))
      composerInput.current?.focus()
      setDrawer(false)
      qc.invalidateQueries({ queryKey: ['conversations'] })
    },
  })
  const remove = useMutation({
    mutationFn: (id: string) => rpc.call('conversation.delete', { conversation_id: id }),
    onSuccess: (_result, id) => {
      qc.setQueriesData<Conversation[]>({queryKey:['conversations']}, items => items?.filter(item => item.id !== id))
      if (id===selected) {
        setSelected(conversations.data?.find(c=>c.id!==id)?.id || '')
      }
      writeDraft(id, '')
      qc.removeQueries({queryKey:['conversation',id],exact:true})
      notify(ui('会话已删除。','Chat deleted.'))
      qc.invalidateQueries({ queryKey: ['conversations'] })
    },
  })
  const askDelete = async (item:Conversation) => {
    if(item.is_main) return notify(ui('项目主对话接收子任务回报，不能删除。','The project hub receives worker updates and cannot be deleted.'))
    if(await confirmAction({title:ui(`删除「${item.title}」？`,`Delete "${item.title}"?`),
      message:ui('将删除此会话及消息。已发布的交付物、运行记录和长期记忆会保留。','This deletes the chat and its messages. Artifacts, run history and long-term memory are kept.'),
      confirmLabel:ui('删除会话','Delete chat'),destructive:true})) remove.mutate(item.id)
  }
  const rename = useMutation({
    mutationFn: (title: string) => rpc.call('conversation.rename', { conversation_id: selected, title }),
    onSuccess: () => {
      setRenaming(false)
      qc.invalidateQueries({ queryKey: ['conversation', selected] })
      qc.invalidateQueries({ queryKey: ['conversations'] })
    },
  })
  const send = useMutation({
    mutationFn: async ({ id, text, queued }: { id: string; text: string; after:number; queued:File[] }) =>
      rpc.call<{run?:Run}>('conversation.send', { conversation_id: id, content: text, mode, background:true, files:await Promise.all(queued.map(encodeFile)) }),
    onMutate: ({id,queued}) => {
      if(queued.length)setAttachments(prev=>({...prev,[id]:[]}))
      writeDraft(id, '')
      setLive({ runId: '', content: '', reasoning: '', tools: [], toolActivity: [], status: 'starting' })
    },
    onSuccess: async (result,{id}) => {
      sentRun.current = result.run?.id || ''
      await Promise.all([
        qc.invalidateQueries({ queryKey: ['conversation', id] }),
        qc.invalidateQueries({ queryKey: ['conversations'] }),
        qc.invalidateQueries({ queryKey: ['tasks', id] }),
        qc.invalidateQueries({ queryKey: ['runs', id] }),
        qc.invalidateQueries({ queryKey: ['artifacts', id] }),
      ])
      if(currentChat.current===id) setLive(previous=>previous?.status==='starting' ? null : previous)
    },
    onError: async (_err,{id,text,after,queued}) => {
      await qc.invalidateQueries({queryKey:['conversation',id]})
      if(currentChat.current===id) setLive(null)
      const history=qc.getQueryData<{messages:Message[]}>(['conversation',id])
      if(!history?.messages.some(m=>(m.id??0)>after && m.role==='user' && (m.content===text || !!m.revision))) {
        writeDraft(id, readDraft(id) || text)
        if(queued.length)setAttachments(prev=>({...prev,[id]:[...queued,...(prev[id]||[])]}))
      }
    },
  })

  useEffect(()=>{
    let pending:{run_id:string;type:string;delta:string}|null=null
    let frame=0
    function flush(){
      if(frame)cancelAnimationFrame(frame)
      frame=0
      const chunk=pending
      pending=null
      if(chunk)setLive(previous=>reduceAgentEvent(previous,chunk))
    }
    const unsubscribe=rpc.on('agent.event',event=>{
      if(event?.conversation_id!==selected)return
      if(event.type==='assistant_delta'||event.type==='reasoning_delta'){
        if(pending && (pending.run_id!==event.run_id || pending.type!==event.type))flush()
        if(pending)pending.delta+=event.delta
        else pending={run_id:event.run_id,type:event.type,delta:event.delta}
        if(!frame)frame=requestAnimationFrame(flush)
        return
      }
      flush()
      setLive(previous=>reduceAgentEvent(previous,event))
      if(['agent_started','steer_applied','agent_completed','agent_failed'].includes(event.type))
        void qc.invalidateQueries({queryKey:['conversation',selected]})
    })
    return ()=>{unsubscribe();if(frame)cancelAnimationFrame(frame)}
  },[selected,qc])

  useEffect(() => {
    const feed = messagesEndRef.current?.parentElement
    if (feed && followTail.current) feed.scrollTop = feed.scrollHeight
  }, [detail.data?.messages.length, live?.content])

  const chatApprovals = approvals.data?.filter(item => item.conversation_id === selected || item.run_id === live?.runId || runs.data?.some(r => r.id === item.run_id)) || []
  const approvalTarget = destination?.kind === 'approval' && destination.chat === selected ? destination.id : null
  const exactApproval = useQuery({queryKey:['approvals','target',approvalTarget], enabled:!!approvalTarget,
    queryFn:() => rpc.call<{approval:Approval}>('approval.get',{approval_id:approvalTarget}).then(x => x.approval)})
  const pendingApproval = exactApproval.data?.status === 'pending' ? exactApproval.data :
    chatApprovals.find(a => a.id === approvalTarget) || chatApprovals[0]
  const answer = useMutation({
    mutationFn: (args:{id:string;conversation_id:string;answer:string;mode?:'normal'|'plan'}) => rpc.call('question.answer',args),
    onSuccess: async (_,args) => {
      const key = args.conversation_id + '/question/' + args.id
      if (readDraft(key).trim() === args.answer) writeDraft(key,'')
      await Promise.all([qc.invalidateQueries({queryKey:['questions']}),qc.invalidateQueries({queryKey:['runs',args.conversation_id]}),qc.invalidateQueries({queryKey:['conversation',args.conversation_id]})])
    },
    onError: () => { void qc.invalidateQueries({queryKey:['questions']}) },
  })
  const approval = useMutation({
    mutationFn: ({ id, yes, scope }: { id: string; yes: boolean; scope: PermissionScope }) =>
      rpc.call(yes ? 'approval.approve' : 'approval.deny', { approval_id: id, scope }),
    onSuccess: () => approvals.refetch(),
  })
  const interrupt = useMutation({
    mutationFn: (id: string) => rpc.call('run.interrupt', { run_id: id }),
    onSuccess: () => setLive(previous => (previous ? { ...previous, status: 'interrupted' } : null)),
  })
  const recover = useMutation({
    mutationFn: (id: string) => rpc.call('run.recover', { run_id: id }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['runs', selected] })
      qc.invalidateQueries({ queryKey: ['conversation', selected] })
    },
  })
  const pendingPlans = useQuery({
    queryKey: ['tasks', selected, 'pending'], enabled: !!selected,
    queryFn: () => rpc.call<{tasks: Task[]}>('task.list', {conversation_id: selected, status: 'pending'}).then(x => x.tasks),
  })
  const decidePlan = useMutation({
    mutationFn: ({id, accepted}: {id: string; accepted: boolean; chat: string}) =>
      rpc.call(accepted ? 'task.plan_start' : 'task.plan_reject', {task_id: id}),
    onSettled: async (_result, _error, {chat}) => {
      void qc.invalidateQueries({queryKey:['project-brief']})
      void qc.invalidateQueries({queryKey:['conversations']})
      await Promise.all(['runs','tasks','conversation'].map(key =>
        qc.invalidateQueries({queryKey: [key, chat]})))
    },
  })

  const convention = !files.length && mode === 'normal' ? conventionText(input) : null
  const scope = scopeByChat[selected] || 'workspace'
  const remember = useMutation({
    mutationFn: (args: {conversation_id: string; text: string; scope: string; request_id: string}) =>
      rpc.call('memory.convention', args),
    onSuccess: async (_result, args) => {
      if (conventionText(readDraft(args.conversation_id)) === args.text) writeDraft(args.conversation_id, '')
      request.current = {signature: '', id: ''}
      await Promise.all(['conversation','conversations','memory','memory-governance'].map(key => qc.invalidateQueries({queryKey:[key]})))
    },
  })
  useEffect(() => {
    if (sourceTarget?.chat !== selected || !detail.data || !sourceTarget) return
    if (detail.isFetching) return
    if (sourceTarget.element.startsWith('plan-') && pendingPlans.isFetching) return
    const source = sourceTarget.element === 'composer' ? composerInput.current : document.getElementById(sourceTarget.element)
    if (source instanceof HTMLDetailsElement) source.open=true
    if (source) { followTail.current = false; source.focus(); source.scrollIntoView({block:'nearest'}) }
    else notify(ui('这条记录已更新。','This item has changed.'))
    setSourceTarget(null)
  }, [detail.data, detail.isFetching, selected, sourceTarget, pendingPlans.isFetching, notify])
  const openBriefMessage = async (id:number) => {
    const chat = selected
    const latest = await detail.refetch()
    if (currentChat.current !== chat) return
    if (latest.error) return notify(String(latest.error))
    setSourceTarget({chat,element:'chat-message-'+id})
  }
  const openBriefDecision = async (item:BriefDecision) => {
    if (item.kind === 'question' || item.kind === 'approval') {
      openAttention({kind:item.kind,id:item.id,revision:item.id,chat:item.session_id,title:item.title,body:item.evidence})
      return
    }
    try {
      const current = await rpc.call<{decisions:BriefDecision[]}>('project.brief')
      if (!current.decisions.some(d => d.kind === item.kind && d.id === item.id && d.session_id === item.session_id)) {
        await qc.invalidateQueries({queryKey:['project-brief']})
        return notify(ui('这项决定已处理。','This decision has been handled.'))
      }
      setSelected(item.session_id)
      setSourceTarget({chat:item.session_id,element:item.kind === 'plan' ? 'plan-'+item.id : 'composer'})
    } catch (error) { notify(String(error)) }
  }
  const submit = async (provided?:string) => {
    const queued = provided ? [] : files
    const text = (provided??input).trim() || (queued.length ? ui('请看看这些附件。','Please look at the attached files.') : '')
    if(queued.length && (question || executingRunId)) return notify(ui('当前运行结束后即可发送附件。','Send these files when the current run finishes.'))
    if (!selected || !text || create.isPending || remember.isPending || submittingSteer.current) return
    const forget=text.match(/^(?:\/forget\b|(?:请你?\s*)?(?:帮我\s*)?(?:彻底)?(?:忘掉|忘记|遗忘)|(?:please\s+)?forget\b(?:\s+about\b)?)\s*[：:]?\s*([\s\S]*)$/i)
    if(forget){
      const target=forget[1].trim().replace(/^[「“"]|[」”"]$/g,'')
      const previous=detail.data?.messages.filter(m=>m.role==='user'&&!m.withdrawn).at(-1)?.content||''
      openForget(/^(这件事|这件事情|这条记忆|这个|刚才那件事|it|this|that|this fact)[。.!！]?$/i.test(target)?previous:target)
      if(!provided)setInput('')
      return
    }
    if (question) {
      if (!provided && !answer.isPending) answer.mutate({id:question.id,conversation_id:selected,answer:text,mode:replyModes[question.id]})
      return
    }
    if (executingRunId && convention === null) {
      const signature = JSON.stringify([selected, executingRunId, text])
      if (steerRequest.current.signature !== signature) steerRequest.current = {signature, id:crypto.randomUUID()}
      submittingSteer.current = true
      steer.mutate({conversation_id:selected, run_id:executingRunId, content:text, request_id:steerRequest.current.id})
      return
    }
    if (working) return
    try {
      const id = selected
      followTail.current = true
      if (!provided && convention !== null) {
        if (!convention || convention.length > 2000) return
        const signature = JSON.stringify([id, convention, scope])
        if (request.current.signature !== signature) request.current = {signature, id: crypto.randomUUID().replaceAll('-', '')}
        remember.mutate({conversation_id:id, text:convention, scope, request_id:request.current.id})
        return
      }
      send.mutate({ id, text, queued, after:detail.data?.messages.at(-1)?.id??0 })
    } catch { /* 创建失败由表单错误区显示。 */ }
  }

  useEffect(()=>rpc.on('side.created',e=>{if(e.parent===currentChat.current && (e.run_id===sentRun.current || (send.isPending && send.variables?.id===e.parent))) setSelected(e.chat)}),[send.isPending,send.variables,setSelected])

  const togglePin = (id: string) => {
    const next = pinned.includes(id) ? pinned.filter(item => item !== id) : [...pinned, id]
    setPinned(next)
    localStorage.setItem('koreagent:pinned-conversations', JSON.stringify(next))
  }

  const currentRun = runs.data?.find(item => isRunActive(item.status)) || runs.data?.[0]
  const executingRunId = question?.run_id || live?.status === 'running' && live.runId || (currentRun && isRunActive(currentRun.status) ? currentRun.id : null)
  const working = !!executingRunId || (send.isPending && send.variables?.id === selected)
  const activeTask = tasks.data?.find(item => isTaskActive(item.status)) || tasks.data?.[0]
  const latestPlan = currentRun?.source === 'accepted_plan' ? tasks.data?.find(t => t.id === currentRun.source_id) : undefined
  const activeTaskCount = tasks.data?.filter(item => item.status === 'active' || item.status === 'blocked').length || 0
  const starter = !detail.isLoading && !detail.error && !detail.data?.messages.length && !live && !pendingApproval
  const history = conversations.data?.some(chat=>chat.message_count>0)
  const hasBrowser = !!activity.data?.browser_open
  const railContext = JSON.stringify([selected,pendingApproval?.id,hasBrowser])
  const showActivity = !quietView && (railOverride?.context===railContext ? railOverride.open :
    wide && (railPinned || !!pendingApproval || hasBrowser))
  const panes = useChatPanes(wide,!focusMode && !quietView,showActivity,!!pendingApproval || hasBrowser)
  function setRailOpen(open:boolean) {
    if(open && quietView) toggleQuietView()
    setRailOverride({context:railContext,open})
  }
  const currentStep = latestPlan?.steps.find(s=>isTaskStepInProgress(s.status))?.title
  const currentTool = live?.toolActivity.find(t=>t.status==='running')?.name ||
    activity.data?.jobs.find(j=>j.status==='running' && j.run_id===executingRunId)?.name
  const progressText = pendingApproval ? ui('等你确认','Needs approval') : question ? ui('等你答复','Needs reply') :
    currentStep || (currentTool && toolLabel(currentTool)) || ui('正在执行','Working')
  const reads = useMemo(()=>readsByAnswer(detail.data?.messages || [],activity.data?.jobs || []),[detail.data?.messages,activity.data?.jobs])
  const logInput = useRef<HTMLInputElement>(null)
  const pasteSequence = useRef(0)
  const attachmentState = useRef({selected,files,working,question})
  attachmentState.current = {selected,files,working,question}
  useEffect(()=>()=>{pasteSequence.current++},[selected,working,question?.id])
  const logPrompt = ui('请解释这份测试日志中的一个失败，引用对应的原始日志行。','Explain one failing test and quote the relevant lines from the attached log.')
  function addFiles(added:File[], analyze=false) {
    if (!added.length || !selected || working || question) return
    const latest = attachmentState.current
    if(latest.selected!==selected || latest.working || latest.question) return
    const next = [...latest.files,...added]
    if(next.length>8 || next.reduce((sum,f)=>sum+f.size,0)>8*1024*1024)
      return notify(ui('每条消息最多 8 个附件，合计 8 MB。','Up to 8 files and 8 MB per message.'))
    setAttachments(prev=>({...prev,[selected]:next}))
    attachmentState.current = {...latest,files:next}
    if(analyze && !input.trim()) fillSuggestion(logPrompt)
  }
  function pasteNative(sequence:number) {
    if (!window.koreNext?.pasteAttachments || sequence!==pasteSequence.current || working || question) return
    void window.koreNext.pasteAttachments().then(items=>{
      if(sequence===pasteSequence.current) addFiles(items.map(item=>new File([item.bytes],item.name)))
    }).catch(error=>{
      if(sequence===pasteSequence.current) notify(String(error).includes('attachment-limit') ?
        ui('每条消息最多 8 个附件，合计 8 MB。','Up to 8 files and 8 MB per message.') :
        ui('无法读取剪贴板附件，请重新复制文件。','Could not read this attachment. Copy the file again.'))
    })
  }
  function schedulePasteFallback() {
    if (!window.koreNext?.pasteAttachments) return
    const sequence = ++pasteSequence.current
    window.setTimeout(()=>pasteNative(sequence),120)
  }
  useEffect(()=>{
    const onMenuPaste = () => {if(document.activeElement===composerInput.current) schedulePasteFallback()}
    window.addEventListener('builddev-menu-paste',onMenuPaste)
    return ()=>window.removeEventListener('builddev-menu-paste',onMenuPaste)
  },[selected,working,question?.id])
  const approvalCard = pendingApproval?.tool_name==='social_read' ? <SocialApproval key={pendingApproval.id} item={pendingApproval}/> :
    pendingApproval && <InlineApproval key={pendingApproval.id} approval={pendingApproval} pending={approval.isPending}
      decide={(yes,scope)=>approval.mutate({id:pendingApproval.id,yes,scope})}/>
  const review = pendingApproval && <>
    {pendingApproval.ui_scope === 'desktop' && window.koreNext && <button className="desktop-approval-link" onClick={()=>void window.koreNext?.showApproval(pendingApproval.id)}>{ui('在独立窗口核对操作','Inspect in approval window')}</button>}
    {approvalCard}
    {approval.error && approval.variables?.id===pendingApproval.id && <ErrorBox error={approval.error}/>}
  </>
  const outgoing=send.isPending && send.variables.id===selected && !detail.data?.messages.some(
    m=>m.role==='user' && (m.id??0)>send.variables.after && (m.content===send.variables.text || !!m.revision)) ? send.variables.text : null

  return (
    <div ref={panes.layout} className={`chat-layout${focusMode ? ' focus-mode' : ''}${quietView?' quiet-view':''}`}>
      {drawer && <button className="drawer-scrim" aria-label={ui("关闭会话列表", "Close chat history")} onClick={() => setDrawer(false)} />}

      <aside id="chat-history" className={`conversation-list ${drawer ? 'open' : ''}`} style={{width:panes.left.width}} aria-label={ui("会话列表", "Chat history")}>
        <PaneDivider {...panes.left}/>
        <div className="conversation-title">
          <div>
            <strong>{ui("会话工作区", "Conversations")}</strong>
            <small>{conversations.data ? `${conversations.data.length} ${ui("条记录","chats")}` :
              conversations.isError ? ui('连接失败','Connection failed') : ui('正在读取…','Loading…')}</small>
          </div>
          <div className="conversation-title-actions">
            <button className="btn-icon-soft" disabled={create.isPending} aria-label={ui("新建会话", "New chat")} title={ui("新建 Side chat · Ctrl+Alt+N", "New side chat · Ctrl+Alt+N")} onClick={() => create.mutate()}>
              <Plus size={16} />
            </button>
            <button className="mobile-only btn-icon-soft" aria-label={ui("关闭会话列表", "Close chat history")} onClick={() => setDrawer(false)}>
              <X size={16} />
            </button>
          </div>
        </div>

        {detail.data?.conversation.is_main && !!detail.data.messages.length && <><FirstMeeting/><DeveloperIntro force={profileRequested} busy={working || !!input.trim() || mode==='plan'} start={text=>void submit(text)}/></>}
        {!!questions.data?.length && <details className="pending-decisions"><summary>{ui('等你决定','Needs your decision')} · {questions.data.length}</summary>
          {questions.data.map(q => <button key={q.id} onClick={() => {setChosenQuestion(q.id);setSelected(q.conversation_id);setDrawer(false)}}>
            <strong>{conversations.data?.find(c => c.id === q.conversation_id)?.title}</strong>{q.question}
          </button>)}
        </details>}
        <label className="conversation-search">
          <Search size={13} />
          <input
            value={searchTerm}
            onChange={event => setSearchTerm(event.target.value)}
            placeholder={ui("筛选会话…", "Find a conversation…")}
            aria-label={ui("筛选会话", "Filter chats")}
          />
        </label>

        <div className="conversation-scroll">
          {ordered.map(item => {
            const isPinned = pinned.includes(item.id)
            const subtitle = item.id===selected && currentTool && working && !pendingApproval && !question
              ? ui('进行中 · ','Working · ') + toolLabel(currentTool) : conversationProgress(item)
            return (
              <div className={`conversation-row ${selected === item.id ? 'selected' : ''}`} key={item.id}>
                <button
                  aria-current={selected === item.id ? 'true' : undefined}
                  onClick={() => {
                    setSelected(item.id)
                    setDrawer(false)
                  }}
                >
                  <span className="conversation-row-title">
                    {isPinned && <Pin size={11} className="pin-mark" />}
                    {item.title}
                  </span>
                  <small title={subtitle}>{subtitle}</small>
                </button>
                <button
                  className="pin-btn"
                  aria-label={isPinned ? ui("取消置顶", "Unpin") : ui("置顶会话", "Pin chat")}
                  title={isPinned ? ui("取消置顶", "Unpin") : ui("置顶会话", "Pin chat")}
                  onClick={() => togglePin(item.id)}
                >
                  {isPinned ? <PinOff size={13} /> : <Pin size={13} />}
                </button>
                {!item.is_main && <button className="pin-btn" title={ui('删除会话','Delete chat')} aria-label={ui(`删除 ${item.title}`,`Delete ${item.title}`)} disabled={remove.isPending} onClick={()=>void askDelete(item)}><Trash2 size={13}/></button>}
              </div>
            )
          })}
          {!ordered.length && conversations.isSuccess && (
            <p className="conversation-empty">{searchTerm ? ui("没有匹配的会话", "No matching chats") : ui("点击右上角创建第一个会话", "Start with a message.")}</p>
          )}
        </div>
      </aside>

      <section className={`workspace${starter ? ' is-new' : ''}`}>
          <>
            <header className="workspace-head">
              <button className="icon history-toggle" aria-expanded={!focusMode} aria-label={ui('切换会话侧栏', 'Toggle chat history')} title={ui('切换会话侧栏', 'Toggle chat history')} onClick={() => setFocusMode(v => !v)}><PanelLeft size={17}/></button>
              <button className="mobile-only icon" aria-label={ui("打开会话列表", "Open chat history")} onClick={() => setDrawer(true)}>
                <Menu size={18} />
              </button>
              <div className="workspace-head-meta">
                {renaming ? (
                  <RenameForm
                    initial={detail.data?.conversation.title || ''}
                    save={value => rename.mutate(value)}
                    cancel={() => setRenaming(false)}
                  />
                ) : (
                  <>
                    <h2>{detail.data?.conversation.title || ui("会话", "Conversation")}</h2>
                    <div className="workspace-submeta">
                      {working || pendingApproval ? <button className="live-pill progress-trigger" aria-controls="chat-activity" aria-expanded={showActivity}
                        onClick={()=>setRailOpen(!showActivity)} title={progressText}><i aria-hidden="true"/>{progressText}</button> :
                        <span className="live-pill">{conversations.isError && !conversations.data ? ui('未连接','Disconnected') :
                          !selected ? ui('正在读取…','Loading…') : ui('就绪','Ready')}</span>}
                      {activeTaskCount > 0 && <small>{activeTaskCount} {ui("个持续任务", "active tasks")}</small>}
                    </div>
                  </>
                )}
              </div>
              {selected && <div className="row-actions">
                <button className="focus-switch" aria-pressed={quietView} onClick={toggleQuietView}>{quietView?ui('退出专注','Exit focus'):ui('专注','Focus')}</button>
                <button className="icon" aria-controls="chat-activity" aria-expanded={showActivity} aria-label={ui('切换任务栏','Toggle activity')} title={ui('任务','Activity')} onClick={() => setRailOpen(!showActivity)}>
                  <PanelRight size={16}/>
                </button>
                <button className="icon" aria-label={ui("重命名会话", "Rename chat")} title={ui("重命名", "Rename")} onClick={() => setRenaming(true)}>
                  <Pencil size={15} />
                </button>
                <button
                  className="icon danger"
                  disabled={!detail.data || remove.isPending}
                  aria-label={ui("删除会话", "Delete chat")}
                  title={detail.data?.conversation.is_main ? ui('项目主对话不可删除','The project hub cannot be deleted') : ui("删除会话", "Delete chat")}
                  onClick={() => detail.data && void askDelete(detail.data.conversation)}
                >
                  <Trash2 size={15} />
                </button>
              </div>}
            </header>


            {detail.data?.origin_run && <div className="output-strip"><button onClick={()=>onOpenRun(detail.data!.origin_run!)}>{ui('查看原任务的进展与产物','Open original task progress and outputs')}</button></div>}
            {detail.data && !detail.data.conversation.is_main && <GoalBoards chat={selected} openChat={()=>composerInput.current?.focus()}/>}
            {detail.data && !detail.data.conversation.is_main && !!artifacts.data?.length && <details key={selected} className="output-strip" open><summary>{ui('任务产出','Outputs')} · {artifacts.data.length}</summary><div>{artifacts.data.map(a=>isMiniApp(a)
              ? <MiniApp key={a.id} id={a.id} title={a.title} label={a.title} back={()=>composerInput.current?.focus()}/>
              : <button key={a.id} onClick={()=>document.getElementById('output-'+a.id)?.scrollIntoView({block:'center'})}>{a.title}</button>)}</div></details>}
            {detail.data?.conversation.is_main && <ProjectBrief busy={working || !!input.trim()}
              library={history || artifacts.data?.length ? onOpenApps : undefined}
              resume={detail.data.messages.length && !working && !question ? ()=>fillSuggestion(resumePrompt()) : undefined}
              chat={setSelected} trace={onOpenRun} decide={openBriefDecision}
              message={id => void openBriefMessage(id)}/>}
            {currentRun && latestPlan && <div className="plan-run-status" role="status">
              <span>{latestPlan.title} · {statusLabel(currentRun.status)}</span>
              {isRunActive(currentRun.status) && <small>{latestPlan.steps.find(s => isTaskStepInProgress(s.status))?.title}</small>}
              <button onClick={() => onOpenRun(currentRun.id)}>{ui('查看进度', 'View progress')}</button>
            </div>}
            {tasks.error && (
              <div className="chat-query-error" role="alert">
                {ui("任务进度加载失败。", "Could not load progress.")}
                <button onClick={() => tasks.refetch()}>{ui("重试", "Retry")}</button>
              </div>
            )}

            <div className="messages" aria-live="polite" onScroll={e => {
              const feed = e.currentTarget
              followTail.current = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 64
              setAwayFromTail(!followTail.current)
            }}>
              {!conversations.data && conversations.isError ? (
                <div className="chat-query-error" role="alert">{ui('暂时无法读取会话记录。','Chat history is temporarily unavailable.')}
                  <button onClick={()=>void conversations.refetch()}>{ui('重新连接','Reconnect')}</button></div>
              ) : !selected || detail.isLoading ? (
                <Busy />
              ) : detail.error ? (
                <div className="chat-query-error" role="alert">
                  {ui("会话加载失败。", "Could not load this chat.")}
                  <button onClick={() => detail.refetch()}>{ui("重试", "Retry")}</button>
                </div>
              ) : detail.data?.messages.length ? (
                detail.data.messages.map((message, index) => {
                  const answers = message.role === 'assistant' && message.tool_calls?.length ? detail.data.answers?.filter(a =>
                    a.run_id === message.run_id && message.tool_calls?.some(c => c.id === a.call_id)) : []
                  if (message.withdrawn) return <div className="chat-turn message-withdrawn" tabIndex={-1} id={'chat-message-'+message.id} key={selected+':'+message.id}>
                    {ui('你撤回了一条消息','You withdrew a message')}
                  </div>
                  if (!visibleChatMessage(message) && !answers?.length) return null
                  return <div className="chat-turn" tabIndex={-1} id={'chat-message-' + message.id} key={`${selected}:${message.id ?? index}`}>
                  {answers?.map(a => <div className="decision-record" key={a.call_id}><strong>{a.question}</strong><p>{a.answer}</p></div>)}
                  <MessageBubble message={message} chat={selected} activeRun={executingRunId || null} source={detail.data.conversation.is_main ? undefined : selected} openSession={setSelected} />
                  {message.id && reads.has(message.id) && <details className="answer-evidence">
                    <summary>{ui('查看依据','Inspect sources')} · {ui(`${reads.get(message.id)!.length} 条读取记录`,`${reads.get(message.id)!.length} file reads`)}</summary>
                    {reads.get(message.id)!.map((record,i)=><div key={i}><strong>{record.path}</strong><pre>{record.output}</pre></div>)}
                    {message.run_id && <button onClick={()=>onOpenRun(message.run_id!)}>{ui('查看完整运行','Inspect full run')}</button>}
                  </details>}
                  {message.public_profiles && <FirstProfileFindings links={message.public_profiles} choose={fillSuggestion}/>}
                  {message.files?.map(f=><FilePreview key={f.id} chat={selected} id={f.id} name={f.name}/>)}
                  {message.role==='assistant' && message.run_id && !detail.data.messages.slice(index+1).some(m=>m.run_id===message.run_id && visibleChatMessage(m)) &&
                    artifacts.data?.filter(a=>a.run_id===message.run_id).map(a=><ArtifactInline key={a.id} artifact={a}/>)}
                  {message.role==='assistant' && !message.tool_calls?.length && !detail.data.messages.slice(index+1).some(m=>m.role==='assistant' && m.run_id===message.run_id && visibleChatMessage(m)) &&
                    activity.data?.jobs.filter(job=>job.name==='shell' && job.status!=='running' && job.run_id===message.run_id).map(job=>
                      <details className="background-job" key={job.id}><summary>{ui('后台命令','Background command')} · {statusLabel(job.status)}</summary>
                        {job.output && <pre>{job.output}</pre>}<button onClick={()=>onOpenRun(job.run_id)}>{ui('查看运行','Inspect run')}</button>
                      </details>)}
                  {message.receipt && <p className="chat-receipt">{message.receipt}</p>}
                  {detail.data.conventions?.filter(item => item.source_ref === 'chat:' + selected + '#' + message.id)
                    .map(item => <ConventionReview key={item.id} item={item} showOriginal={!!message.revision} />)}
                  {message.role === 'assistant' && !message.tool_calls?.length && message.run_id && (!!detail.data.recalls?.[message.run_id]?.length || !!detail.data.wiki_recalls?.[message.run_id]?.selected.length) &&
                    <RecallSources chat={selected} entries={detail.data.recalls?.[message.run_id] || []} wiki={detail.data.wiki_recalls?.[message.run_id]} onSource={(chat, id) => {
                      setSelected(chat); setSourceTarget({chat, element:'chat-message-'+id})
                    }} onRun={onOpenRun} />}
                </div>})
              ) : !outgoing && !live ? (
                <div className="starter-state">
                  {detail.data?.conversation.is_main ? <div className="meeting-stack">
                    <h3>{history ? ui('接着开发这个项目','Pick up your project') : ui('从一份测试日志开始','Start with a test log')}</h3>
                    <p>{history ? ui('从已有记录找回上次的进展。','Find your next step in the project history.') :
                      ui('选一份失败日志，我会解释一个失败，并引用对应的日志行。','Choose a test log to explain a failure and see the lines behind it.')}</p>
                  </div> : <div className="starter-hero">
                    <h3>{ui("这个 Side chat 想先做什么？", "Where should this side chat begin?")}</h3>
                    <p>{ui("可以先定一个目标，或发来现有资料，让我帮你理出第一步。", "Set a goal or send me your material and we’ll find a first step.")}</p>
                    <div className="reply-options"><button onClick={()=>fillSuggestion(ui('帮我梳理这个项目的目标，先问我最重要的问题。','Help me shape this project. Ask me the most important question first.'))}>{ui('一起定目标','Define the goal')}</button><button onClick={()=>fillSuggestion(ui('我希望整理这些资料：','Help me organize these materials: '))}>{ui('整理资料','Organize material')}</button></div>
                  </div>}
                </div>
              ) : null}

              {outgoing && <MessageBubble message={{role:'user',content:outgoing}} openSession={setSelected}/>}
              {live && showsLiveReply(live, detail.data?.messages) &&
                <LiveRun live={live} />}
              {!live && executingRunId && !question && !pendingApproval && <div className="thinking" role="status">{ui('我还在跟进，可以随时补充要求。','Still working. You can add a detail at any time.')}</div>}
              {currentRun?.status==='failed' && <div className="composer-notice" role="alert">
                <span>{ui('这次任务没有完成。','This task didn’t finish.')} {currentRun.error?.slice(0,220)}</span>
                <button onClick={()=>onOpenRun(currentRun.id)}>{ui('查看运行','Inspect run')}</button>
              </div>}
              {pendingPlans.data?.map(task => <PlanDecision key={task.id} task={task}
                pending={decidePlan.isPending || !!currentRun && isRunActive(currentRun.status)}
                decide={accepted => decidePlan.mutate({id: task.id, accepted, chat: selected})} />)}
              {decidePlan.error && decidePlan.variables?.chat === selected && <ErrorBox error={decidePlan.error} />}
              {artifacts.data?.filter(a=>!detail.data?.messages.some(m=>m.role==='assistant' && a.run_id && a.run_id===m.run_id && visibleChatMessage(m))).map(item => (
                <ArtifactInline key={item.id} artifact={item} />
              ))}
              {!working && !question && !pendingApproval && detail.data?.messages.filter(visibleChatMessage).at(-1)?.role==='assistant' && <div className="reply-options">
                <NextReplies chat={selected} last={detail.data.messages.filter(visibleChatMessage).at(-1)?.id} choose={fillSuggestion}/>
              </div>}
              <div ref={messagesEndRef} />
            </div>

            {question && <div className="decision-prompt" role="status"><small>{ui('继续这项任务需要你的决定','Your decision is needed to continue')}</small><strong>{question.question}</strong></div>}
            {!showActivity && review}
            {activity.data?.steers.map(item => <div className="steer-receipt" key={item.request_id} role="status">
              <span>{item.status === 'pending' ? ui('已收到，等待当前步骤交接','Received · waiting for the current step') : ui('运行已结束，这条补充尚未采用','Run ended before applying this message')}</span>
              <q>{item.content}</q>
              {item.status !== 'pending' && <button onClick={() => {setInput(item.content); composerInput.current?.focus()}}>{ui('放回输入框','Copy to composer')}</button>}
            </div>)}

            {awayFromTail && <div className="jump-to-latest"><button onClick={()=>{const feed=messagesEndRef.current?.parentElement;if(feed)feed.scrollTop=feed.scrollHeight;followTail.current=true;setAwayFromTail(false)}}>{ui('回到最新消息 ↓','Jump to latest ↓')}</button></div>}
            <div className="composer-dock"
              onDragOver={e=>{if(e.dataTransfer.types.includes('Files')) e.preventDefault()}}
              onDrop={e=>{
                if (!e.dataTransfer.types.includes('Files')) return
                e.preventDefault()
                const dropped = Array.from(e.dataTransfer.files)
                const hasLog = dropped.some(file=>/\.(log|tap|junit\.xml)$/i.test(file.name))
                addFiles(dropped, hasLog && starter && !!detail.data?.conversation.is_main)
              }}>
              <div className="composer-notices">
                {[
                  answer.variables?.conversation_id === selected && answer,
                  remember.variables?.conversation_id === selected && remember,
                  send.variables?.id === selected && send, create, remove,
                  steer.variables?.conversation_id === selected && steer, recover,
                ].map((mutation,i)=>mutation && mutation.error ? <ComposerNotice key={i} error={mutation.error} dismiss={mutation.reset}/> : null)}
              </div>
              <div className="composer">
                {!!files.length && <div className="file-chips" aria-label={ui('待发送附件','Attachments to send')}>{files.map((file,i)=><DraftAttachment key={selected+':'+file.name+':'+i} file={file} disabled={working}
                  remove={()=>setAttachments(prev=>({...prev,[selected]:files.filter((_,j)=>j!==i)}))}/>)}</div>}
                <textarea
                  rows={1}
                  ref={composerInput}
                  disabled={!selected || (!!question && answer.isPending)}
                  value={input}
                  onPaste={event=>{
                    const sequence = ++pasteSequence.current
                    const data = event.clipboardData
                    const pasted = data.files.length ? Array.from(data.files) :
                      Array.from(data.items).filter(item=>item.kind==='file').map(item=>item.getAsFile()).filter((file):file is File=>!!file)
                    if(pasted.length) {
                      event.preventDefault()
                      if(working || question) notify(ui('当前运行结束后即可发送附件。','Send these files when the current run finishes.'))
                      else addFiles(pasted)
                    } else if(window.koreNext?.pasteAttachments && /^file:\/\//im.test(data.getData('text/uri-list'))) {
                      event.preventDefault()
                      pasteNative(sequence)
                    } else if(!data.getData('text/plain') && !data.getData('text/html')) {
                      pasteNative(sequence)
                    }
                  }}
                  onChange={event => setInput(event.target.value)}
                  onKeyDown={event => {
                    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase()==='v' && !event.shiftKey) schedulePasteFallback()
                    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing && event.nativeEvent.keyCode !== 229) {
                      event.preventDefault()
                      submit()
                    }
                  }}
                  placeholder={question ? ui('回答上面的问题…','Answer the question above…') : executingRunId ? ui('补充要求，或告诉我先看哪里…','Add a detail or change direction…') : mode === 'plan' ? ui("描述目标，Agent 将先输出无副作用的行动计划…", "Describe a goal to plan before making changes…") : ui("给 BuildDev.Bot 发消息…", "Message BuildDev.Bot…")}
                  aria-label={ui("消息内容", "Message")}
                />
                {!question && convention !== null && <div className="convention-scope">
                  <label>{ui('约定适用于', 'Applies to')} <select value={scope}
                    onChange={e => setScopeByChat({...scopeByChat, [selected]:e.target.value})}>
                    <option value="workspace">{ui('当前工作区','This workspace')}</option>
                    <option value="chat">{ui('仅此会话','This chat only')}</option>
                  </select></label>
                  <small>{scope === 'workspace' ? detail.data?.workspace : detail.data?.conversation.title}</small>
                  {convention.length > 2000 && <small role="alert">{ui('每条约定最多 2000 字。','Limit each convention to 2000 characters.')}</small>}
                </div>}
                <div className="composer-row">
                  <div className="mode-segmented" role="radiogroup" aria-label={ui("运行模式", "Run mode")}>
                    <button
                      type="button"
                      role="radio"
                      disabled={question ? answer.isPending : working}
                      aria-checked={chosenMode === 'normal'}
                      className={chosenMode === 'normal' ? 'active' : ''}
                      onClick={() => chooseMode('normal')}
                    >
                      <Zap size={13} />
                      {ui("执行模式", "Execute")}
                    </button>
                    <button
                      type="button"
                      role="radio"
                      disabled={question ? answer.isPending : working}
                      aria-checked={chosenMode === 'plan'}
                      className={chosenMode === 'plan' ? 'active' : ''}
                      onClick={() => chooseMode('plan')}
                    >
                      <Compass size={13} />
                      {ui("计划模式", "Plan")}
                    </button>
                  </div>

                  <div className="composer-actions">
                    <FilePicker disabled={!selected || working || !!question} add={added=>addFiles(added)}/>
                    {!working && <Dictation key={selected} focus={() => composerInput.current?.focus()}
                      append={text => setInput(draft => draft + (/[A-Za-z0-9]$/.test(draft) && /^[A-Za-z0-9]/.test(text) ? ' ' : '') + text)} />}
                    <span className="composer-hint">{ui("Enter 发送", "Enter to send")}</span>
                    {executingRunId && (
                      <button
                        type="button"
                        className="danger"
                        disabled={interrupt.isPending}
                        onClick={() => {
                          void confirmAction({
                            title: ui("中断当前运行？", "Interrupt this run?"),
                            message: ui("当前执行将停止，已有进度会保存为检查点，可稍后恢复。", "Execution stops now. Progress is saved so you can resume later."),
                            confirmLabel: ui("中断并保存", "Stop and save"),
                          }).then(yes => {
                            if (yes) interrupt.mutate(executingRunId)
                          })
                        }}
                      >
                        <PauseCircle size={14} />
                        {ui("中断", "Interrupt")}
                      </button>
                    )}
                      <button
                        type="button"
                        className="primary send-btn"
                        disabled={!selected || (!input.trim() && !files.length) || answer.isPending || steer.isPending || (!question && working && (!executingRunId || convention !== null)) || create.isPending || remember.isPending || (!question && convention !== null && (!convention || convention.length > 2000))}
                        onClick={()=>void submit()}
                      >
                        {question ? ui('回答','Answer') : convention !== null ? ui('提交约定','Review convention') : executingRunId ? ui("补充", "Steer") : ui("发送", "Send")}
                        <ArrowUp size={14} />
                      </button>
                  </div>
                </div>
              </div>
              {starter && <div className="starter-shortcuts">
                {history && <button className="starter-primary" onClick={()=>fillSuggestion(resumePrompt())}>{ui('接着开发','Pick up a project')}</button>}
                {detail.data?.conversation.is_main && <>
                  <input type="file" ref={logInput} hidden aria-label={ui('选择测试日志','Choose test log')} onChange={e=>{
                    addFiles(Array.from(e.target.files || []),true);e.target.value=''
                  }}/>
                  <button className={history?'':'starter-primary'} disabled={working || !!question} onClick={()=>logInput.current?.click()}>
                    {ui('选择测试日志','Choose test log')}</button>
                  <small>{ui('也可粘贴或拖入文件','Or paste or drop a file')}</small>
                </>}
                {starterPrompts().map(item => <button key={item.label} title={item.text}
                  onClick={() => fillSuggestion(item.text)}>
                  {item.label}<ChevronRight size={12} aria-hidden="true"/>
                </button>)}
              </div>}
              {starter && detail.data?.conversation.is_main && <div className="starter-setup"><FirstMeeting/>
                <DeveloperIntro force={profileRequested} busy={working || !!input.trim()} start={t=>void submit(t)}/>
              </div>}
            </div>
          </>
      </section>
      {showActivity && <aside id="chat-activity" className={'activity-rail'+(pendingApproval || hasBrowser?' reviewing':'')} style={{width:panes.right.width}} aria-label={ui('会话任务','Chat activity')}>
        <PaneDivider {...panes.right}/>
        <div className="activity-scroll">
        <header><h2>{pendingApproval ? ui('等你确认','Review action') : ui('任务','Activity')}</h2><div className="row-actions">
          {wide && <button className="icon" aria-pressed={railPinned} aria-label={ui('固定任务栏','Pin activity')} title={ui('固定任务栏','Pin activity')} onClick={()=>{
            localStorage.setItem('builddev:activity-pinned',railPinned?'off':'on');setRailPinned(!railPinned);setRailOverride(null)
          }}><Pin size={15}/></button>}
          <button className="icon" aria-label={ui('收起任务栏','Close activity')} onClick={() => setRailOpen(false)}><PanelRight size={15}/></button></div></header>
        {review}
        {selected && <ChatBrowser key={selected} chat={selected} active={hasBrowser} ask={text=>{setInput(text);composerInput.current?.focus()}}/>}
        {(activeTask || currentRun) && <TaskPanel task={activeTask} run={currentRun} onOpenRun={onOpenRun} recovering={recover.isPending} onRecover={id => recover.mutate(id)}/>}
        {activity.data?.jobs.map(job => <details className="background-job" key={job.id}>
          <summary><strong>{toolLabel(job.name)}</strong>
            <small>{statusLabel(job.status)}</small></summary>
          {job.output && <pre>{job.output}</pre>}
          <button onClick={() => onOpenRun(job.run_id)}>{ui('查看运行','Inspect run')}</button>
        </details>)}
        {activity.isError ? <button onClick={() => activity.refetch()}>{ui('重试加载后台任务','Retry background tasks')}</button> :
          !activeTask && !currentRun && !activity.isLoading && !activity.data?.jobs.length && <p className="activity-empty">{ui('暂无任务','No tasks yet')}</p>}
        </div>
      </aside>}
    </div>
  )
}

/* -------------------------------------------------------------------------- */
/* 子组件                                                                      */
/* -------------------------------------------------------------------------- */

function TaskPanel({
  task,
  run,
  onOpenRun,
  onRecover,
  recovering,
}: {
  task?: Task
  run?: Run
  onOpenRun(id: string): void
  onRecover(id: string): void
  recovering: boolean
}) {
  if (!task && !run) return null
  const done = task?.steps.filter(step => step.status === 'completed').length || 0
  const total = task?.steps.length || 0
  const current =
    task?.steps.find(step => isTaskStepInProgress(step.status)) ||
    task?.steps.find(step => step.status === 'pending')

  return (
    <section className="chat-task-panel" aria-label={ui("当前任务进度", "Task progress")}>
      <div className="chat-task-heading">
        <div>
          <strong>{task?.title || ui("最近一次运行", "Latest run")}</strong>
          <small>
            {task
              ? `${done}/${total}${ui(" 步已完成", " steps complete")}${current ? `${ui(" · 当前：", " · current: ")}${stripInlineMarkdown(current.title)}` : ''}`
              : `${ui("状态：", "Status: ")}${statusLabel(run?.status)}`}
          </small>
          {run?.status === 'failed' && run.error && <small className="run-error-summary">{run.error.slice(0,240)}</small>}
        </div>
        <div className="row-actions">
          {run && (
            <button onClick={() => onOpenRun(run.id)}>
              {ui("查看运行", "Inspect run")} <ChevronRight size={14} />
            </button>
          )}
          {run && isRunRecoverable(run.status) && (
            <button disabled={recovering} onClick={() => onRecover(run.id)}>
              <RefreshCw size={14} />
              {ui("恢复", "Resume")}
            </button>
          )}
        </div>
      </div>
      {task && total > 0 && (
        <>
          <progress max={total} value={done} aria-label={ui("任务完成进度", "Task progress")} />
          <ol>
            {task.steps.map(step => (
              <li key={step.id}>
                <StatusBadge value={step.status} />
                <span>{stripInlineMarkdown(step.title)}</span>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  )
}

function RenameForm({ initial, save, cancel }: { initial: string; save(value: string): void; cancel(): void }) {
  const [value, setValue] = useState(initial)
  return (
    <form
      className="rename-form"
      onSubmit={event => {
        event.preventDefault()
        if (value.trim()) save(value.trim())
      }}
    >
      <input autoFocus value={value} onChange={event => setValue(event.target.value)} aria-label={ui("会话标题", "Chat title")} />
      <button className="primary" type="submit">
        {ui("保存", "Save")}
      </button>
      <button type="button" onClick={cancel}>
        {ui("取消", "Cancel")}
      </button>
    </form>
  )
}

const missingModelNotices = new Set([
  '模型尚未配置。请在“设置”中填写 API Key、模型和服务地址。',
  '模型尚未配置。请在“设置”中填写 API Key。',
])

function ChatMessageContent({text, assistant}: {text:string; assistant:boolean}) {
  if (assistant && missingModelNotices.has(text.trim())) return <>
    <p>{ui('模型尚未配置，请先填写模型服务信息。','Set up a model provider to continue this chat.')}</p>
    <a className="model-setup-link" href="#settings/general/models">
      <Settings2 size={15} aria-hidden="true"/>{ui('一键配置','Configure model')}
    </a>
  </>
  return <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
}

function MessageBubble({ message, chat, activeRun, source, openSession }: { message: Message; chat?:string; activeRun?:string|null; source?:string; openSession(id:string):void }) {
  const data = message.message_context?.data
  const handoff = useMutation({mutationFn:()=>rpc.call<{sessionId:string}>('conversation.handoff',{conversation_id:source,message_id:message.id})})
  const feedback = useMutation({mutationFn:(action:string)=>rpc.call<{feedback:string}>('project.feedback',{card:data?.card,action})})
  if (!visibleChatMessage(message)) return null
  return (
    <MessageActions chat={chat} message={message} activeRun={activeRun}><article className={`message ${message.role}`}>
      <div className="avatar" aria-hidden="true">
        {message.role === 'user' ? ui("你", "You") : message.role === 'assistant' ? <Bot size={15} /> : 'T'}
      </div>
      <div className="message-body">
        {message.message_context && <small>{({discovery_source:ui('来源动态','Source update'),weekly:ui('项目周报','Project report'),monitor_alert:ui('监控提醒','Monitor alert'),side_chat:ui('Side chat 入口','Side chat'),delivery:ui("定时任务", "Scheduled task"), goal_created:ui("目标已建立", "Goal created"), question:ui("目标提问", "Goal question"), result:ui("目标结果", "Goal result"), note:ui("项目进展","Project note"), project_run:ui("子会话回报","Worker update"), project_reminder:ui("项目提醒","Project reminder")} as Record<string,string>)[message.message_context.kind]}</small>}
        {message.message_context?.data?.session_id && <button onClick={() => openSession(message.message_context!.data!.session_id!)}>{message.message_context.kind === 'handoff' ? ui('查看原对话','View source chat') : ui('打开任务对话','Open task chat')}</button>}
        <ChatMessageContent text={message.display_message || message.content || ''} assistant={message.role==='assistant' && !message.message_context}/>
        {message.reaction && <span className="message-reaction" role="img" aria-label={ui('助手的反应','Agent reaction')+' '+message.reaction} title={ui('助手的反应','Agent reaction')}>{message.reaction}</span>}
        {message.message_context?.kind==='handoff' && <small>{ui('从副对话转入','Shared from a side chat')}</small>}
        {source && message.id && !message.message_context && ['user','assistant'].includes(message.role) && message.content?.trim() && <div>
          <button disabled={handoff.isPending} onClick={()=>handoff.data ? openSession(handoff.data.sessionId) : handoff.mutate()}>
            {handoff.data ? ui('已转入 · 查看主对话','Shared · Open project hub') : ui('转到主对话','Share to project hub')}</button>
          {handoff.isError && <small role="alert">{String(handoff.error)}</small>}
        </div>}
        {data?.expired && <small>{ui('历史建议，已失效','Historical suggestion, no longer active')}</small>}
        {!data?.expired && ['github_advice','project_reminder'].includes(message.message_context?.kind || '') && data?.card && <div aria-label={ui('建议反馈','Suggestion feedback')}>
          {(['accept','later','irrelevant'] as const).map((action,i)=><button key={action}
            disabled={feedback.isPending || !!feedback.data || !!data.feedback}
            aria-pressed={(feedback.data?.feedback || data.feedback)===action} onClick={()=>feedback.mutate(action)}>
            {[ui('采纳','Accept'),ui('明天提醒','Tomorrow'),ui('不相关','Not relevant')][i]}</button>)}
          {feedback.isError && <small role="alert">{String(feedback.error)}</small>}
        </div>}
        {message.display_message && message.display_message !== message.content && <details>
          <summary>{ui("查看完整回传", "Show full response")}</summary><ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content || ''}</ReactMarkdown>
        </details>}
      </div>
    </article></MessageActions>
  )
}

function LiveRun({ live }: { live: LiveRunState }) {
  if (!['starting', 'running'].includes(live.status) && !live.awaitingHistory) {
    return null
  }
  return (
    <article className="message assistant live-message">
      <div className="avatar" aria-hidden="true">
        <Bot size={15} />
      </div>
      <div className="message-body">
        {live.content ? (
          <><ChatMessageContent text={live.content} assistant/><div className="chat-message-actions live-copy"><CopyMessage text={live.content}/></div></>
        ) : ['starting', 'running'].includes(live.status) ? (
          <div className="thinking">
            <span />
            <span />
            <span />
            {({shell:ui('正在处理命令…','Processing the command…'),browser_use:ui('正在查看网页…','Reading the page…'),read_file:ui('正在读文件…','Reading the file…'),web_fetch:ui('正在核对来源…','Checking the source…'),demo_publish:ui('正在检查交付物…','Checking the deliverable…')} as Record<string,string>)[[...live.toolActivity].reverse().find(t=>t.status==='running')?.name || ''] || (live.tools.length ? ui('我在整理刚拿到的结果…','Putting the results together…') : ui('正在思考…','Thinking…'))}
          </div>
        ) : null}
      </div>
    </article>
  )
}

function ArtifactInline({ artifact }: { artifact: Artifact }) {
  const mini = isMiniApp(artifact)
  return (
    <article className="artifact-inline" id={'output-'+artifact.id} tabIndex={-1}>
      <div className="artifact-inline-icon">
        <FileOutput size={17} />
      </div>
      <div>
        <strong>{artifact.title}{artifact.version && ` · v${artifact.version}`}</strong>
        <small>{mini ? ui('Mini App','Mini app') : artifact.description || artifact.filename || ui("Agent 交付物", "Artifact")}</small>
      </div>
      {artifact.kind === 'file' ? (
        <>{mini ? <MiniApp id={artifact.id} title={artifact.title} back={()=>document.querySelector<HTMLTextAreaElement>('.composer textarea')?.focus()}/>
          : <FilePreview id={artifact.id} name={artifact.filename || artifact.title}/>}<ArtifactDownload id={artifact.id} /></>
      ) : (
        <button onClick={() => artifact.source_url && openExternalUrl(artifact.source_url)}>{ui("打开", "Open")}</button>
      )}
    </article>
  )
}

function InlineApproval({
  approval,
  pending,
  decide,
}: {
  approval: Approval
  pending: boolean
  decide(yes: boolean, scope: PermissionScope): void
}) {
  const [scope, setScope] = useState<PermissionScope>('once')
  const title = approvalTitle(approval)
  const reason = approvalReason(approval)
  return (
    <section className="inline-approval" role="alert">
      <div>
        <strong>{title}</strong>
        {reason && <p>{reason}</p>}
        {approval.tool_name === 'mcp_connect' && <dl className="approval-facts">
          {approvalFacts(Object.fromEntries(Object.entries(approval.arguments).filter(([key]) => !['tool_name', 'name'].includes(key)))).map(([label, value]) =>
            <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
        </dl>}
        <ApprovalObservation approval={approval}/>
        {approval.tool_name.startsWith('github_') && approval.tool_name!=='github_comment' && <p><code>{String(approval.arguments.repo)} #{String(approval.arguments.number)}</code></p>}
        {approval.tool_name!=='mcp_connect' && <details className="approval-detail"><summary>{ui('核对操作内容','Inspect action details')}</summary>
          <pre>{String(approval.arguments.content ?? approval.arguments.command ?? approval.arguments.body ?? JSON.stringify(approval.arguments,null,2))}</pre>
        </details>}
        {scope !== 'once' && <small>{ui("仅记住工具和完整参数均相同的操作。", "Applies only to this tool with these exact arguments.")}</small>}
      </div>
      <div className="inline-approval-actions">
        <select value={scope} onChange={event => setScope(event.target.value as PermissionScope)} aria-label={ui("允许范围", "Permission scope")}>
          {(approval.available_scopes || ['once']).map(item => (
            <option value={item} key={item}>
              {permissionScopeLabel(item)}
            </option>
          ))}
        </select>
        <button disabled={pending} onClick={() => decide(false, 'once')}>
          {ui("拒绝", "Deny")}
        </button>
        <button className="primary" disabled={pending} onClick={() => decide(true, scope)}>
          {ui("允许", "Allow")}
        </button>
      </div>
    </section>
  )
}

function PlanDecision({
  task,
  pending,
  decide,
}: {
  task: Task
  pending: boolean
  decide(accepted: boolean): void
}) {
  return (
    <section className="plan-decision" id={'plan-'+task.id} tabIndex={-1}>
      <header>
        <div>
          <strong>{stripInlineMarkdown(task.title)}</strong>
          <small>{ui("确认后将在本对话开始执行。", "Start this plan in this chat.")}</small>
        </div>
        <StatusBadge value={task.status} />
      </header>
      <ol>
        {task.steps.map(step => (
          <li key={step.id}>
            <span>{stripInlineMarkdown(step.title)}</span>
            {step.description && <small>{stripInlineMarkdown(step.description)}</small>}
          </li>
        ))}
      </ol>
      {task.status === 'pending' && (
        <footer>
          <button disabled={pending} onClick={() => decide(false)}>
            {ui("退回计划", "Reject plan")}
          </button>
          <button className="primary" disabled={pending} onClick={() => decide(true)}>
            {ui("确认并开始执行", "Approve and start")}
          </button>
        </footer>
      )}
    </section>
  )
}
