import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Search,
  ScanSearch,
  MessagesSquare,
  Library,
  Bookmark,
  CircleHelp,
  Upload as UploadIcon,
  X,
  ChevronDown,
  ArrowDownWideNarrow,
  ArrowRight,
  Play,
  LoaderCircle,
  Trash2,
  TriangleAlert,
  CircleCheck,
  RotateCcw,
  MessageSquareText,
  FolderOpen,
  Video as VideoIcon,
} from 'lucide-react'
import {
  api,
  clock,
  Features,
  Hit,
  loadLibrary,
  media,
  Selection,
  sourceNames,
  thumbnail,
  stored,
  Video,
} from './api'
import Player from './Player'
import Upload, { Modal } from './Upload'
import { demo, logo } from './demo'
import './style.css'
import { Ask } from './Ask'

import Scenes from './Scenes'
const pages = {
  Scenes: ScanSearch,
  Ask: MessagesSquare,
  Search,
  Library,
  Saved: Bookmark,
}
type Page = keyof typeof pages
const roles = {
  error: ['Error', TriangleAlert],
  fix: ['Fix', CircleCheck],
  rerun: ['Rerun', RotateCcw],
  context: ['Mention', MessageSquareText],
} as const
const starters = [
  'KeyError',
  'Fix the KeyError caused by a trailing space',
  'Where is the cell rerun successfully?',
  'IndexError',
  'dict.get()',
]
const params = new URLSearchParams(location.search)
const direct = params.get('video')
function mark(text: string, query: string) {
  const terms = (query.match(/[\p{L}\p{N}_]+/gu) || []).filter(
    (w) =>
      w.length > 2 &&
      !/^(the|and|where|why|how|what|does|from|for|with|was|can|that|this|when|instructor)$/i.test(
        w,
      ),
  )
  if (!terms.length) return text
  const exp = new RegExp(
    '(' + terms.map((w) => w.replace(/error$/i, '\\s*error')).join('|') + ')',
    'gi',
  )
  return text
    .split(exp)
    .map((part, i) => (i % 2 ? <mark key={i}>{part}</mark> : part))
}

