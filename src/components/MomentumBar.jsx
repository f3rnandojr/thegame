const TOTAL_MINUTES = 90
const BUCKET = 5
const SEGMENTS = TOTAL_MINUTES / BUCKET  // 18

export default function MomentumBar({ momentumData, currentMinute }) {
  return (
    <div style={{
      background: 'var(--bg-card)',
      border: '1px solid var(--border)',
      borderRadius: 'var(--radius-lg)',
      padding: '10px 16px'
    }}>
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginBottom: 8
      }}>
        <div style={{
          fontFamily: 'var(--font-display)',
          fontSize: 10,
          letterSpacing: '0.1em',
          color: 'var(--text-muted)',
          textTransform: 'uppercase'
        }}>
          Momentum
        </div>
        <div style={{ display: 'flex', gap: 12, fontSize: 9, fontFamily: 'var(--font-display)', color: 'var(--text-muted)' }}>
          <span style={{ color: '#4fc3f7' }}>■ Casa</span>
          <span style={{ color: '#ef9a9a' }}>■ Visitante</span>
        </div>
      </div>

      <div style={{
        display: 'flex',
        gap: 2,
        height: 18,
        borderRadius: 4,
        overflow: 'hidden'
      }}>
        {Array.from({ length: SEGMENTS }, (_, i) => {
          const bucketStart = i * BUCKET
          const bucketEnd = bucketStart + BUCKET
          const team = momentumData?.[i]
          const isPlayed = bucketEnd <= currentMinute + 1

          let bg = 'var(--bg-secondary)'
          if (isPlayed) {
            if (team === 'home') bg = 'rgba(79,195,247,0.65)'
            else if (team === 'away') bg = 'rgba(239,154,154,0.65)'
            else bg = 'rgba(255,255,255,0.08)'
          }

          const isHalfTimeBorder = i === 9  // after 45'

          return (
            <div
              key={i}
              title={`${bucketStart}'–${bucketEnd}'`}
              style={{
                flex: 1,
                background: bg,
                borderRadius: 2,
                opacity: isPlayed ? 1 : 0.2,
                transition: 'background 0.35s ease',
                borderRight: isHalfTimeBorder ? '1px solid rgba(255,255,255,0.2)' : 'none'
              }}
            />
          )
        })}
      </div>

      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        marginTop: 4,
        fontSize: 8,
        color: 'var(--text-muted)',
        fontFamily: 'var(--font-display)'
      }}>
        <span>0'</span>
        <span>45'</span>
        <span>90'</span>
      </div>
    </div>
  )
}
