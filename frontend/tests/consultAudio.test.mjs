import assert from 'node:assert/strict'
import { test } from 'node:test'
import { canRecordConsultation, consultationAudioFile, recordConsultation } from '../src/consultAudio.ts'

class Track extends EventTarget {
  readyState = 'live'
  constructor(kind) { super(); this.kind = kind }
  stop() { this.readyState = 'ended' }
}

class Stream {
  constructor(tracks) { this.tracks = tracks }
  getTracks() { return this.tracks }
  getAudioTracks() { return this.tracks.filter(track => track.kind === 'audio') }
  getVideoTracks() { return this.tracks.filter(track => track.kind === 'video') }
}

function captureFixture(t, { surface = 'browser', tabAudio = true, sameTab = true } = {}) {
  const microphone = new Track('audio')
  const remote = new Track('audio')
  const video = new Track('video')
  const mixed = new Track('audio')
  const inputs = []
  const context = { closed: false }
  let handle = ''
  video.getSettings = () => ({ displaySurface: surface })
  video.getCaptureHandle = () => ({ handle: sameTab ? handle : 'outra-aba' })
  const browser = {
    getDisplayMedia: t.mock.fn(async () => new Stream(tabAudio ? [video, remote] : [video])),
    getUserMedia: t.mock.fn(async () => new Stream([microphone])),
    setCaptureHandleConfig: ({ handle: value }) => { handle = value },
  }
  let target
  const globals = {
    window: { isSecureContext: true },
    location: { origin: 'https://proaps.test' },
    navigator: { mediaDevices: browser },
    MediaStream: Stream,
    AudioContext: class {
      state = 'running'
      resume() { return Promise.resolve() }
      close() { context.closed = true; return Promise.resolve() }
      createMediaStreamDestination() { return { stream: new Stream([mixed]) } }
      createMediaStreamSource(input) { inputs.push(input.getTracks()); return { connect: next => next } }
      createGain() { return { gain: { value: 1 }, connect: () => {} } }
    },
    MediaRecorder: class {
      static isTypeSupported() { return true }
      state = 'inactive'
      constructor(stream, { mimeType }) { this.mimeType = mimeType; target = stream }
      start() { this.state = 'recording' }
      stop() {
        this.state = 'inactive'
        this.ondataavailable({ data: new Blob(['áudio sintético']) })
        this.onstop()
      }
    },
  }
  for (const [key, value] of Object.entries(globals)) {
    const initial = Object.getOwnPropertyDescriptor(globalThis, key)
    Object.defineProperty(globalThis, key, { value, configurable: true })
    t.after(() => {
      if (initial) Object.defineProperty(globalThis, key, initial)
      else delete globalThis[key]
    })
  }
  return { microphone, remote, video, mixed, inputs, context, browser, output: () => target?.getTracks() }
}

test('combina o microfone e o áudio da aba em uma única gravação sem vídeo', async t => {
  const fixture = captureFixture(t)
  const onComplete = t.mock.fn()
  const recording = await recordConsultation(true, new AbortController().signal, { onComplete, onError: assert.fail })
  assert.deepEqual(fixture.inputs, [[fixture.microphone], [fixture.remote]])
  assert.deepEqual(fixture.output(), [fixture.mixed])
  recording.stop()
  const [audio, reason] = onComplete.mock.calls[0].arguments
  assert.equal(audio.type, 'audio/webm')
  assert.ok(audio.size > 0)
  assert.equal(reason, 'manual')
  for (const track of [fixture.microphone, fixture.remote, fixture.video, fixture.mixed]) {
    assert.equal(track.readyState, 'ended')
  }
  assert.equal(fixture.context.closed, true)
})

test('rejeita o compartilhamento sem áudio ou da aba errada antes de abrir o microfone', async t => {
  await t.test('sem áudio', async child => {
    const fixture = captureFixture(child, { tabAudio: false })
    await assert.rejects(recordConsultation(true, new AbortController().signal, {}), /Compartilhar áudio da aba/)
    assert.equal(fixture.browser.getUserMedia.mock.callCount(), 0)
    assert.equal(fixture.video.readyState, 'ended')
  })
  await t.test('aba errada', async child => {
    const fixture = captureFixture(child, { sameTab: false })
    await assert.rejects(recordConsultation(true, new AbortController().signal, {}), /Compartilhar áudio da aba/)
    assert.equal(fixture.browser.getUserMedia.mock.callCount(), 0)
    assert.equal(fixture.remote.readyState, 'ended')
  })
})

test('desabilita a captura da aba sem suporte para confirmar a origem', async t => {
  const fixture = captureFixture(t)
  delete fixture.browser.setCaptureHandleConfig
  assert.equal(canRecordConsultation(false), true)
  assert.equal(canRecordConsultation(true), false)
  await assert.rejects(recordConsultation(true, new AbortController().signal, {}), /indisponível/)
  assert.equal(fixture.browser.getDisplayMedia.mock.callCount(), 0)
  assert.equal(fixture.browser.getUserMedia.mock.callCount(), 0)
})

test('libera a aba e rejeita a gravação quando não consegue ler a identidade da aba', async t => {
  const fixture = captureFixture(t)
  delete fixture.video.getCaptureHandle
  await assert.rejects(recordConsultation(true, new AbortController().signal, {}), /Compartilhar áudio da aba/)
  assert.equal(fixture.browser.getUserMedia.mock.callCount(), 0)
  assert.equal(fixture.remote.readyState, 'ended')
})

test('libera o microfone quando a permissão é concedida depois de abandonar a página', async t => {
  const fixture = captureFixture(t)
  const controller = new AbortController()
  let allowMicrophone
  fixture.browser.getUserMedia = () => new Promise(resolve => { allowMicrophone = resolve })
  const onComplete = t.mock.fn()
  const recording = recordConsultation(false, controller.signal, { onComplete })
  controller.abort()
  allowMicrophone(new Stream([fixture.microphone]))
  await assert.rejects(recording, { name: 'AbortError' })
  assert.equal(fixture.microphone.readyState, 'ended')
  assert.equal(onComplete.mock.callCount(), 0)
})

test('preserva o trecho gravado quando o compartilhamento termina', async t => {
  const fixture = captureFixture(t)
  const onComplete = t.mock.fn()
  await recordConsultation(true, new AbortController().signal, { onComplete })
  fixture.video.dispatchEvent(new Event('ended'))
  assert.equal(onComplete.mock.calls[0].arguments[1], 'interrupted')
  assert.equal(fixture.microphone.readyState, 'ended')
})

test('normaliza a mídia de arquivo para os formatos publicados pelo servidor', () => {
  const wav = new File(['RIFF'], 'consulta.WAV', { type: 'audio/x-wav' })
  assert.equal(consultationAudioFile(wav).type, 'audio/wav')
  assert.throws(() => consultationAudioFile(new File(['x'], 'consulta.mp3')), /Selecione um áudio/)
})
