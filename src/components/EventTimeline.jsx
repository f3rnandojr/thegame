import { useMatchStore } from '../store'
import { EVENT_LABELS } from '../engine/matchEngine'

const EXCLUDE = new Set([
  'possession_change', 'kickoff', 'pass', 'dribble',
  'tackle', 'free_kick', 'pass_start', 'pass_complete',
  'carry', 'duel', 'tackle_success', 'foul_committed',
  'shot_release', 'shot_saved', 'ball_in_net', 'restart',
  'set_piece',
])

const SYSTEM_EVENTS = new Set(['half_time', 'full_time'])

const EVENT_CODES = {
  goal: 'G',
  shot: 'SH',
  save: 'SV',
  yellow_card: 'YC',
  red_card: 'RC',
  foul: 'FL',
  substitution: 'SB',
  corner: 'CK',
  offside: 'OF',
  half_time: 'HT',
  full_time: 'FT',
  tactical_adjustment: 'AI',
}

function getAccent(type) {
  if (type === 'goal') return 'var(--accent)'
  if (type === 'yellow_card') return '#f4d35e'
  if (type === 'red_card') return 'var(--danger)'
  if (type === 'substitution') return 'var(--home)'
  if (type === 'tactical_adjustment') return '#40c4ff'
  if (SYSTEM_EVENTS.has(type)) return 'rgba(255,255,255,0.18)'
  return 'transparent'
}

function getCardBg(type) {
  if (type === 'goal') return 'rgba(34,211,127,0.08)'
  if (type === 'yellow_card') return 'rgba(244,211,94,0.06)'
  if (type === 'red_card') return 'rgba(255,68,68,0.06)'
  if (type === 'substitution') return 'rgba(78,168,222,0.06)'
  if (type === 'tactical_adjustment') return 'rgba(64,196,255,0.07)'
  return 'rgba(255,255,255,0.035)'
}

function eventText(event, isSystem) {
  if (event.type === 'pass_start' && event.target_player_name) return `${event.player_name} para ${event.target_player_name}`
  if (event.type === 'pass_complete' && event.related_player_name) return `${event.player_name} recebe de ${event.related_player_name}`
  if (event.type === 'shot_saved' && event.related_player_name) return `${event.player_name} defende chute de ${event.related_player_name}`
  if (event.type === 'tackle_success' && event.related_player_name) return `${event.player_name} desarma ${event.related_player_name}`
  if (event.type === 'tactical_adjustment') return `Ajuste tático - ${event.detail || 'mudança de plano'}`
  return `${event.player_name && !isSystem ? `${event.player_name} - ` : ''}${EVENT_LABELS[event.type] ?? event.type}`
}

export default function EventTimeline({ events }) {
  const { currentMinute } = useMatchStore()

  const visible = events
    .map((e, idx) => ({ ...e, _key: idx }))
    .filter(e => !EXCLUDE.has(e.type) && (e.minute ?? 0) <= currentMinute)
    .reverse()

  return (
    <div style={{
      background: 'linear-gradient(180deg, rgba(255,255,255,0.045), rgba(255,255,255,0.02))',
      border: '1px solid rgba(255,255,255,0.09)',
      borderRadius: 'var(--radius-lg)',
      padding: 14,
      maxHeight: 330,
      overflowY: 'auto',
      boxShadow: '0 14px 36px rgba(0,0,0,0.22)',
    }}>
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        fontFamily: 'var(--font-display)',
        fontSize: 11,
        letterSpacing: '0.12em',
        color: 'var(--text-secondary)',
        textTransform: 'uppercase',
        marginBottom: 10,
      }}>
        <span>Eventos</span>
        <span style={{ color: 'var(--text-muted)', fontSize: 10 }}>{visible.length}</span>
      </div>

      {visible.length === 0 && (
        <div style={{ color: 'var(--text-muted)', fontSize: 12, textAlign: 'center', padding: '18px 0' }}>
          Aguardando inicio...
        </div>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        {visible.map(event => {
          const isSystem = SYSTEM_EVENTS.has(event.type)
          const accent = getAccent(event.type)
          const cardBg = getCardBg(event.type)

          return (
            <div
              key={event._key}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 10,
                padding: '9px 11px',
                borderRadius: 7,
                background: cardBg,
                border: '1px solid rgba(255,255,255,0.07)',
                borderLeft: `2px solid ${accent}`,
                animation: 'slideUp 0.2s ease',
              }}
            >
              <span style={{
                width: 28,
                height: 24,
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                borderRadius: 5,
                background: accent === 'transparent' ? 'rgba(255,255,255,0.06)' : accent,
                color: accent === 'transparent' ? 'var(--text-secondary)' : '#06100b',
                fontFamily: 'var(--font-display)',
                fontSize: 11,
                fontWeight: 800,
                flexShrink: 0,
                lineHeight: 1,
              }}>
                {EVENT_CODES[event.type] ?? '-'}
              </span>

              <span style={{
                fontFamily: 'var(--font-display)',
                fontSize: 13,
                fontWeight: 700,
                color: isSystem ? 'var(--text-muted)' : 'var(--accent)',
                minWidth: 32,
                flexShrink: 0,
              }}>
                {event.minute != null ? `${event.minute}'` : ''}
              </span>

              <span style={{
                fontSize: 13,
                color: isSystem ? 'var(--text-muted)' : 'var(--text-primary)',
                fontStyle: isSystem ? 'italic' : 'normal',
                flex: 1,
                minWidth: 0,
              }}>
                <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {eventText(event, isSystem)}
                </div>
                {event.type === 'substitution' && event.detail && (
                  <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginTop: 2 }}>
                    {event.detail}
                  </div>
                )}
              </span>

              {!isSystem && event.team && (
                <span style={{
                  width: 7,
                  height: 7,
                  borderRadius: '50%',
                  flexShrink: 0,
                  background: event.team === 'home' ? 'var(--home)' : 'var(--away)',
                }} />
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
