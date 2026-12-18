import type { Turn } from './Ask'
// The standalone preview contains just the four sample indexes and their media.
// The full app always searches the server-side SQLite index.
import type { Hit, Video, Scene } from './api'
type DemoData = {
  media: Record<string, string>
  videos: Video[]
  hits: Hit[]
  scenes: Scene[]
  aliases: Record<string, string>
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
      videos: demo.videos.map((v) => ({
        ...v,
        frames: demo.scenes.filter((s) => s.video_id === v.id).length,
      })),
      features: { speech: false, ocr: false, model: '' },
    }
  if (path.endsWith('/moments'))
    return demo.hits.filter((h) => h.video_id === path.split('/')[3])
  const q = url.searchParams.get('q') || ''
  const vid = url.searchParams.get('video')
  if (url.pathname === '/api/scenes') {
    const tokens = (s: string) =>
      new Set(
        words(s)
          .filter((x) => !demo.noise.includes(x))
          .map((x) => demo.aliases[x] || x),
      )
    const terms = [...tokens(q)]
    const matches = (s: string) => {
      const t = tokens(s)
      return terms.filter((x) => t.has(x)).length
    }
    const rows = demo.scenes
      .filter((s) => !vid || vid === s.video_id)
      .map((s) => ({
        s,
        rank: matches(s.label) * 3 + matches(s.ocr) * 2 + matches(s.context),
      }))
      .filter((x) => !q || x.rank)
      .sort((a, b) => b.rank - a.rank)
    const offset = Number(url.searchParams.get('offset') || 0)
    const limit = Number(url.searchParams.get('limit') || 80)
    return {
      results: rows.slice(offset, offset + limit).map((x) => x.s),
      total: rows.length,
      has_more: offset + limit < rows.length,
    }
  }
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
