import {useRef, useState} from 'react'
import {useMutation, useQuery} from '@tanstack/react-query'
import {BookOpen} from 'lucide-react'
import {ui} from '../appearance'
import {Review} from '../KnowledgeGovernance'
import {Empty, ErrorBox} from '../components/Primitives'
import {rpc} from '../rpc'

export function ProjectWiki() {
  const [editing, setEditing] = useState(false)
  const editor = useRef<HTMLDetailsElement>(null)
  const wiki = useQuery({
    queryKey: ['wiki-governance'],
    queryFn: () => rpc.call<{ entries: any[] }>('wiki.list', {}).then(value => value.entries),
  })
  const [draft, setDraft] = useState({
    title: '',
    summary: '',
    content: '',
    source_type: 'manual',
    source_ref: '',
    applicability: '',
    supersedes_id: '',
  })
  const propose = useMutation({
    mutationFn: () => rpc.call('wiki.propose', draft),
    onSuccess: () => {
      setDraft({ title: '', summary: '', content: '', source_type: 'manual', source_ref: '', applicability: '', supersedes_id: '' })
      setEditing(false)
      void wiki.refetch()
    },
  })
  return <section className="memory-column">
    <details ref={editor} className="memory-import" open={editing} onToggle={e=>setEditing(e.currentTarget.open)}>
      <summary>{draft.supersedes_id ? ui('修订 Wiki 条目','Revise Wiki entry') : ui('添加 Wiki 条目','Add Wiki entry')}</summary>
          <div className="mini-form">
            <input placeholder={ui("标题", "Title")} value={draft.title} onChange={event => setDraft({ ...draft, title: event.target.value })} />
            <input placeholder={ui("摘要", "Summary")} value={draft.summary} onChange={event => setDraft({ ...draft, summary: event.target.value })} />
            <textarea placeholder={ui("项目事实或经验", "Project fact or lesson")} value={draft.content} onChange={event => setDraft({ ...draft, content: event.target.value })} />
            <select value={draft.source_type} onChange={event => setDraft({ ...draft, source_type: event.target.value })}>
              <option value="manual">{ui("人工记录", "Manual note")}</option>
              <option value="file">{ui("仓库文件", "Repository file")}</option>
              <option value="run">{ui("任务运行", "Task run")}</option>
            </select>
            <input placeholder={ui("来源路径或 Run ID", "Source path or run ID")} value={draft.source_ref} onChange={event => setDraft({ ...draft, source_ref: event.target.value })} />
            <input placeholder={ui("适用范围，例如 backend API", "Scope, e.g. backend API")} value={draft.applicability} onChange={event => setDraft({ ...draft, applicability: event.target.value })} />
            {draft.supersedes_id && <small>{ui("正在修订", "Editing")} {draft.supersedes_id}</small>}
            <button
              disabled={!draft.title || !draft.summary || !draft.content || !draft.source_ref || !draft.applicability || propose.isPending}
              onClick={() => propose.mutate()}
            >
              {ui("提交候选", "Submit candidate")}
            </button>
            {draft.supersedes_id && <button onClick={()=>{
              setDraft({title:'',summary:'',content:'',source_type:'manual',source_ref:'',applicability:'',supersedes_id:''})
              setEditing(false)
            }}>{ui('取消修订','Cancel revision')}</button>}
            {propose.error && <p className="form-error">{String(propose.error)}</p>}
          </div>
    </details>
    {wiki.isPending ? <p role="status">{ui('正在读取项目 Wiki…','Loading project Wiki…')}</p> : wiki.error ? <ErrorBox error={wiki.error}/> :
      !wiki.data?.length && <Empty icon={BookOpen} title={ui('还没有项目 Wiki 条目','No project Wiki entries yet')} hint={ui('可以记录项目约定或技术决策，附上来源，审核通过后供对话引用。','Add a project convention or decision with its source for review.')}/>}
          {wiki.data?.map(item => (
            <Review key={item.id} item={item} kind="wiki" refresh={() => wiki.refetch()}>
              {item.status === 'active' || item.status === 'quarantined' ? (
                <button
                  onClick={() => {
                    setEditing(true)
                    setDraft({
                      title: item.title,
                      summary: item.summary,
                      content: item.content,
                      source_type: item.source_type,
                      source_ref: item.source_ref,
                      applicability: item.applicability,
                      supersedes_id: item.id,
                    })
                    editor.current?.scrollIntoView({block:"nearest"})
                  }}
                >
                  {ui("修订为新版本", "Save new version")}
                </button>
              ) : null}
            </Review>
          ))}
  </section>
}
