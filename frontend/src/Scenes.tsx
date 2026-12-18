import { useEffect, useState, useRef, useMemo } from 'react'
import {
  ArrowRight,
  ArrowLeftRight,
  Bookmark,
  ChevronDown,
  ChevronRight,
  ChevronLeft,
  ScanSearch,
  Expand,
  Search,
  X,
  Video as Movie,
  Sparkles,
  LoaderCircle,
  Layers3,
  ListVideo,
  ArrowUp,
  Image as ImageIcon,
} from 'lucide-react'
import {
  api,
  clock,
  Features,
  frameURL,
  Hit,
  Scene,
  Selection,
  Video,
} from './api'
import { demo } from './demo'
import { Modal } from './Upload'
import Player from './Player'
import type { Turn } from './Ask'
import './scenes.css'

type Props = {
  videos: Video[]
  features: Features
  saved: Hit[]
  toggle: (h: Hit) => void
  notice: (s: string) => void
}
type Data = { results: Scene[]; total: number; has_more: boolean }
type Review = { scene: Scene; previous?: Scene }
const examples = [
  'Confusion matrix',
  'Bar chart',
  'Network diagram',
  'KeyError',
  'str.strip()',
]
const byFrame = (s: Scene) => frameURL(s.video_id, s.frame)

function Inspector({
  review,
  close,
  vision,
  seek,
}: {
  review: Review
  close: () => void
  vision?: string
  seek: (s: Scene) => void
}) {
  const { scene, previous } = review
  const [question, setQuestion] = useState('')
  const [response, setResponse] = useState<Turn>()
  const [waiting, setWaiting] = useState(false)
  const [error, setError] = useState('')
  const controller = useRef<AbortController>()
  useEffect(() => () => controller.current?.abort(), [])
  const request = async (q: string) => {
    if (!q.trim() || waiting) return
    const job = new AbortController()
    controller.current = job
    setWaiting(true)
    setError('')
    setResponse(undefined)
    try {
      const data = await api<Turn>('/api/inspect', {
        method: 'POST',
        signal: job.signal,
        headers: { 'X-ReelKosha': 'local', 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: q.trim(),
          video: scene.video_id,
          frame: scene.frame,
          compare: !!previous,
        }),
      })
      setResponse(data)
    } catch (e) {
      if (!job.signal.aborted) setError((e as Error).message)
    } finally {
      if (!job.signal.aborted) setWaiting(false)
    }
  }
  return (
    <Modal title={previous ? 'Compare scenes' : 'Inspect frame'} close={close}>
      <div className="inspector">
        <div className={'snapshot-grid ' + (previous ? 'pair' : '')}>
          {(previous ? [previous, scene] : [scene]).map((s, i) => (
            <figure key={s.frame}>
              <img src={byFrame(s)} alt={s.heading} />
              <figcaption>
                <b>{previous ? (i ? 'After' : 'Before') : s.title}</b>
                <button
                  onClick={() => {
                    close()
                    seek(s)
                  }}
                >
                  Go to {clock(s.start)} <ArrowRight />
                </button>
              </figcaption>
            </figure>
          ))}
        </div>
        {previous && (
          <small>
            {scene.change}% of sampled pixels changed between these frames.
          </small>
        )}
        {scene.context && (
          <p className="align-text">
            <b>Transcript</b> {scene.context}
          </p>
        )}
        {previous && scene.diff ? (
          <details open className="screen-lines">
            <summary>Screen text changes · OCR estimate</summary>
            <pre>
              {scene.diff.split('\n').map((l, i) => (
                <span
                  key={i}
                  className={l.startsWith('+') ? 'added' : 'removed'}
                >
                  {l}
                </span>
              ))}
            </pre>
          </details>
        ) : (
          scene.ocr && (
            <details className="screen-lines">
              <summary>Read screen text · OCR estimate</summary>
              <pre>{scene.ocr}</pre>
            </details>
          )
        )}
        {vision ? (
          <div className="inspect-ask">
            <form
              onSubmit={(e) => {
                e.preventDefault()
                void request(question)
              }}
            >
              <Sparkles />
              <input
                aria-label="Ask about these frames"
                placeholder={
                  previous
                    ? 'What changed between these frames?'
                    : 'Ask about this frame…'
                }
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                maxLength={300}
              />
              <button
                className="primary"
                aria-label="Ask vision model"
                disabled={waiting || !question.trim()}
              >
                <ArrowUp />
              </button>
            </form>
            {waiting ? (
              <p role="status">
                <LoaderCircle className="spin" /> Inspecting the screenshot…
              </p>
            ) : response ? (
              <>
                <p>{response.claims.map((c) => c.text).join(' ')}</p>
                <small>{response.notice}</small>
              </>
            ) : (
              <small>
                Images and nearby text go to your configured vision model,{' '}
                {vision}.
              </small>
            )}
            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}
          </div>
        ) : (
          <small className="off-note">
            {demo
              ? 'Run the full project with vision enabled to ask about these frames.'
              : 'Launch Start-With-Vision.cmd to ask questions about these frames.'}
          </small>
        )}
      </div>
    </Modal>
  )
}

