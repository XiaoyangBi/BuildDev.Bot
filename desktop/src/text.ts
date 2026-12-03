/**
 * [INPUT]: 无外部依赖
 * [OUTPUT]: 导出 stripInlineMarkdown 函数
 * [POS]: desktop/src 的纯文本展示清洗工具。任务步骤标题等由模型生成的 Markdown 片段在此脱去行内标记，避免 **、*、` 字面量出现在 UI。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
 */

/** 脱去成对的行内 Markdown 强调/代码标记，保留内部文本。仅用于纯文本展示位，不影响消息正文的 Markdown 渲染。 */
export function stripInlineMarkdown(text: string | null | undefined): string {
  if (!text) return ''
  return text
    .replace(/\*\*([^*]+?)\*\*/g, '$1')
    .replace(/(?<!\*)\*([^*]+?)\*(?!\*)/g, '$1')
    .replace(/__([^_]+?)__/g, '$1')
    .replace(/`([^`]+?)`/g, '$1')
}
