import { useState } from 'react'
import { teamsAPI, saveAPI, clubImportAPI, coachAPI } from '../services/api'
import IncludePlayersPanel from '../components/IncludePlayersPanel'
import DuplicatePlayersPanel from '../components/DuplicatePlayersPanel'

const PLAY_STYLES = ['possession', 'counter_attack', 'direct', 'high_press', 'park_the_bus']
const FORMATIONS = ['4-3-3', '4-4-2', '4-2-3-1', '3-5-2', '5-3-2', '4-1-4-1']

export default function ManagePage({ navigate }) {
  const [teams, setTeams] = useState([])
  const [showTeams, setShowTeams] = useState(false)
  const [teamCountryFilter, setTeamCountryFilter] = useState('')
  const [loading, setLoading] = useState(false)
  const [worldId, setWorldId] = useState('legacy')

  const [showImport, setShowImport] = useState(false)
  const [importLoading, setImportLoading] = useState(false)
  const [countries, setCountries] = useState([])
  const [selectedCountry, setSelectedCountry] = useState('')
  const [clubs, setClubs] = useState([])
  const [clubsLoading, setClubsLoading] = useState(false)
  const [selectedClubIds, setSelectedClubIds] = useState(new Set())
  const [importing, setImporting] = useState(false)
  const [importMsg, setImportMsg] = useState('')

  const [showIncludePlayers, setShowIncludePlayers] = useState(false)
  const [showDuplicates, setShowDuplicates] = useState(false)

  const [showCoach, setShowCoach] = useState(false)
  const [freeCoaches, setFreeCoaches] = useState([])
  const [coachLoading, setCoachLoading] = useState(false)
  const [coachMsg, setCoachMsg] = useState('')
  const [savingCoach, setSavingCoach] = useState(false)
  const [coachForm, setCoachForm] = useState({
    name: '', nationality: '', play_style: 'possession', preferred_formation: '4-3-3', reputation: 50,
  })

  const btnBase = {
    cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 800,
    textTransform: 'uppercase', letterSpacing: '0.1em', border: 'none',
  }

  async function resolveWorldId() {
    const saves = await saveAPI.list()
    const mostRecentWorldId = saves.data?.[0]?.world_id || 'legacy'
    setWorldId(mostRecentWorldId)
    return mostRecentWorldId
  }

  async function handleEditTeam() {
    if (showTeams) { setShowTeams(false); return }
    setLoading(true)
    try {
      const mostRecentWorldId = await resolveWorldId()
      const r = await teamsAPI.getAll(mostRecentWorldId)
      setTeams(r.data)
      setTeamCountryFilter('')
      setShowTeams(true)
    } finally {
      setLoading(false)
    }
  }

  async function handleImportClubs() {
    if (showImport) { setShowImport(false); return }
    setImportLoading(true)
    setImportMsg('')
    try {
      const wid = await resolveWorldId()
      const r = await clubImportAPI.countries()
      setCountries(r.data)
      setShowImport(true)
      if (r.data?.[0]?.country) {
        await loadClubs(r.data[0].country, wid)
      }
    } catch {
      setImportMsg('Erro ao carregar paises disponiveis para importacao.')
      setShowImport(true)
    } finally {
      setImportLoading(false)
    }
  }

  async function loadClubs(country, wid) {
    setSelectedCountry(country)
    setClubsLoading(true)
    setSelectedClubIds(new Set())
    try {
      const r = await clubImportAPI.clubs(country, wid ?? worldId)
      setClubs(r.data)
    } catch {
      setClubs([])
    } finally {
      setClubsLoading(false)
    }
  }

  function toggleClub(externalId) {
    setSelectedClubIds(prev => {
      const next = new Set(prev)
      if (next.has(externalId)) next.delete(externalId)
      else next.add(externalId)
      return next
    })
  }

  async function handleConfirmImport() {
    if (selectedClubIds.size === 0) return
    setImporting(true)
    setImportMsg('')
    try {
      const r = await clubImportAPI.importClubs(worldId, [...selectedClubIds])
      setImportMsg(`${r.data.created_count} clube(s) importado(s)${r.data.skipped_count ? `, ${r.data.skipped_count} ja existia(m)` : ''}.`)
      await loadClubs(selectedCountry, worldId)
      if (showTeams) {
        const t = await teamsAPI.getAll(worldId)
        setTeams(t.data)
      }
    } catch {
      setImportMsg('Erro ao importar os clubes selecionados.')
    } finally {
      setImporting(false)
    }
  }

  async function handleToggleCoach() {
    if (showCoach) { setShowCoach(false); return }
    setCoachLoading(true)
    setCoachMsg('')
    try {
      const wid = await resolveWorldId()
      const r = await coachAPI.list(wid, true)
      setFreeCoaches(r.data)
      setShowCoach(true)
    } catch {
      setCoachMsg('Erro ao carregar treinadores livres.')
      setShowCoach(true)
    } finally {
      setCoachLoading(false)
    }
  }

  async function handleCreateCoach() {
    if (!coachForm.name.trim() || !coachForm.nationality.trim()) {
      setCoachMsg('Erro: preencha nome e nacionalidade.')
      return
    }
    setSavingCoach(true)
    setCoachMsg('')
    try {
      await coachAPI.create(coachForm, worldId)
      setCoachMsg(`Treinador "${coachForm.name}" incluido como livre.`)
      setCoachForm({ name: '', nationality: '', play_style: 'possession', preferred_formation: '4-3-3', reputation: 50 })
      const r = await coachAPI.list(worldId, true)
      setFreeCoaches(r.data)
    } catch {
      setCoachMsg('Erro ao incluir o treinador.')
    } finally {
      setSavingCoach(false)
    }
  }

  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', background: 'var(--bg-primary)' }}>

      <div style={{
        height: 44, minHeight: 44, flexShrink: 0,
        borderBottom: '1px solid rgba(255,255,255,0.07)',
        display: 'flex', alignItems: 'center', gap: 12, padding: '0 16px',
        background: 'var(--bg-secondary)',
      }}>
        <button onClick={() => navigate('menu')} style={{
          ...btnBase, fontSize: 11, padding: '5px 12px',
          border: '1px solid var(--border)', borderRadius: 4,
          color: 'var(--text-secondary)', background: 'var(--bg-card)', fontWeight: 700,
        }}>
          ← Voltar
        </button>
        <span style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: 'var(--text-muted)', letterSpacing: '0.12em', textTransform: 'uppercase' }}>
          FM Engine › Gerenciar
        </span>
      </div>

      <div style={{
        flex: 1, display: 'flex', flexDirection: 'column',
        alignItems: 'center',
        gap: 14, padding: '32px 32px 48px', overflowY: 'auto',
      }}>
        <div style={{
          fontFamily: 'var(--font-display)', fontSize: 18, fontWeight: 900,
          color: 'var(--text-primary)', letterSpacing: '0.08em',
          textTransform: 'uppercase', marginBottom: 8,
        }}>
          Gerenciamento
        </div>

        <button onClick={async () => { const wid = await resolveWorldId(); navigate('create-team', { worldId: wid }) }} style={{
          ...btnBase, width: 300, padding: '18px 0', fontSize: 14,
          background: '#1e3a8a', color: '#ffffff', borderRadius: 8,
          boxShadow: '0 4px 20px rgba(59,130,246,0.2)',
        }}>
          Criar Time
        </button>

        <button onClick={handleEditTeam} style={{
          ...btnBase, width: 300, padding: '18px 0', fontSize: 14,
          background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.1)',
          color: loading ? 'var(--text-muted)' : 'var(--text-primary)', borderRadius: 8,
        }}>
          {loading ? 'Carregando...' : 'Editar Time'}
        </button>

        <button onClick={handleImportClubs} style={{
          ...btnBase, width: 300, padding: '18px 0', fontSize: 14,
          background: 'var(--bg-card)', border: '1px solid rgba(59,130,246,0.35)',
          color: importLoading ? 'var(--text-muted)' : '#3b82f6', borderRadius: 8,
        }}>
          {importLoading ? 'Carregando...' : 'Importar Clubes'}
        </button>

        <button onClick={() => setShowIncludePlayers(v => !v)} style={{
          ...btnBase, width: 300, padding: '18px 0', fontSize: 14,
          background: 'var(--bg-card)', border: '1px solid rgba(59,130,246,0.35)',
          color: '#3b82f6', borderRadius: 8,
        }}>
          Incluir Jogadores
        </button>

        <button onClick={() => setShowDuplicates(v => !v)} style={{
          ...btnBase, width: 300, padding: '18px 0', fontSize: 14,
          background: 'var(--bg-card)', border: '1px solid rgba(59,130,246,0.35)',
          color: '#3b82f6', borderRadius: 8,
        }}>
          Jogadores Duplicados
        </button>

        <button onClick={handleToggleCoach} style={{
          ...btnBase, width: 300, padding: '18px 0', fontSize: 14,
          background: 'var(--bg-card)', border: '1px solid rgba(59,130,246,0.35)',
          color: coachLoading ? 'var(--text-muted)' : '#3b82f6', borderRadius: 8,
        }}>
          {coachLoading ? 'Carregando...' : 'Incluir Treinador'}
        </button>

        <button disabled style={{
          ...btnBase, width: 300, padding: '18px 0', fontSize: 14,
          background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.06)',
          color: 'var(--text-muted)', borderRadius: 8, cursor: 'not-allowed', opacity: 0.45,
        }}>
          Mercado <span style={{ fontSize: 10, marginLeft: 6 }}>(em breve)</span>
        </button>

        {showTeams && (() => {
          const teamCountries = [...new Set(teams.map(t => t.country).filter(Boolean))].sort()
          const filteredTeams = teamCountryFilter ? teams.filter(t => t.country === teamCountryFilter) : teams
          return (
          <div style={{ width: 300, display: 'flex', flexDirection: 'column', gap: 6, marginTop: 4 }}>
            <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 2 }}>
              Times cadastrados ({filteredTeams.length}{teamCountryFilter ? ` de ${teams.length}` : ''})
            </div>
            {teamCountries.length > 1 && (
              <select
                value={teamCountryFilter}
                onChange={e => setTeamCountryFilter(e.target.value)}
                style={{
                  height: 38, padding: '0 10px', borderRadius: 6, marginBottom: 4,
                  background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.1)',
                  color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontSize: 13,
                  cursor: 'pointer',
                }}
              >
                <option value="">Todos os países</option>
                {teamCountries.map(c => <option key={c} value={c}>{c}</option>)}
              </select>
            )}
            {filteredTeams.length === 0 && (
              <div style={{ color: 'var(--text-muted)', fontSize: 12 }}>Nenhum time encontrado.</div>
            )}
            {filteredTeams.map(t => (
              <div key={t._id} onClick={() => navigate('edit-team', { teamId: t._id, worldId })} style={{
                background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)',
                borderRadius: 8, padding: '10px 14px',
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                cursor: 'pointer', transition: 'border-color 0.15s, background 0.15s',
              }}
              onMouseEnter={e => {
                e.currentTarget.style.borderColor = 'rgba(59,130,246,0.3)'
                e.currentTarget.style.background = 'rgba(59,130,246,0.04)'
              }}
              onMouseLeave={e => {
                e.currentTarget.style.borderColor = 'rgba(255,255,255,0.08)'
                e.currentTarget.style.background = 'var(--bg-card)'
              }}>
                <span style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700, color: 'var(--text-primary)' }}>
                  {t.name}
                </span>
                <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>
                  {t.coach?.name ?? '—'} →
                </span>
              </div>
            ))}
          </div>
          )
        })()}

        {showImport && (
          <div style={{ width: 520, maxWidth: '100%', display: 'flex', flexDirection: 'column', gap: 10, marginTop: 4 }}>
            <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em' }}>
              Importar clubes (Transfermarkt)
            </div>

            {countries.length === 0 ? (
              <div style={{ color: 'var(--text-muted)', fontSize: 12 }}>
                Nenhum dataset de clubes encontrado no servidor.
              </div>
            ) : (
              <>
                <select
                  value={selectedCountry}
                  onChange={e => loadClubs(e.target.value)}
                  style={{
                    height: 38, padding: '0 10px', borderRadius: 6,
                    background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.1)',
                    color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontSize: 13,
                  }}
                >
                  {countries.map(c => (
                    <option key={c.country} value={c.country}>{c.country} ({c.club_count})</option>
                  ))}
                </select>

                <div style={{
                  maxHeight: 320, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 4,
                  border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, padding: 8,
                }}>
                  {clubsLoading && <div style={{ color: 'var(--text-muted)', fontSize: 12, padding: 6 }}>Carregando clubes...</div>}
                  {!clubsLoading && clubs.length === 0 && (
                    <div style={{ color: 'var(--text-muted)', fontSize: 12, padding: 6 }}>Nenhum clube encontrado.</div>
                  )}
                  {!clubsLoading && clubs.map(club => (
                    <label key={club.external_id} style={{
                      display: 'flex', alignItems: 'center', gap: 8,
                      padding: '6px 8px', borderRadius: 6,
                      background: selectedClubIds.has(club.external_id) ? 'rgba(59,130,246,0.1)' : 'transparent',
                      cursor: club.already_imported ? 'default' : 'pointer',
                      opacity: club.already_imported ? 0.5 : 1,
                    }}>
                      <input
                        type="checkbox"
                        disabled={club.already_imported}
                        checked={selectedClubIds.has(club.external_id)}
                        onChange={() => toggleClub(club.external_id)}
                        style={{ accentColor: '#3b82f6', cursor: 'pointer' }}
                      />
                      <span style={{ flex: 1, fontSize: 13, color: 'var(--text-primary)', fontFamily: 'var(--font-display)' }}>
                        {club.name}
                      </span>
                      {club.already_imported && (
                        <span style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Ja importado</span>
                      )}
                    </label>
                  ))}
                </div>

                <button
                  onClick={handleConfirmImport}
                  disabled={importing || selectedClubIds.size === 0}
                  style={{
                    ...btnBase, padding: '12px 0', fontSize: 13, borderRadius: 8,
                    background: (importing || selectedClubIds.size === 0) ? 'rgba(255,255,255,0.06)' : '#1e3a8a',
                    color: (importing || selectedClubIds.size === 0) ? 'var(--text-muted)' : '#ffffff',
                    cursor: (importing || selectedClubIds.size === 0) ? 'not-allowed' : 'pointer',
                  }}
                >
                  {importing ? 'Importando...' : `Importar selecionados (${selectedClubIds.size})`}
                </button>
              </>
            )}

            {importMsg && (
              <div style={{ fontSize: 12, color: importMsg.startsWith('Erro') ? '#ef5350' : '#3b82f6' }}>
                {importMsg}
              </div>
            )}
          </div>
        )}

        {showIncludePlayers && <IncludePlayersPanel />}
        {showDuplicates && <DuplicatePlayersPanel />}

        {showCoach && (
          <div style={{ width: 420, maxWidth: '100%', display: 'flex', flexDirection: 'column', gap: 10, marginTop: 4 }}>
            <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em' }}>
              Incluir treinador livre
            </div>

            <input
              placeholder="Nome"
              value={coachForm.name}
              onChange={e => setCoachForm({ ...coachForm, name: e.target.value })}
              style={{
                height: 38, padding: '0 10px', borderRadius: 6,
                background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.1)',
                color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontSize: 13,
              }}
            />
            <input
              placeholder="Nacionalidade"
              value={coachForm.nationality}
              onChange={e => setCoachForm({ ...coachForm, nationality: e.target.value })}
              style={{
                height: 38, padding: '0 10px', borderRadius: 6,
                background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.1)',
                color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontSize: 13,
              }}
            />
            <div style={{ display: 'flex', gap: 10 }}>
              <select
                value={coachForm.play_style}
                onChange={e => setCoachForm({ ...coachForm, play_style: e.target.value })}
                style={{
                  flex: 1, height: 38, padding: '0 10px', borderRadius: 6,
                  background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.1)',
                  color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontSize: 13,
                }}
              >
                {PLAY_STYLES.map(s => <option key={s} value={s}>{s}</option>)}
              </select>
              <select
                value={coachForm.preferred_formation}
                onChange={e => setCoachForm({ ...coachForm, preferred_formation: e.target.value })}
                style={{
                  flex: 1, height: 38, padding: '0 10px', borderRadius: 6,
                  background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.1)',
                  color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontSize: 13,
                }}
              >
                {FORMATIONS.map(f => <option key={f} value={f}>{f}</option>)}
              </select>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span style={{ fontSize: 11, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em' }}>
                Reputacao
              </span>
              <input
                type="number" min={0} max={100}
                value={coachForm.reputation}
                onChange={e => setCoachForm({ ...coachForm, reputation: Math.max(0, Math.min(100, Number(e.target.value) || 0)) })}
                style={{
                  width: 80, height: 32, padding: '0 10px', borderRadius: 6,
                  background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.1)',
                  color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontSize: 13,
                }}
              />
            </div>

            <button
              onClick={handleCreateCoach}
              disabled={savingCoach}
              style={{
                ...btnBase, padding: '12px 0', fontSize: 13, borderRadius: 8,
                background: savingCoach ? 'rgba(255,255,255,0.06)' : '#1e3a8a',
                color: savingCoach ? 'var(--text-muted)' : '#ffffff',
                cursor: savingCoach ? 'not-allowed' : 'pointer',
              }}
            >
              {savingCoach ? 'Salvando...' : 'Incluir treinador livre'}
            </button>

            {coachMsg && (
              <div style={{ fontSize: 12, color: coachMsg.startsWith('Erro') ? '#ef5350' : '#3b82f6' }}>
                {coachMsg}
              </div>
            )}

            <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginTop: 6 }}>
              Treinadores livres ({freeCoaches.length})
            </div>
            <div style={{
              maxHeight: 260, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 4,
              border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, padding: 8,
            }}>
              {freeCoaches.length === 0 && (
                <div style={{ color: 'var(--text-muted)', fontSize: 12, padding: 6 }}>Nenhum treinador livre no momento.</div>
              )}
              {freeCoaches.map(c => (
                <div key={c._id} style={{
                  display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                  padding: '6px 8px', borderRadius: 6,
                }}>
                  <span style={{ fontSize: 13, color: 'var(--text-primary)', fontFamily: 'var(--font-display)' }}>
                    {c.name} <span style={{ color: 'var(--text-muted)', fontSize: 11 }}>({c.nationality})</span>
                  </span>
                  <span style={{ fontSize: 11, color: '#3b82f6' }}>Rep. {c.reputation}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
