import { useCallback, useEffect, useState } from 'react'
import { ClinicIcon, LegalBanner, Notice } from '../components'
import { ThemeToggle } from '../theme'
import { requestJson } from '../data'
import { JitsiFrame } from './JitsiRoom'

type InviteState = { estado: 'aguardando' } | { estado: 'encerrada' } | { estado: 'aberta'; sala: string }
const ignoreJoin = () => {}

export default function VideoGuest() {
  const id = window.location.hash.slice(1)
  const valid = /^[a-f0-9]{32}$/.test(id)
  const [invite, setInvite] = useState<InviteState>({ estado: 'aguardando' })
  const [error, setError] = useState('')
  const [open, setOpen] = useState(false)
  const leave = useCallback(() => setOpen(false), [])

  useEffect(() => {
    if (!valid) return
    const controller = new AbortController()
    let timer: number | undefined
    async function refresh() {
      try {
        const status = await requestJson<InviteState>('/api/teleconsulta/convite', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ convite: id }), signal: controller.signal,
        })
        if (controller.signal.aborted) return
        setInvite(status)
        setError('')
        if (status.estado !== 'aberta') setOpen(false)
        if (status.estado === 'encerrada') return
      } catch {
        if (controller.signal.aborted) return
        setError('Não foi possível verificar o convite. Tentando novamente.')
      }
      timer = window.setTimeout(refresh, 2000)
    }
    void refresh()
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [id, valid])

  return <div className="mobile-layout">
    <LegalBanner compact />
    <header className="mobile-bar"><ClinicIcon /><strong>Teleconsulta · ProAPS</strong><ThemeToggle /></header>
    <main className="inner-card guest-meeting">
      {!valid ? <h1>Convite indisponível</h1> :
        invite.estado === 'encerrada' ? <h1>Consulta encerrada</h1> :
        invite.estado === 'aguardando' ? <><h1>Aguardando a equipe</h1><p>A opção de entrar aparece quando a equipe liberar a sala.</p></> :
        open ? <>
          <button type="button" onClick={leave}>Sair da consulta</button>
          <JitsiFrame room={invite.sala} guest onJoined={ignoreJoin} onClose={leave} />
        </> : <><h1>A equipe está esperando</h1>
          <p>Nesta demonstração, a equipe pode gravar o áudio para gerar o rascunho da consulta.</p>
          <button className="primary" type="button" onClick={() => setOpen(true)}>Entrar como convidado</button>
        </>}
      {error && <Notice tone="red"><p role="alert">{error}</p></Notice>}
    </main>
  </div>
}
