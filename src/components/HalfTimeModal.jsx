import { useState } from 'react'

const MAX_SUBS = 3

const MAIN_ATTR_CFG = {
  GK:  { key: 'reflexes',  label: 'Ref' },
  CB:  { key: 'defending', label: 'Def' },
  LB:  { key: 'defending', label: 'Def' },
  RB:  { key: 'defending', label: 'Def' },
  CDM: { key: 'tackling',  label: 'Tac' },
  CM:  { key: 'passing',   label: 'Pas' },
  CAM: { key: 'passing',   label: 'Pas' },
  LW:  { key: 'pace',      label: 'Pac' },
  RW:  { key: 'pace',      label: 'Pac' },
  ST:  { key: 'shooting',  label: 'Sho' },
}

function getMainAttr(player) {
  const cfg = MAIN_ATTR_CFG[player.position]
  if (!cfg) return { value: player.attributes?.physical ?? 50, label: 'Phy' }
  return { value: player.attributes?.[cfg.key] ?? 50, label: cfg.label }
}

function ratingColor(r) {
  if (r >= 8.0) return '#00e676'
  if (r >= 7.0) return '#69f0ae'
  if (r >= 6.0) return '#fff176'
  if (r >= 5.0) return '#ffb74d'
  return '#ef9a9a'
}

