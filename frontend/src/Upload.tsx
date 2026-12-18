import React, { useEffect, useRef, useState } from 'react'
import {
  UploadCloud,
  FileVideo2,
  X,
  ArrowRight,
  LoaderCircle,
} from 'lucide-react'
import { api, Features } from './api'

export function Modal({
  title,
  close,
  children,
}: {
  title: string
  close: () => void
  children: React.ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    ref.current?.showModal()
  }, [])
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
      aria-label={title}
    >
      <div className="dialog-title">
        <h2>{title}</h2>
        <button className="icon" title="Close" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  )
}

export default function Upload({
  features,
  close,
  done,
}: {
  features: Features
  close: () => void
  done: () => void
}) {
  const [file, setFile] = useState<File>()
  const [method, setMethod] = useState(features.speech ? 'speech' : 'visual')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [drag, setDrag] = useState(false)
  const add = (video?: File) => {
    if (!video) return
    setError('')
    if (!/\.(mp4|webm)$/i.test(video.name) || video.size > 1024 ** 3) {
      setError('Select an MP4 or WebM video up to 1 GiB.')
      return
    }
    setFile(video)
  }
  const upload = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (!file) return setError('Select a video first.')
    setBusy(true)
    setError('')
    const data = new FormData(e.currentTarget)
    data.set('video', file)
    try {
      await api('/api/videos', { method: 'POST', body: data })
      done()
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }
  return (
    <Modal title="Upload video" close={() => !busy && close()}>
      <form className="upload-form" onSubmit={upload}>
        <label
          className={'drop ' + (drag ? 'drag' : '')}
          onDragOver={(e) => {
            e.preventDefault()
            setDrag(true)
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDrag(false)
            add(e.dataTransfer.files[0])
          }}
        >
          <input
            type="file"
            accept="video/mp4,video/webm"
            onChange={(e) => add(e.target.files?.[0])}
          />
          {file ? <FileVideo2 /> : <UploadCloud />}
          <b>{file ? file.name : 'Drop your video here or browse'}</b>
          <small>
            {file
              ? (file.size / 1024 ** 2).toFixed(1) +
                ' MB · Choose a different file'
              : 'MP4 or WebM · Up to 1 GiB and 2 hours'}
          </small>
        </label>
        <label>
          Video title
          <input
            name="title"
            type="text"
            placeholder={
              file?.name.replace(/\.[^.]+$/, '') || 'Use the file name'
            }
            maxLength={140}
          />
        </label>
        <label>
          Index using
          <select
            name="method"
            value={method}
            onChange={(e) => setMethod(e.target.value)}
          >
            <option value="visual">
              Visual scenes only (works without audio)
            </option>
            <option value="speech" disabled={!features.speech}>
              Automatic transcription
              {!features.speech ? ' (not installed)' : ''}
            </option>
            <option value="captions">Caption file (SRT or VTT)</option>
            <option value="screen" disabled={!features.ocr}>
              Screen text only{!features.ocr ? ' (needs Tesseract)' : ''}
            </option>
          </select>
        </label>
        <small>
          All videos get visual chapters.{' '}
          {features.clip
            ? 'CLIP will also index images for visual search.'
            : 'Install CLIP for natural language image search.'}
        </small>
        {method === 'captions' && (
          <input name="subtitle" type="file" accept=".vtt,.srt" required />
        )}
        {method === 'speech' && (
          <small>
            Whisper runs on your computer. The first run downloads the{' '}
            {features.model} model unless it’s already installed.
          </small>
        )}
        {method !== 'screen' && features.ocr && (
          <label className="check">
            <input name="screen" type="checkbox" value="true" /> Also read
            on-screen text and compare code changes
          </label>
        )}
        {method === 'screen' && (
          <small>
            Tesseract reads English text every 3 seconds. Small code and brief
            changes may be missed.
          </small>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="primary" disabled={busy}>
          {busy ? (
            <>
              <LoaderCircle className="spin" />
              Uploading…
            </>
          ) : (
            <>
              Upload and index <ArrowRight />
            </>
          )}
        </button>
      </form>
    </Modal>
  )
}
