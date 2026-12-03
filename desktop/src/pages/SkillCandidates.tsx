import {useState} from 'react'
import {useMutation, useQuery} from '@tanstack/react-query'
import {Review} from '../KnowledgeGovernance'
import {rpc} from '../rpc'
import {ui} from '../appearance'

export function SkillVersions({ skill, refresh }: { skill: any; refresh(): unknown }) {
  const [open, setOpen] = useState(false)
  const history = useQuery({
    queryKey: ['skill-history', skill.scope, skill.name],
    queryFn: () =>
      rpc.call<{ versions: any[] }>('skill.history', { name: skill.name, scope: skill.scope }).then(value => value.versions),
    enabled: open,
  })
  const restore = useMutation({
    mutationFn: (version: number) => rpc.call('skill.restore', { name: skill.name, scope: skill.scope, version }),
    onSuccess: () => {
      void history.refetch()
      refresh()
    },
  })

  return (
    <details className="knowledge-review" onToggle={event => setOpen(event.currentTarget.open)}>
      <summary>
        {ui("版本记录 · v", "Version history · v")}{skill.version || 1}
      </summary>
      {history.data?.map(version => (
        <div className="skill-version-row" key={version.version}>
          <strong>v{version.version}</strong>
          <small className="tabular">{new Date(version.created_at).toLocaleString()}</small>
          <pre>{version.instructions}</pre>
          <button disabled={restore.isPending || version.version === skill.version} onClick={() => restore.mutate(version.version)}>
            {ui("恢复为新版本", "Restore as new version")}
          </button>
        </div>
      ))}
      {history.error && <p role="alert" className="form-error">{String(history.error)}</p>}
      {restore.error && <p className="form-error">{String(restore.error)}</p>}
    </details>
  )
}

export function SkillCandidates({items,refresh}:{items:any[];refresh():unknown}) {
  const promote = useMutation({
    mutationFn: (candidate: any) =>
      rpc.call('skill.install', {
        name: candidate.action?.kind === 'update' ? candidate.action.skill_name : candidate.name,
        description: candidate.description,
        instructions: candidate.instructions,
        scope: 'project',
        candidate_id: candidate.id,
      }),
    onSuccess: refresh,
  })

  const pending = ['approved','ready','observing']
  const current = pending.flatMap(status=>items.filter(item=>item.status===status))
  const history = items.filter(item=>!pending.includes(item.status))
  const render = (item:any) => <Review key={item.id} item={item} kind="skill" refresh={refresh}>
    {item.status==='observing' && <p>{ui('继续观察类似任务的成功记录后，可进入审核。','Further successful runs of this workflow can make it ready for review.')}</p>}
    {item.status==='approved' && <button disabled={promote.isPending} onClick={()=>promote.mutate(item)}>
      {item.action?.kind==='update' ? ui('更新 Skill','Update skill') : ui('安装已审核 Skill','Install reviewed skill')}</button>}
  </Review>
  return <div className="candidate-list">
    {!current.length && <p>{ui('暂无候选 Skill。相似任务中重复成功的步骤会在这里出现。','No current candidates. Repeated successful workflows appear here.')}</p>}
    {current.map(render)}
    {history.length>0 && <details><summary>{ui('候选历史','Candidate history')} · {history.length}</summary>{history.map(render)}</details>}
    {promote.error && <p role="alert" className="form-error">{String(promote.error)}</p>}
  </div>
}
