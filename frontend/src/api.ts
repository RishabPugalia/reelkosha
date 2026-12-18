import { demo, sampleData } from './demo'
export type Source = 'screen' | 'speech' | 'captions' | 'visual'
export type Features = {
  speech: boolean
  ocr: boolean
  model: string
  retrieval?: string
  llm?: string
  database?: string
  clip?: boolean
  vision?: string
}
export type Video = {
  id: string
  title: string
  duration: number
  count: number
  frames?: number
  indexing_frames?: boolean
  sample: number
  note: string
  status: 'queued' | 'ready' | 'indexing' | 'failed'
  sources: string | null
}
export type Cue = {
  id: number
  video_id: string
  start: number
  end: number
  text: string
  source: Source
  frame?: number
  frame_time?: number
  stage: 'error' | 'fix' | 'rerun' | 'context'
  related_to?: number
}
export type Hit = Cue & { title: string }
export type Scene = Hit & {
  frame: number
  frame_time: number
  label: string
  heading: string
  context: string
  ocr: string
  diff: string
  change: number | null
  match?: string
}
export const frameURL = (id: string, n: number) =>
  demo
    ? demo.media[id + '-frame-' + n]
    : '/api/videos/' + encodeURIComponent(id) + '/frames/' + n
export const thumbnail = (h: Hit) =>
  h.frame === undefined
    ? media(h.video_id, 'poster', h.start)
    : frameURL(h.video_id, h.frame)
export type Selection = {
  id: string
  time: number
  play: boolean
  cue?: number
}
export const media = (key: string, asset = 'play', at?: number) => {
  if (demo && asset !== 'moments')
    return (
      demo.media[key + '-' + (at ?? asset)] || demo.media[key + '-' + asset]
    )
  return (
    '/api/videos/' +
    encodeURIComponent(key) +
    '/' +
    asset +
    (at === undefined ? '' : '?at=' + at)
  )
}
export const sourceNames = {
  visual: 'Scene',
  screen: 'Screen text',
  speech: 'Speech',
  captions: 'Captions',
}
export const clock = (seconds: number) => {
  const t = Math.max(0, Math.floor(seconds))
  const parts = [Math.floor(t / 60) % 60, t % 60]
  if (t >= 3600) parts.unshift(Math.floor(t / 3600))
  return parts.map((v) => String(v).padStart(2, '0')).join(':')
}
export async function api<T>(
  url: string,
  options: RequestInit = {},
): Promise<T> {
  if (demo) return sampleData(url) as T
  const response = await fetch(url, {
    headers: { 'X-ReelKosha': 'local' },
    ...options,
  })
  const json = await response.json()
  if (!response.ok)
    throw new Error(
      typeof json.detail === 'string'
        ? json.detail
        : 'Check the file and try again.',
    )
  return json
}
export const loadLibrary = () =>
  api<{ videos: Video[]; features: Features }>('/api/library')
export function stored<T>(key: string, initial: T): T {
  try {
    return JSON.parse(localStorage.getItem(key) ?? 'null') ?? initial
  } catch {
    return initial
  }
}
