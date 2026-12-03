/**
 * [INPUT]: 依赖 @tanstack/react-query、../rpc、../apiConfig 与 ../components/Primitives
 * [OUTPUT]: 导出 ArtifactsPage 组件（文件与 URL 交付物列表与下载/打开操作）
 * [POS]: desktop/src/pages 的交付物档案页；由 App.tsx 路由挂载
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { GoalBoards } from './GoalBoards'
import { ui } from '../appearance'
import { useQuery } from '@tanstack/react-query'
import { ExternalLink, FileOutput, Globe } from 'lucide-react'
import { ArtifactDownload } from '../components/ArtifactDownload'
import {MiniApp,isMiniApp} from '../components/MiniApp'
import { Empty, ErrorBox, Page, formatBytes, openExternalUrl } from '../components/Primitives'
import { rpc } from '../rpc'
import type { Artifact } from '../types'

export function ArtifactsPage({openChat}:{openChat(id:string):void}) {
  const query = useQuery({
    queryKey: ['artifacts'],
    queryFn: () => rpc.call<{ artifacts: Artifact[] }>('artifact.list', { limit: 100 }).then(x => x.artifacts),
  })

  return (
    <Page title={ui("应用", "Apps & artifacts")} subtitle={ui("集中查阅 Agent 在各次运行中发布的文件与外部链接。", "Files and links published by your agent.")}>
      <GoalBoards openChat={openChat}/>
      <div className="card-grid">
        {query.data?.map(item => (
          <article className="card artifact-card" key={item.id}>
            <div className="card-head">
              <span className="card-icon">
                {item.kind === 'url' ? <Globe size={16} /> : <FileOutput size={16} />}
              </span>
              <span className="card-meta-pill tabular">
                {item.kind === 'file' ? formatBytes(item.size_bytes) : ui("外部链接", "External link")}
              </span>
            </div>
            <h3>{item.title}</h3>
            <p>{isMiniApp(item) ? ui('Mini App','Mini app') : item.description || item.filename || item.source_url}</p>
            <small className="tabular">{new Date(item.created_at).toLocaleString()}</small>
            <div className="card-actions">
              {isMiniApp(item) && <MiniApp id={item.id} title={item.title} back={item.conversation_id ? ()=>openChat(item.conversation_id!) : undefined}/>}
              {item.kind === 'url' && item.source_url ? (
                <button className="primary" onClick={() => openExternalUrl(item.source_url!)}>
                  <ExternalLink size={14} />
                  {ui("打开链接", "Open link")}
                </button>
              ) : (
                <ArtifactDownload id={item.id} />
              )}
            </div>
          </article>
        ))}
      </div>
      {query.error && <ErrorBox error={query.error} />}
      {!query.isLoading && !query.data?.length && (
        <Empty icon={FileOutput} title={ui("暂无交付物", "No artifacts yet")} hint={ui("Agent 发布的文件产物、报告与外链会按时间归档在这里。", "Generated files, reports and links appear here.")} />
      )}
    </Page>
  )
}