function TeamSubPanel({ teamName, dotColor, starters, bench, ratings, subs, onSub }) {
  const [selectedOut, setSelectedOut] = useState(null)
  const [selectedIn, setSelectedIn]   = useState(null)

  const subbedOutIds = subs.map(s => s.outId)
  const subbedInIds  = subs.map(s => s.inId)

  const availStarters = starters.filter(p => !subbedOutIds.includes(p._id))
  const availBench    = bench.filter(p => !subbedInIds.includes(p._id))
  const canConfirm    = selectedOut && selectedIn && subs.length < MAX_SUBS

  function handleConfirm() {
    if (!canConfirm) return
    onSub({ outId: selectedOut._id, inId: selectedIn._id })
    setSelectedOut(null)
    setSelectedIn(null)
  }

  const allKnown = [...starters, ...bench]
  function getName(id) {
    return allKnown.find(p => p._id === id)?.name.split(' ').pop() ?? '?'
  }

  const subsRemaining = MAX_SUBS - subs.length

  return (
    <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 10 }}>
      {/* Team label */}
      <div style={{
        display: 'flex', alignItems: 'center', gap: 6,
        fontFamily: 'var(--font-display)', fontSize: 10,
        letterSpacing: '0.1em', color: 'var(--text-muted)', textTransform: 'uppercase'
      }}>
        <span style={{
          width: 8, height: 8, borderRadius: '50%',
          background: dotColor, display: 'inline-block', flexShrink: 0
        }} />
        {teamName}
        <span style={{ marginLeft: 'auto', fontSize: 9 }}>
          {subsRemaining} sub{subsRemaining !== 1 ? 's' : ''} restante{subsRemaining !== 1 ? 's' : ''}
        </span>
      </div>

      {/* Starters + Bench columns */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
        {/* Titulares */}
        <div>
          <div style={{
            fontSize: 9, color: 'var(--text-muted)',
            fontFamily: 'var(--font-display)', letterSpacing: '0.08em',
            textTransform: 'uppercase', marginBottom: 5
          }}>
            Titulares
          </div>
          {availStarters.map(player => {
            const rating = ratings?.[player._id] ?? 6.0
            const isSelected = selectedOut?._id === player._id
            return (
              <div
                key={player._id}
                onClick={() => subs.length < MAX_SUBS && setSelectedOut(isSelected ? null : player)}
                style={{
                  display: 'flex', alignItems: 'center', gap: 4,
                  padding: '4px 6px', borderRadius: 4,
                  cursor: subs.length < MAX_SUBS ? 'pointer' : 'default',
                  marginBottom: 2,
                  background: isSelected ? 'rgba(239,154,154,0.18)' : 'transparent',
                  border: isSelected
                    ? '1px solid rgba(239,154,154,0.5)'
                    : '1px solid transparent',
                  transition: 'background 0.15s'
                }}
              >
                <span style={{
                  fontSize: 8, fontWeight: 700, color: dotColor,
                  fontFamily: 'var(--font-display)', minWidth: 25, flexShrink: 0
                }}>
                  {player.position}
                </span>
                <span style={{
                  fontSize: 10, color: 'var(--text-primary)',
                  flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'
                }}>
                  {player.name.split(' ').pop()}
                </span>
                <span style={{
                  fontSize: 10, fontWeight: 700,
                  color: ratingColor(rating),
                  fontFamily: 'var(--font-display)', flexShrink: 0
                }}>
                  {rating.toFixed(1)}
                </span>
                {isSelected && (
                  <span style={{ color: '#ef9a9a', fontSize: 10, flexShrink: 0 }}>↓</span>
                )}
              </div>
            )
          })}
        </div>

        {/* Reservas */}
        <div>
          <div style={{
            fontSize: 9, color: 'var(--text-muted)',
            fontFamily: 'var(--font-display)', letterSpacing: '0.08em',
            textTransform: 'uppercase', marginBottom: 5
          }}>
            Reservas
          </div>
          {availBench.length === 0 && (
            <div style={{ fontSize: 10, color: 'var(--text-muted)', padding: '4px 0' }}>
              Sem reservas
            </div>
          )}
          {availBench.map(player => {
            const attr = getMainAttr(player)
            const isSelected = selectedIn?._id === player._id
            return (
              <div
                key={player._id}
                onClick={() => subs.length < MAX_SUBS && setSelectedIn(isSelected ? null : player)}
                style={{
                  display: 'flex', alignItems: 'center', gap: 4,
                  padding: '4px 6px', borderRadius: 4,
                  cursor: subs.length < MAX_SUBS ? 'pointer' : 'default',
                  marginBottom: 2,
                  background: isSelected ? 'rgba(79,195,247,0.18)' : 'transparent',
                  border: isSelected
                    ? '1px solid rgba(79,195,247,0.5)'
                    : '1px solid transparent',
                  transition: 'background 0.15s'
                }}
              >
                <span style={{
                  fontSize: 8, fontWeight: 700, color: dotColor,
                  fontFamily: 'var(--font-display)', minWidth: 25, flexShrink: 0
                }}>
                  {player.position}
                </span>
                <span style={{
                  fontSize: 10, color: 'var(--text-primary)',
                  flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'
                }}>
                  {player.name.split(' ').pop()}
                </span>
                <span style={{
                  fontSize: 9, color: 'var(--text-muted)',
                  fontFamily: 'var(--font-display)', flexShrink: 0
                }}>
                  {attr.label} {attr.value}
                </span>
                {isSelected && (
                  <span style={{ color: '#4fc3f7', fontSize: 10, flexShrink: 0 }}>↑</span>
                )}
              </div>
            )
          })}
        </div>
      </div>

      {/* Botão de confirmação */}
      {(selectedOut || selectedIn) && (
        <button
          onClick={handleConfirm}
          disabled={!canConfirm}
          style={{
            padding: '7px 12px',
            background: canConfirm ? 'rgba(0,230,118,0.12)' : 'var(--bg-secondary)',
            border: `1px solid ${canConfirm ? 'var(--accent)' : 'var(--border)'}`,
            color: canConfirm ? 'var(--accent)' : 'var(--text-muted)',
            fontFamily: 'var(--font-display)', fontSize: 10, fontWeight: 600,
            borderRadius: 'var(--radius)', cursor: canConfirm ? 'pointer' : 'not-allowed',
            letterSpacing: '0.04em', textTransform: 'uppercase',
            transition: 'all 0.15s'
          }}
        >
          {!selectedOut
            ? 'Selecione quem sai ↓'
            : !selectedIn
              ? 'Selecione quem entra ↑'
              : `Confirmar: ${selectedOut.name.split(' ').pop()} → ${selectedIn.name.split(' ').pop()}`}
        </button>
      )}

      {/* Lista de substituições confirmadas */}
      {subs.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          {subs.map((sub, i) => (
            <div key={i} style={{
              display: 'flex', alignItems: 'center', gap: 5,
              fontSize: 10, color: 'var(--text-secondary)',
              padding: '3px 0', borderBottom: '1px solid var(--border)'
            }}>
              <span style={{ color: '#4fc3f7', fontSize: 11 }}>↑</span>
              <span style={{ color: 'var(--text-primary)' }}>{getName(sub.inId)}</span>
              <span style={{ color: 'var(--text-muted)', fontSize: 9 }}>por</span>
              <span style={{ color: '#ef9a9a' }}>{getName(sub.outId)}</span>
              <span style={{ color: '#ef9a9a', fontSize: 11 }}>↓</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default function HalfTimeModal({
  score, homeTeam, awayTeam,
  homeStarters, awayStarters,
  homeBench, awayBench,
  ratings,
  onContinue
}) {
  const [homeSubs, setHomeSubs] = useState([])
  const [awaySubs, setAwaySubs] = useState([])

  return (
    <div style={{
      position: 'fixed', inset: 0,
      background: 'rgba(0,0,0,0.85)',
      zIndex: 100,
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      padding: 16, overflowY: 'auto'
    }}>
      <div style={{
        background: 'var(--bg-secondary)',
        border: '1px solid var(--border)',
        borderRadius: 'var(--radius-lg)',
        padding: '24px',
        width: '100%', maxWidth: 680,
        display: 'flex', flexDirection: 'column', gap: 20,
        margin: 'auto'
      }}>
        {/* Placar */}
        <div style={{ textAlign: 'center' }}>
          <div style={{
            fontFamily: 'var(--font-display)', fontSize: 11,
            letterSpacing: '0.15em', color: 'var(--text-muted)',
            textTransform: 'uppercase', marginBottom: 8
          }}>
            Intervalo — 45'
          </div>
          <div style={{
            fontFamily: 'var(--font-display)', fontSize: 44,
            fontWeight: 700, color: 'var(--text-primary)',
            letterSpacing: '0.06em', lineHeight: 1
          }}>
            {score.home} <span style={{ color: 'var(--text-muted)' }}>:</span> {score.away}
          </div>
          <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 6 }}>
            {homeTeam?.name} × {awayTeam?.name}
          </div>
        </div>

        <div style={{
          borderTop: '1px solid var(--border)', paddingTop: 16,
          fontFamily: 'var(--font-display)', fontSize: 10,
          letterSpacing: '0.1em', color: 'var(--text-muted)',
          textTransform: 'uppercase', textAlign: 'center', marginBottom: -8
        }}>
          Substituições
        </div>

        {/* Dois painéis lado a lado */}
        <div style={{ display: 'flex', gap: 20 }}>
          <TeamSubPanel
            teamName={homeTeam?.name || 'Casa'}
            dotColor="#4fc3f7"
            starters={homeStarters ?? []}
            bench={homeBench ?? []}
            ratings={ratings}
            subs={homeSubs}
            onSub={sub => setHomeSubs(prev => [...prev, sub])}
          />
          <div style={{ width: 1, background: 'var(--border)', flexShrink: 0 }} />
          <TeamSubPanel
            teamName={awayTeam?.name || 'Fora'}
            dotColor="#ef9a9a"
            starters={awayStarters ?? []}
            bench={awayBench ?? []}
            ratings={ratings}
            subs={awaySubs}
            onSub={sub => setAwaySubs(prev => [...prev, sub])}
          />
        </div>

        {/* Botão continuar */}
        <button
          onClick={() => onContinue({ home: homeSubs, away: awaySubs })}
          style={{
            padding: '13px 24px',
            background: 'var(--accent)', color: '#001a0d',
            fontFamily: 'var(--font-display)', fontSize: 15,
            fontWeight: 700, letterSpacing: '0.08em', textTransform: 'uppercase',
            borderRadius: 'var(--radius)', border: 'none', cursor: 'pointer'
          }}
        >
          Iniciar 2º Tempo →
        </button>
      </div>
    </div>
  )
}
