export const MAX_CONSULT_AUDIO_BYTES = 6 * 1024 * 1024
const STOP_AT_BYTES = MAX_CONSULT_AUDIO_BYTES - 256 * 1024
const FORMATS = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4', 'audio/webm', 'audio/ogg']
const TAB_PROMPT = 'Selecione a aba do ProAPS e marque “Compartilhar áudio da aba”.'
const fileTypes: Readonly<Record<string, string>> = {
  webm: 'audio/webm', ogg: 'audio/ogg', wav: 'audio/wav', mp4: 'audio/mp4', m4a: 'audio/mp4',
}

export function consultationAudioFile(file: File) {
  const mime = fileTypes[file.name.split('.').pop()?.toLowerCase() ?? '']
  if (!mime) throw new Error('Selecione um áudio em WebM, OGG, WAV, MP4 ou M4A.')
  if (!file.size || file.size > MAX_CONSULT_AUDIO_BYTES) {
    throw new Error('Selecione um áudio válido de até 6 MB.')
  }
  return file.type === mime ? file : file.slice(0, file.size, mime)
}

type DisplayOptions = DisplayMediaStreamOptions & {
  preferCurrentTab: boolean
  selfBrowserSurface: 'include'
  systemAudio: 'exclude'
  surfaceSwitching: 'exclude'
  monitorTypeSurfaces: 'exclude'
}
type CaptureDevices = MediaDevices & {
  setCaptureHandleConfig?: (config: { handle: string; permittedOrigins: string[] }) => void
}
type CaptureTrack = MediaStreamTrack & {
  getCaptureHandle?: () => { handle: string } | null
}

export function canRecordConsultation(withTab: boolean) {
  const devices: CaptureDevices | undefined = navigator.mediaDevices
  return window.isSecureContext && typeof MediaRecorder !== 'undefined' &&
    typeof devices?.getUserMedia === 'function' &&
    (!withTab || (typeof AudioContext !== 'undefined' &&
      typeof devices.getDisplayMedia === 'function' && typeof devices.setCaptureHandleConfig === 'function'))
}

export async function recordConsultation(withTab: boolean, signal: AbortSignal, handlers: {
  onComplete: (audio: Blob, reason: 'manual' | 'limit' | 'interrupted') => void
  onError: (message: string) => void
}) {
  if (!canRecordConsultation(withTab)) throw new Error('A gravação está indisponível neste navegador. Anexe um arquivo de áudio.')
  const mimeType = FORMATS.find(type => MediaRecorder.isTypeSupported(type))
  if (!mimeType) throw new Error('O navegador não oferece um formato de gravação compatível. Anexe um arquivo de áudio.')
  signal.throwIfAborted()
  const devices: CaptureDevices = navigator.mediaDevices
  const tracks: MediaStreamTrack[] = []
  let context: AudioContext | undefined
  let recorder: MediaRecorder | undefined
  let clean = false
  let captureHandle: string | undefined
  let reason: 'manual' | 'limit' | 'interrupted' = 'manual'

  function release() {
    if (clean) return
    clean = true
    for (const track of tracks) {
      track.removeEventListener('ended', interrupted)
      track.stop()
    }
    void context?.close().catch(() => {})
    if (captureHandle) devices.setCaptureHandleConfig?.({ handle: '', permittedOrigins: [] })
    signal.removeEventListener('abort', abort)
  }

  function abort() {
    if (recorder?.state === 'recording') recorder.stop()
    release()
  }

  function interrupted() {
    stop('interrupted')
  }

  function stop(why: typeof reason = 'manual') {
    if (recorder?.state !== 'recording') return
    reason = why
    recorder.stop()
  }

  function keep(stream: MediaStream) {
    const next = stream.getTracks()
    if (signal.aborted) {
      next.forEach(track => track.stop())
      signal.throwIfAborted()
    }
    tracks.push(...next)
    return stream.getAudioTracks()[0]
  }

  signal.addEventListener('abort', abort, { once: true })
  try {
    let tabAudio: MediaStreamTrack | undefined
    if (withTab) {
      if (!devices.setCaptureHandleConfig) throw new Error(TAB_PROMPT)
      captureHandle = crypto.randomUUID()
      devices.setCaptureHandleConfig({ handle: captureHandle, permittedOrigins: [location.origin] })
      const options: DisplayOptions = {
        video: { displaySurface: 'browser' },
        audio: { suppressLocalAudioPlayback: false } as MediaTrackConstraints,
        preferCurrentTab: true, selfBrowserSurface: 'include', systemAudio: 'exclude',
        surfaceSwitching: 'exclude', monitorTypeSurfaces: 'exclude',
      }
      context = new AudioContext()
      const displayRequest = devices.getDisplayMedia(options)
      const resumed = context.resume().catch(() => {})
      const display = await displayRequest
      tabAudio = keep(display)
      const video: CaptureTrack | undefined = display.getVideoTracks()[0]
      if (!tabAudio || video?.getSettings().displaySurface !== 'browser' ||
        video.getCaptureHandle?.()?.handle !== captureHandle) {
        throw new Error(TAB_PROMPT)
      }
      await resumed
      signal.throwIfAborted()
      if (context.state !== 'running') throw new Error('O navegador bloqueou a mixagem de áudio. Tente novamente ou anexe um arquivo.')
    }
    const mic = keep(await devices.getUserMedia({ audio: { echoCancellation: true } }))
    if (!mic || tracks.some(track => track.readyState !== 'live')) {
      throw new Error('O áudio da aba ou do microfone foi interrompido. Tente novamente.')
    }
    let audioStream = new MediaStream([mic])
    if (context && tabAudio) {
      const mixed = context.createMediaStreamDestination()
      for (const input of [mic, tabAudio]) {
        const source = context.createMediaStreamSource(new MediaStream([input]))
        const gain = context.createGain()
        gain.gain.value = 0.5
        source.connect(gain).connect(mixed)
      }
      audioStream = mixed.stream
      tracks.push(...audioStream.getTracks())
    }
    recorder = new MediaRecorder(audioStream, { mimeType, audioBitsPerSecond: 64000 })
    const chunks: Blob[] = []
    let size = 0
    recorder.ondataavailable = ({ data }) => {
      if (!data.size || clean) return
      chunks.push(data)
      size += data.size
      if (size >= STOP_AT_BYTES) stop('limit')
    }
    recorder.onerror = () => {
      release()
      if (!signal.aborted) handlers.onError('A gravação foi interrompida pelo navegador. Tente novamente ou anexe um arquivo.')
    }
    recorder.onstop = () => {
      if (clean) return
      const type = (recorder?.mimeType || mimeType).split(';')[0]
      release()
      if (!size || size > MAX_CONSULT_AUDIO_BYTES) {
        handlers.onError('O áudio ficou vazio ou excedeu 6 MB. Grave um trecho menor ou anexe um arquivo.')
        return
      }
      handlers.onComplete(new Blob(chunks, { type }), reason)
    }
    tracks.forEach(track => track.addEventListener('ended', interrupted))
    recorder.start(1000)
    return { stop }
  } catch (failure) {
    release()
    if (failure instanceof DOMException && failure.name === 'NotAllowedError') {
      throw new Error(withTab ? 'Permita o uso do microfone e o compartilhamento de áudio da aba ou anexe um arquivo.' :
        'Permita o uso do microfone ou anexe um arquivo.')
    }
    throw failure
  }
}