function App() {
  const [page, setPage] = useState<Page>(direct ? 'Library' : 'Scenes')
  const [videos, setVideos] = useState<Video[]>([])
  const [features, setFeatures] = useState<Features>({
    speech: false,
    ocr: false,
    model: '',
  })
  const [ready, setReady] = useState(false)
  const [draft, setDraft] = useState('KeyError')
  const [query, setQuery] = useState('KeyError')
  const [filter, setFilter] = useState('')
  const [sort, setSort] = useState('Relevance')
  const [hits, setHits] = useState<Hit[]>([])
  const [more, setMore] = useState(false)
  const [loading, setLoading] = useState(false)
  const [saved, setSaved] = useState<Hit[]>(() => stored<Hit[]>('rk-saved', []))
  const [selection, setSelection] = useState<Selection | null>(null)
  const [dialog, setDialog] = useState<'upload' | 'help' | null>(null)
  const [remove, setRemove] = useState<Video | null>(null)
  const [toast, setToast] = useState('')
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const timeout = useRef<number>()
  const field = useRef<HTMLInputElement>(null)
  const link = useRef(direct)
  const current = videos.find(
    (v) => v.id === selection?.id && v.status === 'ready',
  )
  const readyVideos = videos.filter((v) => v.status === 'ready')
  const indexing = videos.some(
    (v) => v.indexing_frames || ['queued', 'indexing'].includes(v.status),
  )
  const list =
    page === 'Saved'
      ? saved.filter((h) => readyVideos.some((v) => v.id === h.video_id))
      : hits
  const results =
    sort === 'Timestamp' && page === 'Search'
      ? [...list].sort((a, b) => a.start - b.start)
      : list
  const notice = (s: string) => {
    setToast(s)
    clearTimeout(timeout.current)
    timeout.current = window.setTimeout(() => setToast(''), 2500)
  }
  const refresh = async () => {
    try {
      const data = await loadLibrary()
      setVideos(data.videos)
      setFeatures(data.features)
      setReady(true)
      setError('')
      if (link.current) {
        const video = data.videos.find(
          (v) => v.id === link.current && v.status === 'ready',
        )
        if (video)
          setSelection({
            id: video.id,
            time: Math.min(
              video.duration,
              Math.max(0, Number(params.get('t')) || 0),
            ),
            play: false,
            cue: Number(params.get('cue')),
          })
        else notice('This video is unavailable.')
        link.current = null
      }
    } catch (e) {
      setError('Could not load videos. Check that the local server is running.')
    }
  }
  useEffect(() => {
    void refresh()
  }, [])
  useEffect(() => {
    if (indexing) {
      const t = setInterval(refresh, 1800)
      return () => clearInterval(t)
    }
  }, [indexing])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (
        e.key === '/' &&
        page === 'Search' &&
        !dialog &&
        document.activeElement?.tagName !== 'INPUT'
      ) {
        e.preventDefault()
        field.current?.focus()
        field.current?.select()
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [page, dialog])
  useEffect(() => {
    if (page !== 'Search' || !ready) return
    if (!query.trim()) {
      setHits([])
      setSelection(null)
      setLoading(false)
      return
    }
    const controller = new AbortController()
    setLoading(true)
    const arguments_ = new URLSearchParams({
      q: query,
      video: filter,
      mode: 'hybrid',
    })
    api<{ results: Hit[]; has_more: boolean }>('/api/search?' + arguments_, {
      signal: controller.signal,
    })
      .then((data) => {
        if (controller.signal.aborted) return
        setHits(data.results)
        setMore(data.has_more)
        setLoading(false)
        setError('')
        const h = data.results[0]
        setSelection(
          h ? { id: h.video_id, time: h.start, play: false, cue: h.id } : null,
        )
      })
      .catch((e) => {
        if (!controller.signal.aborted) {
          setError(e.message)
          setLoading(false)
        }
      })
    return () => controller.abort()
  }, [query, filter, page, ready, revision, readyVideos.length])
  function navigate(next: Page) {
    if (!demo && location.search) history.replaceState(null, '', '/')
    setPage(next)
    if (next === 'Library') {
      const first = readyVideos[0]
      setSelection(first ? { id: first.id, time: 0, play: false } : null)
    }
    if (next === 'Saved') {
      const first = saved.find((h) =>
        readyVideos.some((v) => v.id === h.video_id),
      )
      setSelection(
        first
          ? {
              id: first.video_id,
              time: first.start,
              play: false,
              cue: first.id,
            }
          : null,
      )
    }
    if (next === 'Search') setRevision((r) => r + 1)
    window.scrollTo(0, 0)
  }
  function ask(q: string) {
    setDraft(q)
    setQuery(q.trim())
    setRevision((r) => r + 1)
    setPage('Search')
    setDialog(null)
    if (!demo && location.search) history.replaceState(null, '', '/')
  }
  const choose = (id: string, time = 0, cue?: number) => {
    if (!demo && location.search) history.replaceState(null, '', '/')
    setSelection({ id, time, play: true, cue })
    if (window.innerWidth <= 850)
      window.setTimeout(
        () =>
          document
            .querySelector('#watch')
            ?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
        50,
      )
  }
  const saveAll = (items: Hit[]) => {
    setSaved(items)
    try {
      localStorage.setItem('rk-saved', JSON.stringify(items))
    } catch {
      notice('Bookmarks will only last for this session.')
    }
  }
  const toggle = (h: Hit) => {
    const rest = saved.filter((x) => x.id !== h.id || x.video_id !== h.video_id)
    const exists = rest.length !== saved.length
    notice(exists ? 'Removed from saved moments' : 'Moment saved')
    saveAll(exists ? rest : [h, ...saved])
    if (exists && page === 'Saved' && h.id === selection?.cue) {
      const first = rest[0]
      setSelection(
        first
          ? {
              id: first.video_id,
              time: first.start,
              play: false,
              cue: first.id,
            }
          : null,
      )
    }
  }
  async function deleteVideo() {
    if (!remove) return
    try {
      await api('/api/videos/' + remove.id, { method: 'DELETE' })
      if (selection?.id === remove.id) setSelection(null)
      if (filter === remove.id) setFilter('')
      saveAll(saved.filter((s) => s.video_id !== remove.id))
      setRemove(null)
      await refresh()
      notice('Video removed')
    } catch (e) {
      notice((e as Error).message)
      setRemove(null)
    }
  }
  const count = new Set(results.map((h) => h.video_id)).size
  const isSearch = page === 'Search'
  const isLibrary = page === 'Library'
  return (
    <>
      <header>
        <div className="shell top">
          <button className="logo" onClick={() => navigate('Scenes')}>
            <img src={logo} alt="" />
            ReelKosha
          </button>
          <nav>
            {(Object.keys(pages) as Page[]).map((name) => {
              const Icon = pages[name]
              return (
                <button
                  key={name}
                  className={page === name ? 'active' : ''}
                  onClick={() => navigate(name)}
                >
                  <Icon />
                  {name}
                  {name === 'Library' && indexing && (
                    <LoaderCircle className="spin" />
                  )}
                </button>
              )
            })}
          </nav>
          <button
            className="icon help"
            title="Quick guide"
            onClick={() => setDialog('help')}
          >
            <CircleHelp />
          </button>
          {demo ? (
            <span className="demo-tag">Sample library</span>
          ) : (
            <button
              className="primary upload"
              onClick={() => setDialog('upload')}
              disabled={!ready}
            >
              <UploadIcon />
              Upload<span> video</span>
            </button>
          )}
        </div>
      </header>
      <main className="shell">
        {page === 'Scenes' ? (
          ready ? (
            <Scenes
              videos={readyVideos}
              features={features}
              saved={saved}
              toggle={toggle}
              notice={notice}
            />
          ) : null
        ) : page === 'Ask' ? (
          ready ? (
            <Ask
              videos={readyVideos}
              features={features}
              saved={saved}
              toggle={toggle}
              notice={notice}
            />
          ) : null
        ) : isSearch ? (
          <form
            className="searchbar"
            onSubmit={(e) => {
              e.preventDefault()
              ask(draft)
            }}
          >
            <Search className="lens" />
            <input
              ref={field}
              maxLength={300}
              aria-label="Search your videos"
              value={draft}
              placeholder="Ask a question or search for a term"
              onChange={(e) => setDraft(e.target.value)}
            />
            {draft ? (
              <button
                type="button"
                className="icon clear"
                title="Clear search"
                onClick={() => {
                  ask('')
                  field.current?.focus()
                }}
              >
                <X />
              </button>
            ) : (
              <kbd>/</kbd>
            )}
            <label className="filter">
              <VideoIcon />
              <span>
                {videos.find((v) => v.id === filter)?.title || 'All videos'}
              </span>
              <ChevronDown />
              <select
                aria-label="Filter by video"
                value={filter}
                onChange={(e) => {
                  setFilter(e.target.value)
                  ask(draft)
                }}
              >
                <option value="">All videos</option>
                {readyVideos.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.title}
                  </option>
                ))}
              </select>
            </label>
            <button className="primary submit" aria-label="Search videos">
              Search
              <ArrowRight />
            </button>
          </form>
        ) : (
          <h1>{isLibrary ? 'Video library' : 'Saved moments'}</h1>
        )}
        {error && (
          <p className="error" role="alert">
            {error}{' '}
            <button
              onClick={() => {
                void refresh()
                setRevision((i) => i + 1)
              }}
            >
              Retry
            </button>
          </p>
        )}
        {!ready && !error ? (
          <div className="empty">
            <LoaderCircle className="spin" />
            Loading videos…
          </div>
        ) : page === 'Ask' || page === 'Scenes' ? null : (
          <div className={'workspace ' + (!current ? 'solo' : '')}>
            <section className="list">
              {isLibrary ? (
                <>
                  <div className="summary">
                    <h2>{videos.length} videos</h2>
                    <span>·</span> {readyVideos.length} indexed
                  </div>
                  {videos.map((v) => (
                    <div
                      key={v.id}
                      className={
                        'item video-item ' +
                        (selection?.id === v.id ? 'chosen' : '')
                      }
                    >
                      <button
                        className="hit"
                        onClick={() => choose(v.id)}
                        disabled={v.status !== 'ready'}
                      >
                        <div className="thumb">
                          <img src={media(v.id, 'poster')} alt="" />
                          <time>{clock(v.duration)}</time>
                        </div>
                        <div className="desc">
                          <h3>{v.title}</h3>
                          <p>
                            {v.status === 'ready'
                              ? (v.sample ? 'Sample · ' : '') +
                                (v.frames || 0) +
                                ' scenes' +
                                (v.count
                                  ? ' · ' +
                                    v.count +
                                    ' moments · ' +
                                    v.sources
                                      ?.split(',')
                                      .map(
                                        (k) =>
                                          sourceNames[
                                            k as keyof typeof sourceNames
                                          ],
                                      )
                                      .join(' + ')
                                  : '')
                              : v.status === 'failed'
                                ? 'Indexing failed'
                                : 'Indexing…'}
                          </p>
                          {v.note && (
                            <small
                              className={v.status === 'failed' ? 'error' : ''}
                            >
                              {v.note}
                            </small>
                          )}
                        </div>
                      </button>
                      {!v.sample && ['ready', 'failed'].includes(v.status) && (
                        <button
                          className="icon bookmark"
                          title="Remove upload"
                          onClick={() => setRemove(v)}
                        >
                          <Trash2 />
                        </button>
                      )}
                    </div>
                  ))}
                </>
              ) : loading ? (
                <div className="empty">
                  <LoaderCircle className="spin" />
                  Searching…
                </div>
              ) : results.length ? (
                <>
                  <div className="summary">
                    <h2>
                      {results.length}
                      {more && isSearch ? '+' : ''} moment
                      {results.length !== 1 ? 's' : ''}
                    </h2>
                    <span>
                      in {count} video{count !== 1 ? 's' : ''}
                    </span>
                    {isSearch && (
                      <label className="sort">
                        <ArrowDownWideNarrow />
                        {sort}
                        <ChevronDown />
                        <select
                          aria-label="Sort by"
                          value={sort}
                          onChange={(e) => setSort(e.target.value)}
                        >
                          <option>Relevance</option>
                          <option>Timestamp</option>
                        </select>
                      </label>
                    )}
                  </div>
                  {results.map((h) => {
                    const [role, Icon] = roles[h.stage]
                    const pinned = saved.some(
                      (x) => x.id === h.id && x.video_id === h.video_id,
                    )
                    return (
                      <div
                        key={h.video_id + h.id}
                        className={
                          'item ' +
                          (h.id === selection?.cue &&
                          selection.id === h.video_id
                            ? 'chosen'
                            : '')
                        }
                      >
                        <button
                          className="hit"
                          onClick={() => choose(h.video_id, h.start, h.id)}
                        >
                          <div className="thumb">
                            <img alt="" src={thumbnail(h)} />
                            <time>
                              <Play fill="white" />
                              {clock(h.start)}
                            </time>
                          </div>
                          <div className="desc">
                            <h3>{h.title}</h3>
                            <p>{mark(h.text, isSearch ? query : '')}</p>
                            <div className="meta">
                              <b className={h.stage}>
                                <Icon />
                                {h.source === 'visual' ? 'Frame' : role}
                              </b>
                              <span>·</span>
                              {sourceNames[h.source]}
                              {h.related_to !== undefined
                                ? ' · Nearby match'
                                : ''}
                            </div>
                          </div>
                        </button>
                        <button
                          className={
                            'icon bookmark ' + (pinned ? 'pinned' : '')
                          }
                          title={pinned ? 'Unsave moment' : 'Save moment'}
                          onClick={() => toggle(h)}
                        >
                          <Bookmark fill={pinned ? 'currentColor' : 'none'} />
                        </button>
                      </div>
                    )
                  })}
                  {more && isSearch && (
                    <small>
                      Showing the top 100 matches. Narrow your search for more
                      detail.
                    </small>
                  )}
                </>
              ) : (
                <div className="empty">
                  {isSearch ? <Search /> : <Bookmark />}
                  <h2>
                    {!isSearch
                      ? 'No saved moments yet'
                      : query
                        ? 'No matching moments'
                        : 'Ask a question. Find the exact moment.'}
                  </h2>
                  <p>
                    {!isSearch
                      ? 'Save a moment with the bookmark beside a search result.'
                      : query
                        ? 'Try a shorter phrase or search all videos.'
                        : 'Search speech, captions and text on screen.'}
                  </p>
                  {isSearch ? (
                    <div className="starters">
                      {starters.map((s) => (
                        <button
                          key={s}
                          onClick={() => {
                            setFilter('')
                            ask(s)
                          }}
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  ) : (
                    <button
                      className="primary"
                      onClick={() => navigate('Search')}
                    >
                      Search videos <ArrowRight />
                    </button>
                  )}
                </div>
              )}
            </section>
            {current && selection ? (
              <Player
                key={current.id}
                video={current}
                selection={selection}
                saved={saved}
                toggle={toggle}
                notice={notice}
              />
            ) : (
              isLibrary && (
                <div className="empty">
                  <FolderOpen />
                  Select a video to watch
                </div>
              )
            )}
          </div>
        )}
      </main>
      {dialog === 'upload' && (
        <Upload
          features={features}
          close={() => setDialog(null)}
          done={() => {
            setDialog(null)
            navigate('Library')
            void refresh()
            notice('Video added to the indexing queue')
          }}
        />
      )}
      {dialog === 'help' && (
        <Modal title="Quick guide" close={() => setDialog(null)}>
          <div className="guide">
            <p>
              Scenes lets you search images, inspect a screenshot or compare two
              consecutive frames. Try “confusion matrix” in the silent
              diagnostics clip. Visual labels are estimates. Use Ask for cited
              answers. Switch to Search to browse individual matches. Press{' '}
              <kbd>/</kbd> to focus search. Choose a result to play from its
              timestamp.
            </p>
            <p>
              Try one of these searches across the three sample Python lessons.
            </p>
            <div className="starters">
              {starters.slice(1).map((s) => (
                <button
                  key={s}
                  onClick={() => {
                    setFilter('')
                    ask(s)
                  }}
                >
                  {s}
                </button>
              ))}
            </div>
            <p>
              Labels such as “Fix” and “Rerun” are inferred from wording. Check
              the clip to verify what happened.
            </p>
            {demo ? (
              <p>
                This offline demo searches stored labels, captions and screen
                text across four videos. The full project includes uploads,
                automatic speech recognition, and screen text indexing.
              </p>
            ) : (
              <p>
                Videos are stored locally. If you configure a remote model it
                may receive images and excerpts. Copied links work while this
                local app is running. Bookmarks live in this browser.
              </p>
            )}
          </div>
        </Modal>
      )}
      {remove && (
        <Modal title="Remove this video?" close={() => setRemove(null)}>
          <p>
            This removes the local copy of “{remove.title}”, its index and its
            saved moments. Your original file stays where it is.
          </p>
          <div className="buttons">
            <button className="secondary" onClick={() => setRemove(null)}>
              Cancel
            </button>
            <button className="primary danger" onClick={deleteVideo}>
              Remove video
            </button>
          </div>
        </Modal>
      )}
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
