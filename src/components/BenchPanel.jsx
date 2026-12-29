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
  const value = player.attributes?.[cfg.key] ?? player.attributes?.physical ?? 50
  return { value, label: cfg.label }
}

function BenchTeam({ teamName, bench, isHome }) {
  const dotColor = isHome ? '#4fc3f7' : '#ef9a9a'

  return (
    <div style={{
      flex: 1,
      background: 'var(--bg-card)',
      border: '1px solid var(--border)',
      borderRadius: 'var(--radius-lg)',
      padding: '10px 12px',
      minWidth: 0
    }}>
      <div style={{
        display: 'flex',
        alignItems: 'center',
        gap: 6,
        fontFamily: 'var(--font-display)',
        fontSize: 10,
        letterSpacing: '0.1em',
        color: 'var(--text-muted)',
        textTransform: 'uppercase',
        marginBottom: 8
      }}>
        <span style={{
          width: 8, height: 8, borderRadius: '50%',
          background: dotColor, display: 'inline-block', flexShrink: 0
        }} />
        {teamName} — Reservas
      </div>

      {bench.length === 0 ? (
        <div style={{ fontSize: 11, color: 'var(--text-muted)', textAlign: 'center', padding: '8px 0' }}>
          Nenhum reserva
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 0 }}>
          {bench.map((player, i) => {
            const attr = getMainAttr(player)
            return (
              <div key={player._id} style={{
                display: 'flex',
                alignItems: 'center',
                gap: 8,
                padding: '5px 0',
                borderBottom: i < bench.length - 1 ? '1px solid var(--border)' : 'none'
              }}>
                <span style={{
                  fontSize: 9, fontWeight: 700, color: dotColor,
                  fontFamily: 'var(--font-display)', minWidth: 28,
                  letterSpacing: '0.02em'
                }}>
                  {player.position}
                </span>
                <span style={{
                  fontSize: 11, color: 'var(--text-primary)', flex: 1,
                  overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'
                }}>
                  {player.name}
                </span>
                <span style={{
                  fontSize: 10, color: 'var(--text-muted)',
                  fontFamily: 'var(--font-display)', whiteSpace: 'nowrap'
                }}>
                  {attr.label} {attr.value}
                </span>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default function BenchPanel({ homeTeam, awayTeam, homeBench, awayBench }) {
  if (!homeTeam && !awayTeam) return null
  if (!homeBench?.length && !awayBench?.length) return null

  return (
    <div style={{ display: 'flex', gap: 10 }}>
      {homeTeam && (
        <BenchTeam
          teamName={homeTeam.name}
          bench={homeBench ?? []}
          isHome={true}
        />
      )}
      {awayTeam && (
        <BenchTeam
          teamName={awayTeam.name}
          bench={awayBench ?? []}
          isHome={false}
        />
      )}
    </div>
  )
}
