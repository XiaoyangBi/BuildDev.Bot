/**
 * [INPUT]: 依赖 @tanstack/react-query、./rpc、./eventInvalidation、./domain/status、./ConfirmDialog、./components/* 与 ./pages/*
 * [OUTPUT]: 默认导出 App 根壳层组件（导航栏、主题切换、全局事件订阅、命令面板与按页 ErrorBoundary 隔离）
 * [POS]: desktop/src 的应用顶层入口壳层；不包含各业务页面内部实现
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Activity, Compass, Moon, Sun,
  NotebookText,
  Clock3,
  Cpu,
  FileOutput,
  MessageSquare,
  Languages,
  Terminal,
  Search,
  Settings,
  ShieldCheck,
} from 'lucide-react'
import { ConfirmProvider, useConfirmAction, useConfirmOpen } from './ConfirmDialog'
import { setAppearance, useAppearance, ui } from './appearance'
import PreferencesView from './PreferencesView'
import RunExplorer from './RunExplorer'
import { CommandPalette, type Command } from './components/CommandPalette'
import { ErrorBoundary } from './components/ErrorBoundary'
import { ForgetDialog } from './components/ForgetDialog'
import { ToastContext, ToastTray, type Toast } from './components/Primitives'
import { isRunActive } from './domain/status'
import { queryKeysForAgentEvent } from './eventInvalidation'
import { ApprovalsPage } from './pages/ApprovalsPage'
import { ArtifactsPage } from './pages/ArtifactsPage'
import { AutomationsPage } from './pages/AutomationsPage'
import { DiscoverPage, type DiscoverCard } from './pages/DiscoverPage'
import { ChatPage } from './pages/ChatPage'
import { ComputerPage } from './pages/ComputerPage'
import { MemoryPage } from './pages/MemoryPage'
import type { Attention } from '../shared/attention'
import { approvalTitle } from './approvalPresentation'
import { rpc } from './rpc'
import type { Approval, Conversation, ProactiveGoal, Run, RunQuestion } from './types'

type View = 'chat' | 'discover' | 'runs' | 'automations' | 'approvals' | 'artifacts' | 'computer' | 'memory' | 'settings'

const NAV_ITEMS: Array<[View, string, typeof MessageSquare]> = [
  ['chat', '对话', MessageSquare],
  ['discover','发现',Compass],
  ['runs', '运行', Activity],
  ['automations', '工作台', Clock3],
  ['approvals', '审批', ShieldCheck],
  ['artifacts', '应用', FileOutput],
  ['computer', '电脑', Cpu],
  ['memory', '记忆', NotebookText],
  ['settings', '设置', Settings],
]

const NAV_EN = ['Chat', 'Discover', 'Runs', 'Workspace', 'Approvals', 'Apps & artifacts', 'Computer', 'Memory', 'Settings']

function useHostEvents(onInline:(item:Attention)=>void, onOpen:(item:Attention)=>void, onResolved:(key:string)=>void) {
  const query = useQueryClient()
  const actions = useRef({onInline,onOpen,onResolved})
  actions.current = {onInline,onOpen,onResolved}
  useEffect(() => {
    rpc.connect()
    const invalidate = (...keys:string[]) => keys.forEach(key => void query.invalidateQueries({queryKey:[key]}))
    const deliver = (item:Attention) => {
      if (window.koreNext?.deliverAttention) void window.koreNext.deliverAttention(item)
      else actions.current.onInline(item)
    }
    const resolve = (key:string) => {
      void window.koreNext?.resolveAttention?.(key)
      actions.current.onResolved(key)
    }
    const subscriptions = [
      rpc.on('agent.event', e => invalidate(...queryKeysForAgentEvent(String(e?.type || '')))),
      rpc.on('profile.updated', () => invalidate('memory-structured','discover')),
      rpc.on('mcp.updated', () => invalidate('extensions', 'model-settings')),
      rpc.on('run.status', () => invalidate('runs','project-brief','conversations')),
      rpc.on('activity.updated', () => invalidate('conversations')),
      rpc.on('artifact.created', () => invalidate('artifacts','project-brief','conversations')),
      rpc.on('approval.required', (a:Approval) => {
        invalidate('approvals','project-brief','discover','conversations')
        deliver({kind:'approval', id:a.id, revision:a.id, chat:a.conversation_id || undefined,
          title:[query.getQueryData<Conversation[]>(['conversations'])?.find(c => c.id === a.conversation_id)?.title, ui('操作等待批准','Approval needed')].filter(Boolean).join(' · '), body:a.reason || approvalTitle(a)})
      }),
      rpc.on('approval.resolved', a => {invalidate('approvals','project-brief','discover','conversations'); resolve('approval/' + a.id)}),
      rpc.on('question.required', (q:RunQuestion) => {
        invalidate('questions','project-brief','discover','conversations')
        deliver({kind:'question', id:q.id, revision:q.id, chat:q.conversation_id,
          title:[q.chat_title, ui('等你决定','Needs your decision')].filter(Boolean).join(' · '), body:q.question})
      }),
      rpc.on('question.resolved', q => {
        invalidate('questions','project-brief','discover','conversations')
        void query.invalidateQueries({queryKey:['conversation',q.conversation_id]})
        resolve('question/' + q.id)
      }),
      rpc.on('proactive.alert', d => {
        invalidate('proactive','discover','tasks','task-specs')
        if (d.goal_id) deliver({kind:'goal',id:d.goal_id,revision:d.id,title:d.goal_title,body:d.message})
      }),
      rpc.on('proactive.resolved', d => {invalidate('proactive','discover'); resolve('goal/' + d.goal_id)}),
      rpc.on('project.brief.updated', () => invalidate('project-brief')),
      rpc.on('conversation.updated', e => {
        invalidate('conversations','project-brief','goal-boards','goal-details','discover')
        if (e?.conversation_id) void query.invalidateQueries({queryKey:['conversation',e.conversation_id]})
        if (e?.changed_message_id) void query.invalidateQueries({queryKey:['next-replies',e.conversation_id]})
      }),
    ]
    const native = window.koreNext?.onAttention?.((event,item) => {
      if (event === 'open') actions.current.onOpen(item)
      else actions.current.onInline(item)
    })
    return () => { subscriptions.forEach(unsubscribe => unsubscribe()); native?.() }
  }, [query])
}

export default function App() {
  return (
    <ConfirmProvider>
      <AppContent />
    </ConfirmProvider>
  )
}

function AppContent() {
  const [privacyRevision,setPrivacyRevision]=useState(0)
  const confirmAction = useConfirmAction()
  const confirmOpen = useConfirmOpen()
  const cache = useQueryClient()
  useEffect(()=>rpc.on('memory.forgotten',()=>{
    cache.removeQueries({type:'inactive'})
    void cache.resetQueries()
    setPrivacyRevision(n=>n+1)
  }),[cache])
  const routeView = (): View => {
    const hash = window.location.hash
    if (hash.startsWith('#memory/') || hash==='#settings/knowledge') return 'memory'
    if (hash.startsWith('#settings/')) return 'settings'
    return hash==='#discover' ? 'discover' : 'chat'
  }
  const [view, updateView] = useState<View>(routeView)
  const setView = useCallback((next: View) => {
    const hash = window.location.hash
    if ((hash.startsWith('#settings/') && next!=='settings') || (hash.startsWith('#memory/') && next!=='memory')) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search)
    }
    updateView(next)
  }, [])
  useEffect(() => {
    const navigate = () => {
      const next = routeView()
      if (window.location.hash==='#settings/knowledge') window.history.replaceState(null,'','#memory/long-term')
      updateView(next)
    }
    navigate()
    window.addEventListener('hashchange',navigate)
    return () => window.removeEventListener('hashchange',navigate)
  }, [])
  useEffect(()=>{
    if(window.location.protocol==='file:')return
    const url=new URL(window.location.href)
    if(view==='discover' && !url.hash)url.hash='discover'
    else if(view!=='discover' && url.hash==='#discover')url.hash=''
    if(url.href!==window.location.href)window.history.replaceState(window.history.state,'',url.href)
  },[view])
  const appearance = useAppearance()
  const host = useQuery({queryKey: ['system'], queryFn: () => rpc.call<{platform: string}>('system.info')})
  const nav = NAV_ITEMS.map(([id, label, Icon], i) => [id, ui(label, NAV_EN[i]), Icon] as const).filter(([id]) => id !== 'computer' || host.data?.platform === 'darwin')
  const [status, setStatus] = useState(rpc.status)
  const [palette, setPalette] = useState(false)
  const [hadConnection, setHadConnection] = useState(false)
  const [toasts, setToasts] = useState<Toast[]>([])
  const [focusedConversationId, setFocusedConversationId] = useState<string | null>(null)
  const [feedTarget,setFeedTarget]=useState<{chat:string;element:string;draft?:string}|null>(null)
  const openCard=(c:DiscoverCard)=>{
    if(c.decision && (c.kind==='approval' || c.kind==='question')){
      void openNotice({kind:c.kind,id:c.decision,revision:c.decision,chat:c.chat,title:c.title,body:c.body});return
    }
    void cache.invalidateQueries({queryKey:['conversation',c.chat]})
    setFocusedConversationId(c.chat);setFeedTarget({chat:c.chat,element:c.element});setView('chat')
  }
  const [focusedRunId, setFocusedRunId] = useState<string | null>(null)
  const [requestedMode, setRequestedMode] = useState<'normal' | 'plan' | null>(null)

  const pushToast = useCallback((message: string, tone: Toast['tone'], detail?:Toast['detail']) => {
    const id = Date.now() + Math.random()
    setToasts(items => [...items.slice(-3), { id, message, tone, detail }])
    window.setTimeout(() => setToasts(items => items.filter(item => item.id !== id)), 5000)
  }, [])

  const [destination,setDestination] = useState<Attention | null>(null)
  const [notice,setNotice] = useState<Attention | null>(null)
  const openNotice = async (item:Attention) => {
    setNotice(null)
    try {
      if (item.kind === 'approval') {
        const {approval} = await rpc.call<{approval:Approval}>('approval.get',{approval_id:item.id})
        if (approval.status !== 'pending') return pushToast(ui('这项审批已经处理。','This approval has been handled.'),'info')
        cache.setQueryData(['approvals','target',item.id],approval)
        if (approval.ui_scope === 'desktop' && window.koreNext) { await window.koreNext.showApproval(item.id); return }
      }
      if (item.kind === 'question') {
        const {questions} = await rpc.call<{questions:RunQuestion[]}>('question.list',{conversation_id:item.chat})
        if (!questions.some(q => q.id === item.id)) return pushToast(ui('这个问题已经处理。','This question has been handled.'),'info')
      }
      if (item.kind === 'goal') {
        const {goals} = await rpc.call<{goals:ProactiveGoal[]}>('proactive.list',{limit:500})
        const goal = goals.find(g => g.id === item.id)
        if (!goal || goal.status !== 'active' || goal.latest_decision?.reason === 'target_met')
          return pushToast(ui('这条提醒已经结束。','This alert is no longer active.'),'info')
      }
      setDestination({...item})
      if (item.kind === 'goal') setView('automations')
      else if (item.chat) {setFocusedConversationId(item.chat); setView('chat')}
      else setView('approvals')
    } catch (error) { pushToast(String(error),'danger') }
  }
  useHostEvents(item => {
    if (item.chat && view === 'chat' && item.chat === focusedConversationId) return
    setNotice(item)
  }, item => void openNotice(item), key => setNotice(item => item && item.kind + '/' + item.id === key ? null : item))

  const runSummary = useQuery({
    queryKey: ['runs', 'rail'],
    queryFn: () => rpc.call<{ runs: Run[] }>('run.list', { limit: 100 }).then(value => value.runs),
    refetchInterval: 15000,
    retry: false,
  })
  const approvalSummary = useQuery({
    queryKey: ['approvals', 'rail'],
    queryFn: () => rpc.call<{ approvals: Approval[] }>('approval.list', { status: 'pending', limit: 100 }).then(value => value.approvals),
    refetchInterval: 15000,
    retry: false,
  })

  const runningCount = runSummary.data?.filter(item => isRunActive(item.status)).length || 0
  const approvalCount = approvalSummary.data?.length || 0
  const activeRun = runSummary.data?.find(item => isRunActive(item.status))
  const currentViewLabel = nav.find(([id]) => id === view)?.[1] || 'BuildDev.Bot'

  const commands: Command[] = [
    {
      id: 'new-conversation',
      label: ui("新建会话", "New chat"),
      hint: ui("对话", "Chat"),
      run: () => {
        void rpc
          .call<{ conversation: Conversation;reused:boolean }>('conversation.create', {reuse_latest_empty:true,side:true})
          .then(result => {
            if (result.reused) pushToast(ui('最新会话还是空的，已为你打开，请在这里发送第一条消息。','Your latest chat is empty. Send your first message there.'),'info')
            setFocusedConversationId(result.conversation.id)
            setView('chat')
          })
          .catch(error => pushToast(String(error), 'danger'))
      },
    },
    {
      id: 'mode-normal',
      label: ui("切换为执行模式", "Switch to Execute"),
      hint: ui("对话", "Chat"),
      run: () => {
        setRequestedMode('normal')
        setView('chat')
      },
    },
    {
      id: 'mode-plan',
      label: ui("切换为计划模式", "Switch to Plan"),
      hint: ui("对话", "Chat"),
      run: () => {
        setRequestedMode('plan')
        setView('chat')
      },
    },
    {
      id: 'toggle-theme',
      label: ui('配置主题与语言', 'Theme and language'),
      hint: ui("外观", "Appearance"),
      run: () => setView('settings'),
    },
    ...(activeRun
      ? [
          {
            id: 'view-active-run',
            label: ui("查看当前运行", "View active run"),
            hint: activeRun.user_message.slice(0, 40),
            run: () => {
              setFocusedRunId(activeRun.id)
              setView('runs')
            },
          },
          {
            id: 'stop-active-run',
            label: ui("中断当前运行", "Interrupt active run"),
            hint: ui("保留检查点", "Keep checkpoint"),
            run: () => {
              void confirmAction({
                title: ui("中断当前运行？", "Interrupt this run?"),
                message: ui("当前执行将停止，已有进度会保存为检查点，可稍后恢复。", "Execution stops now. Progress is saved so you can resume later."),
                confirmLabel: ui("中断并保存", "Stop and save"),
              }).then(yes => {
                if (yes) void rpc.call('run.interrupt', { run_id: activeRun.id }).catch(error => pushToast(String(error), 'danger'))
              })
            },
          },
        ]
      : []),
    ...nav.map(
      ([id, label]): Command => ({
        id: `go-${id}`,
        label: `${ui("打开", "Open ")}${label}`,
        hint: ui("页面", "Page"),
        run: () => setView(id),
      }),
    ),
  ]

  useEffect(() => {
    rpc.onStatus = value => {
      setStatus(value)
      if (value === 'connected') {
        setHadConnection(true)
        void cache.invalidateQueries({type:'active'})
      }
    }
    rpc.connect()
    return () => {
      rpc.onStatus = undefined
    }
  }, [])

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (confirmOpen) return
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setPalette(value => !value)
      }
      if ((event.ctrlKey || event.metaKey) && event.altKey && event.code==='KeyN' && !event.repeat) {
        event.preventDefault()
        void rpc.call<{conversation:Conversation}>('conversation.create',{side:true,reuse_latest_empty:true})
          .then(r=>{setFocusedConversationId(r.conversation.id);setView('chat');setPalette(false)})
          .catch(error=>pushToast(String(error),'danger'))
      }
      if (event.key === 'Escape') setPalette(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [confirmOpen])

  const renderView = () => {
    switch (view) {
      case 'discover': return <DiscoverPage open={openCard} discuss={(chat,draft)=>{setFocusedConversationId(chat);setFeedTarget({chat,element:'composer',draft});setView('chat')}} connect={()=>{setFocusedConversationId('builddev-project-hub');setFeedTarget({chat:'builddev-project-hub',element:'public-profile'});setView('chat')}}/>
      case 'chat':
        return (
          <ChatPage
            feedTarget={feedTarget} consumedTarget={()=>setFeedTarget(null)}
            destination={destination}
            openAttention={item => void openNotice(item)}
            selected={focusedConversationId || ''}
            setSelected={setFocusedConversationId}
            notify={message=>pushToast(message,'info')}
            requestedMode={requestedMode}
            onOpenApps={()=>setView('artifacts')}
            onOpenRun={id => {
              setFocusedRunId(id)
              setView('runs')
            }}
          />
        )
      case 'runs':
        return (
          <RunExplorer
            initialRunId={focusedRunId}
            onOpenConversation={id => {
              setFocusedConversationId(id)
              setView('chat')
            }}
          />
        )
      case 'automations':
        return <AutomationsPage openChat={id=>{setFocusedConversationId(id);setView('chat')}} targetGoal={destination?.kind === 'goal' ? destination : undefined}/>
      case 'approvals':
        return <ApprovalsPage />
      case 'artifacts':
        return <ArtifactsPage openChat={id=>{setFocusedConversationId(id);setView('chat')}}/>
      case 'computer':
        return <ComputerPage />
      case 'memory':
        return <MemoryPage />
      case 'settings':
        return <PreferencesView />
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label={ui("主导航", "Navigation")}>
        <div className="brand" title="BuildDev.Bot">
          <Terminal size={20} strokeWidth={2} />
        </div>

        <nav>
          {nav.map(([id, label, Icon]) => {
            const count = id === 'runs' ? runningCount : id === 'approvals' ? approvalCount : 0
            return (
              <button
                key={id}
                aria-label={label}
                aria-current={view === id ? 'page' : undefined}
                title={label}
                className={view === id ? 'active' : ''}
                onClick={() => setView(id)}
              >
                <Icon size={18} strokeWidth={view === id ? 2.1 : 1.75} />
                <span>{label}</span>
                {count > 0 && (
                  <b className="nav-badge tabular" aria-label={`${count}${ui(" 项待处理", " pending")}`}>
                    {count > 99 ? '99+' : count}
                  </b>
                )}
              </button>
            )
          })}
        </nav>

        <div className="sidebar-footer">
          <button className="rail-utility theme-toggle" aria-label={ui('切换明暗主题','Toggle light and dark theme')} title={ui('切换明暗主题','Toggle light and dark theme')}
            onClick={()=>setAppearance(document.documentElement.dataset.theme==='dark'?'light':'dark')}>
            <Moon aria-hidden="true" className="moon" size={16}/><Sun aria-hidden="true" className="sun" size={16}/>
          </button>
          <button
            className="rail-utility"
            aria-label={ui("打开操作面板", "Open command palette")}
            title={ui("操作面板（Ctrl+K）", "Commands (Ctrl+K)")}
            onClick={() => setPalette(true)}
          >
            <Search size={16} />
            <span>⌘K</span>
          </button>
          <button
            className="rail-utility"
            aria-label={ui('Switch to English', '切换到中文')}
            title={ui('Switch to English', '切换到中文')}
            onClick={() => setAppearance(appearance.language === 'en' ? 'zh' : 'en')}
          >
            <Languages size={16} />
          </button>
          <div
            className={`host-dot ${status}`}
            role="status"
            aria-label={`Host ${status}`}
            title={`${ui("Host 连接状态：", "Host: ")}${status}`}
          />
        </div>
      </aside>

      <ForgetDialog/>
      <main key={privacyRevision} className={view === 'chat' ? 'app-main chat-main' : 'app-main'}>
        {view === 'chat' && <div className="command-strip"><button onClick={() => setPalette(true)}>
          <Search size={13}/><span>{ui('搜索页面或操作','Search pages and commands')}</span>
          <kbd>{navigator.platform.includes('Mac') ? '⌘ K' : 'Ctrl K'}</kbd>
        </button></div>}
        {hadConnection && status === 'offline' && (
          <div className="host-banner" role="status">
            <span />
            {ui("Host 连接已断开，正在重连…", "Host disconnected. Reconnecting…")}
          </div>
        )}
        <ErrorBoundary key={view} scope={currentViewLabel}>
          <ToastContext.Provider value={pushToast}>{renderView()}</ToastContext.Provider>
        </ErrorBoundary>
      </main>

      {palette && <CommandPalette commands={commands} close={() => setPalette(false)} />}
      {notice && <aside className="attention-notice" role="status">
        <strong>{notice.title}</strong><span>{notice.body}</span>
        <button onClick={() => void openNotice(notice)}>{ui('查看并处理','Open')}</button>
        <button aria-label={ui('收起提醒','Dismiss notice')} onClick={() => setNotice(null)}>×</button>
      </aside>}
      <ToastTray items={toasts} dismiss={id => setToasts(values => values.filter(item => item.id !== id))} />
    </div>
  )
}
