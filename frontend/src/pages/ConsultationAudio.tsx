import { useCallback, useEffect, useRef, useState } from 'react'
import { Mic } from 'lucide-react'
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
  const [preview, setPreview] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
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
    if (submitting.current) return
    submitting.current = true
    setPhase('sending')
    setError('')
    try {
      const { consulta } = await synthesize(patientId, clip)
      onDraft(consulta)
    } catch (failure) {
      setError(errorMessage(failure))
      setStatus('A gravação está pronta para tentar a síntese novamente.')
    } finally {
      submitting.current = false
      setPhase('idle')
    }
  }, [patientId, onDraft])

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
    if (capture.current || submitting.current) return
    const controller = new AbortController()
    capture.current = controller
    formerRecording.current = null
    submitOnStop.current = false
    setPhase('preparing')
    setAudio(null)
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
    <h3>Áudio da consulta</h3>
    {joined && supported && phase === 'idle' && !audio &&
      <p>Na janela do navegador, selecione a aba do ProAPS e marque “Compartilhar áudio da aba”.</p>}
    {!supported && <p>{withTab ? 'Para gravar as duas vozes, abra a sala da equipe no Chrome ou Edge em um computador.' :
      'A gravação do microfone está indisponível neste navegador. Anexe um áudio sintético.'}</p>}
    {phase === 'idle' && !audio && (!withTab || joined) && <div className="action-stack">
      <button type="button" className="primary" disabled={!supported} onClick={() => void start()}>
        <Mic size={16} /> {withTab ? 'Iniciar e gravar consulta' : 'Gravar microfone'}
      </button>
      {withTab && (!supported || error) && <button type="button" onClick={onSkipRecording}>Liberar convidado sem gravar</button>}
    </div>}
    {phase === 'preparing' && <p role="status">Aguardando a permissão do navegador para gravar…</p>}
    {phase === 'recording' && <p role="status">{withTab ? 'Gravando as duas vozes. Ao encerrar a consulta, o rascunho será gerado automaticamente.' : 'Gravando o microfone…'}</p>}
    {phase === 'recording' && !withTab && <button type="button"
      onClick={() => { setPhase('finishing'); recording.current?.stop() }}>Parar gravação</button>}
    {phase === 'finishing' && <p role="status">Finalizando a gravação…</p>}
    {phase === 'sending' && <p role="status">Gerando o rascunho do prontuário…</p>}
    {status && phase === 'idle' && <p role="status">{status}</p>}
    {error && <p role="alert">{error}</p>}
    {phase === 'idle' && (!withTab || !joined) && <>
      <label>Arquivo de áudio · até 6 MB<input type="file" accept=".webm,.ogg,.wav,.mp4,.m4a"
        onChange={event => {
          const file = event.currentTarget.files?.[0]
          event.currentTarget.value = ''
          if (!file) return
          setError('')
          try {
            setAudio(consultationAudioFile(file))
            setStatus('Arquivo selecionado. Confira o áudio antes do envio.')
          } catch (failure) {
            setError(errorMessage(failure))
          }
        }} /></label>
      {audio && preview && <audio controls aria-label="Prévia do áudio da consulta" src={preview} />}
      <button className="primary" type="button" disabled={!audio}
        onClick={() => { if (audio) void send(audio) }}>Gerar rascunho com o áudio</button>
    </>}
  </div>
}
