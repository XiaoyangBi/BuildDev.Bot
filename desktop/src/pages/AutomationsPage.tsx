/**
 * [INPUT]: 依赖 @tanstack/react-query、../rpc、../ConfirmDialog 与 ../components/Primitives
 * [OUTPUT]: 导出 AutomationsPage；定时执行与只读目标提醒分区展示
 * [POS]: desktop/src/pages 的自动化调度页面；由 App.tsx 路由挂载
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { isTaskActive } from '../domain/status'
import { GoalBoards } from './GoalBoards'
import { ui } from '../appearance'
import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Clock3, Plus } from 'lucide-react'
import { useConfirmAction } from '../ConfirmDialog'
import { Empty, ErrorBox, Page, StatusBadge } from '../components/Primitives'
import { rpc } from '../rpc'
import type { Automation } from '../types'
import type { Attention } from '../../shared/attention'
import { ProactiveGoalsPanel } from './ProactiveGoalsPanel'

function scheduleLabel(item: Automation): string {
  if (item.schedule.kind === 'once') {
    return `${ui("一次 · ", "Once · ")}${item.schedule.run_at ? new Date(item.schedule.run_at).toLocaleString(undefined, {timeZone: item.schedule.timezone}) : ui("未设置", "Not set")}`
  }
  if (item.schedule.kind === 'interval') return `${ui("每 ", "Every ")}${item.schedule.interval_seconds}${ui(" 秒", " s")}`
  return `Cron ${item.schedule.cron_expr}`
}

export function AutomationsPage({targetGoal,openChat}:{targetGoal?:Attention;openChat(id:string):void}) {
  const confirmAction = useConfirmAction()
  const query = useQuery({
    queryKey: ['automations'],
    queryFn: () => rpc.call<{ automations: Automation[] }>('automation.list', {}).then(x => x.automations),
    refetchInterval: 30000,
  })
  const [open, setOpen] = useState(false)
  const [showGoals, setShowGoals] = useState(!!targetGoal)
  useEffect(() => {if (targetGoal) setShowGoals(true)},[targetGoal])
  const action = useMutation({
    mutationFn: ({ method, id }: { method: string; id: string }) => rpc.call(method, { automation_id: id }),
    onSuccess: () => query.refetch(),
  })

  return (
    <Page
      title={ui("工作台", "Workspace")}
      subtitle={ui("查看长期项目、监控条件和约好的汇报。", "Follow long-running projects, monitors and scheduled reports.")}
      actions={
        <button className="primary" onClick={() => setOpen(true)}>
          <Plus size={15} />
          {ui("新建自动化", "New automation")}
        </button>
      }
    >
      <GoalBoards openChat={openChat}/>
      {open && (
        <AutomationForm
          close={() => setOpen(false)}
          done={() => {
            setOpen(false)
            query.refetch()
          }}
        />
      )}
      <div className="card-grid">
        {query.data?.map(item => (
          <article className="card" key={item.id}>
            <div className="card-head">
              <span className="card-icon">
                <Clock3 size={16} />
              </span>
              <StatusBadge value={item.status} />
            </div>
            <h3>{item.title}</h3>
            <p>{item.prompt}</p>
            <dl>
              <dt>{ui("计划", "Schedule")}</dt>
              <dd>{scheduleLabel(item)}</dd>
              <dt>{ui("时区", "Time zone")}</dt>
              <dd className="mono">{item.schedule.timezone}</dd>
              <dt>{ui("下次运行", "Next run")}</dt>
              <dd className="tabular">{item.next_run_at ? new Date(item.next_run_at).toLocaleString(undefined, {timeZone: item.schedule.timezone}) : '—'}</dd>
              <dt>{ui("上次运行", "Last run")}</dt>
              <dd className="tabular">{item.last_run_at ? new Date(item.last_run_at).toLocaleString(undefined, {timeZone: item.schedule.timezone}) : ui("尚未运行", "Not run yet")}</dd>
            </dl>
            <OccurrenceHistory id={item.id} />
            <div className="card-actions">
              {item.status === 'active' ? (
                <button onClick={() => action.mutate({ method: 'automation.pause', id: item.id })}>{ui("暂停", "Pause")}</button>
              ) : item.status === 'paused' ? (
                <button onClick={() => action.mutate({ method: 'automation.resume', id: item.id })}>{ui("恢复", "Resume")}</button>
              ) : null}
              <button
                className="danger"
                onClick={() => {
                  void confirmAction({
                    title: `${ui("取消“", "Cancel “")}${item.title}${ui("”？", "”?")}`,
                    message: ui("这项自动化将停止后续触发，已经创建的运行不受影响。", "Future triggers will stop. Existing runs are unaffected."),
                    confirmLabel: ui("取消自动化", "Cancel automation"),
                    destructive: true,
                  }).then(yes => {
                    if (yes) action.mutate({ method: 'automation.cancel', id: item.id })
                  })
                }}
              >
                {ui("取消", "Cancel")}
              </button>
            </div>
          </article>
        ))}
      </div>
      {query.error && <ErrorBox error={query.error} />}
      {!query.isLoading && !query.data?.length && (
        <Empty
          icon={Clock3}
          title={ui("暂无自动化", "No automations yet")}
          hint={ui("创建一次性、固定间隔或 Cron 触发任务，让 Agent 按节奏静默执行。", "Schedule a task in chat or create one here.")}
          action={
            <button className="primary" onClick={() => setOpen(true)}>
              <Plus size={15} />
              {ui("创建第一条自动化", "Create an automation")}
            </button>
          }
        />
      )}
      <TaskSpecifications/>
      <details open={showGoals} onToggle={e => setShowGoals(e.currentTarget.open)}>
        <summary>{ui("数值目标与只读提醒", "Metric goals and alerts")}</summary>
        {showGoals && <ProactiveGoalsPanel target={targetGoal} openChat={openChat}/>}
      </details>
    </Page>
  )
}

function OccurrenceHistory({ id }: { id: string }) {
  const [open, setOpen] = useState(false)
  const [status, setStatus] = useState('')
  const history = useQuery({
    queryKey: ['occurrences', id, status], enabled: open, refetchInterval: open ? 10000 : false,
    queryFn: () => rpc.call<{runs: {run_id:string; state:string; scheduled_for:string}[]}>('automation.occurrences',
      {automation_id:id, status:status || null}),
  })
  return <details onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>{ui("排期与执行记录", "Schedule and history")}</summary>
    <select aria-label={ui("筛选班次状态", "Filter occurrences")} value={status} onChange={e => setStatus(e.target.value)}>
      {Object.entries({'':ui("全部", "All"), queued:ui("已排期", "Queued"), picked:ui("已领取", "Picked"), successful:ui("成功", "Success"), failed:ui("失败", "Failed"), exception:ui("回传未确认", "Delivery unconfirmed"),
        canceled:ui("已取消", "Canceled"), skipped:ui("已跳过", "Skipped"), interrupted:ui("已中断", "Interrupted")}).map(([value,label]) => <option key={value} value={value}>{label}</option>)}
    </select>
    {history.error ? <ErrorBox error={history.error}/> : history.isLoading ? <p>{ui("读取中…", "Loading…")}</p> :
      history.data?.runs.length ? <ul>{history.data.runs.map(r => <li key={r.run_id}>
        {new Date(r.scheduled_for).toLocaleString()} · {r.state}</li>)}</ul> : <p>{ui("没有匹配的班次。", "No matching occurrences.")}</p>}
  </details>
}

function AutomationForm({ close, done }: { close(): void; done(): void }) {
  const [form, setForm] = useState({
    title: '',
    prompt: '',
    kind: 'once',
    run_at: '',
    interval_seconds: '3600',
    cron_expr: '0 9 * * *',
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Shanghai',
  })
  const preview = useQuery({
    queryKey: ['schedule-preview', form.run_at, form.timezone],
    enabled: form.kind === 'once' && !!form.run_at && !!form.timezone,
    queryFn: () => rpc.call<{run_at: string}>('automation.preview_once', {local_time: form.run_at, timezone: form.timezone}),
    retry: false, staleTime: Infinity,
  })
  const previewErrors: Record<string, string> = {
    invalid_timezone: ui('请输入有效时区，例如 Asia/Shanghai。', 'Enter a time zone such as Asia/Shanghai.'),
    nonexistent_local_time: ui('夏令时切换会跳过这个时间，请选其他时间。', 'This time is skipped by a clock change. Choose another time.'),
    ambiguous_local_time: ui('这个时间在时钟回拨时出现两次。请选择其他时间，或用 UTC 指定。', 'This time occurs twice. Choose another time or use UTC.'),
  }
  const title = useRef<HTMLInputElement>(null)

  useEffect(() => {
    title.current?.focus()
    const esc = (event: KeyboardEvent) => {
      if (event.key === 'Escape') close()
    }
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [close])

  const mutation = useMutation({
    mutationFn: () =>
      rpc.call('automation.create', {
        ...form,
        run_at: form.kind === 'once' ? preview.data?.run_at : undefined,
        interval_seconds: form.kind === 'interval' ? Number(form.interval_seconds) : undefined,
        cron_expr: form.kind === 'cron' ? form.cron_expr : undefined,
      }),
    onSuccess: done,
  })

  return (
    <div
      className="modal-back"
      onMouseDown={event => {
        if (event.target === event.currentTarget) close()
      }}
    >
      <form
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="automation-title"
        onSubmit={event => {
          event.preventDefault()
          if (form.kind !== 'once' || preview.data) mutation.mutate()
        }}
      >
        <h2 id="automation-title">{ui("新建自动化", "New automation")}</h2>
        <label>
          {ui("标题", "Title")}
          <input ref={title} value={form.title} onChange={event => setForm({ ...form, title: event.target.value })} required />
        </label>
        <label>
          {ui("任务指令", "Instructions")}
          <textarea value={form.prompt} onChange={event => setForm({ ...form, prompt: event.target.value })} required />
        </label>
        <label>
          {ui("触发类型", "Schedule type")}
          <select value={form.kind} onChange={event => setForm({ ...form, kind: event.target.value })}>
            <option value="once">{ui("一次", "Once")}</option>
            <option value="interval">{ui("固定间隔", "Interval")}</option>
            <option value="cron">{ui("Cron 表达式", "Cron expression")}</option>
          </select>
        </label>
        {form.kind === 'once' && (
          <label>
            {ui("运行时间", "Run at")}
            <input
              type="datetime-local"
              value={form.run_at}
              onChange={event => setForm({ ...form, run_at: event.target.value })}
              required
            />
          </label>
        )}
        {form.kind === 'interval' && (
          <label>
            {ui("间隔秒数", "Interval in seconds")}
            <input
              type="number"
              min="1"
              value={form.interval_seconds}
              onChange={event => setForm({ ...form, interval_seconds: event.target.value })}
              required
            />
          </label>
        )}
        {form.kind === 'cron' && (
          <label>
            {ui("Cron 表达式", "Cron expression")}
            <input
              value={form.cron_expr}
              onChange={event => setForm({ ...form, cron_expr: event.target.value })}
              required
            />
          </label>
        )}
        <label>
          {ui("执行时区", "IANA time zone")}
          <input value={form.timezone} onChange={event => setForm({ ...form, timezone: event.target.value })} required />
          <small>{ui("例如 Asia/Shanghai", "e.g. Asia/Shanghai")}</small>
        </label>
        {form.kind === 'once' && preview.data && <p role="status" className="field-note">
          {ui('将在', 'Scheduled for')} {form.run_at.replace('T', ' ')} ({form.timezone})
          {' · '}{new Date(preview.data.run_at).toISOString().slice(0, 16).replace('T', ' ')} UTC
        </p>}
        {form.kind === 'once' && preview.error && <p role="alert">{previewErrors[preview.error.message] || preview.error.message}</p>}
        <div className="modal-actions">
          <button type="button" onClick={close}>
            {ui("取消", "Cancel")}
          </button>
          <button className="primary" type="submit" disabled={mutation.isPending || (form.kind === 'once' && !preview.data)}>
            {mutation.isPending ? ui("创建中…", "Creating…") : ui("创建", "Create")}
          </button>
        </div>
        {mutation.error && <ErrorBox error={mutation.error} />}
      </form>
    </div>
  )
}

function TaskSpecifications() {
  const tasks = useQuery({
    queryKey: ['task-specs'],
    queryFn: () => rpc.call<{ tasks: any[] }>('task.list', { limit: 100 }).then(value => value.tasks),
  })
  const active = tasks.data?.filter(task => isTaskActive(task.status)) || []
  if (tasks.error) return <ErrorBox error={tasks.error}/>
  if (!active.length) return null
  return <details><summary>{ui('任务规格','Task specifications')} · {active.length}</summary>
    {active.map(task => <TaskSpecEditor key={task.id+':'+task.spec_revision} task={task} refresh={()=>tasks.refetch()}/>)}
  </details>
}

function TaskSpecEditor({ task, refresh }: { task: any; refresh(): unknown }) {
  const [goal, setGoal] = useState(task.goal || '')
  const [constraints, setConstraints] = useState((task.constraints || []).join('\n'))
  const [criteria, setCriteria] = useState((task.success_criteria || []).join('\n'))
  const revise = useMutation({
    mutationFn: () =>
      rpc.call('task.spec_revise', {
        task_id: task.id,
        goal,
        constraints: constraints
          .split('\n')
          .map((value: string) => value.trim())
          .filter(Boolean),
        success_criteria: criteria
          .split('\n')
          .map((value: string) => value.trim())
          .filter(Boolean),
      }),
    onSuccess: refresh,
  })

  return (
    <details className="knowledge-review">
      <summary>
        {task.title} · Spec v{task.spec_revision || 1}
      </summary>
      <small>
        {ui("已绑定 Run：", "Linked run:")}
        {Object.entries(task.spec_bindings || {})
          .map(([run, version]) => `${run.slice(0, 8)}(v${version})`)
          .join('、') || ui("无", "None")}
      </small>
      <small>{ui("修订后的约束从下一次 Run 开始生效；已有 Run 保持原绑定版本。", "Revisions apply to new runs only. Existing runs keep their specification.")}</small>
      <label>
        {ui("目标", "Goal")}
        <textarea value={goal} onChange={event => setGoal(event.target.value)} />
      </label>
      <label>
        {ui("约束（每行一条）", "Constraints (one per line)")}
        <textarea value={constraints} onChange={event => setConstraints(event.target.value)} />
      </label>
      <label>
        {ui("验收条件（每行一条）", "Acceptance criteria (one per line)")}
        <textarea value={criteria} onChange={event => setCriteria(event.target.value)} />
      </label>
      <button disabled={revise.isPending} onClick={() => revise.mutate()}>
        {ui("保存新 Spec 版本", "Save specification")}
      </button>
      {revise.error && <p className="form-error">{String(revise.error)}</p>}
    </details>
  )
}

