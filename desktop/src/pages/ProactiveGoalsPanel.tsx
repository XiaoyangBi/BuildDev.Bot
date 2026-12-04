import type { Attention } from '../../shared/attention'
/**
 * [INPUT]: 依赖 Host 的 proactive RPC、React Query 与记忆页 UI 原语
 * [OUTPUT]: 导出 ProactiveGoalsPanel，管理目标、复查时间、介入策略和决策依据
 * [POS]: 记忆页的主动目标工作区；用户提供带来源观测，Host 只按确定性规则提醒
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { ui } from '../appearance'
import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BellRing, Plus, ShieldCheck } from 'lucide-react'
import { Empty, ErrorBox, StatusBadge } from '../components/Primitives'
import { rpc } from '../rpc'
import type { ProactiveDecision, ProactiveGoal } from '../types'

interface ProactiveData {
  goals: ProactiveGoal[]
  decisions: ProactiveDecision[]
}

const operators = () => [
  ['gte', ui("达到或超过", "At least")],
  ['gt', ui("高于", "Above")],
  ['lte', ui("不超过", "At most")],
  ['lt', ui("低于", "Below")],
  ['eq', ui("等于", "Equals")],
] as const

const decisionLabels = (): Record<string, string> => ({
  gap_detected: ui("达到介入条件", "Intervention threshold reached"),
  grace_period: ui("等待指标恢复", "Giving the metric time to recover"),
  memory_changed: ui("依据的约定已变更", "Linked memory changed"),
  already_notified: ui("本轮已提醒", "Already alerted"),
  awaiting_source: ui("等待读取最新来源", "Waiting for a fresh reading"),
  superseded: ui("已有更新的观测", "Newer reading available"),
  target_met: ui("目标已满足", "Goal met"),
  stale_observation: ui("观测已过期", "Observation expired"),
  quiet_hours: ui("处于静默时段", "Quiet hours"),
  daily_limit: ui("达到每日上限", "Daily limit reached"),
  cooldown: ui("仍在冷却期", "Cooldown active"),
  invalid_notification_policy: ui("提醒策略无效", "Invalid notification policy"),
})

const interventions = () => ({
  notify: ui("发提醒", "Notify me"),
  suggest: ui("建议下一步", "Suggest a next step"),
  ask: ui("提交计划，等我确认", "Draft a plan for my approval"),
  create_task: ui("直接创建本地待办", "Create a local task"),
})

function goalRule(goal: ProactiveGoal): string {
  const operator = operators().find(([key]) => key === goal.rule.operator)?.[1] || goal.rule.operator
  return `${goal.observation_key} ${operator} ${goal.rule.target}${goal.rule.unit ? ` ${goal.rule.unit}` : ''}`
}

export function ProactiveGoalsPanel({target,openChat}:{target?:Attention;openChat(id:string):void}) {
  const client = useQueryClient()
  const query = useQuery({
    queryKey: ['proactive'],
    queryFn: () => rpc.call<ProactiveData>('proactive.list', {}),
    refetchInterval: 30000,
  })
  const lastTarget = useRef<Attention>()
  useEffect(() => {
    if (!target || !query.data || lastTarget.current === target) return
    const card = document.getElementById('metric-goal-' + target.id)
    if (card) {lastTarget.current = target; card.focus({preventScroll:true}); card.scrollIntoView({block:'center'})}
  },[target,query.dataUpdatedAt])
  const [open, setOpen] = useState(false)
  const create = useMutation({
    mutationFn: (form: GoalForm) => rpc.call('proactive.goal.create', {
      ...form,
      target: Number(form.target),
      cooldown_minutes: Number(form.cooldown_minutes),
      max_per_day: Number(form.max_per_day),
      grace_minutes: Number(form.grace_minutes),
    }),
    onSuccess: () => {
      setOpen(false)
      void client.invalidateQueries({ queryKey: ['proactive'] })
    },
  })

  return (
    <section className="proactive-panel">
      <div className="memory-import-heading">
        <div>
          <h2>{ui("目标提醒", "Goal alerts")}</h2>
          <p>{ui("设置值得跟进的变化，以及希望助手帮到哪一步。", "Choose which changes deserve attention and how to follow up.")}</p>
        </div>
        <button aria-label={ui("创建目标", "Create goal")} onClick={() => setOpen(value => !value)}>
          <Plus size={16} />
        </button>
      </div>
      <div className="proactive-safety">
        <ShieldCheck size={15} />
        {ui("静默时段、冷却时间和每日上限适用于每个目标。", "Every goal respects quiet hours, cooldowns and a daily limit.")}
      </div>
      {open && <GoalForm close={() => setOpen(false)} submit={form => create.mutate(form)} />}
      {create.error && <ErrorBox error={create.error} />}
      {query.error && <ErrorBox error={query.error} />}
      {!query.data?.goals.length && !query.isLoading ? (
        <Empty
          icon={BellRing}
          title={ui("还没有目标", "No goals yet")}
          hint={ui("创建一条可量化的目标，再录入带来源和有效期的观测。", "Set a metric goal and add a dated observation with its source.")}
          action={<button className="primary" onClick={() => setOpen(true)}>{ui("创建第一个目标", "Create your first goal")}</button>}
        />
      ) : (
        <div className="proactive-goal-list">
          {query.data?.goals.map(goal => (
            <GoalCard key={goal.id} goal={goal} openChat={openChat}/>
          ))}
        </div>
      )}
      {Boolean(query.data?.decisions.length) && (
        <div className="proactive-history">
          <h3>{ui("最近决策", "Recent decisions")}</h3>
          {query.data?.decisions.slice(0, 8).map(decision => (
            <article key={decision.id} className={`proactive-decision ${decision.action}`}>
              <span>{decision.outcome === 'wait' ? ui('稍后复查','Recheck later') : decision.action === 'notify' ? ui("提醒", "Alert") : ui("静默", "Silent")}</span>
              <div>
                <strong>{decision.goal_title} · {decisionLabels()[decision.reason] || decision.reason}</strong>
                <small>{decision.message} · {new Date(decision.created_at).toLocaleString()}</small>
                {decision.trigger && <details>
                  <summary>{ui('判断依据', 'Decision details')}</summary>
                  <small>{decision.trigger.kind === 'scheduled_recheck' ? ui('定时复查', 'Scheduled recheck') : ui('新观测', 'New reading')} · {decision.observation.source} · {new Date(decision.observation.observed_at).toLocaleString()}</small>
                  <small>{decision.detail} · {ui('有效至', 'Valid until')} {new Date(decision.observation.valid_until).toLocaleString()}</small>
                  {decision.policy && <small>{ui('静默时间', 'Quiet hours')} {decision.policy.quiet_hours.start}–{decision.policy.quiet_hours.end} ({decision.policy.timezone}) · {ui('冷却分钟', 'Cooldown, minutes')} {decision.policy.cooldown_minutes} · {ui('每日上限', 'Daily limit')} {decision.policy.max_per_day}</small>}
                  <small>{decision.memory ? `${ui('依据的记忆', 'Memory used')} · ${decision.memory.title} (v${decision.memory.revision}) · ${decision.memory.summary}` : ui('本次未使用记忆', 'No memory used for this decision')}</small>
                  {decision.next_check_at && <small>{ui('下次复查', 'Next check')} · {new Date(decision.next_check_at).toLocaleString()}</small>}
                  {decision.intervention && decision.intervention !== 'none' && <small>{interventions()[decision.intervention]}</small>}
                  {decision.task_id && decision.conversation_id && <button onClick={() => openChat(decision.conversation_id!)}>{ui('打开任务所在对话', 'Open task in chat')}</button>}
                </details>}
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}

interface GoalForm {
  title: string
  observation_key: string
  operator: ProactiveGoal['rule']['operator']
  target: string
  unit: string
  timezone: string
  quiet_hours_start: string
  quiet_hours_end: string
  cooldown_minutes: string
  max_per_day: string
  grace_minutes: string
  intervention: keyof ReturnType<typeof interventions>
  memory_id: string
  followup: string
}

function GoalForm({ close, submit }: { close(): void; submit(form: GoalForm): void }) {
  const memories = useQuery({
    queryKey: ['memory'],
    queryFn: () => rpc.call<{active: {id: string; title: string; review?: object; scope_key?: string}[]}>('memory.list', {}),
  })
  const eligible = memories.data?.active.filter(item => item.review && !item.scope_key) ?? []
  const [form, setForm] = useState<GoalForm>({
    title: '',
    observation_key: '',
    operator: 'gte',
    target: '',
    unit: '',
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Shanghai',
    quiet_hours_start: '22:00',
    quiet_hours_end: '08:00',
    cooldown_minutes: '1440',
    max_per_day: '1',
    grace_minutes: '0',
    intervention: 'notify',
    memory_id: '',
    followup: '',
  })
  const update = (key: keyof GoalForm, value: string) => setForm(current => ({ ...current, [key]: value }))
  return (
    <form
      className="proactive-goal-form"
      onSubmit={event => {
        event.preventDefault()
        submit(form)
      }}
    >
      <label>{ui("目标名称", "Goal name")}<input value={form.title} onChange={event => update('title', event.target.value)} required maxLength={120} /></label>
      <div className="proactive-form-row">
        <label>{ui("观测键", "Metric key")}<input value={form.observation_key} onChange={event => update('observation_key', event.target.value)} required placeholder={ui("例如 weekly_progress", "e.g. weekly_progress")} /></label>
        <label>{ui("目标条件", "Condition")}
          <select value={form.operator} onChange={event => update('operator', event.target.value)}>
            {operators().map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
      </div>
      <div className="proactive-form-row">
        <label>{ui("目标值", "Target")}<input type="number" step="any" value={form.target} onChange={event => update('target', event.target.value)} required /></label>
        <label>{ui("单位", "Unit")}<input value={form.unit} onChange={event => update('unit', event.target.value)} placeholder={ui("可选", "Optional")} maxLength={24} /></label>
      </div>
      <div className="proactive-form-row">
        <label>{ui("静默开始", "Quiet from")}<input type="time" value={form.quiet_hours_start} onChange={event => update('quiet_hours_start', event.target.value)} required /></label>
        <label>{ui("静默结束", "Quiet until")}<input type="time" value={form.quiet_hours_end} onChange={event => update('quiet_hours_end', event.target.value)} required /></label>
      </div>
      <label>{ui("IANA 时区", "IANA time zone")}<input value={form.timezone} onChange={event => update('timezone', event.target.value)} required /></label>
      <div className="proactive-form-row">
        <label>{ui("提醒冷却（分钟）", "Cooldown (minutes)")}<input type="number" min="15" max="10080" value={form.cooldown_minutes} onChange={event => update('cooldown_minutes', event.target.value)} required /></label>
        <label>{ui("每日提醒上限", "Daily limit")}<input type="number" min="1" max="5" value={form.max_per_day} onChange={event => update('max_per_day', event.target.value)} required /></label>
      </div>
      <div className="proactive-form-row">
        <label>{ui('介入前等待（分钟）', 'Wait before acting (minutes)')}<input type="number" min="0" max="10080" required value={form.grace_minutes} onChange={e => update('grace_minutes', e.target.value)} /></label>
        <label>{ui('触发后', 'When triggered')}<select value={form.intervention} onChange={e => update('intervention', e.target.value)}>
          {Object.entries(interventions()).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
      </div>
      {form.intervention !== 'notify' && <label>{ui('跟进事项', 'Follow-up')}<input required maxLength={400} value={form.followup} onChange={e => update('followup', e.target.value)} /></label>}
      {eligible.length > 0 && <label>{ui('依据的全局约定', 'Linked global memory')}<select value={form.memory_id} onChange={e => update('memory_id', e.target.value)}>
        <option value="">{ui('不关联记忆', 'No linked memory')}</option>
        {eligible.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
      </select></label>}
      <div className="card-actions">
        <button type="button" onClick={close}>{ui("返回", "Back")}</button>
        <button className="primary" type="submit">{ui("保存目标", "Save goal")}</button>
      </div>
    </form>
  )
}

function GoalCard({ goal,openChat }: { goal: ProactiveGoal;openChat(id:string):void }) {
  const discuss=useMutation({mutationFn:()=>rpc.call<{chat:string}>('watch.chat',{goal_id:goal.id}),onSuccess:r=>openChat(r.chat)})
  const stop=useMutation({mutationFn:()=>rpc.call('proactive.goal.stop',{goal_id:goal.id}),onSuccess:()=>client.invalidateQueries({queryKey:['proactive']})})
  const client = useQueryClient()
  const [value, setValue] = useState('')
  const [source, setSource] = useState('用户手动录入')
  const [validity, setValidity] = useState('60')
  const observation = useMutation({
    mutationFn: () => rpc.call('proactive.observation.record', {
      goal_id: goal.id,
      value: Number(value),
      source,
      valid_for_minutes: Number(validity),
    }),
    onSuccess: () => {
      setValue('')
      void client.invalidateQueries({ queryKey: ['proactive'] })
    },
  })
  const status = useMutation({
    mutationFn: () => rpc.call(`proactive.goal.${goal.status === 'active' ? 'pause' : 'resume'}`, { goal_id: goal.id }),
    onSuccess: () => client.invalidateQueries({ queryKey: ['proactive'] }),
  })

  return (
    <article className="proactive-goal-card" id={'metric-goal-'+goal.id} tabIndex={-1}>
      <header>
        <div>
          <h3>{goal.title}</h3>
          <p>{goal.watch?([goal.watch.field,({below:'低于',above:'高于',contains:'包含',changed:'内容变化'} as Record<string,string>)[goal.watch.condition],goal.watch.target].filter(Boolean).join(' ')):goalRule(goal)}</p>
          {goal.watch && <small>{goal.watch.url} · {ui('每 5 分钟检查','Checks every 5 min')}</small>}
          {goal.poll_error && <p role="status">{ui('上次读取失败','Last check failed')} · {goal.poll_error}</p>}
        </div>
        <StatusBadge value={goal.status} />
      </header>
      <div className="proactive-policy">
        <span>{ui("静默", "Silent")} {goal.quiet_hours.start}–{goal.quiet_hours.end} · {goal.timezone}</span>
        <span>{ui("冷却", "Cooldown")} {goal.cooldown_minutes} {ui("分钟 · 每日最多", "minutes · daily limit")} {goal.max_per_day} {ui("次", "times")}</span>
      </div>
      {goal.status === 'active' && goal.pending_check && <p>{ui('下次复查', 'Next check')} · {new Date(goal.pending_check.due_at).toLocaleString()}</p>}
      {goal.latest_observation && (
        <div className="proactive-observation">
          <strong>{ui("最近观测：", "Latest observation:")}{goal.latest_observation.value}{goal.rule.unit ? ` ${goal.rule.unit}` : ''}</strong>
          <small>{ui("来源", "Source")} {goal.latest_observation.source} {ui("· 有效至", "· valid until")} {new Date(goal.latest_observation.valid_until).toLocaleString()}</small>
          {goal.latest_decision && <small>{ui("决策：", "Decision:")}{decisionLabels()[goal.latest_decision.reason] || goal.latest_decision.reason}</small>}
        </div>
      )}
      {!goal.watch && goal.status === 'active' && (
        <form
          className="proactive-observation-form"
          onSubmit={event => {
            event.preventDefault()
            observation.mutate()
          }}
        >
          <label>{ui("当前值", "Current value")}<input type="number" step="any" value={value} onChange={event => setValue(event.target.value)} required /></label>
          <label>{ui("来源", "Source")}<input value={source} onChange={event => setSource(event.target.value)} required maxLength={200} /></label>
          <label>{ui("有效分钟", "Valid for (minutes)")}<input type="number" min="1" max="10080" value={validity} onChange={event => setValidity(event.target.value)} required /></label>
          <button className="primary" type="submit" disabled={observation.isPending}>
            {observation.isPending ? ui("评估中…", "Evaluating…") : ui("记录并评估", "Record and evaluate")}
          </button>
        </form>
      )}
      {(observation.error || status.error) && <ErrorBox error={observation.error || status.error} />}
      <div className="card-actions">
        <button onClick={()=>discuss.mutate()} disabled={discuss.isPending}>{ui('在 Side chat 跟进','Discuss in a side chat')}</button>
        {goal.status!=='stopped' && <button disabled={stop.isPending} onClick={()=>stop.mutate()}>{ui('停止监控','Stop monitoring')}</button>}
        {discuss.error && <ErrorBox error={discuss.error}/>}
        {stop.error && <ErrorBox error={stop.error}/>}
        <button type="button" onClick={() => status.mutate()} disabled={status.isPending || goal.status==='stopped'}>
          {goal.status==='stopped'?ui('已停止','Stopped'):goal.status === 'active' ? ui("暂停目标", "Pause goal") : ui("恢复目标", "Resume goal")}
        </button>
      </div>
    </article>
  )
}
