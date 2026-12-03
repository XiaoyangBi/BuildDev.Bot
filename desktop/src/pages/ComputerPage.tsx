/**
 * [INPUT]: 依赖 @tanstack/react-query、../rpc、../apiConfig 与 ../components/Primitives
 * [OUTPUT]: 导出 ComputerPage 组件（桌面运行时状态、权限、独占租约与最新屏幕观察）
 * [POS]: desktop/src/pages 的电脑控制观测页；由 App.tsx 路由挂载
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { ui } from '../appearance'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Cpu } from 'lucide-react'
import { computerScreenshotUrl } from '../apiConfig'
import { Busy, Empty, ErrorBox, Page, StatusBadge } from '../components/Primitives'
import { rpc } from '../rpc'

export function ComputerPage() {
  const status = useQuery({
    queryKey: ['computer'],
    queryFn: () => rpc.call<any>('computer.status', {}),
    refetchInterval: 15000,
  })
  const observation = useQuery({
    queryKey: ['observation'],
    queryFn: () => rpc.call<any>('computer.latest_observation', {}),
    refetchInterval: 10000,
  })
  const permission = useMutation({
    mutationFn: (name: string) => rpc.call('computer.request_permission', { permission: name }),
    onSuccess: () => status.refetch(),
  })

  return (
    <Page
      title={ui("电脑", "Computer")}
      subtitle={ui("查看 Computer Helper 的平台运行时、系统权限、机器独占租约和最新观察。", "Inspect the desktop runtime, permissions and latest observation.")}
    >
      <div className="computer-grid">
        <article className="card">
          <div className="card-head">
            <span className="card-icon">
              <Cpu size={18} />
            </span>
            {!status.isLoading && <StatusBadge value={status.data?.available ? 'available' : 'unavailable'} />}
          </div>
          <h3>Computer Runtime</h3>
          {status.isLoading ? (
            <Busy />
          ) : (
            <>
              <dl>
                <dt>{ui("平台", "Platform")}</dt>
                <dd className="mono">{status.data?.platform}</dd>
                <dt>{ui("运行时", "Runtime")}</dt>
                <dd className="mono">{status.data?.runtime || '—'}</dd>
                <dt>{ui("辅助功能", "Accessibility")}</dt>
                <dd>{status.data?.permissions?.accessibility}</dd>
                <dt>{ui("屏幕录制", "Screen recording")}</dt>
                <dd>{status.data?.permissions?.screen_recording}</dd>
                <dt>{ui("机器租约", "Machine lease")}</dt>
                <dd className="mono">
                  {status.data?.lease?.busy ? `Run ${status.data.lease.owner_run_id?.slice(0, 8)}` : ui("空闲", "Idle")}
                </dd>
              </dl>
              {status.data?.platform === 'darwin' && (
                <div className="permission-actions">
                  <button
                    disabled={permission.isPending || status.data?.permissions?.accessibility === 'granted'}
                    onClick={() => permission.mutate('accessibility')}
                  >
                    {ui("请求辅助功能权限", "Request accessibility access")}
                  </button>
                  <button
                    disabled={permission.isPending || status.data?.permissions?.screen_recording === 'granted'}
                    onClick={() => permission.mutate('screen_recording')}
                  >
                    {ui("请求屏幕录制权限", "Request recording access")}
                  </button>
                </div>
              )}
              {status.data?.reason && <p className="field-note">{status.data.reason}</p>}
              {permission.error && <ErrorBox error={permission.error} />}
            </>
          )}
        </article>

        <article className="observation">
          <div className="section-heading">
            <h3>{ui("最新观察", "Latest observation")}</h3>
            {observation.data?.observation && (
              <div className="observation-summary">
                <span>{observation.data.observation.elements?.length || 0} {ui("个界面元素", "UI elements")}</span>
                <span>{observation.data.observation.windows?.length || 0} {ui("个窗口", "windows")}</span>
              </div>
            )}
          </div>
          {observation.data?.observation ? (
            <>
              <img
                alt={ui("Computer Helper 最新桌面观察", "Latest desktop observation")}
                src={computerScreenshotUrl(observation.data.observation.id)}
              />
              <details>
                <summary>{ui("查看元素树数据", "Show accessibility tree")}</summary>
                <pre>{JSON.stringify(observation.data.observation, null, 2)}</pre>
              </details>
            </>
          ) : (
            <Empty icon={Cpu} title={ui("没有观察数据", "No observations")} hint={ui("运行电脑控制任务后，这里会实时展示桌面截图与可访问性元素树。", "Screenshots and accessibility information appear after a computer task.")} />
          )}
        </article>
      </div>
    </Page>
  )
}
