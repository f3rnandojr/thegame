import { useEffect, useMemo, useState } from 'react'
import { gameAPI } from '../services/api'
import { useMatchStore } from '../store'

export default function NewGamePage({ navigate }) {
  const [options, setOptions] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selectedCountries, setSelectedCountries] = useState([])
  const [addCountry, setAddCountry] = useState('')
  const [selectedClub, setSelectedClub] = useState(null)
  const [starting, setStarting] = useState(false)

  const btnBase = {
    cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 800,
    textTransform: 'uppercase', letterSpacing: '0.1em', border: 'none',
  }

  useEffect(() => {
    gameAPI.newGameOptions()
      .then(r => setOptions(r.data))
      .catch(() => setError('Erro ao carregar os países disponíveis.'))
      .finally(() => setLoading(false))
  }, [])

  const eligibleCountries = useMemo(
    () => (options?.countries ?? []).filter(c => c.eligible),
    [options]
  )
  const availableToAdd = useMemo(
    () => eligibleCountries.filter(c => !selectedCountries.includes(c.country)),
    [eligibleCountries, selectedCountries]
  )
  const addedCountryInfo = useMemo(
    () => selectedCountries.map(name => eligibleCountries.find(c => c.country === name)).filter(Boolean),
    [selectedCountries, eligibleCountries]
  )
  const clubs = useMemo(
    () => addedCountryInfo.flatMap(c => (c.clubs ?? []).map(club => ({ ...club, country: c.country, flag: c.flag }))),
    [addedCountryInfo]
  )
  const totalPlayers = useMemo(
    () => clubs.reduce((sum, c) => sum + (c.player_count || 0), 0),
    [clubs]
  )

  function handleAddCountry() {
    if (!addCountry) return
    setSelectedCountries(prev => [...prev, addCountry])
    setAddCountry('')
  }

  function handleRemoveCountry(country) {
    setSelectedCountries(prev => prev.filter(c => c !== country))
    if (selectedClub?.country === country) setSelectedClub(null)
  }

  async function handleStart() {
    if (!selectedClub || selectedCountries.length === 0 || starting) return
    setStarting(true)
    setError('')
    try {
      const res = await gameAPI.newGame({
        countries: selectedCountries,
        club_name: selectedClub.name,
        club_country: selectedClub.country,
      })
      const saveId = res.data?.save_id
      const leagueId = res.data?.league_id
      if (!res.data?.user_team_id) {
        setError('Não foi possível vincular o clube escolhido. Tente novamente.')
        setStarting(false)
        return
      }
      useMatchStore.getState().setActiveSave(saveId, leagueId)
      navigate('save', { saveId })
    } catch (err) {
      console.error(err)
      setError('Erro ao iniciar o novo jogo.')
      setStarting(false)
    }
  }

  const inputSel = {
    height: 38, padding: '0 10px', borderRadius: 6,
    background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.1)',
    color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontSize: 13,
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
          FM Engine › Novo Jogo
        </span>
      </div>

      {loading ? (
        <div style={{ padding: 32, color: 'var(--text-muted)', fontSize: 13 }}>Carregando países disponíveis...</div>
      ) : (
        <div style={{ flex: 1, display: 'flex', gap: 24, padding: 28, overflowY: 'auto' }}>
          <div style={{ flex: 2, display: 'flex', flexDirection: 'column', gap: 14, minWidth: 0 }}>
            <div style={{
              fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 900,
              color: 'var(--text-primary)', letterSpacing: '0.06em', textTransform: 'uppercase',
            }}>
              Países
            </div>

            <div style={{ display: 'flex', gap: 10 }}>
              <select value={addCountry} onChange={e => setAddCountry(e.target.value)} style={{ ...inputSel, flex: 1 }}>
                <option value="">Selecione um país...</option>
                {availableToAdd.map(c => (
                  <option key={c.country} value={c.country}>{c.flag} {c.country} ({c.club_count} clubes)</option>
                ))}
              </select>
              <button
                onClick={handleAddCountry}
                disabled={!addCountry}
                style={{
                  ...btnBase, padding: '0 22px', fontSize: 13, borderRadius: 8,
                  background: addCountry ? '#1e3a8a' : 'rgba(255,255,255,0.06)',
                  color: addCountry ? '#ffffff' : 'var(--text-muted)',
                  cursor: addCountry ? 'pointer' : 'not-allowed',
                }}
              >
                Adicionar país
              </button>
            </div>

            <div style={{ border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, overflow: 'hidden' }}>
              <div style={{
                display: 'grid', gridTemplateColumns: '40px 1fr 1fr 60px', gap: 8,
                padding: '8px 12px', background: 'rgba(255,255,255,0.03)',
                fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.1em',
              }}>
                <span></span><span>País</span><span>Divisões incluídas</span><span></span>
              </div>
              {addedCountryInfo.length === 0 && (
                <div style={{ padding: 16, color: 'var(--text-muted)', fontSize: 12 }}>
                  Nenhum país adicionado ainda.
                </div>
              )}
              {addedCountryInfo.map(c => (
                <div key={c.country} style={{
                  display: 'grid', gridTemplateColumns: '40px 1fr 1fr 60px', gap: 8, alignItems: 'center',
                  padding: '10px 12px', borderTop: '1px solid rgba(255,255,255,0.06)',
                }}>
                  <span style={{ fontSize: 18 }}>{c.flag}</span>
                  <span style={{ fontSize: 13, color: 'var(--text-primary)', fontFamily: 'var(--font-display)' }}>{c.country}</span>
                  <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                    {c.divisions.filter(d => d.eligible).map(d => `Divisão ${d.division}`).join(', ')}
                  </span>
                  <button onClick={() => handleRemoveCountry(c.country)} style={{
                    ...btnBase, fontSize: 10, padding: '5px 8px', borderRadius: 4,
                    background: 'rgba(239,83,80,0.12)', color: '#ef5350', border: '1px solid rgba(239,83,80,0.3)',
                  }}>
                    Remover
                  </button>
                </div>
              ))}
            </div>

            {(options?.excluded?.length ?? 0) > 0 && (
              <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                Ficaram de fora: {options.excluded.map(e => `${e.country} (${e.reason})`).join(' · ')}
              </div>
            )}

            {clubs.length > 0 && (
              <>
                <div style={{
                  fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 900,
                  color: 'var(--text-primary)', letterSpacing: '0.06em', textTransform: 'uppercase', marginTop: 10,
                }}>
                  Escolha seu clube
                </div>
                <div style={{
                  maxHeight: 420, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 4,
                  border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, padding: 8,
                }}>
                  {clubs.map(club => {
                    const isSelected = selectedClub?.name === club.name && selectedClub?.country === club.country
                    return (
                      <div
                        key={`${club.country}-${club.name}`}
                        onClick={() => setSelectedClub(club)}
                        style={{
                          display: 'flex', alignItems: 'center', gap: 10,
                          padding: '8px 10px', borderRadius: 6, cursor: 'pointer',
                          background: isSelected ? 'rgba(59,130,246,0.12)' : 'transparent',
                          border: isSelected ? '1px solid #3b82f6' : '1px solid transparent',
                        }}
                      >
                        {club.logo_url ? (
                          <img src={club.logo_url} alt="" style={{ width: 22, height: 22, objectFit: 'contain', flexShrink: 0 }} />
                        ) : (
                          <span style={{ width: 22, height: 22, flexShrink: 0 }}>{club.flag}</span>
                        )}
                        <span style={{ flex: 1, fontSize: 13, color: 'var(--text-primary)', fontFamily: 'var(--font-display)' }}>
                          {club.name}
                        </span>
                        <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                          {club.country} / Divisão {club.division}
                        </span>
                        <span style={{ fontSize: 11, color: '#3b82f6', minWidth: 70, textAlign: 'right' }}>
                          Prestige {club.prestige}
                        </span>
                      </div>
                    )
                  })}
                </div>
              </>
            )}
          </div>

          <div style={{ flex: 1, minWidth: 260 }}>
            <div style={{
              position: 'sticky', top: 0, background: 'var(--bg-card)',
              border: '1px solid rgba(255,255,255,0.08)', borderRadius: 10, padding: 18,
              display: 'flex', flexDirection: 'column', gap: 14,
            }}>
              <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em' }}>
                Resumo
              </div>

              <div>
                <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.1em' }}>Data de início</div>
                <div style={{ fontSize: 14, color: 'var(--text-primary)', fontFamily: 'var(--font-display)' }}>1 de abril de 2026</div>
              </div>

              <div>
                <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.1em' }}>Clube escolhido</div>
                {selectedClub ? (
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 4 }}>
                    {selectedClub.logo_url ? (
                      <img src={selectedClub.logo_url} alt="" style={{ width: 28, height: 28, objectFit: 'contain' }} />
                    ) : (
                      <span style={{ fontSize: 20 }}>{selectedClub.flag}</span>
                    )}
                    <div>
                      <div style={{ fontSize: 14, color: 'var(--text-primary)', fontFamily: 'var(--font-display)' }}>{selectedClub.name}</div>
                      <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                        {selectedClub.country} / Divisão {selectedClub.division} / Prestige {selectedClub.prestige}
                      </div>
                    </div>
                  </div>
                ) : (
                  <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 4 }}>Nenhum clube selecionado</div>
                )}
              </div>

              <div style={{ display: 'flex', gap: 16 }}>
                <div>
                  <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Clubes</div>
                  <div style={{ fontSize: 18, color: '#3b82f6', fontFamily: 'var(--font-display)', fontWeight: 800 }}>{clubs.length}</div>
                </div>
                <div>
                  <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Jogadores</div>
                  <div style={{ fontSize: 18, color: '#3b82f6', fontFamily: 'var(--font-display)', fontWeight: 800 }}>{totalPlayers}</div>
                </div>
              </div>

              <button
                onClick={handleStart}
                disabled={!selectedClub || selectedCountries.length === 0 || starting}
                style={{
                  ...btnBase, padding: '14px 0', fontSize: 14, borderRadius: 8,
                  background: (!selectedClub || starting) ? 'rgba(255,255,255,0.06)' : 'linear-gradient(90deg, #1e3a8a, #3b82f6)',
                  color: (!selectedClub || starting) ? 'var(--text-muted)' : '#ffffff',
                  cursor: (!selectedClub || starting) ? 'not-allowed' : 'pointer',
                }}
              >
                {starting ? 'Iniciando...' : 'Iniciar'}
              </button>

              {error && (
                <div style={{ fontSize: 12, color: '#ef5350' }}>{error}</div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
