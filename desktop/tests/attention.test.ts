import { describe, expect, it, vi } from 'vitest'
import { DesktopAttention } from '../electron/attention'
import type { Attention } from '../shared/attention'

const question:Attention = {kind:'question',id:'q',revision:'q',chat:'chat',title:'Decision',body:'Which time zone?'}
function desktop() {
  const service = new DesktopAttention()
  const inline = vi.fn(), dismiss = vi.fn(), open = vi.fn()
  const show = vi.fn((_click:()=>void) => dismiss)
  const send = (focused:boolean, item=question) => service.deliver(item,focused,inline,show,open)
  return {service,inline,dismiss,open,show,send}
}

describe('desktop attention', () => {
  it('has one presentation even when two renderers report the same decision', () => {
    const d = desktop()
    d.send(true); d.send(false)
    expect(d.inline).toHaveBeenCalledTimes(1)
    expect(d.show).not.toHaveBeenCalled()
  })
  it('opens the original target and retracts the banner when focus returns', () => {
    const d = desktop()
    d.send(false); d.send(false)
    expect(d.show).toHaveBeenCalledTimes(1)
    d.show.mock.calls[0][0]()
    expect(d.open).toHaveBeenCalledOnce()
    d.service.focus()
    expect(d.dismiss).toHaveBeenCalledOnce()
  })
  it('ignores a click or a duplicate event after the decision was answered', () => {
    const d = desktop()
    d.send(false); d.service.resolve('question/q')
    d.show.mock.calls[0][0](); d.send(false)
    expect(d.open).not.toHaveBeenCalled()
    expect(d.show).toHaveBeenCalledOnce()
  })
  it('replaces an earlier observation for the same goal', () => {
    const d = desktop()
    const goal:Attention = {...question, kind:'goal', id:'g',revision:'first'}
    d.send(false,goal); d.send(false,{...goal,revision:'next'})
    expect(d.dismiss).toHaveBeenCalledOnce()
    d.show.mock.calls[0][0](); expect(d.open).not.toHaveBeenCalled()
    d.show.mock.calls[1][0](); expect(d.open).toHaveBeenCalledOnce()
  })
})
