import { demo } from './demo'
import React, { useEffect, useRef, useState } from 'react'
import {
  Maximize,
  Minimize,
  Pause,
  Play,
  Volume2,
  VolumeX,
  Bookmark,
  Link2,
  Text,
  Check,
  Monitor,
  Clapperboard,
} from 'lucide-react'
import {
  api,
  Cue,
  clock,
  Hit,
  media,
  Selection,
  Video,
  Scene,
  frameURL,
} from './api'

type Props = {
  compact?: boolean
  onClock?: (t: number) => void
  video: Video
  selection: Selection
  saved: Hit[]
  toggle: (h: Hit) => void
  notice: (s: string) => void
}

export default function Player({
  compact,
  onClock,
  video,
  selection,
  saved,
  toggle,
  notice,
}: Props) {
  const ref = useRef<HTMLVideoElement>(null)
  const viewport = useRef<HTMLDivElement>(null)
  const transcript = useRef<HTMLDivElement>(null)
  const [lines, setLines] = useState<Cue[]>([])
  const [chapters, setChapters] = useState<Scene[]>([])
  const [time, setTime] = useState(selection.time)
  const [playing, setPlaying] = useState(false)
  const [muted, setMuted] = useState(false)
  const [follow, setFollow] = useState(true)
  const [speed, setSpeed] = useState(1)
  const [full, setFull] = useState(false)
  const [error, setError] = useState('')
  const [source, setSource] = useState<'screen' | 'transcript' | 'visual'>(
    'transcript',
  )
  const [copied, setCopied] = useState(false)
  const duration = video.duration
  const screen = lines.filter((l) => l.source === 'screen')
  const spoken = lines.filter((l) => l.source !== 'screen')
  const visible: Cue[] =
    source === 'visual' ? chapters : source === 'screen' ? screen : spoken
  const live = visible.findLast(
    (l) => l.start <= time + 0.025 && l.end > time + 0.025,
  )
  const pinned =
    !!live && saved.some((h) => h.id === live.id && h.video_id === video.id)
  const jump = (t: number, play = false) => {
    const el = ref.current
    if (!el) return
    t = Math.max(0, Math.min(duration, t))
    el.currentTime = t
    setTime(t)
    onClock?.(t)
    if (play)
      el.play().catch(() => {
        if (el.error)
          setError(
            'This browser cannot play this video. Try an H.264 MP4 in Chrome or Edge.',
          )
      })
    else el.pause()
  }
  const playPause = () => {
    const el = ref.current!
    if (!el.paused) el.pause()
    else
      el.play().catch(() =>
        setError('Playback failed. Check the video format.'),
      )
  }
  useEffect(() => {
    const abort = new AbortController()
    if (!compact)
      api<{ results: Scene[] }>(
        '/api/scenes?limit=480&video=' + encodeURIComponent(video.id),
        { signal: abort.signal },
      )
        .then((d) => setChapters(d.results))
        .catch((e) => {
          if (!abort.signal.aborted) notice(e.message)
        })
    if (!compact)
      api<Cue[]>(media(video.id, 'moments'), { signal: abort.signal })
        .then(setLines)
        .catch((e) => {
          if (!abort.signal.aborted) notice(e.message)
        })
    const onFull = () => setFull(!!document.fullscreenElement)
    document.addEventListener('fullscreenchange', onFull)
    return () => {
      abort.abort()
      document.removeEventListener('fullscreenchange', onFull)
    }
  }, [video.id])
  useEffect(() => {
    if (compact) return
    if ((selection.cue ?? 0) < 0 || (!lines.length && chapters.length)) {
      setSource('visual')
      return
    }
    if (!lines.length) return
    const cue = lines.find((l) => l.id === selection.cue)
    setSource(
      cue?.source === 'screen' || !spoken.length ? 'screen' : 'transcript',
    )
  }, [selection, lines, chapters])
  useEffect(() => {
    const el = ref.current!
    const ready = () => jump(selection.time, selection.play)
    if (el.readyState >= 1) ready()
    else el.addEventListener('loadedmetadata', ready, { once: true })
    return () => el.removeEventListener('loadedmetadata', ready)
  }, [selection])
  useEffect(() => {
    const list = transcript.current
    const active = list?.querySelector<HTMLButtonElement>('.now')
    if (follow && list && active) {
      const y = active.offsetTop
      if (
        y + active.offsetHeight > list.scrollTop + list.clientHeight ||
        y < list.scrollTop
      )
        list.scrollTo({ top: y - 48, behavior: 'smooth' })
    }
  }, [live?.id, follow])
  const copyLink = async () => {
    const link = new URL(location.origin + '/')
    link.searchParams.set('video', video.id)
    link.searchParams.set('t', String(Math.floor(time * 1000) / 1000))
    if (live) link.searchParams.set('cue', String(live.id))
    try {
      await navigator.clipboard.writeText(link.href)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
      notice('Local link copied at ' + clock(time))
    } catch {
      window.prompt('Copy this local link', link.href)
    }
  }
  const cycle = () => {
    const rates = [1, 1.25, 1.5, 1.75, 2, 0.75]
    const next = rates[(rates.indexOf(speed) + 1) % rates.length]
    ref.current!.playbackRate = next
    setSpeed(next)
  }
  async function fullscreen() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen()
      else await viewport.current?.requestFullscreen()
    } catch {
      notice('Fullscreen is unavailable in this browser.')
    }
  }
  return (
    <section className="player" aria-label="Video player" id="watch">
      <div
        className="viewport"
        ref={viewport}
        onDoubleClick={(e) => {
          if (e.target === ref.current) void fullscreen()
        }}
      >
        <video
          ref={ref}
          src={media(video.id)}
          playsInline
          preload="auto"
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          onTimeUpdate={(e) => {
            setTime(e.currentTarget.currentTime)
            onClock?.(e.currentTarget.currentTime)
          }}
          onError={() =>
            setError(
              'Cannot play this file in this browser. Try an H.264 MP4 in Chrome or Edge.',
            )
          }
          onClick={playPause}
          aria-label={video.title}
        />
        {error && <div className="video-error">{error}</div>}
        <div className="controls">
          <input
            type="range"
            className="seek"
            aria-label="Seek video"
            min="0"
            max={duration}
            step=".01"
            style={
              {
                '--progress': (time / duration) * 100 + '%',
              } as React.CSSProperties
            }
            value={time}
            onChange={(e) => jump(+e.target.value, playing)}
          />
          <div className="transport">
            <button title={playing ? 'Pause' : 'Play'} onClick={playPause}>
              {playing ? (
                <Pause fill="currentColor" />
              ) : (
                <Play fill="currentColor" />
              )}
            </button>
            <button
              title={muted ? 'Unmute' : 'Mute'}
              onClick={() => {
                ref.current!.muted = !muted
                setMuted(!muted)
              }}
            >
              {muted ? <VolumeX /> : <Volume2 />}
            </button>
            <span className="clock">
              {clock(time)} <span>/</span> {clock(duration)}
            </span>
            <button
              className="speed"
              onClick={cycle}
              title="Change playback speed"
            >
              {speed}×
            </button>
            <button
              onClick={fullscreen}
              title={full ? 'Exit fullscreen' : 'Fullscreen'}
            >
              {full ? <Minimize /> : <Maximize />}
            </button>
          </div>
        </div>
      </div>
      {!compact && (
        <>
          <div className="player-title">
            <h2>{video.title}</h2>
            {!demo && (
              <button
                className="icon"
                onClick={copyLink}
                title="Copy link to this time"
              >
                {copied ? <Check /> : <Link2 />}
              </button>
            )}
            <button
              className={'icon ' + (pinned ? 'pinned' : '')}
              disabled={!live}
              onClick={() => live && toggle({ ...live, title: video.title })}
              title={pinned ? 'Remove saved moment' : 'Save current moment'}
            >
              <Bookmark fill={pinned ? 'currentColor' : 'none'} />
            </button>
          </div>
          <div className="trans-head">
            {!!spoken.length && (
              <button
                className={source === 'transcript' ? 'selected' : ''}
                onClick={() => setSource('transcript')}
              >
                <Text />
                Transcript
              </button>
            )}
            {!!screen.length && (
              <button
                className={source === 'screen' ? 'selected' : ''}
                onClick={() => setSource('screen')}
              >
                <Monitor />
                Screen text
              </button>
            )}
            {chapters.length > 0 && (
              <button
                className={source === 'visual' ? 'selected' : ''}
                onClick={() => setSource('visual')}
              >
                <Clapperboard />
                Scenes
              </button>
            )}
            <button
              className="follow"
              role="switch"
              aria-checked={follow}
              onClick={() => setFollow(!follow)}
            >
              Auto-scroll <span />
            </button>
          </div>
          <div ref={transcript} className="transcript">
            {visible.map((l) => (
              <button
                key={l.id}
                className={l.id === live?.id ? 'now' : ''}
                onClick={() => jump(l.start, true)}
              >
                <time>{clock(l.start)}</time>
                {source === 'visual' && l.frame !== undefined && (
                  <img
                    className="proof-img"
                    alt=""
                    src={frameURL(l.video_id, l.frame)}
                    loading="lazy"
                  />
                )}
                <span>{l.text}</span>
              </button>
            ))}
          </div>
        </>
      )}
    </section>
  )
}
