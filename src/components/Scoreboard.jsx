import { useMatchStore } from '../store'

export default function Scoreboard({ homeTeam, awayTeam }) {
  const { score, currentMinute, matchStatus } = useMatchStore()

  const statusLabel = {
    idle: '',
    simulating: `${currentMinute}'`,
    halftime: 'HT',
    half_time: 'HT',
    finished: 'FT'
  }

  return (
    <div style={{
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      gap: 12,
      padding: '16px 18px',
      background: 'linear-gradient(180deg, rgba(255,255,255,0.055), rgba(255,255,255,0.025))',
      borderRadius: 'var(--radius-lg)',
      border: '1px solid rgba(255,255,255,0.1)',
      marginBottom: 8,
      boxShadow: '0 16px 42px rgba(0,0,0,0.28), inset 0 1px 0 rgba(255,255,255,0.05)',
      backdropFilter: 'blur(12px)',
      WebkitBackdropFilter: 'blur(12px)',
    }}>
      {/* Time da casa */}
      <div style={{ flex: 1, textAlign: 'right', paddingRight: 12, minWidth: 0 }}>
        <div style={{
          fontFamily: 'var(--font-display)',
          fontSize: 'clamp(18px, 2.6vw, 28px)',
          fontWeight: 700,
          letterSpacing: '0.02em',
          textTransform: 'uppercase',
          color: 'var(--text-primary)',
          whiteSpace: 'nowrap',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
        }}>
          {homeTeam?.name || '---'}
        </div>
        <div style={{ fontSize: 11, color: 'var(--home)', marginTop: 2, fontWeight: 700, letterSpacing: '0.08em', textTransform: 'uppercase' }}>
          {homeTeam?.formation || ''}
        </div>
      </div>

      {/* Placar */}
      <div style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        minWidth: 132,
        padding: '2px 18px 0',
        borderLeft: '1px solid rgba(255,255,255,0.08)',
        borderRight: '1px solid rgba(255,255,255,0.08)',
      }}>
        <div style={{
          fontFamily: 'var(--font-display)',
          fontSize: 'clamp(42px, 6vw, 62px)',
          fontWeight: 700,
          color: 'var(--text-primary)',
          lineHeight: 0.9,
          letterSpacing: '0.02em',
          fontVariantNumeric: 'tabular-nums',
        }}>
          {score.home}<span style={{ color: 'var(--text-muted)', padding: '0 8px' }}>:</span>{score.away}
        </div>
        <div style={{
          marginTop: 8,
          fontFamily: 'var(--font-display)',
          fontSize: 13,
          color: matchStatus === 'simulating' ? 'var(--accent)' : 'var(--text-secondary)',
          letterSpacing: '0.08em',
          minHeight: 18,
          fontWeight: 700,
        }}>
          {statusLabel[matchStatus]}
        </div>
      </div>

      {/* Time visitante */}
      <div style={{ flex: 1, textAlign: 'left', paddingLeft: 12, minWidth: 0 }}>
        <div style={{
          fontFamily: 'var(--font-display)',
          fontSize: 'clamp(18px, 2.6vw, 28px)',
          fontWeight: 700,
          letterSpacing: '0.02em',
          textTransform: 'uppercase',
          color: 'var(--text-primary)',
          whiteSpace: 'nowrap',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
        }}>
          {awayTeam?.name || '---'}
        </div>
        <div style={{ fontSize: 11, color: 'var(--away)', marginTop: 2, fontWeight: 700, letterSpacing: '0.08em', textTransform: 'uppercase' }}>
          {awayTeam?.formation || ''}
        </div>
      </div>
    </div>
  )
}
