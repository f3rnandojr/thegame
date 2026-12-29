import { useEffect, useMemo, useState } from 'react'
import { EVENT_LABELS } from '../engine/matchEngine'

const TRACKED_EVENTS = new Set([
  'kickoff',
  'restart',
  'pass_start',
  'pass',
  'pass_complete',
  'carry',
  'dribble',
  'duel',
  'tackle',
  'tackle_success',
  'foul',
  'foul_committed',
  'set_piece',
  'corner',
  'free_kick',
  'penalty',
  'shot_release',
  'shot',
  'save',
  'shot_saved',
  'goal',
  'ball_in_net',
  'possession_change',
  'tactical_adjustment',
])

const EVENT_ACCENT = {
  goal: '#00e676',
  ball_in_net: '#00e676',
  shot: '#ffaa00',
  shot_release: '#ffaa00',
  save: '#4fc3f7',
  shot_saved: '#4fc3f7',
  foul: '#ff6b6b',
  foul_committed: '#ff6b6b',
  yellow_card: '#ffd54f',
  red_card: '#ff4444',
  tackle: '#7dd3fc',
  tackle_success: '#7dd3fc',
}

function clamp(value, min = 2, max = 98) {
  const n = Number(value)
  if (!Number.isFinite(n)) return 50
  return Math.max(min, Math.min(max, n))
}

function pointFromEvent(event) {
  if (!event) return { x: 50, y: 50, tx: 50, ty: 50 }
  const x = clamp(event.x)
  const y = clamp(event.y)
  const tx = event.target_x == null ? x : clamp(event.target_x)
  const ty = event.target_y == null ? y : clamp(event.target_y)
  return { x, y, tx, ty }
}

function teamColor(team) {
  return team === 'away' ? '#d94848' : '#d8b94a'
}

function mirrorBounds(bounds) {
  return [100 - bounds[1], 100 - bounds[0]]
}

function visualBounds(player, attacking) {
  const position = player?.position
  let bounds
  if (position === 'GK') bounds = [4, attacking ? 18 : 14]
  else if (['CB'].includes(position)) bounds = [12, attacking ? 54 : 44]
  else if (['LB', 'RB'].includes(position)) bounds = [12, attacking ? 72 : 54]
  else if (position === 'CDM') bounds = [24, attacking ? 62 : 54]
  else if (position === 'CM') bounds = [24, attacking ? 78 : 66]
  else if (position === 'CAM') bounds = [40, attacking ? 88 : 74]
  else if (['LW', 'RW'].includes(position)) bounds = [44, attacking ? 94 : 80]
  else if (position === 'ST') bounds = [48, attacking ? 96 : 84]
  else bounds = [4, 96]
  return player?.team === 'away' ? mirrorBounds(bounds) : bounds
}

function clampVisualPlayerX(player, eventTeam, x) {
  const attacking = player?.team === eventTeam
  const [min, max] = visualBounds(player, attacking)
  return clamp(x, min, max)
}

function eventLabel(event) {
  if (!event) return 'Aguardando'
  if (event.type === 'pass_start') return 'Passe'
  if (event.type === 'pass_complete') return 'Recepção'
  if (event.type === 'shot_release') return 'Finalização'
  if (event.type === 'shot_saved') return 'Defesa'
  if (event.type === 'ball_in_net') return 'Gol'
  if (event.type === 'foul_committed') return 'Falta'
  if (event.type === 'tackle_success') return 'Desarme'
  if (event.type === 'set_piece') return EVENT_LABELS[event.detail] || 'Bola parada'
  if (event.type === 'tactical_adjustment') return 'Ajuste tático'
  return EVENT_LABELS[event.type] || event.type
}

function eventDescription(event, teamName) {
  if (!event) return 'Aguardando lance'
  if (event.type === 'pass_start' && event.player_name && event.target_player_name) {
    return `${event.player_name} para ${event.target_player_name}`
  }
  if (event.type === 'pass_complete' && event.player_name && event.related_player_name) {
    return `${event.player_name} recebe de ${event.related_player_name}`
  }
  if (event.type === 'shot_saved' && event.player_name && event.related_player_name) {
    return `${event.player_name} defende chute de ${event.related_player_name}`
  }
  if (event.type === 'tackle_success' && event.player_name && event.related_player_name) {
    return `${event.player_name} desarma ${event.related_player_name}`
  }
  if (event.type === 'tactical_adjustment') {
    return `${teamName || 'Time'} mudou ${event.detail || 'o plano'}`
  }
  return event.player_name || teamName || 'Aguardando lance'
}

