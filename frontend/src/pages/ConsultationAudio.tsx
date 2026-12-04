import { useEffect, useRef, useState } from 'react'
import { Mic } from 'lucide-react'
import { canRecordConsultation, consultationAudioFile, recordConsultation } from '../consultAudio'
import { errorMessage, synthesize } from '../workflow'

export default function ConsultationAudio({ patientId, withTab, joined, onSuccess }: {
  patientId: string; withTab: boolean; joined: boolean; onSuccess: () => Promise<void>
}) {
  const capture = useRef<AbortController | null>(null)
  const recording = useRef<Awaited<ReturnType<typeof recordConsultation>> | null>(null)
  const [phase, setPhase] = useState<'idle' | 'preparing' | 'recording' | 'finishing' | 'sending'>('idle')
  const [audio, setAudio] = useState<Blob | null>(null)
  const [preview, setPreview] = useState('')
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const supported = canRecordConsultation(withTab)

  useEffect(() => () => capture.current?.abort(), [])
  useEffect(() => {
    if (!audio) return
    const url = URL.createObjectURL(audio)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [audio])

  useEffect(() => {
    if (!withTab || joined) return
    if (recording.current) {
      recording.current.stop('interrupted')
    } else if (capture.current) {
      capture.current.abort()
      capture.current = null
      setPhase('idle')
    }
  }, [withTab, joined])

  async function start() {
    if (capture.current) return
    const controller = new AbortController()
    capture.current = controller
    setPhase('preparing')
    setAudio(null)
    setStatus('')
    setError('')
    function ended() {
      capture.current = null
      recording.current = null
      setPhase('idle')
    }
    try {
      recording.current = await recordConsultation(withTab, controller.signal, {
        onComplete: (blob, reason) => {
          ended()
          setAudio(blob)
          setStatus(reason === 'limit' ? 'Gravação encerrada ao se aproximar de 6 MB. Confira o trecho gravado.' :
            reason === 'interrupted' ? 'Captura interrompida. Confira o trecho gravado.' : 'Áudio pronto para envio.')
        },
        onError: message => { ended(); setError(message) },
      })
      setPhase('recording')
    } catch (failure) {
      if (controller.signal.aborted) return
      ended()
      setError(errorMessage(failure))
    }
  }

  async function send() {
    if (!audio) return
    setPhase('sending')
    setError('')
    try {
      await synthesize(patientId, audio)
      await onSuccess()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setPhase('idle')
    }
  }

  return <div className="consultation-step">
    <h3>Áudio para o SOAP</h3>
    {supported ? <p>{withTab ?
      'Use fones. Ao iniciar a gravação, selecione a aba do ProAPS e marque “Compartilhar áudio da aba”.' :
      'Grave o microfone deste dispositivo ou anexe um áudio sintético.'}</p> :
      <p>{withTab ? 'A gravação das duas vozes exige um navegador que confirme a aba do ProAPS. Você também pode anexar um áudio sintético.' : 'A gravação do microfone está indisponível neste navegador. Anexe um áudio sintético.'}</p>}
    <div className="action-stack">
      {phase === 'recording' ?
        <button type="button" onClick={() => { recording.current?.stop(); setPhase('finishing') }}>Parar gravação</button> :
        <button type="button" disabled={phase !== 'idle' || !supported || (withTab && !joined)}
          onClick={() => void start()}><Mic size={16} /> {withTab ? 'Gravar as duas vozes' : 'Gravar microfone'}</button>}
    </div>
    {phase === 'preparing' && <p role="status">Aguardando permissão para gravar…</p>}
    {phase === 'recording' && <p role="status">{withTab ? 'Gravando o microfone e o áudio da aba…' : 'Gravando o microfone…'}</p>}
    {phase === 'finishing' && <p role="status">Finalizando a gravação…</p>}
    <label>Arquivo de áudio · até 6 MB<input type="file" accept=".webm,.ogg,.wav,.mp4,.m4a" disabled={phase !== 'idle'}
      onChange={event => {
        const file = event.currentTarget.files?.[0]
        event.currentTarget.value = ''
        if (!file) return
        setError('')
        try {
          setAudio(consultationAudioFile(file))
          setStatus('Arquivo selecionado. Confira o áudio antes de enviar.')
        } catch (failure) {
          setAudio(null)
          setStatus('')
          setError(errorMessage(failure))
        }
      }} /></label>
    {audio && preview && <audio controls aria-label="Prévia do áudio da consulta" src={preview} />}
    {status && phase === 'idle' && <p role="status">{status}</p>}
    <div className="action-stack">
      <button className="primary" type="button" disabled={!audio || phase !== 'idle'} onClick={() => void send()}>
        {phase === 'sending' ? 'Sintetizando…' : 'Enviar áudio e sintetizar SOAP'}
      </button>
    </div>
    {error && <p role="alert">{error}</p>}
  </div>
}
