/**
 * [INPUT]: 依赖 @tanstack/react-query、./rpc、./ConfirmDialog、./pages/SkillCandidates 与 ./components/Primitives
 * [OUTPUT]: 导出设置页，支持运行预算、模型、MCP、已安装 Skills 和候选 Skills
 * [POS]: desktop/src 的系统设置页面；由 App.tsx 路由挂载
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { useEffect, useMemo, useRef, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { AlertTriangle, Plus, RefreshCw, RotateCcw, Trash2 } from 'lucide-react'
import { useConfirmAction } from './ConfirmDialog'
import { SkillCandidates, SkillVersions } from './pages/SkillCandidates'
import { Page, StatusBadge } from './components/Primitives'
import { rpc } from './rpc'
import { setAppearance, useAppearance, ui, type Theme, type Language } from './appearance'

function RunBudgetSettings() {
  const query = useQuery({ queryKey: ['run-budget'], queryFn: () => rpc.call<{hard_tokens: number}>('run_budget.get') })
  const [draft, setDraft] = useState<string | null>(null)
  const limit = Number(draft)
  const save = useMutation({
    mutationFn: () => rpc.call('run_budget.update', { hard_tokens: limit }),
    onSuccess: async () => { await query.refetch(); setDraft(null) },
  })
  return <div className="role-settings">
    <h3>{ui("单次运行预算", "Run budget")}</h3>
    <form className="form-grid" onSubmit={e => { e.preventDefault(); save.mutate() }}>
      <label>{ui("累计 Token 上限", "Total token limit")}
        <input type="number" min="10" max={Number.MAX_SAFE_INTEGER} step="1" required
          value={draft ?? query.data?.hard_tokens ?? ''} disabled={!query.data || save.isPending}
          onChange={e => { save.reset(); setDraft(e.target.value) }} />
      </label>
      <p className="field-note">{ui("主模型各轮输入与输出合计，不是上下文窗口。调高上限可能增加费用；保存后从下一次运行生效。", "Counts main-model input and output across steps, not context size. Higher limits can increase cost. Applies to new runs.")}</p>
      <div className="inline-actions"><button disabled={!Number.isSafeInteger(limit) || limit < 10 || save.isPending || limit === query.data?.hard_tokens}>{ui("保存预算", "Save budget")}</button>
        {save.isSuccess && <small role="status">{ui("已保存", "Saved")}</small>}</div>
      {(query.error || save.error) && <p className="form-error">{String(query.error || save.error)}</p>}
    </form>
  </div>
}

type SettingsSection = 'general' | 'mcp' | 'skills'

function PreferencesView() {
  const readSection = ():SettingsSection => {
    const initial = window.location.hash.split('/')[1]
    return initial === 'mcp' || initial === 'skills' ? initial : 'general'
  }
  const [section, setSection] = useState<SettingsSection>(readSection)
  useEffect(() => {
    const update = () => setSection(readSection())
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  const appearance = useAppearance()
  const info = useQuery({ queryKey: ['system'], queryFn: () => rpc.call<any>('system.info') })
  const settings = useQuery({ queryKey: ['model-settings'], queryFn: () => rpc.call<any>('model_settings.get') })
  const extensions = useQuery({ queryKey: ['extensions'], queryFn: () => rpc.call<any>('extension.list') })
  const [chosenProvider, setProvider] = useState<string | null>(null)
  const provider = chosenProvider ?? settings.data?.default_provider ?? 'openai'
  const keyInput = useRef<HTMLInputElement>(null)
  const current = useMemo(
    () => settings.data?.providers?.find((p: any) => p.provider === provider),
    [settings.data, provider],
  )
  useEffect(() => {
    const focusModel = () => {
      if (window.location.hash !== '#settings/general/models' || !keyInput.current) return
      keyInput.current.closest('section')?.scrollIntoView({block:'start'})
      keyInput.current.focus({preventScroll:false})
    }
    focusModel()
    window.addEventListener('hashchange', focusModel)
    return () => window.removeEventListener('hashchange', focusModel)
  }, [section, !!current])
  const [draft, setDraft] = useState<any>({})
  const [roles, setRoles] = useState<any>({})

  useEffect(() => {
    if (current) setDraft({ ...current, api_key: '' })
  }, [current])

  useEffect(() => {
    if (settings.data) {
      setRoles({
        reflection: settings.data.reflection,
        maintenance: settings.data.maintenance,
        summary: settings.data.summary,
        skill_learning: settings.data.skill_learning,
      })
    }
  }, [settings.data])

  const input = () => ({
    provider,
    model: draft.model,
    base_url: draft.base_url || null,
    api_style: draft.api_style,
    api_key: draft.api_key || undefined,
  })

  const save = useMutation({
    mutationFn: () =>
      rpc.call('model_settings.update', {
        default_provider: provider,
        providers: settings.data.providers.map((p: any) =>
          p.provider === provider
            ? input()
            : { provider: p.provider, model: p.model, base_url: p.base_url, api_style: p.api_style },
        ),
        reflection: roles.reflection,
        maintenance: roles.maintenance,
        summary: roles.summary,
        skill_learning: roles.skill_learning,
      }),
    onSuccess: () => settings.refetch(),
  })
  const test = useMutation({ mutationFn: () => rpc.call<any>('model_settings.test', input()) })
  const restart = useMutation({
    mutationFn: () => rpc.call('system.restart', {}),
    onSuccess: () => {
      settings.refetch()
      extensions.refetch()
    },
  })

  return (
    <Page title={ui("设置", "Settings")} subtitle={ui("管理外观、模型服务、MCP 和 Skills。", "Customize your workspace, models and integrations.")}>
      <nav className="memory-index" aria-label={ui('设置分类','Settings sections')}>
        {([['general',ui('常规','General')], ['mcp',ui('MCP 服务','MCP servers')], ['skills','Skills']] as const).map(([key,label]) =>
          <button key={key} aria-pressed={section===key} onClick={() => {setSection(key); window.history.replaceState(null,'', '#settings/'+key)}}>{label}</button>)}
      </nav>
      <div className="settings-grid">
        {section==='general' && <>
        <section className="settings-section span-2">
          <h2>{ui('外观与语言', 'Appearance and language')}</h2>
          <div className="form-grid">
            <label>{ui('主题', 'Theme')}<select value={appearance.theme} onChange={e => setAppearance(e.target.value as Theme)}>
              <option value="system">{ui('跟随系统', 'System')}</option>
              <option value="light">{ui('浅色', 'Light')}</option><option value="dark">{ui('深色', 'Dark')}</option>
            </select></label>
            <label>{ui('界面语言', 'Interface language')}<select value={appearance.language} onChange={e => setAppearance(e.target.value as Language)}>
              <option value="zh">简体中文</option><option value="en">English</option>
            </select></label>
          </div>
        </section>
        <section className="settings-section">
          <h2>{ui("模型服务", "Model providers")}</h2>
          <div className="provider-tabs segmented-bar">
            {settings.data?.providers.map((p: any) => (
              <button
                className={provider === p.provider ? 'active' : ''}
                key={p.provider}
                onClick={() => setProvider(p.provider)}
              >
                {p.label}
              </button>
            ))}
          </div>
          {current && (
            <div className="form-grid">
              <label>
                {ui("模型", "Model")}
                <input value={draft.model || ''} onChange={e => setDraft({ ...draft, model: e.target.value })} />
              </label>
              <label>
                Base URL
                <input value={draft.base_url || ''} onChange={e => setDraft({ ...draft, base_url: e.target.value })} />
              </label>
              <label>
                {ui("API 风格", "API style")}
                <select
                  value={draft.api_style || 'chat_completions'}
                  onChange={e => setDraft({ ...draft, api_style: e.target.value })}
                >
                  <option value="chat_completions">Chat Completions</option>
                  <option value="responses">Responses</option>
                  <option value="anthropic_messages">Anthropic Messages</option>
                </select>
              </label>
              <label>
                API Key
                <input
                  ref={keyInput}
                  type="password"
                  value={draft.api_key || ''}
                  placeholder={current.configured ? ui("已配置（留空保持）", "Configured (leave blank to keep)") : ui("请输入 API Key", "Enter API key")}
                  onChange={e => setDraft({ ...draft, api_key: e.target.value })}
                />
              </label>
              <p className="field-note">
                {ui("密钥来源：", "Key source:")}
                {current.key_source === 'dpapi'
                  ? 'Windows DPAPI'
                  : current.key_source === 'keychain'
                    ? 'macOS Keychain'
                    : current.key_source === 'environment'
                      ? ui("环境变量", "Environment")
                      : ui("未配置", "Not configured")}
              </p>
              <div className="inline-actions">
                <button onClick={() => test.mutate()}>
                  {test.isPending ? <RefreshCw size={14} /> : null}
                  {ui("测试连接", "Test connection")}
                </button>
                <button className="primary" onClick={() => save.mutate()}>
                  {ui("保存并设为默认", "Save as default")}
                </button>
              </div>
              {test.data && (
                <div className="test-result-row">
                  <StatusBadge value={test.data.success ? 'available' : 'failed'} />
                  {test.data.error && <p className="form-error">{test.data.error}</p>}
                </div>
              )}
              {save.error && <p className="form-error">{String(save.error)}</p>}
            </div>
          )}

          <div className="role-settings">
            <h3>{ui("后台模型角色", "Background models")}</h3>
            {(['reflection', 'maintenance', 'summary', 'skill_learning'] as const).map(role => {
              const value = roles[role] || {}
              return (
                <div className="role-row" key={role}>
                  <span>
                    <strong>
                      {{ reflection: ui("运行后反思", "Post-run reflection"), maintenance: ui("记忆维护", "Memory maintenance"), summary: ui("上下文摘要", "Context summary"), skill_learning: ui("技能学习", "Skill learning") }[role]}
                    </strong>
                    <small className="mono">
                      {ui("实际使用：", "Active model:")}{settings.data?.active_roles?.[role]?.provider || '—'} /{' '}
                      {settings.data?.active_roles?.[role]?.model || '—'}
                    </small>
                  </span>
                  <label>
                    <input
                      type="checkbox"
                      checked={value.enabled ?? true}
                      onChange={e => setRoles({ ...roles, [role]: { ...value, enabled: e.target.checked } })}
                    />
                    {ui("启用", "Enable")}
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      checked={value.inherit_main ?? true}
                      onChange={e => setRoles({ ...roles, [role]: { ...value, inherit_main: e.target.checked } })}
                    />
                    {ui("继承主模型", "Use main model")}
                  </label>
                  {value.inherit_main === false && (
                    <div className="role-override">
                      <select
                        aria-label={`${role} Provider`}
                        value={value.provider || provider}
                        onChange={e => setRoles({ ...roles, [role]: { ...value, provider: e.target.value } })}
                      >
                        {settings.data?.providers.map((item: any) => (
                          <option key={item.provider} value={item.provider}>
                            {item.label}
                          </option>
                        ))}
                      </select>
                      <input
                        aria-label={`${role}${ui(" 模型", " model")}`}
                        placeholder={ui("模型名", "Model name")}
                        value={value.model || ''}
                        onChange={e => setRoles({ ...roles, [role]: { ...value, model: e.target.value } })}
                      />
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </section>

        <section className="settings-section">
          <div className="section-heading">
            <h2>{ui("Host 运行态", "Host runtime")}</h2>
            {settings.data?.restart_required && <StatusBadge value="restart_required" />}
          </div>
          <dl>
            <dt>{ui("版本", "Version")}</dt>
            <dd className="mono">{info.data?.version || '—'}</dd>
            <dt>{ui("数据库", "Database")}</dt>
            <dd className="mono">{info.data?.database || '—'}</dd>
            <dt>{ui("工作区", "Workspace")}</dt>
            <dd className="mono">{info.data?.workspace || '—'}</dd>
            <dt>{ui("RPC 方法", "RPC methods")}</dt>
            <dd className="tabular">{info.data?.rpc_methods?.length || 0}</dd>
            <dt>{ui("工作区沙箱", "Workspace sandbox")}</dt>
            <dd>
              {info.data?.execution_capabilities?.workspace_sandbox === 'unavailable'
                ? <>{ui("启动本机 Podman 或 Docker，并准备运行镜像。", "Start local Podman or Docker and pull the runtime image.")} <code>{info.data.execution_capabilities.sandbox_image}</code></>
                : info.data?.execution_capabilities?.workspace_sandbox || ui("未知", "Unknown")}
            </dd>
          </dl>
          {info.data?.legacy_permission_rules_needing_review > 0 && (
            <p className="field-note">
              {ui("有", "There are")} {info.data.legacy_permission_rules_needing_review} {ui("条旧授权规则已停用；再次执行相应操作时需要重新审批。", "disabled legacy permission rules. Their actions require approval again.")}
            </p>
          )}
          {settings.data?.restart_required && (
            <div className="restart-panel">
              <p>{ui("扩展配置已改变，需要重启 Host 内部服务才能生效。", "Restart host services to apply extension changes.")}</p>
              <button disabled={!settings.data?.can_restart || restart.isPending} onClick={() => restart.mutate()}>
                <RotateCcw size={14} />
                {restart.isPending ? ui("重启中…", "Restarting…") : ui("安全重启服务", "Restart services")}
              </button>
              {!settings.data?.can_restart && <small>{ui("有运行中的任务，完成或中断后才能重启。", "Finish or interrupt active runs before restarting.")}</small>}
            </div>
          )}
          {restart.error && <p className="form-error">{String(restart.error)}</p>}
          {info.data?.platform && info.data.platform !== 'darwin' && <details>
            <summary>{ui('电脑控制', 'Computer control')}</summary>
            <p>{ui('电脑控制需要运行在 macOS 上的 Host。', 'Desktop control requires a host running macOS.')}</p>
            <small>{ui('当前平台', 'Host platform')} · {info.data.platform}</small>
          </details>}
          <RunBudgetSettings />
        </section>

        </>}
        {(section==='skills' || section==='mcp') && <section className="settings-section span-2">
          {extensions.isPending ? <p role="status">{ui('正在读取扩展…','Loading extensions…')}</p> : extensions.error ? <p role="alert">{String(extensions.error)}</p> :
            <ExtensionManager key={section} section={section} sandboxUnavailable={info.data?.execution_capabilities?.mcp_workspace === false} data={extensions.data} refresh={() => Promise.all([extensions.refetch(),settings.refetch()])}/>}
          {section==='mcp' && settings.data?.restart_required && <div className="restart-panel">
            <button disabled={!settings.data.can_restart || restart.isPending} onClick={()=>restart.mutate()}><RotateCcw size={14}/>{ui('应用配置并重启服务','Apply changes and restart services')}</button>
            {!settings.data.can_restart && <small>{ui('当前任务结束后可重启。','Available once active runs finish.')}</small>}
          </div>}
          {section==='mcp' && restart.error && <p role="alert">{String(restart.error)}</p>}
        </section>}


      </div>
    </Page>
  )
}

function ExtensionManager({ section, data, refresh, sandboxUnavailable }: { section:'skills'|'mcp'; data: any; refresh(): unknown; sandboxUnavailable:boolean }) {
  const candidates = data?.skill_candidates || []
  const servers = data.mcp.servers as Array<any>
  const connectedCount = servers.filter(server => server.state === 'running').length
  const allSkills = data?.skills || []
  const installed = allSkills.filter((s:any) => s.scope !== 'builtin')
  const builtins = allSkills.filter((s:any) => s.scope === 'builtin')
  const [skillQuery, setSkillQuery] = useState('')
  const matchingBuiltins = builtins.filter((s:any) =>
    [s.name, s.description, s.description_en].join(' ').toLowerCase().includes(skillQuery.trim().toLowerCase()))
  const candidateCount = candidates.filter((item:any)=>['ready','observing','approved'].includes(item.status)).length
  const readSkillView = () => {
    const suffix = window.location.hash.split('/')[2]
    return suffix === 'installed' || suffix === 'candidates' || suffix === 'builtin' ? suffix : null
  }
  const defaultSkillView = installed.length ? 'installed' : candidateCount ? 'candidates' : builtins.length ? 'builtin' : 'installed'
  const [skillView, chooseSkillView] = useState<'installed'|'candidates'|'builtin'>(()=>readSkillView() ?? defaultSkillView)
  useEffect(() => {
    const sync = () => chooseSkillView(readSkillView() ?? defaultSkillView)
    window.addEventListener('hashchange',sync)
    return () => window.removeEventListener('hashchange',sync)
  }, [defaultSkillView])
  const confirmAction = useConfirmAction()
  const [skill, setSkill] = useState({ name: '', description: '', instructions: '', scope: 'project' })
  const [mcp, setMcp] = useState({
    name: '', transport:'stdio', url:'', description:'', timeout:'120',
    command: '',
    args: '',
    cwd: '',
    env: '',
    permission: 'human_approval',
    filesystem: 'workspace',
    network: 'denied',
    readable_roots: '',
    writable_roots: '',
    allowed_domains: '',
  })
  const [source, setSource] = useState('')
  const [importPlan, setImportPlan] = useState<any>(null)

  const install = useMutation({
    mutationFn: () => rpc.call('skill.install', skill),
    onSuccess: () => {
      setSkill({ ...skill, name: '', description: '', instructions: '' })
      refresh()
    },
  })
  const toggle = useMutation({
    mutationFn: ({ item, enabled }: any) =>
      rpc.call('skill.set_enabled', { name: item.name, scope: item.scope, enabled }),
    onSuccess: refresh,
  })
  const deleteSkill = useMutation({
    mutationFn: (item: any) =>
      rpc.call('skill.delete', { name: item.name, scope: item.scope, enabled: item.enabled }),
    onSuccess: refresh,
  })

  const env = Object.fromEntries(
    mcp.env
      .split(/\r?\n/)
      .filter(line => line.indexOf('=') > 0)
      .map(line => [line.slice(0,line.indexOf('=')).trim(), line.slice(line.indexOf('=')+1)]),
  )
  const roots = (value: string) =>
    value
      .split(/\r?\n|,/)
      .map(item => item.trim())
      .filter(Boolean)
  const remoteMcp = mcp.transport === 'streamable-http'
  const mcpCommon = {name:mcp.name.trim(),description:mcp.description.trim(),transport:mcp.transport,
    permission:mcp.permission,call_timeout_seconds:Number(mcp.timeout)}
  const mcpPayload = remoteMcp ? {...mcpCommon,url:mcp.url.trim()} : {
    ...mcpCommon,
    command: mcp.command,
    args: mcp.args.split(/\s+/).filter(Boolean),
    cwd: mcp.cwd || null,
    env,
    enabled: true,
    permission: mcp.permission,
    sandbox: {
      filesystem: mcp.filesystem,
      network: mcp.network,
      readable_roots: roots(mcp.readable_roots),
      writable_roots: roots(mcp.writable_roots),
      allowed_domains: roots(mcp.allowed_domains),
    },
  }

  const addMcp = useMutation({
    mutationFn: () => rpc.call('mcp.add', mcpPayload),
    onSuccess: () => {
      setMcp({ ...mcp, name:'', url:'', description:'', command:'', args:'', cwd:'', env:'' })
      refresh()
    },
  })
  const reconnectMcp = useMutation({mutationFn:(name:string)=>rpc.call('mcp.reconnect',{name}),onSuccess:refresh})
  const toggleMcp = useMutation({
    mutationFn: ({ name, enabled }: { name: string; enabled: boolean }) =>
      rpc.call('mcp.set_enabled', { name, enabled }),
    onSuccess: refresh,
  })
  const deleteMcp = useMutation({
    mutationFn: (name: string) => rpc.call('mcp.delete', { name }),
    onSuccess: refresh,
  })
  const previewExtension = useMutation({
    mutationFn: () =>
      rpc.call<any>('extension.import.preview', {
        input: source,
        skill_scope: 'project',
        mcp_permission: 'human_approval',
      }),
    onSuccess: result => setImportPlan(result.plan),
  })
  const importExtension = useMutation({
    mutationFn: () =>
      rpc.call('extension.import.apply', {
        input: source,
        skill_scope: 'project',
        mcp_permission: 'human_approval',
        fingerprint: importPlan.fingerprint,
        confirmed: true,
      }),
    onSuccess: () => {
      setSource('')
      setImportPlan(null)
      refresh()
    },
  })

  return (
    <>
      <h2>{section==='skills' ? 'Skills' : ui('MCP 服务','MCP servers')}</h2>
      {section==='mcp' && <section aria-label={ui('MCP 连接状态','MCP connection status')}>
        <strong role="status">{ui(`已连接 ${connectedCount} 个 · 已配置 ${servers.length} 个`, `${connectedCount} connected · ${servers.length} configured`)}</strong>
        {servers.length === 0 && <p className="field-note">{ui('还没有配置 MCP 服务。在对话中提供服务地址，或在下方添加。','No MCP services configured yet. Give the chat a server URL or add one below.')}</p>}
          {servers.map((s: any) => (
            <div className="extension-row" key={s.name}>
              <div>
                <strong>{s.name}</strong>
                {s.description && <small>{s.description}</small>}
                <small className="mono">{s.transport==='streamable-http' ? s.url+' · Streamable HTTP' : [s.command,...(s.args||[])].join(' ')+' · '+s.sandbox_backend}</small>
                <small>{ui('调用超时','Call timeout')} · {s.call_timeout_seconds || 60} s</small>
                {s.error && <small className="form-error">{s.error}</small>}
                <small className="tabular">
                  {s.tool_names?.length || 0} {ui("个工具 · 重启", "tools · restarts")} {s.restart_count || 0} {ui("次", "times")}
                </small>
                {s.tool_names?.length>0 && <details><summary>{ui('查看工具','View tools')}</summary><ul>{s.tool_names.map((name:string)=><li key={name}>{name}</li>)}</ul></details>}
              </div>
              <div className="row-actions">
                <StatusBadge value={s.state} />
                {['failed','disconnected'].includes(s.state) && s.enabled && <button disabled={reconnectMcp.isPending} onClick={()=>reconnectMcp.mutate(s.name)}>{ui('重新连接','Reconnect')}</button>}
                <button onClick={() => toggleMcp.mutate({ name: s.name, enabled: !s.enabled })}>
                  {s.enabled ? ui("停用", "Disable") : ui("启用", "Enable")}
                </button>
                <button
                  className="danger"
                  aria-label={`${ui("删除 MCP ", "Remove MCP ")}${s.name}`}
                  onClick={() => {
                    void confirmAction({
                      title: `${ui("删除 MCP Server “", "Remove MCP server “")}${s.name}${ui("”？", "”?")}`,
                      message: ui("服务器配置将被删除，之后的运行无法调用它提供的工具。", "Deleting this server removes its tools from future runs."),
                      confirmLabel: ui("删除 Server", "Remove server"),
                      destructive: true,
                    }).then(yes => {
                      if (yes) deleteMcp.mutate(s.name)
                    })
                  }}
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </div>
          ))}
      </section>}
      {section==='skills' && <nav className="memory-tabs segmented-bar" aria-label={ui('Skill 列表','Skill lists')}>
        {([['builtin',ui('内置 Skills','Built-in skills'),builtins.length],['installed',ui('已安装','Installed'),installed.length],['candidates',ui('候选 Skills','Candidate skills'),candidateCount]] as const).map(([key,label,count])=>
          <button key={key} aria-pressed={skillView===key} className={skillView===key?'active':''} onClick={()=>{
            chooseSkillView(key);window.history.replaceState(null,'','#settings/skills/'+key)
          }}>{label} <b className="tab-count tabular">{count}</b></button>)}
      </nav>}
      {section==='skills' && skillView==='candidates' ? <SkillCandidates items={candidates} refresh={refresh}/> :
       section==='skills' && skillView==='builtin' ? <section>
        <input type="search" value={skillQuery} onChange={e=>setSkillQuery(e.target.value)}
          aria-label={ui('搜索内置 Skills','Search built-in skills')} placeholder={ui('搜索名称或用途','Search by name or purpose')}/>
        {matchingBuiltins.map((s:any)=><div className="extension-row" key={s.name}>
          <div><strong>{s.name}</strong><small>{ui(s.description, s.description_en || s.description)}</small></div>
          <button aria-label={`${s.enabled ? ui('停用','Disable') : ui('启用','Enable')} ${s.name}`}
            disabled={toggle.isPending} onClick={()=>toggle.mutate({item:s,enabled:!s.enabled})}>
            {s.enabled ? ui('停用','Disable') : ui('启用','Enable')}</button>
        </div>)}
        {!matchingBuiltins.length && <p>{ui('没有匹配的内置 Skill。','No matching built-in skills.')}</p>}
        {toggle.error && <p role="alert" className="form-error">{String(toggle.error)}</p>}
      </section> : <>
      <div className="import-row">
        <input
          value={source}
          onChange={e => {
            setSource(e.target.value)
            setImportPlan(null)
          }}
          aria-label={section==='mcp' ? ui('MCP 配置 JSON','MCP configuration JSON') : ui('Skill 来源','Skill source')}
          placeholder={section==='mcp' ? ui('粘贴 mcpServers JSON','Paste mcpServers JSON') : ui('本地 Skill 路径或 GitHub 仓库','Local Skill path or GitHub repository')}
        />
        <button disabled={!source || previewExtension.isPending} onClick={() => previewExtension.mutate()}>
          <Plus size={14} />
          {ui("预览导入", "Preview import")}
        </button>
      </div>

      {importPlan && (
        <div className="import-plan">
          <strong>{ui("将执行", "Apply")} {importPlan.actions?.length || 0} {ui("项变更", "changes")}</strong>
          <ul>
            {importPlan.actions?.map((action: string) => (
              <li key={action}>{action}</li>
            ))}
          </ul>
          {importPlan.items?.filter((item:any)=>item.summary).map((item:any) => <p key={item.name}><strong>{item.name}</strong> · {item.summary}</p>)}
          {importPlan.warnings?.map((warning: string) => (
            <p key={warning}>{warning}</p>
          ))}
          <div className="row-actions">
            <button onClick={() => setImportPlan(null)}>{ui("取消", "Cancel")}</button>
            <button className="primary" disabled={importExtension.isPending} onClick={() => importExtension.mutate()}>
              {ui("确认并导入", "Confirm import")}
            </button>
          </div>
        </div>
      )}

      {(previewExtension.error || importExtension.error) && (
        <p className="form-error">{String(previewExtension.error || importExtension.error)}</p>
      )}

      {section==='skills' && data?.skill_diagnostics?.length > 0 && (
        <div className="diagnostic-list">
          <AlertTriangle size={17} />
          <div>
            <strong>{ui("Skill 诊断", "Skill diagnostics")}</strong>
            {data.skill_diagnostics.map((item: any) => (
              <p key={`${item.scope}:${item.name}`}>
                {item.name}：{item.error}
              </p>
            ))}
          </div>
        </div>
      )}

      <div>
        {section==='skills' && <div>
          {!installed.length && <p>{ui('还没有安装 Skill。可以预览导入 SKILL.md，也可以在下方新建。','No skills installed yet. Import a SKILL.md or create a skill below.')}</p>}
          {installed.map((s: any) => (
            <div className="extension-row" key={`${s.scope}:${s.name}`}>
              <div>
                <strong>{s.name}</strong>
                <small>{s.description}</small>
                <small>{s.scope==='user' ? ui('用户级','User') : ui('项目级','Project')} · {s.enabled ? ui('已启用','Enabled') : ui('已停用','Disabled')}</small>
                <SkillVersions skill={s} refresh={refresh}/>
              </div>
              <div className="row-actions">
                <button onClick={() => toggle.mutate({ item: s, enabled: !s.enabled })}>
                  {s.enabled ? ui("停用", "Disable") : ui("启用", "Enable")}
                </button>
                <button
                  className="danger"
                  aria-label={`${ui("删除 Skill ", "Remove skill ")}${s.name}`}
                  onClick={() => {
                    void confirmAction({
                      title: `${ui("删除 Skill “", "Remove skill “")}${s.name}${ui("”？", "”?")}`,
                      message: ui("这项 Skill 将从当前作用域移除，后续运行无法使用。", "Remove this skill from this scope and future runs."),
                      confirmLabel: ui("删除 Skill", "Remove skill"),
                      destructive: true,
                    }).then(yes => {
                      if (yes) deleteSkill.mutate(s)
                    })
                  }}
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </div>
          ))}
          <div className="mini-form">
            <input placeholder={ui("Skill 名称", "Skill name")} value={skill.name} onChange={e => setSkill({ ...skill, name: e.target.value })} />
            <input placeholder={ui("说明", "Description")} value={skill.description} onChange={e => setSkill({ ...skill, description: e.target.value })} />
            <textarea
              placeholder={ui("Skill 指令", "Skill instructions")}
              value={skill.instructions}
              onChange={e => setSkill({ ...skill, instructions: e.target.value })}
            />
            <label>{ui('安装范围','Install for')}<select value={skill.scope} onChange={e=>setSkill({...skill,scope:e.target.value})}><option value="project">{ui('当前项目','This project')}</option><option value="user">{ui('当前用户','This user')}</option></select></label>
            <button className="primary" disabled={install.isPending || !skill.name || !skill.instructions} onClick={() => install.mutate()}>
              {ui("安装 Skill", "Install skill")}
            </button>
          </div>
        </div>}

        {section==='mcp' && <div>
          <div className="mini-form">
            <label><span id="mcp-transport-label">{ui('传输协议','Transport')}</span><select aria-labelledby="mcp-transport-label" value={mcp.transport} onChange={e=>setMcp({...mcp,transport:e.target.value})}>
              <option value="stdio">{ui('本地命令（stdio）','Local command (stdio)')}</option>
              <option value="streamable-http">Streamable HTTP</option>
            </select></label>
            <input placeholder={ui("Server 名称", "Server name")} value={mcp.name} onChange={e => setMcp({ ...mcp, name: e.target.value })} />
            <input placeholder={ui('服务说明（可选）','Description (optional)')} value={mcp.description} onChange={e=>setMcp({...mcp,description:e.target.value})}/>
            <label>{ui('工具调用超时（秒）','Tool call timeout (seconds)')}<input type="number" min="1" max="3600" value={mcp.timeout} onChange={e=>setMcp({...mcp,timeout:e.target.value})}/></label>
            {remoteMcp ? <label>{ui('MCP 服务地址','MCP endpoint')}<input type="url" placeholder="https://example.com/mcp" value={mcp.url} onChange={e=>setMcp({...mcp,url:e.target.value})}/></label> : <>
            <input placeholder={ui("命令", "Command")} value={mcp.command} onChange={e => setMcp({ ...mcp, command: e.target.value })} />
            <input placeholder={ui("参数（空格分隔）", "Arguments (space separated)")} value={mcp.args} onChange={e => setMcp({ ...mcp, args: e.target.value })} />
            <input placeholder={ui("工作目录（可选）", "Working directory (optional)")} value={mcp.cwd} onChange={e => setMcp({ ...mcp, cwd: e.target.value })} />
            <textarea
              placeholder={ui("环境变量，每行 NAME=value", "Environment, one NAME=value per line")}
              value={mcp.env}
              onChange={e => setMcp({ ...mcp, env: e.target.value })}
            />
            </>}
            <div className="mcp-options">
              <label>
                {ui("权限", "Permissions")}
                <select value={mcp.permission} onChange={e => setMcp({ ...mcp, permission: e.target.value })}>
                  <option value="human_approval">{ui("每次审批", "Ask every time")}</option>
                  <option value="allowed">{ui("允许", "Allow")}</option>
                  <option value="forbidden">{ui("禁止", "Deny")}</option>
                </select>
              </label>
              {!remoteMcp && <><label>
                {ui("文件系统", "File system")}
                <select value={mcp.filesystem} onChange={e => setMcp({ ...mcp, filesystem: e.target.value })}>
                  <option value="workspace">{ui("仅工作区", "Workspace only")}</option>
                  <option value="readonly">{ui("只读", "Read only")}</option>
                  <option value="host">{ui("主机", "Host")}</option>
                </select>
              </label>
              <label>
                {ui("网络", "Network")}
                <select value={mcp.network} onChange={e => setMcp({ ...mcp, network: e.target.value })}>
                  <option value="denied">{ui("禁止", "Deny")}</option>
                  <option value="allowed_domains">{ui("仅允许域名", "Allowlisted domains")}</option>
                  <option value="allowed">{ui("允许", "Allow")}</option>
                </select>
              </label>
              </>}
            </div>
            {!remoteMcp && <><textarea
              placeholder={ui("可读目录（逗号或换行分隔）", "Readable directories (comma or newline)")}
              value={mcp.readable_roots}
              onChange={e => setMcp({ ...mcp, readable_roots: e.target.value })}
            />
            <textarea
              placeholder={ui("可写目录（逗号或换行分隔）", "Writable directories (comma or newline)")}
              value={mcp.writable_roots}
              onChange={e => setMcp({ ...mcp, writable_roots: e.target.value })}
            />
            <textarea
              placeholder={ui("允许域名（逗号或换行分隔）", "Allowed domains (comma or newline)")}
              value={mcp.allowed_domains}
              onChange={e => setMcp({ ...mcp, allowed_domains: e.target.value })}
            />
            </>}
            {remoteMcp && <small>{ui('使用匿名 HTTPS 握手，连接后直接显示工具列表。','Connects anonymously over HTTPS and discovers tools immediately.')}</small>}
            {!remoteMcp && sandboxUnavailable && (mcp.filesystem!=='host' || mcp.network!=='allowed') && <p className="field-note">{ui('当前 Host 不支持此沙箱组合。可以保存配置；服务启动时会显示不可用。','This host cannot run this sandbox configuration. You can save it and see its status in the server list.')}</p>}
            <details className="json-preview">
              <summary>{ui("配置预览", "Configuration preview")}</summary>
              <pre>{JSON.stringify(remoteMcp ? mcpPayload : {...mcpPayload,env:Object.fromEntries(Object.keys(env).map(name=>[name,'••••']))}, null, 2)}</pre>
            </details>
            <button className="primary" disabled={addMcp.isPending || !mcp.name.trim() || Number(mcp.timeout)<1 || Number(mcp.timeout)>3600 || (remoteMcp ? !mcp.url.trim() : !mcp.command.trim())} onClick={() => addMcp.mutate()}>
              {addMcp.isPending ? ui('正在添加…','Adding…') : ui("添加 MCP", "Add MCP server")}
            </button>
          </div>
        </div>}
        {[install.error,toggle.error,deleteSkill.error,addMcp.error,reconnectMcp.error,toggleMcp.error,deleteMcp.error].filter(Boolean).map((err,i)=><p key={i} role="alert" className="form-error">{String(err)}</p>)}
      </div>
      </>}
    </>
  )
}

export default PreferencesView
