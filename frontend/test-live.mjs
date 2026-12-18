// Exercise the compiled React components against a real, isolated FastAPI process.
// No layout engine or AV decoding is simulated here. Time assertions check the player targets.
import { spawn } from 'node:child_process'
import assert from 'node:assert/strict'
import { JSDOM, VirtualConsole } from 'jsdom'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { setTimeout as pause } from 'node:timers/promises'

const root = fileURLToPath(new URL('../', import.meta.url))
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'rk-test-'))
const port = process.env.RK_TEST_PORT || '18974'
const base = 'http://127.0.0.1:' + port
const env = {
  ...process.env,
  REELKOSHA_NO_BROWSER: '1',
  REELKOSHA_DATA: dir,
  REELKOSHA_PORT: port,
  REELKOSHA_LLM: 'extractive',
}
delete env.REELKOSHA_DATABASE_URL
const server = spawn(env.PYTHON || 'python', ['run.py'], {
  env,
  cwd: root,
  stdio: 'inherit',
})
const errors = []
const consoleApi = new VirtualConsole().on('jsdomError', (e) =>
  errors.push(e.message),
)
let dom
async function until(fn) {
  for (let i = 0; i < 300; i++) {
    if (server.exitCode !== null)
      throw new Error(
        'Server stopped. Check the test port and Python interpreter.',
      )
    if (await fn()) return
    if (dom?.window.document.querySelector('[role=alert]'))
      throw new Error(
        dom.window.document.querySelector('[role=alert]').textContent,
      )
    await pause(50)
  }
  throw new Error('Timeout waiting for ' + String(fn) + ' ' + errors.join(' '))
}
try {
  await until(async () => {
    try {
      return (await fetch(base + '/api/library')).ok
    } catch {
      return false
    }
  })
  const html = await (await fetch(base + '/')).text()
  const bundle = html.match(/src="(\/assets\/[^"]+.js)"/)[1]
  const js = await (await fetch(base + bundle)).text()
  dom = new JSDOM(html, {
    url: base,
    runScripts: 'outside-only',
    pretendToBeVisual: true,
    virtualConsole: consoleApi,
    beforeParse(w) {
      w.AbortController = AbortController
      w.AbortSignal = AbortSignal
      w.fetch = (url, opts) => fetch(new URL(url, base), opts)
      w.HTMLElement.prototype.scrollTo = () => {}
      w.HTMLElement.prototype.scrollIntoView = () => {}
      w.scrollTo = () => {}
      w.HTMLDialogElement.prototype.showModal = function () {
        this.open = true
      }
      w.HTMLMediaElement.prototype.play = async function () {
        this.dispatchEvent(new w.Event('play'))
      }
      w.HTMLMediaElement.prototype.pause = function () {
        this.dispatchEvent(new w.Event('pause'))
      }
      Object.defineProperty(w.HTMLMediaElement.prototype, 'readyState', {
        get: () => 1,
      })
    },
  })
  const w = dom.window
  w.eval(js)
  const $ = (sel) => w.document.querySelector(sel)
  await until(() => $('.scene-row'))
  assert.equal(w.document.querySelectorAll('.scene-row').length, 20)
  $('.scene-tries button').click()
  await until(() => $('video').currentTime === 6)
  assert.match($('.scene-info h2').textContent, /Confusion matrix/)
  await until(() => !$('.scene-actions .secondary').disabled)
  $('.scene-actions .secondary').click()
  await until(() => $('.snapshot-grid.pair img'))
  assert.match($('.snapshot-grid.pair img').src, /charts\/frames\/0/)
  $('dialog button').click()
  $('nav button:nth-child(2)').click()
  await until(() => $('.start>button'))
  $('.start>button').click()
  await until(() => $('.answer-body'))
  assert.match($('.answer-body').textContent, /str.strip/)
  await until(() => $('video').currentTime === 21)
  $('.proof-row:nth-of-type(2)').click()
  await until(() => $('video').currentTime === 7)
  const input = $('textarea')
  const submit = async (q) => {
    Object.getOwnPropertyDescriptor(
      w.HTMLTextAreaElement.prototype,
      'value',
    ).set.call(input, q)
    input.dispatchEvent(new w.Event('input', { bubbles: true }))
    await until(() => !$('.ask-input form button').disabled)
    $('.ask-input form button').click()
    await until(() => $('.question')?.textContent.includes(q) && !$('.waiting'))
  }
  await submit('Did it work?')
  await until(() => $('video').currentTime === 28)
  assert.match($('.answer-body').textContent, /succeeds/)
  await submit('How do you train a neural network?')
  assert.match($('.answer-body').textContent, /enough evidence/)
  $('.new-thread').click()
  await until(() => $('.start'))
  assert.equal($('.history'), null)
  assert.deepEqual(errors, [])
  console.log(
    'OK — rebuilt interface and live API, follow-up, abstention, new chat and citation targets',
  )
} finally {
  dom?.window.close()
  if (server.exitCode === null) {
    const exit = new Promise((resolve) => server.once('close', resolve))
    server.kill()
    await exit
  }
  fs.rmSync(dir, { recursive: true, force: true })
}
