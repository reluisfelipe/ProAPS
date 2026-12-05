import assert from 'node:assert/strict'
import { test } from 'node:test'
import { equityFilters } from '../src/model.ts'

const selected = patient => equityFilters.filter(f => f.matches(patient)).map(f => f.id)
test('um caso mantém lacuna, barreira e seguimento visíveis quando a capacidade se esgota', () => {
  const patient = { status: 'ESTRATIFICADO', accessBarrier: 'locomoção', interrupted: true,
    stratification: { elegivel_semana_atual: false, equidade: { lacunas_clinicas: ['Pressão arterial'] } } }
  assert.deepEqual(selected(patient), ['lacunas', 'barreiras', 'seguimento', 'capacidade'])
  assert.deepEqual(selected({ ...patient, status: 'ENCAMINHADO_ACS' }), ['lacunas', 'barreiras', 'seguimento'])
})
test('um registro legado sem estratificação não comprova falta de vaga', () => {
  assert.deepEqual(selected({ status: 'ESTRATIFICADO' }), [])
})
