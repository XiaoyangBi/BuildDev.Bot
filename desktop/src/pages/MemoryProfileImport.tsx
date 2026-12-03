/**
 * [INPUT]: 依赖 Host 的 memory.profile.preview/import RPC、React Query 与记忆表单原语
 * [OUTPUT]: 导出 MemoryProfileImport，预览 Markdown 档案并将选中章节写为待审核记忆
 * [POS]: 记忆页的受控导入面板；文件内容只进入候选记忆，不绕过人工审核
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

import { ui } from '../appearance'
import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { FileUp, ShieldCheck } from 'lucide-react'
import { ErrorBox } from '../components/Primitives'
import { rpc } from '../rpc'

interface ProfileSection {
  id: string
  title: string
  summary: string
  content: string
  source_ref: string
  duplicate: boolean
  risk_flags: Record<string, boolean>
}

interface ProfilePreview {
  filename: string
  sections: ProfileSection[]
  section_count: number
}

interface ProfileDraft {
  filename: string
  content: string
}

export function MemoryProfileImport() {
  const client = useQueryClient()
  const [draft, setDraft] = useState<ProfileDraft | null>(null)
  const [preview, setPreview] = useState<ProfilePreview | null>(null)
  const [selected, setSelected] = useState<string[]>([])
  const [message, setMessage] = useState('')
  const previewMutation = useMutation({
    mutationFn: (input: ProfileDraft) => rpc.call<ProfilePreview>('memory.profile.preview', { ...input }),
    onSuccess: result => {
      setPreview(result)
      setSelected(result.sections.filter(section => !section.duplicate).map(section => section.id))
      setMessage('')
    },
  })
  const importMutation = useMutation({
    mutationFn: (sectionIds: string[]) => {
      if (!draft) throw new Error(ui("请先选择 Markdown 文件", "Select a Markdown file first."))
      return rpc.call<{ created: Array<{ id: string }>; duplicate_ids: string[] }>('memory.profile.import', {
        ...draft,
        section_ids: sectionIds,
      })
    },
    onSuccess: result => {
      void client.invalidateQueries({ queryKey: ['memory'] })
      setMessage(`${ui("已创建 ", "Created ")}${result.created.length}${ui(" 条待审核记忆，跳过 ", " candidates; skipped ")}${result.duplicate_ids.length}${ui(" 条重复章节。", " duplicate sections.")}`)
    },
  })

  async function chooseFile(file?: File) {
    if (!file) return
    if (file.size > 256_000) {
      setDraft(null)
      setPreview(null)
      setMessage(ui("文件不能超过 256 KB。", "Maximum file size: 256 KB."))
      return
    }
    try {
      const input = { filename: file.name, content: await file.text() }
      setDraft(input)
      setPreview(null)
      previewMutation.mutate(input)
    } catch (error) {
      setMessage(error instanceof Error ? error.message : ui("无法读取此文件。", "Could not read this file."))
    }
  }

  function toggleSection(id: string) {
    setSelected(current => current.includes(id) ? current.filter(item => item !== id) : [...current, id])
  }

  return (
    <section className="memory-import-panel">
      <div className="memory-import-heading">
        <div>
          <h2>{ui("从 Markdown 添加候选记忆", "Import memory candidates")}</h2>
          <p>{ui("选择要导入的章节。审核通过后才能检索，不会覆盖个人档案。", "Choose sections to review. Only approved memories are searchable. Your profile is unchanged.")}</p>
        </div>
        <FileUp size={18} />
      </div>
      <label className="memory-file-picker">
        <span>{ui("选择 Markdown 文件", "Choose Markdown file")}</span>
        <input
          type="file"
          accept=".md,.markdown,text/markdown,text/plain"
          onChange={event => void chooseFile(event.target.files?.[0])}
        />
      </label>
      {previewMutation.isPending && <p className="field-note">{ui("正在解析", "Parsing")} {draft?.filename || ui("文件", "File")}…</p>}
      {previewMutation.error && <ErrorBox error={previewMutation.error} />}
      {message && <p className="memory-import-result" role="status">{message}</p>}
      {preview && (
        <div className="memory-import-preview">
          <div className="memory-import-summary">
            <strong>{preview.filename}</strong>
            <span>{preview.section_count} {ui("个章节 · 已选", "sections · selected")} {selected.length}</span>
          </div>
          {preview.sections.map(section => {
            const risks = Object.entries(section.risk_flags || {}).filter(([, flagged]) => flagged).map(([key]) => key)
            return (
              <article className="memory-import-section" key={section.id}>
                <label className="memory-import-select">
                  <input
                    type="checkbox"
                    checked={selected.includes(section.id)}
                    disabled={section.duplicate}
                    onChange={() => toggleSection(section.id)}
                  />
                  <span>
                    <strong>{section.title}</strong>
                    <small>{section.duplicate ? ui("已导入过，将跳过", "Already imported; skipping") : section.summary}</small>
                  </span>
                </label>
                {risks.length > 0 && (
                  <span className="memory-import-risk"><ShieldCheck size={13} />{ui("需人工检查：", "Review required:")}{risks.join('、')}</span>
                )}
                <details>
                  <summary>{ui("预览正文", "Preview content")}</summary>
                  <pre>{section.content}</pre>
                </details>
              </article>
            )
          })}
          <button
            className="primary"
            disabled={!selected.length || importMutation.isPending}
            onClick={() => importMutation.mutate(selected)}
          >
            {importMutation.isPending ? ui("正在导入…", "Importing…") : `${ui("导入 ", "Import ")}${selected.length}${ui(" 个章节为待审核记忆", " sections for review")}`}
          </button>
          {importMutation.error && <ErrorBox error={importMutation.error} />}
        </div>
      )}
    </section>
  )
}
