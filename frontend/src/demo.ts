import type { Turn } from './Ask'
// The standalone preview contains just the three index snapshots and their media.
// The full app always searches the server-side SQLite index.
import type { Hit, Video } from './api'
type DemoData = {
  media: Record<string, string>
  videos: Video[]
  hits: Hit[]
  answers: Turn[]
  noise: string[]
  stages: Record<string, string[]>
}
export const demo = (window as Window & { rkSample?: DemoData }).rkSample
export const logo = demo?.media.logo || '/mark.svg'
const words = (s: string): string[] =>
  s
    .toLowerCase()
    .replace(/\b(key|index|type|value|name)\s+error\b/g, '$1error')
    .replace(/\bre[- ]run\b/g, 'rerun')
    .match(/[\p{L}\p{N}]+/gu) ?? []
export function sampleData(path: string) {
  if (!demo) throw new Error('Sample data unavailable')
  const url = new URL(path, 'http://localhost')
  if (url.pathname === '/api/library')
    return {
      videos: demo.videos,
      features: { speech: false, ocr: false, model: '' },
    }
  if (path.endsWith('/moments'))
    return demo.hits.filter((h) => h.video_id === path.split('/')[3])
  const q = url.searchParams.get('q') || ''
  const vid = url.searchParams.get('video')
  const all = Array.from(new Set(words(q)))
  const roles = Object.keys(demo.stages).filter((s) =>
    demo.stages[s].some((w) => all.includes(w)),
  )
  const terms = all.filter(
    (w) =>
      !demo.noise.includes(w) &&
      (!roles.length ||
        !['error', 'cell', 'again', 'run', 'issue'].includes(w)),
  )
  const errors = terms.filter((w) => w.endsWith('error') && w !== 'error')
  const hits = demo.hits.filter((h) => !vid || vid === h.video_id)
  const tokens = hits.map((h) => words(h.text))
  const weights = terms.map(
    (w) => 1 / tokens.filter((t) => t.includes(w)).length,
  )
  const scores = hits.map((h, i) => {
    if (errors.length && !errors.some((w) => tokens[i].includes(w))) return 0
    let score = 0
    terms.forEach((w, j) => {
      if (tokens[i].includes(w)) score += 4 + weights[j]
    })
    if (terms.length && !score) return 0
    if (roles.includes(h.stage)) score += 10
    if (!roles.length && errors.length && h.stage === 'error') score += 3
    if (score && h.text.toLowerCase().includes(q.toLowerCase())) score += 2
    return score
  })
  return {
    results: hits
      .map((h, i) => ({ h, s: scores[i] }))
      .filter((x) => x.s > 0)
      .sort((a, b) => b.s - a.s)
      .map((x) => x.h),
    has_more: false,
  }
}
