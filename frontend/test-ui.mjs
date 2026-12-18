// Component tests only. JSDOM does not lay out CSS or decode video/audio.
import fs from 'node:fs'
import assert from 'node:assert/strict'
import { JSDOM, VirtualConsole } from 'jsdom'

const documentText = fs.readFileSync(
  process.argv[2] || new URL('../ReelKosha-V3-Demo.html', import.meta.url),
  'utf8',
)
const errors = []
const virtualConsole = new VirtualConsole().on('jsdomError', (e) =>
  errors.push(e.message),
)
const dom = new JSDOM(documentText, {
  url: 'https://local.test/',
  runScripts: 'dangerously',
  virtualConsole,
  beforeParse(w) {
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
      get() {
        return 1
      },
    })
  },
})
const { window: w } = dom
const $ = (sel) => w.document.querySelector(sel)
const all = (sel) => [...w.document.querySelectorAll(sel)]
const turn = async () => {
  for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 10))
  assert.deepEqual(errors, [])
}
const click = async (sel) => {
  assert.ok($(sel), sel)
  $(sel).click()
  await turn()
}
await turn()
assert.equal(all('.scene-row').length, 20)
await click('.scene-tries button')
assert.equal($('video').currentTime, 6)
await click('.scene-actions .secondary')
assert.equal(all('.snapshot-grid img').length, 2)
await click('dialog button')
await click('.scene-actions .primary')
assert.equal(all('.snapshot-grid img').length, 1)
await click('dialog button')
await click('nav button:nth-child(2)')
assert.match($('.question').textContent, /KeyError/)
assert.equal($('video').currentTime, 21)
assert.equal(all('.proof-row').length, 4)
await click('.stamp')
assert.equal($('video').currentTime, 14)
await click('.sample-question')
assert.equal($('video').currentTime, 28)
assert.match($('.answer-body').textContent, /succeeds/)
await click('.sample-question:nth-of-type(2)')
assert.match($('.question').textContent, /Compare/)
assert.match($('.answer-body').textContent, /dict.get/)
await click('.proof-row:nth-of-type(2)')
assert.equal($('video').currentTime, 22)
await click('nav button:nth-child(3)')
assert.equal(all('.hit').length, 5)
assert.equal($('video').currentTime, 7)
assert.equal($('video').src.slice(0, 22), 'data:video/mp4;base64,')
assert.equal($('.now time').textContent, '00:07')
await click('.item:has(.fix) .hit')
assert.equal($('video').currentTime, 21)
assert.equal($('.now time').textContent, '00:21')
await click('.player-title .icon')
await click('nav button:nth-child(5)')
assert.equal(all('.item').length, 1)
assert.equal($('video').currentTime, 21)
await click('.bookmark')
assert.ok($('.empty'))
await click('nav button:nth-child(4)')
assert.equal(all('.video-item').length, 4)
await click('nav button:nth-child(3)')
await click('.help')
await click('dialog .starters button')
assert.equal($('.chosen time').textContent, '00:21')
assert.ok($('.chosen .fix'))
await click('.transcript button:last-child')
assert.equal($('video').currentTime, 28)
await click('.clear')
assert.ok($('.empty'))
await click('.starters button:nth-child(4)')
assert.equal(all('.hit').length, 2)
assert.ok($('.chosen h3').textContent.includes('List'))
const input = $('.searchbar input')
const set = Object.getOwnPropertyDescriptor(
  w.HTMLInputElement.prototype,
  'value',
).set
const examples = JSON.parse(
  fs.readFileSync(new URL('../tests/questions.json', import.meta.url), 'utf8'),
)
for (const [query, id, time, stage] of examples) {
  set.call(input, query)
  input.dispatchEvent(new w.Event('input', { bubbles: true }))
  await turn()
  await click('.submit')
  if (!id) {
    assert.equal($('.hit'), null)
    continue
  }
  assert.equal(
    $('.chosen h3').textContent,
    w.rkSample.videos.find((v) => v.id === id).title,
    query,
  )
  assert.equal($('video').currentTime, time, query)
  assert.ok($('.chosen .' + stage), query)
}
console.log(
  'OK — sample interface, transcript navigation, player targets, saved moments, library, guide and ' +
    examples.length +
    ' searches',
)
w.close()
