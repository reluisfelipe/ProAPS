import { useCallback, useEffect, useRef, useState } from 'react'
import { AudioLines, Mic, Upload } from 'lucide-react'
import { canRecordConsultation, consultationAudioFile, recordConsultation } from '../consultAudio'
import { errorMessage, synthesize } from '../workflow'
import type { Consultation } from '../workflow'

export default function ConsultationAudio({ patientId, withTab, joined, ended, onRecordingReady, onSkipRecording, onDraft }: {
  patientId: string; withTab: boolean; joined: boolean; ended: boolean
  onRecordingReady: () => void; onSkipRecording: () => void; onDraft: (draft: Consultation) => void
}) {
  const capture = useRef<AbortController | null>(null)
  const recording = useRef<Awaited<ReturnType<typeof recordConsultation>> | null>(null)
  const formerRecording = useRef<Blob | null>(null)
  const submitOnStop = useRef(false)
  const handledEnd = useRef(false)
  const submitting = useRef(false)
  const [phase, setPhase] = useState<'idle' | 'preparing' | 'recording' | 'finishing' | 'sending'>('idle')
  const [audio, setAudio] = useState<Blob | null>(null)
  const [fileName, setFileName] = useState('')
  const [preview, setPreview] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [authorized, setAuthorized] = useState(false)
  const supported = canRecordConsultation(withTab)

  useEffect(() => () => capture.current?.abort(), [])
  useEffect(() => {
    if (!audio) {
      setPreview('')
      return
    }
    const url = URL.createObjectURL(audio)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [audio])

  const send = useCallback(async (clip: Blob) => {
    if (!authorized || submitting.current) return
    submitting.current = true
    setPhase('sending')
    setError('')
    try {
      const { consulta } = await synthesize(patientId, clip, authorized)
      onDraft(consulta)
    } catch (failure) {
      setError(errorMessage(failure))
      setStatus('O áudio continua disponível para tentar novamente.')
    } finally {
      submitting.current = false
      setPhase('idle')
    }
  }, [patientId, onDraft, authorized])

  useEffect(() => {
    if (!ended) {
      handledEnd.current = false
      return
    }
    if (!withTab || handledEnd.current) return
    handledEnd.current = true
    if (recording.current) {
      submitOnStop.current = true
      setPhase('finishing')
      recording.current.stop()
    } else if (formerRecording.current) {
      void send(formerRecording.current)
    } else {
      capture.current?.abort()
      capture.current = null
      setPhase('idle')
      setStatus('A chamada terminou sem gravação disponível. Anexe um áudio da consulta para gerar o rascunho.')
    }
  }, [withTab, ended, send])

  async function start() {
    if (!authorized || capture.current || submitting.current) return
    const controller = new AbortController()
    capture.current = controller
    formerRecording.current = null
    submitOnStop.current = false
    setPhase('preparing')
    setAudio(null)
    setFileName('')
    setStatus('')
    setError('')
    function clearCapture() {
      capture.current = null
      recording.current = null
      setPhase('idle')
    }
    try {
      const active = await recordConsultation(withTab, controller.signal, {
        onComplete(clip, reason) {
          clearCapture()
          formerRecording.current = clip
          setAudio(clip)
          if (submitOnStop.current) {
            void send(clip)
            return
          }
          setStatus(reason === 'limit' ? 'Gravação interrompida pelo limite de 6 MB. O trecho gravado está disponível.' :
            reason === 'interrupted' ? 'A captura foi interrompida. O trecho gravado está disponível.' : 'Áudio pronto para gerar o rascunho.')
        },
        onError(message) {
          clearCapture()
          setError(message)
        },
      })
      if (controller.signal.aborted) return
      recording.current = active
      setPhase('recording')
      if (withTab) onRecordingReady()
    } catch (failure) {
      if (controller.signal.aborted) return
      clearCapture()
      setError(errorMessage(failure))
    }
  }

  return <div className="consultation-step">
    <h3><AudioLines size={18} aria-hidden="true" /> Áudio da consulta</h3>
    <label><input type="checkbox" checked={authorized} disabled={phase !== 'idle'}
      onChange={e => setAuthorized(e.target.checked)} /> Confirmo que ambos os participantes autorizaram a gravação e o processamento externo deste áudio sintético.</label>
    {withTab && supported && !joined && !ended && phase === 'idle' && !audio &&
      <p>Entre na sala da equipe para gravar as duas vozes ou anexe um áudio da consulta.</p>}
    {joined && supported && phase === 'idle' && !audio &&
      <p>Na janela do navegador, selecione a aba do ProAPS e marque “Compartilhar áudio da aba”.</p>}
    {!supported && <p>{withTab ? 'Para gravar as duas vozes, abra a sala da equipe no Chrome ou Edge em um computador.' :
      'A gravação do microfone está indisponível neste navegador. Anexe um áudio sintético.'}</p>}
    {phase === 'idle' && !audio && (!withTab || joined) && <div className="action-stack">
      <button type="button" className="primary" disabled={!supported || !authorized} onClick={() => void start()}>
        <Mic size={16} /> {withTab ? 'Iniciar e gravar consulta' : 'Gravar microfone'}
      </button>
      {withTab && <button type="button" onClick={onSkipRecording}>Liberar convidado sem gravar</button>}
    </div>}
    {phase === 'preparing' && <p role="status">Aguardando a permissão do navegador para gravar…</p>}
    {phase === 'recording' && <p role="status">{withTab ? 'Gravando as duas vozes. Ao encerrar a consulta, o rascunho será gerado automaticamente.' : 'Gravando o microfone…'}</p>}
    {phase === 'recording' && !withTab && <button type="button"
      onClick={() => { setPhase('finishing'); recording.current?.stop() }}>Parar gravação</button>}
    {phase === 'finishing' && <p role="status">Finalizando a gravação…</p>}
    {phase === 'sending' && <p role="status">Gerando o rascunho do prontuário…</p>}
    {status && phase === 'idle' && <p role="status">{status}</p>}
    {error && <p className="consultation-error" role="alert">{error}</p>}
    {phase === 'idle' && (!withTab || !joined) && <>
      <div className="consultation-upload">
        <div>
          <strong className="consultation-filename">{fileName || (audio ? 'Gravação da consulta' : 'Anexar áudio')}</strong>
          <p id="consultation-file-limits">WEBM, OGG, WAV, MP4 ou M4A · até 6 MB</p>
        </div>
        <label className="button">
          <Upload size={16} aria-hidden="true" /> {audio ? 'Trocar arquivo' : 'Escolher arquivo'}
          <input type="file" accept=".webm,.ogg,.wav,.mp4,.m4a" aria-describedby="consultation-file-limits"
            onChange={event => {
              const file = event.currentTarget.files?.[0]
              event.currentTarget.value = ''
              if (!file) return
              setError('')
              try {
                setAudio(consultationAudioFile(file))
                setFileName(file.name)
                setStatus('Arquivo selecionado. Confira o áudio antes do envio.')
              } catch (failure) {
                setError(errorMessage(failure))
              }
            }} />
        </label>
      </div>
      {audio && preview && <audio controls preload="metadata" aria-label="Prévia do áudio da consulta" src={preview} />}
      <div className="action-stack">
        <button className="primary" type="button" disabled={!audio || !authorized}
          onClick={() => { if (audio) void send(audio) }}>Gerar rascunho com o áudio</button>
      </div>
    </>}
  </div>
}