export default function Scenes({
  videos,
  features,
  saved,
  toggle,
  notice,
}: Props) {
  const [scope, setScope] = useState('')
  const [draft, setDraft] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  const [data, setData] = useState<Data>()
  const [pick, setPick] = useState<Scene>()
  const [timeline, setTimeline] = useState<Scene[]>([])
  const [time, setTime] = useState(0)
  const [review, setReview] = useState<Review>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [revision, setRevision] = useState(0)
  const list = useRef<HTMLDivElement>(null)
  const ref = useRef<HTMLInputElement>(null)
  const counts = videos.map((v) => v.id + ':' + v.frames).join(',')
  const focus = (s: Scene | undefined) => {
    setPick(s)
    setTime(s?.start ?? 0)
  }
  const search = (q: string) => {
    setDraft(q)
    setQuery(q.trim())
    setPage(0)
    setRevision((x) => x + 1)
  }
  useEffect(() => {
    const ac = new AbortController()
    setBusy(true)
    setError('')
    const params = new URLSearchParams({
      q: query,
      video: scope,
      offset: String(page * 40),
      limit: '40',
    })
    api<Data>('/api/scenes?' + params, { signal: ac.signal })
      .then((result) => {
        if (ac.signal.aborted) return
        setData(result)
        focus(result.results[0])
        setBusy(false)
        if (list.current) list.current.scrollTop = 0
      })
      .catch((e) => {
        if (!ac.signal.aborted) {
          setBusy(false)
          setError(e.message)
        }
      })
    return () => ac.abort()
  }, [scope, query, counts, page, revision])
  const id = pick?.video_id
  useEffect(() => {
    setTimeline([])
    if (!id) return
    const ac = new AbortController()
    api<Data>('/api/scenes?limit=480&video=' + encodeURIComponent(id), {
      signal: ac.signal,
    })
      .then((result) => {
        if (!ac.signal.aborted) setTimeline(result.results)
      })
      .catch((e) => {
        if (!ac.signal.aborted) setError(e.message)
      })
    return () => ac.abort()
  }, [id, counts])
  const selection = useMemo<Selection | undefined>(
    () =>
      pick && {
        id: pick.video_id,
        time: pick.start,
        play: false,
        cue: pick.id,
      },
    [pick],
  )
  const current = videos.find((v) => v.id === id)
  const scene =
    timeline.findLast((s) => s.video_id === id && s.start <= time + 0.001) ??
    pick
  const prev = scene && timeline[scene.frame - 1]
  const next = scene && timeline[scene.frame + 1]
  const pinned = saved.some((x) => x.video_id === id && x.id === scene?.id)
  const select = (s: Scene) => {
    focus({ ...s })
    if (window.innerWidth <= 850)
      document
        .querySelector('.scene-focus')
        ?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }
  const pause = () =>
    document.querySelector<HTMLVideoElement>('.scene-focus video')?.pause()
  return (
    <section className="scenes-page">
      <div className="scene-title">
        <h1>Visual search</h1>
        <span>
          <i />
          {demo
            ? 'Indexed samples'
            : features.clip
              ? 'CLIP enabled'
              : 'Frame labels & text'}
          {features.vision ? ' · Vision enabled' : ''}
        </span>
      </div>
      <form
        className="searchbar"
        onSubmit={(e) => {
          e.preventDefault()
          search(draft)
        }}
      >
        <ScanSearch className="lens" />
        <input
          ref={ref}
          aria-label="Search scenes"
          placeholder={demo ? 'Search frames or code…' : 'Describe a scene…'}
          value={draft}
          maxLength={300}
          onChange={(e) => setDraft(e.target.value)}
        />
        {(draft || query) && (
          <button
            className="icon clear"
            type="button"
            aria-label="Clear visual search"
            onClick={() => {
              search('')
              ref.current?.focus()
            }}
          >
            <X />
          </button>
        )}
        <label className="filter">
          <Movie />
          <span>
            {videos.find((v) => v.id === scope)?.title || 'All videos'}
          </span>
          <ChevronDown />
          <select
            aria-label="Filter scenes by video"
            value={scope}
            onChange={(e) => {
              setScope(e.target.value)
              search(draft)
            }}
          >
            <option value="">All videos</option>
            {videos.map((v) => (
              <option key={v.id} value={v.id}>
                {v.title}
              </option>
            ))}
          </select>
        </label>
        <button className="primary submit" aria-label="Find scenes">
          Search {busy ? <LoaderCircle className="spin" /> : <ArrowRight />}
        </button>
      </form>
      <div className="scene-tries">
        <span>Try</span>
        {examples.map((ex) => (
          <button
            key={ex}
            aria-pressed={query === ex}
            onClick={() => {
              setScope('')
              search(ex)
            }}
          >
            {ex}
          </button>
        ))}
      </div>
      {error && (
        <p role="alert" className="error">
          {error} <button onClick={() => search(query)}>Retry</button>
        </p>
      )}
      {!data && !error ? (
        <div className="empty">
          <LoaderCircle className="spin" /> Loading scenes…
        </div>
      ) : !scene || !current || !selection ? (
        <div className="empty">
          <Search />
          <h2>No matching scenes</h2>
          <p>Try a different description or check the video filter.</p>
          <button
            className="secondary"
            onClick={() => {
              setScope('')
              search('')
            }}
          >
            Browse all scenes
          </button>
        </div>
      ) : (
        <div className="scene-grid">
          <div className="scene-focus">
            <Player
              key={current.id}
              compact
              onClock={setTime}
              video={current}
              selection={selection}
              saved={saved}
              toggle={toggle}
              notice={notice}
            />
            <div className="scene-foot">
              <div className="scene-details">
                <div className="scene-info">
                  <div>
                    <span className="scene-num">
                      SCENE {String(scene.frame + 1).padStart(2, '0')}
                    </span>
                    <span className="scene-stamp">
                      {clock(scene.start)} – {clock(scene.end)}
                    </span>
                  </div>
                  <h2>{scene.heading}</h2>
                  <span className="scene-video">
                    <Movie /> {scene.title}
                  </span>
                </div>
                <button
                  className={'icon ' + (pinned ? 'pinned' : '')}
                  title={pinned ? 'Unsave scene' : 'Save scene'}
                  onClick={() => toggle(scene)}
                >
                  <Bookmark fill={pinned ? 'currentColor' : 'none'} />
                </button>
              </div>
              <div className="scene-actions">
                <button
                  className="primary"
                  onClick={() => {
                    pause()
                    setReview({ scene })
                  }}
                >
                  <Expand />
                  Inspect frame
                </button>
                <button
                  className="secondary"
                  disabled={!prev}
                  title={
                    prev
                      ? 'Compare to previous scene'
                      : 'Choose a later scene to compare'
                  }
                  onClick={() => {
                    pause()
                    setReview({ scene, previous: prev })
                  }}
                >
                  <ArrowLeftRight />
                  Compare
                </button>
                <div className="stepper">
                  <button
                    className="icon"
                    disabled={!prev}
                    title="Previous scene"
                    onClick={() => prev && select(prev)}
                  >
                    <ChevronLeft />
                  </button>
                  <button
                    className="icon"
                    disabled={!next}
                    title="Next scene"
                    onClick={() => next && select(next)}
                  >
                    <ChevronRight />
                  </button>
                </div>
              </div>
            </div>
          </div>
          <section className="scene-panel">
            <div className="panel-head">
              <ListVideo />
              <h2>{query ? 'Matching scenes' : 'All scenes'}</h2>
              <span>{data?.total}</span>
              {query && (
                <button className="reset-scenes" onClick={() => search('')}>
                  Clear
                </button>
              )}
            </div>
            <div ref={list} className="scene-list">
              {data?.results.map((s) => {
                const active =
                  s.video_id === scene.video_id && scene.frame === s.frame
                return (
                  <button
                    className={'scene-row ' + (active ? 'selected' : '')}
                    key={s.video_id + s.id}
                    aria-pressed={active}
                    onClick={() => select(s)}
                  >
                    <div>
                      <img loading="lazy" alt="" src={byFrame(s)} />
                      <time>{clock(s.start)}</time>
                    </div>
                    <span>
                      <b>{s.heading}</b>
                      <em>{s.title}</em>
                      <small>
                        {s.match ? (
                          <Search />
                        ) : s.stage === 'context' ? (
                          <ImageIcon />
                        ) : (
                          <Layers3 />
                        )}
                        {s.match || (s.context ? s.label : 'Visual only')}
                      </small>
                    </span>
                  </button>
                )
              })}
            </div>
            {(!!page || data?.has_more) && (
              <div className="pagination">
                <button disabled={!page} onClick={() => setPage(page - 1)}>
                  Previous
                </button>
                <small>Page {page + 1}</small>
                <button
                  disabled={!data?.has_more}
                  onClick={() => setPage(page + 1)}
                >
                  Next
                </button>
              </div>
            )}
          </section>
        </div>
      )}
      {review && (
        <Inspector
          review={review}
          vision={features.vision}
          close={() => setReview(undefined)}
          seek={select}
        />
      )}
    </section>
  )
}
