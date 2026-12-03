/// <reference types="vite/client" />
declare global { interface Window { koreNext?: { pasteAttachments():Promise<{name:string;bytes:Uint8Array<ArrayBuffer>}[]>; downloadArtifact(id: string, mode: 'download' | 'saveAs'): Promise<string | null>; openExternal(url: string): Promise<void>; deliverAttention(item: import('../shared/attention').Attention):Promise<void>; resolveAttention(key:string):Promise<void>; onAttention(handler:(event:string,item:import('../shared/attention').Attention)=>void):()=>void; showApproval(id?:string):Promise<void>; hideApproval():Promise<void> } } }
export {}
