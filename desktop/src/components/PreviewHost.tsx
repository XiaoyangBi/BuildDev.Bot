import {createContext,useContext,useLayoutEffect,useRef,useState,type ReactNode} from 'react'

type Preview = {title:string;className:string;content:(close:()=>void)=>ReactNode}
const PreviewContext=createContext<((preview:Preview)=>void)|null>(null)

// Results can move from the live feed into a saved message while a preview is open.
export function PreviewHost({children}:{children:ReactNode}) {
  const [preview,show]=useState<Preview|null>(null)
  const dialog=useRef<HTMLDialogElement>(null)
  useLayoutEffect(()=>{if(preview && !dialog.current?.open) dialog.current?.showModal()},[preview])
  return <PreviewContext.Provider value={show}>{children}
    {preview && <dialog ref={dialog} className={preview.className} aria-label={preview.title} onClose={()=>show(null)}>
      {preview.content(()=>dialog.current?.close())}
    </dialog>}
  </PreviewContext.Provider>
}

export function usePreview() {
  const show=useContext(PreviewContext)
  if(!show) throw new Error('PreviewHost missing')
  return show
}
