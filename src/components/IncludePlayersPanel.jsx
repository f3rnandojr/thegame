import { useEffect, useState } from 'react'
import { clubImportAPI, playerImportAPI } from '../services/api'

const btnBase = {
  cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 800,
  textTransform: 'uppercase', letterSpacing: '0.08em', borderRadius: 6,
  border: '1px solid rgba(255,255,255,0.1)',
}

const selectStyle = {
  height: 38, padding: '0 10px', borderRadius: 6,
  background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.1)',
  color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontSize: 13, cursor: 'pointer',
}

function formatCurrency(value) {
  if (!value) return '€0'
  return '€' + new Intl.NumberFormat('pt-BR').format(Math.round(value))
}

export default function IncludePlayersPanel() {
  const [destMode, setDestMode] = useState('base')
  const [countries, setCountries] = useState([])
  const [selectedCountry, setSelectedCountry] = useState('')
  const [clubs, setClubs] = useState([])
  const [selectedClubId, setSelectedClubId] = useState('')
  const [customTeams, setCustomTeams] = useState([])
  const [selectedCustomTeamId, setSelectedCustomTeamId] = useState('')
  const [file, setFile] = useState(null)
  const [loading, setLoading] = useState(false)
  const [review, setReview] = useState(null)
  const [actions, setActions] = useState({})
  const [chosenCandidate, setChosenCandidate] = useState({})
  const [warnings, setWarnings] = useState([])
  const [applying, setApplying] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [searchRow, setSearchRow] = useState(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [extraCandidates, setExtraCandidates] = useState({})

  async function loadCountries() {
    try {
      const r = await clubImportAPI.countries()
      setCountries(r.data)
    } catch {
      setError('Erro ao carregar paises.')
    }
  }

  async function loadClubs(country) {
    setSelectedCountry(country)
    setSelectedClubId('')
    setClubs([])
    if (!country) return
    try {
      const r = await clubImportAPI.clubs(country, 'legacy')
      setClubs(r.data)
    } catch {
      setError('Erro ao carregar clubes deste pais.')
    }
  }

  async function loadCustomTeams() {
    try {
      const r = await playerImportAPI.customTeams()
      setCustomTeams(r.data.teams || [])
    } catch {
      setError('Erro ao carregar times criados.')
    }
  }

  useEffect(() => { loadCountries(); loadCustomTeams() }, [])

  function currentDestination() {
    return destMode === 'custom' ? { teamId: selectedCustomTeamId } : { externalId: selectedClubId }
  }

  function hasDestination() {
    return destMode === 'custom' ? !!selectedCustomTeamId : !!selectedClubId
  }

  async function handlePreview() {
    if (!hasDestination() || !file) return
    setLoading(true)
    setError('')
    setReview(null)
    setResult(null)
    try {
      const r = await playerImportAPI.preview(currentDestination(), file)
      setReview(r.data)
      const initialActions = {}
      const initialChosen = {}
      r.data.rows.forEach(row => {
        initialActions[row.row_index] = row.default_action === 'escolher' ? 'mover' : row.default_action
        if (row.candidates.length) initialChosen[row.row_index] = row.candidates[0].player_id
      })
      setActions(initialActions)
      setChosenCandidate(initialChosen)
      await refreshWarnings(r.data.rows, initialActions, initialChosen)
    } catch (err) {
      setError(err.response?.data?.detail || 'Nao foi possivel ler o CSV.')
    } finally {
      setLoading(false)
    }
  }

  function buildRowsPayload(rows, actionsMap, chosenMap) {
    return rows.map(row => ({
      ...row,
      candidates: extraCandidates[row.row_index] || row.candidates,
      action: actionsMap[row.row_index] || row.default_action,
      chosen_player_id: chosenMap[row.row_index] || null,
    }))
  }

  async function refreshWarnings(rows, actionsMap, chosenMap) {
    try {
      const payload = buildRowsPayload(rows, actionsMap, chosenMap)
      const r = await playerImportAPI.warnings(currentDestination(), payload)
      setWarnings(r.data.warnings || [])
    } catch {
      setWarnings([])
    }
  }

  function setAction(rowIndex, value) {
    const next = { ...actions, [rowIndex]: value }
    setActions(next)
    refreshWarnings(review.rows, next, chosenCandidate)
  }

  function setCandidate(rowIndex, playerId) {
    const next = { ...chosenCandidate, [rowIndex]: playerId }
    setChosenCandidate(next)
    refreshWarnings(review.rows, actions, next)
  }

  function openSearch(rowIndex) {
    setSearchRow(rowIndex)
    setSearchQuery('')
    setSearchResults([])
  }

  async function runSearch() {
    if (!searchQuery.trim()) return
    setSearching(true)
    try {
      const r = await playerImportAPI.search(searchQuery.trim())
      setSearchResults(r.data.results || [])
    } catch {
      setSearchResults([])
    } finally {
      setSearching(false)
    }
  }

  function pickManualCandidate(candidate) {
    const rowIndex = searchRow
    setExtraCandidates(prev => {
      const existing = review.rows.find(r => r.row_index === rowIndex)?.candidates || []
      const already = (prev[rowIndex] || existing).some(c => c.player_id === candidate.player_id)
      const base = prev[rowIndex] || existing
      return { ...prev, [rowIndex]: already ? base : [...base, { ...candidate, exact_match: false, match_score: 0 }] }
    })
    const nextActions = { ...actions, [rowIndex]: 'mover' }
    const nextChosen = { ...chosenCandidate, [rowIndex]: candidate.player_id }
    setActions(nextActions)
    setChosenCandidate(nextChosen)
    setSearchRow(null)
    refreshWarnings(review.rows, nextActions, nextChosen)
  }

  function candidatesFor(row) {
    return extraCandidates[row.row_index] || row.candidates
  }

  async function handleApply() {
    if (!review) return
    setApplying(true)
    setError('')
    try {
      const payload = buildRowsPayload(review.rows, actions, chosenCandidate)
      const r = await playerImportAPI.apply(currentDestination(), payload)
      setResult(r.data)
      setReview(null)
    } catch (err) {
      setError(err.response?.data?.detail || 'Erro ao aplicar a importacao.')
    } finally {
      setApplying(false)
    }
  }

  return (
    <div style={{ width: 680, maxWidth: '100%', display: 'flex', flexDirection: 'column', gap: 12, marginTop: 4 }}>
      <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em' }}>
        Incluir jogadores (CSV) — altera a base usada por saves novos; saves existentes nao mudam
      </div>

      <div style={{ display: 'flex', gap: 14, fontSize: 11, color: 'var(--text-secondary)' }}>
        <label style={{ display: 'flex', gap: 5, alignItems: 'center', cursor: 'pointer' }}>
          <input type="radio" checked={destMode === 'base'} onChange={() => setDestMode('base')} />
          Clube da base
        </label>
        <label style={{ display: 'flex', gap: 5, alignItems: 'center', cursor: 'pointer' }}>
          <input type="radio" checked={destMode === 'custom'} onChange={() => setDestMode('custom')} />
          Time criado na mão
        </label>
      </div>

      {destMode === 'base' ? (
        <div style={{ display: 'flex', gap: 10 }}>
          <select value={selectedCountry} onChange={e => loadClubs(e.target.value)} style={{ ...selectStyle, flex: 1 }}>
            <option value="">País...</option>
            {countries.map(c => <option key={c.country} value={c.country}>{c.country} ({c.club_count})</option>)}
          </select>
          <select value={selectedClubId} onChange={e => setSelectedClubId(e.target.value)} disabled={!clubs.length} style={{ ...selectStyle, flex: 1 }}>
            <option value="">Clube de destino...</option>
            {clubs.map(c => <option key={c.external_id} value={c.external_id}>{c.name}</option>)}
          </select>
        </div>
      ) : (
        <div style={{ display: 'flex', gap: 10 }}>
          <select value={selectedCustomTeamId} onChange={e => setSelectedCustomTeamId(e.target.value)} disabled={!customTeams.length} style={{ ...selectStyle, flex: 1 }}>
            <option value="">{customTeams.length ? 'Time de destino...' : 'Nenhum time criado na mão encontrado'}</option>
            {customTeams.map(t => <option key={t.team_id} value={t.team_id}>{t.name}</option>)}
          </select>
        </div>
      )}

      <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
        <input type="file" accept=".csv" onChange={e => setFile(e.target.files?.[0] || null)} style={{ color: 'var(--text-secondary)', fontSize: 12 }} />
        <button
          onClick={handlePreview}
          disabled={!hasDestination() || !file || loading}
          style={{ ...btnBase, padding: '9px 16px', fontSize: 12, background: (!hasDestination() || !file) ? 'rgba(255,255,255,0.06)' : '#1e3a8a', color: '#fff' }}
        >
          {loading ? 'Lendo...' : 'Conferir CSV'}
        </button>
      </div>

      {error && <div style={{ color: '#ef5350', fontSize: 12 }}>{error}</div>}

      {result && (
        <div style={{ background: 'rgba(0,230,118,0.08)', border: '1px solid rgba(0,230,118,0.3)', borderRadius: 8, padding: 12, fontSize: 12, color: '#00e676' }}>
          Importado: {result.moved.length} movido(s), {result.created.length} criado(s), {result.ignored.length} ignorado(s).
          {result.backups?.length > 0 && <div style={{ marginTop: 4, color: 'var(--text-muted)' }}>Backup: {result.backups.join(', ')}</div>}
        </div>
      )}

      {review && (
        <div style={{ background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, overflow: 'hidden' }}>
          <div style={{ padding: '10px 14px', borderBottom: '1px solid rgba(255,255,255,0.06)', fontSize: 11, color: 'var(--text-muted)' }}>
            Destino: {review.destination.name} ({review.destination_current_squad_size} jogadores atuais) — {review.rows.length} linha(s) no CSV
          </div>

          {warnings.length > 0 && (
            <div style={{ padding: '10px 14px', background: 'rgba(255,215,64,0.08)', borderBottom: '1px solid rgba(255,215,64,0.2)' }}>
              {warnings.map((w, i) => (
                <div key={i} style={{ fontSize: 12, color: '#ffd740' }}>⚠ {w}</div>
              ))}
            </div>
          )}

          <div style={{ maxHeight: 420, overflowY: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
              <thead>
                <tr style={{ background: '#16161a' }}>
                  {['Jogador', 'Clube atual', 'Overall', 'Ação'].map(h => (
                    <th key={h} style={{ padding: '7px 10px', textAlign: 'left', color: '#9aa0a6', fontSize: 10, textTransform: 'uppercase' }}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {review.rows.map((row, idx) => {
                  const candidates = candidatesFor(row)
                  const chosen = candidates.find(c => c.player_id === chosenCandidate[row.row_index])
                  return (
                  <tr key={row.row_index} style={{ background: idx % 2 === 0 ? '#101014' : '#0b0b0f', borderBottom: '1px solid rgba(255,255,255,0.04)' }}>
                    <td style={{ padding: '7px 10px' }}>
                      {row.name} <span style={{ color: 'var(--text-muted)' }}>({row.position}, {row.age}a, {row.nationality})</span>
                    </td>
                    <td style={{ padding: '7px 10px', color: 'var(--text-muted)' }}>
                      {candidates.length > 0 ? (
                        <select value={chosenCandidate[row.row_index] || ''} onChange={e => setCandidate(row.row_index, e.target.value)} style={{ ...selectStyle, height: 28, fontSize: 11, marginBottom: 4 }}>
                          {candidates.map(c => (
                            <option key={c.player_id} value={c.player_id}>
                              {c.current_club_name} — {c.age}a, {c.position}, ov. {c.overall}{c.nationality ? `, ${c.nationality}` : ''}{!c.exact_match ? ' (diferença)' : ''}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <div style={{ marginBottom: 4 }}>não encontrado na base</div>
                      )}
                      <button onClick={() => openSearch(row.row_index)} style={{
                        ...btnBase, fontSize: 9, padding: '3px 8px', background: 'rgba(255,255,255,0.04)',
                        color: 'var(--text-muted)', border: '1px solid rgba(255,255,255,0.1)',
                      }}>Buscar na base</button>
                    </td>
                    <td style={{ padding: '7px 10px' }}>
                      {chosen ? (
                        <span title="Overall real do jogador encontrado na base">{chosen.overall} <span style={{ color: 'var(--text-muted)', fontSize: 10 }}>(base)</span></span>
                      ) : row.computed_overall}
                    </td>
                    <td style={{ padding: '7px 10px' }}>
                      <select value={actions[row.row_index]} onChange={e => setAction(row.row_index, e.target.value)} style={{ ...selectStyle, height: 28, fontSize: 11 }}>
                        {destMode === 'base' && candidates.length > 0 && <option value="mover">Mover</option>}
                        <option value="criar">Criar</option>
                        <option value="ignorar">Ignorar</option>
                      </select>
                    </td>
                  </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <div style={{ padding: 12, display: 'flex', justifyContent: 'flex-end' }}>
            <button
              onClick={handleApply}
              disabled={applying}
              style={{ ...btnBase, padding: '10px 20px', fontSize: 12, background: '#1e3a8a', color: '#fff' }}
            >
              {applying ? 'Aplicando...' : 'Confirmar importação'}
            </button>
          </div>
        </div>
      )}

      {searchRow !== null && (
        <div style={{
          position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)',
          display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 50,
        }} onClick={() => setSearchRow(null)}>
          <div onClick={e => e.stopPropagation()} style={{
            width: 480, maxWidth: '90%', maxHeight: '80vh', overflowY: 'auto',
            background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.12)',
            borderRadius: 10, padding: 16,
          }}>
            <div style={{ fontSize: 13, fontWeight: 700, marginBottom: 10 }}>Buscar jogador na base</div>
            <div style={{ display: 'flex', gap: 8, marginBottom: 10 }}>
              <input
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
                onKeyDown={e => e.key === 'Enter' && runSearch()}
                placeholder="Nome do jogador..."
                style={{ ...selectStyle, flex: 1, cursor: 'text' }}
              />
              <button onClick={runSearch} disabled={searching} style={{ ...btnBase, padding: '0 14px', fontSize: 11, background: '#1e3a8a', color: '#fff' }}>
                {searching ? '...' : 'Buscar'}
              </button>
            </div>
            {searchResults.map(r => (
              <div key={r.player_id} style={{
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                padding: '8px 10px', borderBottom: '1px solid rgba(255,255,255,0.05)', fontSize: 12,
              }}>
                <div>
                  <div style={{ fontWeight: 600 }}>{r.name}</div>
                  <div style={{ color: 'var(--text-muted)', fontSize: 11 }}>
                    {r.current_club_name} — {r.age}a, {r.position}, ov. {r.overall}, {r.nationality}
                  </div>
                </div>
                <button onClick={() => pickManualCandidate(r)} style={{ ...btnBase, fontSize: 10, padding: '6px 10px', background: 'rgba(59,130,246,0.12)', color: '#3b82f6' }}>
                  Usar este
                </button>
              </div>
            ))}
            {searchResults.length === 0 && !searching && (
              <div style={{ color: 'var(--text-muted)', fontSize: 11 }}>Digite um nome e clique em Buscar.</div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
