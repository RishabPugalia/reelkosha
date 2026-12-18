import { useRef, useState, useEffect, useMemo, FormEvent } from 'react'
import {
  ArrowUp,
  ChevronDown,
  CirclePlay,
  LoaderCircle,
  MessageSquarePlus,
  Sparkles,
  Video as VideoIcon,
  ArrowUpRight,
  CornerDownRight,
  ChevronRight,
} from 'lucide-react'
import { api, clock, Features, Hit, Video, Selection, thumbnail } from './api'
import Player from './Player'
import { demo, logo } from './demo'
import './ask.css'

export type Turn = {
  question: string
  session?: string
  claims: { text: string; sources: number[] }[]
  mode: 'frames' | 'vision' | 'extractive' | 'abstain' | 'ollama' | 'gguf'
  notice: string
  sources: Hit[]
  followup: boolean
  retrieval: 'visual' | 'hybrid' | 'keyword'
}
const suggestions = [
  'What caused the KeyError in pandas, and how was it fixed?',
  'Where is the confusion matrix displayed?',
  'Compare the KeyError fixes in both videos.',
  'How do I safely read an absent field from a mapping?',
  'How can I keep track of positions and values while iterating?',
]
const questionLabel = (q: string) => q.replace(/\?$/, '') + '?'
const colors = ['#10796f', '#7a54b5', '#bd6732']
function formatted(text: string) {
  return text
    .split(/(\b\w+\.\w+\(\)|\b\w+_\w+\b|\b\w+Error\b|\benumerate\b)/g)
    .map((p, i) => (i % 2 ? <code key={i}>{p}</code> : p))
}
type Props = {
  videos: Video[]
  features: Features
  saved: Hit[]
  toggle: (h: Hit) => void
  notice: (s: string) => void
}
export function Ask({ videos, features, saved, toggle, notice }: Props) {
  const [thread, setThread] = useState<Turn[]>(() =>
    demo ? [demo.answers[0]] : [],
  )
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [route, setRoute] = useState('auto')
  const [scope, setScope] = useState('')
  const [error, setError] = useState('')
  const [pick, setPick] = useState<Selection | null>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const active = useRef<AbortController>()
  const last = thread.at(-1)
  const answer = useRef<HTMLDivElement>(null)
  const first = last?.sources[0]
  const initial =
    videos.find((v) => v.id === scope) ||
    videos.find((v) => v.id === 'pandas') ||
    videos[0]
  const target = useMemo(
    () =>
      pick ||
      (first
        ? { id: first.video_id, time: first.start, cue: first.id, play: false }
        : null),
    [pick, first],
  )
  const current = videos.find((v) => v.id === target?.id) || initial
  const [initialTarget, setInitialTarget] = useState<Selection>(() => ({
    id: initial?.id || '',
    time: initial?.id === 'pandas' ? 7 : 0,
    play: false,
  }))
  useEffect(() => () => active.current?.abort(), [])
  function reset(next: string) {
    active.current?.abort()
    setBusy(false)
    setScope(next)
    setThread([])
    setText('')
    setPick(null)
    setError('')
    const v = videos.find((v) => v.id === next) || videos[0]
    setInitialTarget({ id: v?.id || '', time: 0, play: false })
    input.current?.focus()
  }
  async function send(question: string, recorded?: Turn) {
    if (!question.trim() || busy) return
    setBusy(true)
    setError('')
    setText('')
    const controller = new AbortController()
    active.current = controller
    try {
      const reply =
        recorded ??
        (await api<Turn>('/api/ask', {
          method: 'POST',
          signal: controller.signal,
          headers: {
            'Content-Type': 'application/json',
            'X-ReelKosha': 'local',
          },
          body: JSON.stringify({
            question: question.trim(),
            video: scope,
            visual: route === 'auto' ? undefined : route === 'visual',
            session: last?.session || '',
          }),
        }))
      if (controller.signal.aborted) return
      setThread((prev) => [...prev.slice(-7), { ...reply, question }])
      const cue = reply.sources[0]
      if (cue)
        setPick({ id: cue.video_id, time: cue.start, play: false, cue: cue.id })
      requestAnimationFrame(() => {
        if (answer.current && answer.current.getBoundingClientRect().top < 0)
          answer.current.scrollIntoView({ block: 'start', behavior: 'smooth' })
      })
    } catch (e) {
      if (!controller.signal.aborted) {
        setError((e as Error).message)
        setText(question)
      }
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }
  function jump(h: Hit) {
    setPick({ id: h.video_id, time: h.start, cue: h.id, play: true })
    if (window.innerWidth <= 850)
      requestAnimationFrame(() =>
        document
          .querySelector('#watch')
          ?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
      )
  }
  const citation = (h: Hit) => (
    <button
      key={h.video_id + ':' + h.id}
      className={
        'stamp ' +
        (target?.id === h.video_id && target.cue === h.id ? 'selected' : '')
      }
      title={h.title + ' · ' + h.text}
      aria-label={'Play ' + h.title + ' at ' + clock(h.start)}
      onClick={() => jump(h)}
    >
      <CirclePlay />
      {clock(h.start)}
    </button>
  )
  const mode =
    last?.mode === 'vision'
      ? demo
        ? 'Recorded vision answer'
        : 'Vision answer'
      : last?.mode === 'frames'
        ? 'Visual matches'
        : last?.mode === 'extractive'
          ? 'Source excerpts'
          : last?.mode === 'abstain'
            ? 'Insufficient evidence'
            : demo
              ? 'Recorded Qwen answer'
              : last?.mode === 'gguf'
                ? 'Local Qwen answer'
                : 'Ollama answer'
  const examples = demo?.answers.filter(
    (r) =>
      r.question !== last?.question &&
      (!r.followup || last?.question === demo?.answers[0].question),
  )
  const submit = (e: FormEvent) => {
    e.preventDefault()
    void send(text)
  }
  return (
    <section className="ask-page">
      <div className="ask-header">
        <div>
          <h1>Ask your videos</h1>
          <span className="status-line">
            <i />
            {demo
              ? 'Recorded examples · 4 sample videos'
              : (features.retrieval === 'hybrid'
                  ? 'Hybrid search'
                  : 'Keyword search') +
                ' · ' +
                (features.database === 'postgresql' ? 'PostgreSQL' : 'SQLite') +
                ' · ' +
                (features.llm === 'extractive'
                  ? 'Source excerpts'
                  : features.llm === 'gguf'
                    ? 'Local model'
                    : 'Ollama')}
          </span>
        </div>
        {!demo && (
          <label className="filter ask-filter">
            <VideoIcon />
            <span>
              {videos.find((v) => v.id === scope)?.title || 'All videos'}
            </span>
            <ChevronDown />
            <select
              aria-label="Ask about a video"
              value={scope}
              onChange={(e) => reset(e.target.value)}
            >
              <option value="">All videos</option>
              {videos.map((v) => (
                <option value={v.id} key={v.id}>
                  {v.title}
                </option>
              ))}
            </select>
          </label>
        )}
        {!demo && (
          <button className="secondary new-thread" onClick={() => reset(scope)}>
            <MessageSquarePlus />
            New chat
          </button>
        )}
      </div>
      <div className="workspace ask-grid">
        <section className="dialogue" ref={answer}>
          {thread.length > 1 && (
            <details className="history">
              <summary>Earlier questions ({thread.length - 1})</summary>
              {thread.slice(0, -1).map((turn, i) => (
                <article key={i}>
                  <strong>{turn.question}</strong>
                  {turn.claims.map((c, j) => (
                    <p key={j}>
                      {formatted(c.text)}{' '}
                      {c.sources.map((n) => citation(turn.sources[n - 1]))}
                    </p>
                  ))}
                  {!turn.claims.length && <small>{turn.notice}</small>}
                </article>
              ))}
            </details>
          )}
          {!last ? (
            <div className="start">
              <div className="start-icon">
                <Sparkles />
              </div>
              <h2>Find the explanation behind a moment</h2>
              <p>
                Ask about a concept, compare examples or trace a fix. Play any
                citation to check the original clip.
              </p>
              <div className="quick-label">Try a question</div>
              {suggestions.map((q) => (
                <button key={q} disabled={busy} onClick={() => send(q)}>
                  {q}
                  <ArrowUpRight />
                </button>
              ))}
            </div>
          ) : (
            <div className="response" aria-live="polite">
              <div className="question">
                {last.followup && <CornerDownRight />}
                <h2>{last.question}</h2>
              </div>
              <div className="answer-body">
                <div className="mode">
                  <img src={logo} alt="" />
                  {mode}
                </div>
                {last.claims.map((c, j) => (
                  <p key={j}>
                    {formatted(c.text)}{' '}
                    {c.sources.map((n) => citation(last.sources[n - 1]))}
                  </p>
                ))}
                {last.notice && <p className="explain">{last.notice}</p>}
              </div>
              {!!last.sources.length && (
                <div className="proof">
                  <div className="quick-label">
                    Video evidence <span>{last.sources.length}</span>
                  </div>
                  {last.sources.map((h) => (
                    <button
                      key={h.video_id + ':' + h.id}
                      onClick={() => jump(h)}
                      title={h.text}
                      className={
                        'proof-row ' +
                        (target?.id === h.video_id && target.cue === h.id
                          ? 'active'
                          : '')
                      }
                    >
                      {h.frame !== undefined ? (
                        <img
                          className="proof-img"
                          src={thumbnail(h)}
                          alt={'Frame at ' + clock(h.frame_time ?? h.start)}
                        />
                      ) : (
                        <i
                          style={{
                            background:
                              colors[
                                Math.max(
                                  0,
                                  videos.findIndex((v) => v.id === h.video_id),
                                ) % 3
                              ],
                          }}
                        />
                      )}
                      <span>
                        <b>{h.title}</b>
                        <em>{h.text}</em>
                      </span>
                      <time>
                        <CirclePlay />
                        {clock(h.start)}
                      </time>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
          {busy && (
            <div className="waiting" role="status">
              <LoaderCircle className="spin" />
              Checking the video evidence…
            </div>
          )}
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          {demo ? (
            <div className="recordings">
              <div className="quick-label">Explore another example</div>
              {examples?.map((r, i) => (
                <button
                  className="sample-question"
                  key={i}
                  onClick={() => send(r.question, r)}
                >
                  {r.followup && <CornerDownRight />}
                  {r.question}
                  <ChevronRight />
                </button>
              ))}
              <small>
                These answers are recorded examples. Use Search for your own
                keywords or run the full app to ask new questions.
              </small>
            </div>
          ) : (
            <div className="ask-input">
              {last && (
                <div className="suggestion-list">
                  {(last.retrieval === 'visual'
                    ? ['Show the line chart', 'Where is the network diagram?']
                    : last.mode === 'abstain'
                      ? suggestions.slice(0, 2)
                      : [
                          'Why did it happen?',
                          'How did they fix it?',
                          'Did it work?',
                        ]
                  )
                    .filter((q) => q !== last.question)
                    .map((q) => (
                      <button key={q} disabled={busy} onClick={() => send(q)}>
                        {questionLabel(q)}
                      </button>
                    ))}
                </div>
              )}
              <div className="evidence-choice">
                <label>
                  Search in{' '}
                  <select
                    aria-label="Question evidence"
                    value={route}
                    onChange={(e) => setRoute(e.target.value)}
                  >
                    <option value="auto">Auto</option>
                    <option value="visual">Visual scenes</option>
                    <option value="text">Transcript and OCR</option>
                  </select>
                </label>
              </div>
              <form onSubmit={submit}>
                <textarea
                  ref={input}
                  value={text}
                  rows={2}
                  maxLength={300}
                  aria-label="Question"
                  placeholder={
                    last
                      ? 'Ask a follow-up question…'
                      : 'Ask a question about your videos…'
                  }
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => {
                    if (
                      e.key === 'Enter' &&
                      !e.shiftKey &&
                      !e.nativeEvent.isComposing
                    ) {
                      e.preventDefault()
                      void send(text)
                    }
                  }}
                />
                <button
                  className="primary"
                  disabled={busy || !text.trim()}
                  aria-label="Send question"
                >
                  <ArrowUp />
                </button>
              </form>
              <small>
                {features.vision
                  ? 'Visual questions send selected frames to ' +
                    features.vision +
                    '.'
                  : 'Visual questions return matching frames.'}{' '}
                Check the cited evidence.
              </small>
            </div>
          )}
        </section>
        {current && (
          <Player
            key={current.id}
            video={current}
            selection={target ?? initialTarget}
            saved={saved}
            toggle={toggle}
            notice={notice}
          />
        )}
      </div>
    </section>
  )
}
