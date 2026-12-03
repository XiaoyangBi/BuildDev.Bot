/**
 * [INPUT]: 依赖 @tanstack/react-query、../rpc、../approvalPresentation 与 ../components/Primitives
 * [OUTPUT]: 导出 ApprovalsPage 组件（敏感操作审批队列与授权范围控制）
 * [POS]: desktop/src/pages 的安全审批中心；由 App.tsx 路由挂载
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { ui } from '../appearance'
import { SocialApproval } from './SocialApproval'
import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { CheckCircle2, ShieldCheck, XCircle } from 'lucide-react'
import { approvalFacts, approvalTitle, permissionScopeLabel } from '../approvalPresentation'
import { Empty, ErrorBox, Page, StatusBadge } from '../components/Primitives'
import { rpc } from '../rpc'
import type { Approval, PermissionScope } from '../types'

export function ApprovalsPage() {
  const query = useQuery({
    queryKey: ['approvals'],
    queryFn: () => rpc.call<{ approvals: Approval[] }>('approval.list', { limit: 100 }).then(x => x.approvals),
    refetchInterval: 15000,
  })
  const [scopes, setScopes] = useState<Record<string, PermissionScope>>({})
  const action = useMutation({
    mutationFn: ({ id, yes, scope }: { id: string; yes: boolean; scope: PermissionScope }) =>
      rpc.call(yes ? 'approval.approve' : 'approval.deny', { approval_id: id, scope }),
    onSuccess: () => query.refetch(),
  })

  return (
    <Page
      title={ui("审批", "Approvals")}
      subtitle={ui("用可读摘要审查敏感工具操作，并明确选择权限持续范围。", "Review sensitive actions and choose a permission scope.")}
    >
      <div className="stack">
        {query.data?.map(item => (
          <article className="approval" key={item.id}>
            <div className="approval-main">
              <div className="approval-heading">
                <StatusBadge value={item.status} />
                <code className="mono">{item.tool_name}</code>
              </div>
              <h3>{approvalTitle(item)}</h3>
              <p>{item.reason}</p>
              <small className="tabular">
                Run {item.run_id?.slice(0, 8) || '—'} · {new Date(item.created_at).toLocaleString()}
                {item.resolution_scope ? ` · ${permissionScopeLabel(item.resolution_scope)}` : ''}
              </small>
              <dl className="approval-facts">
                {approvalFacts(item.arguments).map(([key, value]) => (
                  <div key={key}>
                    <dt>{key}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
              <details>
                <summary>{ui("查看原始参数", "Show raw arguments")}</summary>
                <pre>{JSON.stringify(item.arguments, null, 2)}</pre>
              </details>
            </div>
            {item.status === 'pending' && item.tool_name==='social_read' ? <SocialApproval item={item}/> : item.status === 'pending' && (
              <div className="approval-actions">
                <select
                  value={scopes[item.id] || 'once'}
                  onChange={event => setScopes({ ...scopes, [item.id]: event.target.value as PermissionScope })}
                  aria-label={ui("允许范围", "Permission scope")}
                >
                  {(item.available_scopes || ['once', 'run', 'conversation', 'global']).map(scope => (
                    <option value={scope} key={scope}>
                      {permissionScopeLabel(scope)}
                    </option>
                  ))}
                </select>
                <button
                  className="danger"
                  disabled={action.isPending}
                  onClick={() => action.mutate({ id: item.id, yes: false, scope: 'once' })}
                >
                  <XCircle size={15} />
                  {ui("拒绝", "Deny")}
                </button>
                <button
                  className="primary"
                  disabled={action.isPending}
                  onClick={() => action.mutate({ id: item.id, yes: true, scope: scopes[item.id] || 'once' })}
                >
                  <CheckCircle2 size={15} />
                  {ui("允许", "Allow")}
                </button>
              </div>
            )}
          </article>
        ))}
      </div>
      {query.error && <ErrorBox error={query.error} />}
      {!query.isLoading && !query.data?.length && (
        <Empty icon={ShieldCheck} title={ui("暂无待审批请求", "No pending approvals")} hint={ui("需要人工确认的敏感工具或系统操作会在此排队等待裁决。", "Actions requiring your permission appear here.")} />
      )}
    </Page>
  )
}
