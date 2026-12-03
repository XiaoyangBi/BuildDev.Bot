/** A desktop notice represents an outstanding matter, with its original destination. */
import type { Attention } from '../shared/attention'
export const attentionKey = (item: Pick<Attention, 'kind' | 'id'>) => item.kind + '/' + item.id

/** Single owner for duplicate renderer events and banners that outlive their task. */
export class DesktopAttention {
  private seen = new Map<string, string>()
  private banners = new Map<string, () => void>()

  deliver(item: Attention, focused: boolean, inApp: () => void, show: (open: () => void) => () => void, open: () => void) {
    const key = attentionKey(item)
    const previous = this.seen.get(key)
    if (previous === item.revision || previous === 'closed:' + item.revision) return
    this.close(key)
    this.remember(key, item.revision)
    if (focused) { inApp(); return }
    const dismiss = show(() => {
      if (this.seen.get(key) === item.revision) open()
    })
    this.banners.set(key, dismiss)
  }

  resolve(key: string) {
    this.close(key)
    // Keep a tombstone for a late copy of the same question from another window.
    this.remember(key, 'closed:' + (this.seen.get(key) || key.slice(key.indexOf('/') + 1)).replace(/^closed:/, ''))
  }

  focus() {
    for (const key of this.banners.keys()) this.close(key)
  }

  private remember(key:string, value:string) {
    this.seen.delete(key)
    this.seen.set(key, value)
    if (this.seen.size > 2048) this.seen.delete(this.seen.keys().next().value!)
  }

  private close(key: string) {
    const dismiss = this.banners.get(key)
    this.banners.delete(key)
    dismiss?.()
  }
}
