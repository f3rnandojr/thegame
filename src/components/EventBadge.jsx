import { EVENT_LABELS } from '../engine/matchEngine'

export default function EventBadge({ event, visible }) {
  if (!event || !visible) return null

  const label  = EVENT_LABELS[event.type] || event.type
  const isGoal = event.type === 'goal'
  const description =
    event.type === 'pass_start' && event.target_player_name ? `${event.player_name} para ${event.target_player_name}` :
    event.type === 'pass_complete' && event.related_player_name ? `${event.player_name} recebe de ${event.related_player_name}` :
    event.type === 'shot_saved' && event.related_player_name ? `${event.player_name} defende chute de ${event.related_player_name}` :
    event.type === 'tackle_success' && event.related_player_name ? `${event.player_name} desarma ${event.related_player_name}` :
    event.type === 'tactical_adjustment' ? `Ajuste tático ${event.detail || ''}` :
    event.player_name

  return (
    <div style={{
      display: 'inline-flex',
      alignItems: 'center',
      gap: 10,
      padding: isGoal ? '9px 20px' : '6px 16px',
      backdropFilter: 'blur(12px)',
      WebkitBackdropFilter: 'blur(12px)',
      background: isGoal ? 'rgba(0,230,118,0.18)' : 'rgba(0,0,0,0.45)',
      border: isGoal
        ? '1px solid rgba(0,230,118,0.35)'
        : '1px solid rgba(255,255,255,0.12)',
      borderRadius: 20,
      fontFamily: 'var(--font-display)',
      fontSize: isGoal ? 15 : 12,
      fontWeight: isGoal ? 700 : 500,
      letterSpacing: '0.06em',
      textTransform: 'uppercase',
      color: isGoal ? '#00e676' : 'var(--text-primary)',
      animation: 'fadeInUp 0.25s ease',
      pointerEvents: 'none',
      whiteSpace: 'nowrap',
    }}>
      {description && (
        <span style={{
          fontWeight: 400,
          fontSize: isGoal ? 13 : 11,
          color: isGoal ? 'rgba(0,230,118,0.8)' : 'var(--text-secondary)',
        }}>
          {description}
        </span>
      )}
      <span>{label}</span>
      {event.minute != null && (
        <span style={{
          fontWeight: 700,
          fontSize: isGoal ? 13 : 11,
          color: '#00e676',
        }}>
          {event.minute}'
        </span>
      )}
    </div>
  )
}
