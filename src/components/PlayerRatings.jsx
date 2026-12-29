const POSITION_ORDER = {
  GK: 0, CB: 1, LB: 2, RB: 3,
  CDM: 4, CM: 5, CAM: 6,
  LW: 7, RW: 8, ST: 9
}

function ratingColor(r) {
  if (r >= 8.0) return '#00e676'
  if (r >= 7.0) return '#69f0ae'
  if (r >= 6.0) return '#fff176'
  if (r >= 5.0) return '#ffb74d'
  return '#ef9a9a'
}

function TeamRatings({ teamName, starters, ratings, isHome }) {
  const dotColor = isHome ? '#4fc3f7' : '#ef9a9a'
  const sorted = [...starters].sort(
    (a, b) => (POSITION_ORDER[a.position] ?? 9) - (POSITION_ORDER[b.position] ?? 9)
  )

  return (
    <div style={{ flex: 1, minWidth: 0 }}>
      <div style={{
        display: 'flex',
        alignItems: 'center',
        gap: 6,
        marginBottom: 8,
        fontFamily: 'var(--font-display)',
        fontSize: 10,
        letterSpacing: '0.08em',
        color: 'var(--text-muted)',
        textTransform: 'uppercase'
      }}>
        <span style={{
          width: 8, height: 8, borderRadius: '50%',
          background: dotColor, display: 'inline-block', flexShrink: 0
        }} />
        {teamName}
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 0 }}>
        {sorted.map(player => {
          const rating = ratings?.[player._id] ?? 6.0
          return (
            <div key={player._id} style={{
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              padding: '4px 0',
              borderBottom: '1px solid rgba(255,255,255,0.04)'
            }}>
              <span style={{
                fontSize: 9, fontWeight: 700, color: dotColor,
                fontFamily: 'var(--font-display)', minWidth: 28,
                letterSpacing: '0.02em', flexShrink: 0
              }}>
                {player.position}
              </span>
              <span style={{
                fontSize: 11, color: 'var(--text-primary)',
                flex: 1, overflow: 'hidden',
                textOverflow: 'ellipsis', whiteSpace: 'nowrap'
              }}>
                {player.name.split(' ').pop()}
              </span>
              <span style={{
                fontSize: 12,
                fontWeight: 700,
                color: ratingColor(rating),
                fontFamily: 'var(--font-display)',
                minWidth: 30,
                textAlign: 'right',
                flexShrink: 0,
                transition: 'color 0.3s'
              }}>
                {rating.toFixed(1)}
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}

export default function PlayerRatings({ homeTeam, awayTeam, homeStarters, awayStarters, ratings }) {
  if (!homeTeam && !awayTeam) return null
  if (!homeStarters?.length && !awayStarters?.length) return null

  return (
    <div style={{
      background: 'var(--bg-card)',
      border: '1px solid var(--border)',
      borderRadius: 'var(--radius-lg)',
      padding: '12px 16px'
    }}>
      <div style={{
        fontFamily: 'var(--font-display)',
        fontSize: 10,
        letterSpacing: '0.1em',
        color: 'var(--text-muted)',
        textTransform: 'uppercase',
        textAlign: 'center',
        marginBottom: 12
      }}>
        Notas dos Jogadores
      </div>
      <div style={{ display: 'flex', gap: 24 }}>
        {homeTeam && homeStarters?.length > 0 && (
          <TeamRatings
            teamName={homeTeam.name}
            starters={homeStarters}
            ratings={ratings}
            isHome={true}
          />
        )}
        {homeTeam && awayTeam && homeStarters?.length > 0 && awayStarters?.length > 0 && (
          <div style={{ width: 1, background: 'var(--border)', flexShrink: 0 }} />
        )}
        {awayTeam && awayStarters?.length > 0 && (
          <TeamRatings
            teamName={awayTeam.name}
            starters={awayStarters}
            ratings={ratings}
            isHome={false}
          />
        )}
      </div>
    </div>
  )
}
