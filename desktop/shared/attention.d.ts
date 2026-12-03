export type Attention = {
  kind: 'question' | 'approval' | 'goal'
  id: string
  revision: string
  chat?: string
  title: string
  body: string
}
