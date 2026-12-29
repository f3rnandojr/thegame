const STAT_ROWS = [
  { key: 'shots',    label: 'Finalizações' },
  { key: 'onTarget', label: 'No Gol' },
  { key: 'fouls',    label: 'Faltas' },
  { key: 'offsides', label: 'Impedimentos' },
  { key: 'tackles',  label: 'Desarmes' },
  { key: 'corners',  label: 'Escanteios' },
  { key: 'cards',    label: 'Cartões' },
]

export default function MatchStats({ homeTeam, awayTeam, liveStats, possessionPct }) {
  if (!homeTeam || !awayTeam) return null

  const home     = liveStats?.home ?? {}
  const away     = liveStats?.away ?? {}
  const homePoss = possessionPct?.home ?? 50
  const awayPoss = possessionPct?.away ?? 50

  return (
    <div style={{
      background: 'linear-gradient(180deg, rgba(255,255,255,0.045), rgba(255,255,255,0.02))',
      border: '1px solid rgba(255,255,255,0.09)',
      borderRadius: 'var(--radius-lg)',
      padding: '16px 18px',
      boxShadow: '0 14px 36px rgba(0,0,0,0.22)',
    }}>

      {/* Posse de bola em destaque */}
      <div style={{ marginBottom: 14 }}>
        <div style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'baseline',
          marginBottom: 6,
        }}>
          <span style={{
            fontFamily: 'var(--font-display)', fontSize: 18, fontWeight: 700,
            color: 'var(--home)',
          }}>
            {homePoss}%
          </span>
          <span style={{
            fontFamily: 'var(--font-display)', fontSize: 10, fontWeight: 600,
            letterSpacing: '0.1em', textTransform: 'uppercase',
            color: 'var(--text-muted)',
          }}>
            Posse de bola
          </span>
          <span style={{
            fontFamily: 'var(--font-display)', fontSize: 18, fontWeight: 700,
            color: 'var(--away)',
          }}>
            {awayPoss}%
          </span>
        </div>
        <div style={{
          height: 5, borderRadius: 999,
          background: 'rgba(255,255,255,0.06)',
          overflow: 'hidden', display: 'flex',
        }}>
          <div style={{
            width: `${homePoss}%`,
            background: 'linear-gradient(90deg, var(--home), #7cc8f2)',
            transition: 'width 0.4s ease',
          }} />
          <div style={{
            width: `${awayPoss}%`,
            background: 'linear-gradient(90deg, var(--away), #ff9b9b)',
            transition: 'width 0.4s ease',
          }} />
        </div>
      </div>

      {/* Linhas de estatísticas */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        {STAT_ROWS.map(({ key, label }) => {
          const hv = home[key] ?? 0
          const av = away[key] ?? 0
          const total    = hv + av || 1
          const homePct  = Math.round(hv / total * 100)
          const awayPct  = 100 - homePct

          return (
            <div key={key} style={{ padding: '4px 0' }}>
              <div style={{
                display: 'grid',
                gridTemplateColumns: '1fr auto 1fr',
                alignItems: 'center',
                gap: 10,
                marginBottom: 4,
              }}>
                <div style={{
                  textAlign: 'right',
                  fontFamily: 'var(--font-display)',
                  fontSize: 13, fontWeight: 700,
                  color: 'var(--home)',
                }}>
                  {hv}
                </div>
                <div style={{
                  fontFamily: 'var(--font-display)',
                  fontSize: 10, letterSpacing: '0.08em',
                  color: 'var(--text-muted)',
                  textTransform: 'uppercase',
                  textAlign: 'center',
                  minWidth: 80,
                }}>
                  {label}
                </div>
                <div style={{
                  textAlign: 'left',
                  fontFamily: 'var(--font-display)',
                  fontSize: 13, fontWeight: 700,
                  color: 'var(--away)',
                }}>
                  {av}
                </div>
              </div>
              {(hv > 0 || av > 0) && (
                <div style={{
                  height: 3, borderRadius: 999,
                  background: 'rgba(255,255,255,0.06)',
                  overflow: 'hidden', display: 'flex',
                }}>
                  <div style={{
                    width: `${homePct}%`,
                    background: 'var(--home)',
                    transition: 'width 0.4s ease',
                  }} />
                  <div style={{
                    width: `${awayPct}%`,
                    background: 'var(--away)',
                    transition: 'width 0.4s ease',
                  }} />
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