export default function LiveMatchPitch({ event, homeTeam, awayTeam, userTeamSide, playerRatings = {} }) {
  const [displayPoint, setDisplayPoint] = useState(() => pointFromEvent(event))
  const point = useMemo(() => pointFromEvent(event), [event])
  const playerPositions = Array.isArray(event?.player_positions) ? event.player_positions : []
  const activeEvent = event && TRACKED_EVENTS.has(event.type) ? event : null
  const accent = EVENT_ACCENT[activeEvent?.type] || teamColor(activeEvent?.team)
  const teamName = activeEvent?.team === 'away' ? awayTeam?.name : homeTeam?.name
  const description = eventDescription(activeEvent, teamName)
  const hasMovement = Math.abs(point.x - point.tx) > 0.1 || Math.abs(point.y - point.ty) > 0.1
  const movementPath = `M ${point.x} ${point.y * 0.64} Q ${(point.x + point.tx) / 2} ${((point.y + point.ty) / 2) * 0.64 - 1.8} ${point.tx} ${point.ty * 0.64}`

  useEffect(() => {
    setDisplayPoint(point)
  }, [point.x, point.y])

  useEffect(() => {
    const id = window.setTimeout(() => setDisplayPoint({ ...point, x: point.tx, y: point.ty }), 40)
    return () => window.clearTimeout(id)
  }, [point.x, point.y, point.tx, point.ty])

  return (
    <div style={{
      position: 'relative',
      overflow: 'hidden',
      borderRadius: 8,
      border: '1px solid rgba(255,255,255,0.12)',
      background: '#111814',
      boxShadow: '0 18px 54px rgba(0,0,0,0.34), inset 0 0 0 1px rgba(255,255,255,0.035)',
    }}>
      <div style={{
        position: 'absolute',
        inset: 0,
        background: 'linear-gradient(180deg, rgba(255,255,255,0.1), transparent 22%), radial-gradient(ellipse at 50% 48%, rgba(225,244,178,0.12), transparent 50%)',
        pointerEvents: 'none',
      }} />

      <svg viewBox="0 0 100 64" role="img" aria-label="Campo 2D da partida" style={{
        display: 'block',
        width: '100%',
        aspectRatio: '100 / 64',
      }}>
        <defs>
          <clipPath id="fieldClip">
            <rect x="3" y="4" width="94" height="56" />
          </clipPath>
          <filter id="ballGlow">
            <feGaussianBlur stdDeviation="0.8" result="coloredBlur" />
            <feMerge>
              <feMergeNode in="coloredBlur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
          <linearGradient id="homeDisc" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="#f0d76c" />
            <stop offset="48%" stopColor="#d1a82d" />
            <stop offset="100%" stopColor="#8d6516" />
          </linearGradient>
          <linearGradient id="awayDisc" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="#ef7771" />
            <stop offset="50%" stopColor="#c63e3d" />
            <stop offset="100%" stopColor="#7c2028" />
          </linearGradient>
          <linearGradient id="ballPaint" x1="0" x2="1" y1="0" y2="1">
            <stop offset="0%" stopColor="#ffffff" />
            <stop offset="58%" stopColor="#dfe5e3" />
            <stop offset="100%" stopColor="#9ba5a2" />
          </linearGradient>
          <filter id="softShadow" x="-60%" y="-60%" width="220%" height="220%">
            <feDropShadow dx="0" dy="0.7" stdDeviation="0.45" floodColor="#000" floodOpacity="0.45" />
          </filter>
          <filter id="tokenGlow" x="-60%" y="-60%" width="220%" height="220%">
            <feDropShadow dx="0" dy="0.55" stdDeviation="0.55" floodColor="#000" floodOpacity="0.5" />
          </filter>
        </defs>

        {/* Fundo base + listras verticais clippadas ao campo */}
        <rect x="0" y="0" width="100" height="64" fill="#254c21" />
        {Array.from({ length: 13 }).map((_, idx) => (
          <rect key={idx} x={3 + idx * 8} y="0" width="8" height="64"
            fill={idx % 2 === 0 ? '#3e6f2f' : '#315d28'}
            clipPath="url(#fieldClip)" />
        ))}
        <rect x="3" y="4" width="94" height="56" fill="rgba(255,255,255,0.05)" clipPath="url(#fieldClip)" />

        {/* Bordas, linha do meio e círculo central */}
        <rect x="3" y="4" width="94" height="56" fill="none" stroke="rgba(255,255,255,0.6)" strokeWidth="0.55" />
        <line x1="50" y1="4" x2="50" y2="60" stroke="rgba(255,255,255,0.55)" strokeWidth="0.55" />
        <circle cx="50" cy="32" r="7.2" fill="none" stroke="rgba(255,255,255,0.48)" strokeWidth="0.55" />
        <circle cx="50" cy="32" r="0.42" fill="rgba(255,255,255,0.62)" />

        {/* Área home (esquerda) */}
        <rect x="3" y="19" width="13" height="26" fill="none" stroke="rgba(255,255,255,0.48)" strokeWidth="0.55" />
        <rect x="3" y="25" width="5" height="14" fill="none" stroke="rgba(255,255,255,0.48)" strokeWidth="0.55" />
        <path d="M 16 24.84 A 8.2 8.2 0 0 1 16 39.16" fill="none" stroke="rgba(255,255,255,0.44)" strokeWidth="0.7" />
        <circle cx="12" cy="32" r="0.42" fill="rgba(255,255,255,0.62)" />
        <path d="M 2.7 26.7 L -1.2 28.7 L -1.2 35.3 L 2.7 37.3" fill="none" stroke="rgba(255,255,255,0.72)" strokeWidth="0.45" />
        <path d="M -1.2 28.7 L 2.7 30.1 M -1.2 30.4 L 2.7 31.4 M -1.2 32.1 L 2.7 32.7 M -1.2 33.8 L 2.7 34 M -1.2 35.3 L 2.7 35.3" stroke="rgba(255,255,255,0.42)" strokeWidth="0.18" />

        {/* Área away (direita) */}
        <rect x="84" y="19" width="13" height="26" fill="none" stroke="rgba(255,255,255,0.48)" strokeWidth="0.55" />
        <rect x="92" y="25" width="5" height="14" fill="none" stroke="rgba(255,255,255,0.48)" strokeWidth="0.55" />
        <path d="M 84 24.84 A 8.2 8.2 0 0 0 84 39.16" fill="none" stroke="rgba(255,255,255,0.44)" strokeWidth="0.7" />
        <circle cx="88" cy="32" r="0.42" fill="rgba(255,255,255,0.62)" />
        <path d="M 97.3 26.7 L 101.2 28.7 L 101.2 35.3 L 97.3 37.3" fill="none" stroke="rgba(255,255,255,0.72)" strokeWidth="0.45" />
        <path d="M 101.2 28.7 L 97.3 30.1 M 101.2 30.4 L 97.3 31.4 M 101.2 32.1 L 97.3 32.7 M 101.2 33.8 L 97.3 34 M 101.2 35.3 L 97.3 35.3" stroke="rgba(255,255,255,0.42)" strokeWidth="0.18" />

        {activeEvent && hasMovement && (
          <>
            <path d={movementPath} stroke="rgba(255,255,255,0.4)" strokeWidth="3.6" strokeLinecap="round" fill="none" opacity="0.23" />
            <path d={movementPath} stroke={accent} strokeWidth="1.15" strokeLinecap="round" fill="none" opacity="0.52" />
            <path d={movementPath} stroke="rgba(255,255,255,0.75)" strokeWidth="0.35" strokeLinecap="round" fill="none" opacity="0.5" />
            <circle cx={point.tx} cy={point.ty * 0.64} r="1.15" fill="none" stroke={accent} strokeWidth="0.45" opacity="0.78" />
          </>
        )}

        {playerPositions.map((player) => {
          const isHome = player.team === 'home'
          const hasBall = player.has_ball || player.name === activeEvent?.player_name
          const showUserLabel = userTeamSide && player.team === userTeamSide
          const rating = playerRatings[player.id] ?? playerRatings[player.name] ?? 6.0
          const lastName = String(player.name || '').split(' ').filter(Boolean).pop() || ''
          const outerR = hasBall ? 3.55 : 2.65
          const outerFill = isHome ? 'url(#homeDisc)' : 'url(#awayDisc)'
          const outerStroke = hasBall ? '#fff7c0' : 'rgba(255,255,255,0.34)'
          const outerStrokeWidth = hasBall ? 0.75 : 0.35
          const px = clampVisualPlayerX(player, activeEvent?.team, player.x)
          const py = clamp(player.y) * 0.64
          return (
            <g key={`${player.team}-${player.id}`} style={{
              transition: 'transform 620ms cubic-bezier(.2,.8,.2,1)',
              transform: `translate(${px}px, ${py}px)`,
            }}>
              <ellipse cx="0" cy="2.35" rx={outerR * 1.05} ry="0.75" fill="rgba(0,0,0,0.34)" />
              {hasBall && (
                <circle r="4.65" fill="none" stroke={accent} strokeWidth="0.55" opacity="0.7" />
              )}
              <circle r={outerR} fill={outerFill} stroke={outerStroke} strokeWidth={outerStrokeWidth} filter="url(#tokenGlow)" />
              <ellipse cx="-0.45" cy="-0.85" rx={outerR * 0.52} ry={outerR * 0.24} fill="rgba(255,255,255,0.34)" />
              <circle r={outerR * 0.62} fill="rgba(0,0,0,0.08)" />
              <text
                x="0"
                y="0.45"
                textAnchor="middle"
                dominantBaseline="middle"
                fontSize={hasBall ? '2.0' : '1.65'}
                fontWeight="800"
                fill="white"
                stroke="rgba(0,0,0,0.25)"
                strokeWidth="0.12"
                paintOrder="stroke"
                style={{ pointerEvents: 'none' }}
              >
                {player.number}
              </text>
              {showUserLabel && (
                <g transform="translate(0, 6.25)">
                  <rect
                    x="-6.2"
                    y="-1.9"
                    width="12.4"
                    height="3.9"
                    rx="0.9"
                    fill="rgba(7,11,16,0.72)"
                    stroke="rgba(255,255,255,0.16)"
                    strokeWidth="0.18"
                  />
                  <text
                    x="0"
                    y="-0.35"
                    textAnchor="middle"
                    dominantBaseline="middle"
                    fontSize="1.25"
                    fontWeight="800"
                    fill="#f6fbff"
                    style={{ pointerEvents: 'none' }}
                  >
                    {lastName}
                  </text>
                  <text
                    x="0"
                    y="1.15"
                    textAnchor="middle"
                    dominantBaseline="middle"
                    fontSize="1.05"
                    fontWeight="800"
                    fill={rating >= 7 ? '#74f2a0' : rating < 5.8 ? '#ff9b9b' : '#d8e3ec'}
                    style={{ pointerEvents: 'none' }}
                  >
                    {Number(rating || 6).toFixed(1)}
                  </text>
                </g>
              )}
            </g>
          )
        })}

        {/* Bola */}
        <g style={{
          transition: 'transform 520ms cubic-bezier(.2,.8,.2,1)',
          transform: `translate(${displayPoint.x}px, ${displayPoint.y * 0.64}px)`,
        }}>
          <ellipse cx="0.35" cy="1.25" rx="1.3" ry="0.45" fill="rgba(0,0,0,0.36)" />
          <circle r="1.15" fill="url(#ballPaint)" stroke="rgba(0,0,0,0.38)" strokeWidth="0.18" filter="url(#softShadow)" />
          <path d="M -0.45 -0.5 L 0.1 -0.15 L -0.12 0.44 L -0.68 0.14 Z" fill="#2d3436" opacity="0.72" />
          <path d="M 0.46 -0.35 L 0.74 0.16 L 0.27 0.55 L 0.02 0.08 Z" fill="#2d3436" opacity="0.58" />
        </g>
      </svg>

      <div style={{
        position: 'absolute',
        top: 14,
        left: 14,
        minWidth: 210,
        maxWidth: 'min(420px, calc(100% - 28px))',
        padding: '9px 13px',
        borderRadius: 8,
        background: 'rgba(7,11,16,0.76)',
        border: '1px solid rgba(255,255,255,0.12)',
        backdropFilter: 'blur(10px)',
        WebkitBackdropFilter: 'blur(10px)',
        textAlign: 'left',
        pointerEvents: 'none',
      }}>
        <div style={{
          display: 'flex',
          justifyContent: 'flex-start',
          alignItems: 'center',
          gap: 10,
          minHeight: 24,
          fontFamily: 'var(--font-display)',
          fontSize: 17,
          fontWeight: 700,
          letterSpacing: '0.08em',
          textTransform: 'uppercase',
          color: activeEvent ? '#f6fbff' : 'var(--text-muted)',
        }}>
          <span style={{
            width: 8,
            height: 8,
            borderRadius: 999,
            background: activeEvent ? accent : 'var(--text-muted)',
            boxShadow: activeEvent ? `0 0 14px ${accent}` : 'none',
            flex: '0 0 auto',
          }} />
          <span>{eventLabel(activeEvent)}</span>
        </div>
        <div style={{
          marginTop: 2,
          fontSize: 12,
          color: 'var(--text-secondary)',
          whiteSpace: 'nowrap',
          overflow: 'hidden',
          textOverflow: 'ellipsis',
        }}>
          {description}
          {activeEvent?.minute != null ? ` · ${activeEvent.minute}'` : ''}
        </div>
      </div>

      <div style={{
        position: 'absolute',
        bottom: 10,
        left: 14,
        right: 14,
        display: 'flex',
        justifyContent: 'space-between',
        fontFamily: 'var(--font-display)',
        fontSize: 11,
        letterSpacing: '0.1em',
        color: 'rgba(232,237,242,0.7)',
        textTransform: 'uppercase',
        pointerEvents: 'none',
      }}>
        <span style={{ color: 'var(--home)' }}>{homeTeam?.name || 'Casa'}</span>
        <span style={{ color: 'var(--away)' }}>{awayTeam?.name || 'Visitante'}</span>
      </div>
    </div>
  )
}
