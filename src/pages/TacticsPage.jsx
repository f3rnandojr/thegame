import { useState, useRef, useEffect } from 'react'
import { useMatchStore } from '../store'
import { userTeamAPI, teamsAPI, leagueAPI } from '../services/api'
import {
  getFormationSlotMap,
  getPositionMismatchSeverity,
  pickStartersForFormation,
} from '../utils/tacticsFormation.js'

// ─── Constants ────────────────────────────────────────────────────────────────

const FORMATIONS = ['4-3-3', '4-4-2', '4-2-3-1', '3-5-2', '5-3-2', '4-1-4-1']

const FORMATION_ROWS = {
  '4-3-3':   [1, 4, 3, 3],
  '4-4-2':   [1, 4, 4, 2],
  '4-2-3-1': [1, 4, 2, 3, 1],
  '3-5-2':   [1, 3, 5, 2],
  '5-3-2':   [1, 5, 3, 2],
  '4-1-4-1': [1, 4, 1, 4, 1],
}

const RADAR_AXES = [
  { key: 'pace',      label: 'SPD' },
  { key: 'shooting',  label: 'SHO' },
  { key: 'passing',   label: 'PAS' },
  { key: 'dribbling', label: 'DRB' },
  { key: 'defending', label: 'DEF' },
  { key: 'physical',  label: 'PHY' },
]

const GK_ROLES  = ['traditional_keeper', 'distributor']
const CB_ROLES = ['stopper', 'libero', 'ball_playing', 'no_nonsense']
const FULLBACK_ROLES = ['full_back', 'wing_back', 'attacking_fullback', 'defensive_fullback', 'inverted_fullback']
const CDM_ROLES = ['anchor', 'defensive', 'ball_winner', 'deep_lying_playmaker']
const CM_ROLES = [...CDM_ROLES, 'box_to_box', 'ritmista', 'advanced_playmaker']
const CAM_ROLES = ['advanced_playmaker', 'armador_ofensivo', 'shadow_striker']
const WIDE_ROLES = ['winger', 'inside_forward', 'wide_forward']
const ST_ROLES = ['advanced_forward', 'poacher', 'target_man', 'false_nine']

const POSITION_ROLES = {
  GK: GK_ROLES,
  CB: CB_ROLES, LB: FULLBACK_ROLES, RB: FULLBACK_ROLES,
  CDM: CDM_ROLES, CM: CM_ROLES,
  CAM: CAM_ROLES, LW: WIDE_ROLES, RW: WIDE_ROLES, ST: ST_ROLES,
}

const ROLE_LABELS = {
  traditional_keeper: 'Goleiro Tradicional', distributor: 'Goleiro Distribuidor',
  stopper: 'Defensor', libero: 'Líbero',
  defensive_fullback: 'Lateral Defensivo', attacking_fullback: 'Lateral Ofensivo', inverted_fullback: 'Ala Invertido',
  defensive: 'Volante', ball_winner: 'Volante Combativo', deep_lying_playmaker: 'Armador Recuado',
  box_to_box: 'Box to Box', ritmista: 'Meia de Ligação', advanced_playmaker: 'Meia Avançado',
  armador_ofensivo: 'Armador Ofensivo',
  attacking: 'Attacking MF', pressing_forward: 'Pressing FW', target_man: 'Centro Avante',
  poacher: 'Poacher', false_nine: 'Falso 9', wide_forward: 'Ala',
}

const STRATEGIES = [
  { id: 'counter_attack', name: 'COUNTER ATTACK',  desc: 'Recua linhas, transição rápida' },
  { id: 'total_attack',   name: 'TOTAL ATTACK',    desc: 'Linhas altas, pressão total' },
  { id: 'park_the_bus',   name: 'PARK THE BUS',    desc: 'Bloco baixo, defensivo' },
  { id: 'possession',     name: 'POSSESSION',      desc: 'Passes curtos, posse de bola' },
]

const MARKING_STYLES = [
  { id: 'normal',     label: 'NORMAL' },
  { id: 'aggressive', label: 'AGGRESSIVE' },
  { id: 'hard',       label: 'HARD' },
]

const ATTACKING_FOCUS = [
  { id: 'mixed', label: 'Misto' },
  { id: 'central', label: 'Meio' },
  { id: 'wide', label: 'Laterais' },
  { id: 'left', label: 'Esquerda' },
  { id: 'right', label: 'Direita' },
  { id: 'direct', label: 'Direto' },
]

const BENCH_LIMIT = 12

const COMPATIBLE_POSITIONS = {
  GK:  ['GK'],
  CB:  ['CB', 'LB', 'RB'],
  LB:  ['LB', 'CB', 'RB'],
  RB:  ['RB', 'CB', 'LB'],
  CDM: ['CDM', 'CM'],
  CM:  ['CM', 'CDM', 'CAM'],
  CAM: ['CAM', 'CM', 'LW', 'RW'],
  LW:  ['LW', 'RW', 'ST', 'CAM'],
  RW:  ['RW', 'LW', 'ST', 'CAM'],
  ST:  ['ST', 'LW', 'RW'],
}

const GK_ATTRS  = ['reflexes', 'handling', 'composure', 'positioning']
const DEF_ATTRS = ['defending', 'tackling', 'physical']
const MID_ATTRS = ['passing', 'stamina', 'tackling']
const ATK_ATTRS = ['shooting', 'pace', 'dribbling']

const DEF_POSITIONS = ['CB', 'LB', 'RB']
const MID_POSITIONS = ['CDM', 'CM', 'CAM']
const ATK_POSITIONS = ['LW', 'RW', 'ST']
const POSITION_ORDER = {
  GK: 0,
  LB: 10, CB: 11, RB: 12,
  CDM: 20, CM: 21, CAM: 22,
  LW: 30, ST: 31, RW: 32,
}

// ─── Helpers ──────────────────────────────────────────────────────────────────

function lastName(name) {
  const parts = name.trim().split(' ')
  return parts[parts.length - 1]
}

function attrScore(player, keys) {
  const attrs = player?.attributes || {}
  return keys.reduce((s, k) => s + (attrs[k] ?? 50), 0) / keys.length
}

function formatOverall(value) {
  return Math.round(Number(value || 0))
}

function clubPrimaryColor(teamName, alpha = 0.95) {
  const normalized = (teamName || '').toLowerCase()
  if (normalized.includes('goi')) return `rgba(0,132,61,${alpha})`
  if (normalized.includes('atl')) return `rgba(220,46,38,${alpha})`
  if (normalized.includes('vila')) return `rgba(216,34,44,${alpha})`
  if (normalized.includes('fortaleza')) return `rgba(17,82,161,${alpha})`
  return `rgba(0,160,84,${alpha})`
}

function sortPlayersForFormation(players) {
  return [...(players ?? [])].sort((a, b) => {
    const orderDiff = (POSITION_ORDER[a?.position] ?? 99) - (POSITION_ORDER[b?.position] ?? 99)
    if (orderDiff !== 0) return orderDiff
    return formatOverall(b?.overall) - formatOverall(a?.overall)
  })
}

function detectFormation(players, fallback = '4-4-2') {
  const defenders = players.filter(p => DEF_POSITIONS.includes(p?.position)).length
  const mids = players.filter(p => MID_POSITIONS.includes(p?.position)).length
  const forwards = players.filter(p => ATK_POSITIONS.includes(p?.position)).length
  const detected = `${defenders}-${mids}-${forwards}`
  if (FORMATION_ROWS[detected]) return detected
  if (defenders === 4 && mids >= 4 && forwards <= 2) return '4-4-2'
  if (defenders === 4 && mids <= 3 && forwards >= 3) return '4-3-3'
  if (defenders === 3 && mids >= 5) return '3-5-2'
  if (defenders >= 5) return '5-3-2'
  return FORMATION_ROWS[fallback] ? fallback : '4-4-2'
}

// Roles that pull a midfielder deeper (toward defense) or higher (toward attack),
// so the field visually shows where a player marks/operates regardless of his fixed position.
const ROLE_BAND_OFFSET = {
  anchor: 7, defensive: 7, ball_winner: 7, deep_lying_playmaker: 4,
  box_to_box: 0, ritmista: 0,
  advanced_playmaker: -5, armador_ofensivo: -6, shadow_striker: -6,
}

function computeFormationPositions(starters, formation, playerRoles = {}) {
  const slotMap = getFormationSlotMap(formation)
  const bandOffsetFor = (position, player) => {
    if (!player || !['CDM', 'CM', 'CAM'].includes(position)) return 0
    const role = playerRoles[player._id] ?? player.tactical_role
    return ROLE_BAND_OFFSET[role] ?? 0
  }

  if (formation === '4-4-2') {
    const rowDefs = [
      { count: 1, y: 88, xs: [50], bounds: { yMin: 82, yMax: 94 } },
      { count: 4, y: 73, xs: [15, 37, 63, 85], bounds: { yMin: 66, yMax: 80 } },
      { count: 4, y: 43, xs: [16, 38, 62, 84], bounds: { yMin: 34, yMax: 52 } },
      { count: 2, y: 15, xs: [42, 58], bounds: { yMin: 8, yMax: 24 } },
    ]
    const result = []
    let idx = 0
    rowDefs.forEach((row, rowIdx) => {
      row.xs.forEach((x, colIdx) => {
        const expectedPosition = slotMap[rowIdx]?.[colIdx] ?? null
        const player = starters[idx] ?? null
        result.push({
          x,
          y: row.y + bandOffsetFor(expectedPosition, player),
          player,
          rowIdx,
          colIdx,
          expectedPosition,
          rowCount: row.count,
          bounds: { ...row.bounds, xMin: Math.max(2, x - 10), xMax: Math.min(98, x + 10) },
        })
        idx++
      })
    })
    return result
  }

  const rows = FORMATION_ROWS[formation] || [1, 4, 3, 3]
  const totalRows = rows.length
  const result = []
  let idx = 0
  rows.forEach((count, rowIdx) => {
    const y = 88 - (rowIdx / (totalRows - 1)) * 80
    for (let i = 0; i < count; i++) {
      const x = count === 1 ? 50 : 12 + (i / (count - 1)) * 76
      const expectedPosition = slotMap[rowIdx]?.[i] ?? null
      const player = starters[idx] ?? null
      result.push({
        x,
        y: y + bandOffsetFor(expectedPosition, player),
        player,
        rowIdx,
        colIdx: i,
        expectedPosition,
        rowCount: count,
        bounds: { xMin: Math.max(2, x - 10), xMax: Math.min(98, x + 10), yMin: Math.max(2, y - 8), yMax: Math.min(98, y + 8) },
      })
      idx++
    }
  })
  return result
}

function completeStartersWithBench(starters, bench, targetSize = 11) {
  const nextStarters = [...(starters ?? [])]
  const nextBench = [...(bench ?? [])]
  while (nextStarters.length < targetSize && nextBench.length > 0) {
    const promoted = nextBench.shift()
    nextStarters.push({ ...promoted, is_starter: true })
  }
  return { starters: nextStarters, bench: nextBench }
}

function posColor(position, alpha = 0.92) {
  if (position === 'GK')                     return `rgba(231,116,27,${alpha})`
  if (['CB','LB','RB'].includes(position))   return `rgba(52,152,219,${alpha})`
  if (['CDM','CM','CAM'].includes(position)) return `rgba(39,174,96,${alpha})`
  return `rgba(231,76,60,${alpha})`
}

function ratingColor(r) {
  if (r >= 7.5) return '#00e676'
  if (r >= 6.5) return '#ffee00'
  if (r >= 5.5) return '#ffaa00'
  return '#ff4444'
}

function staminaColor(s) {
  if (s >= 60) return '#00e676'
  if (s >= 35) return '#ffaa00'
  return '#ff4444'
}

function availableRolesForPlayer(player) {
  return POSITION_ROLES[player?.position] ?? []
}

function getStaminaAtMinute(player, minute, snapshots, useSnapshots = true) {
  if (!useSnapshots) return Number(player?.stamina ?? 100)
  const playerName = player?.name
  const keys = Object.keys(snapshots)
    .map(Number)
    .filter(m => m <= minute)
    .sort((a, b) => b - a)
  if (keys.length === 0) return Number(player?.stamina ?? 100)
  return snapshots[String(keys[0])]?.[playerName] ?? Number(player?.stamina ?? 100)
}

// ─── Sub-components ───────────────────────────────────────────────────────────

function getLeagueContextId(leagueContext) {
  const rawId = leagueContext?.leagueId ?? leagueContext?.id ?? leagueContext?._id ?? leagueContext?.league_id
  const id = typeof rawId === 'object'
    ? rawId?.$oid ?? rawId?.oid ?? rawId?.leagueId ?? rawId?.id ?? rawId?._id ?? rawId?.league_id
    : rawId
  return id && typeof id !== 'object' ? String(id) : null
}

function HexRadar({ starters }) {
  const cx = 80, cy = 80, R = 58
  const N = RADAR_AXES.length

  const avgs = RADAR_AXES.map(({ key }) => {
    const vals = starters.filter(p => p?.attributes).map(p => p.attributes[key] ?? 50)
    return vals.length > 0 ? vals.reduce((a, b) => a + b, 0) / vals.length : 50
  })

  function pt(i, r) {
    const angle = (-Math.PI / 2) + (i / N) * 2 * Math.PI
    return { x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle) }
  }

  const gridPoly = (frac) =>
    RADAR_AXES.map((_, i) => { const p = pt(i, R * frac); return `${p.x.toFixed(1)},${p.y.toFixed(1)}` }).join(' ')
  const dataPoly = avgs.map((v, i) => { const p = pt(i, R * (v / 99)); return `${p.x.toFixed(1)},${p.y.toFixed(1)}` }).join(' ')

  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8, width: '100%' }}>
      <svg width={160} height={160} viewBox="0 0 160 160">
        {[0.25, 0.5, 0.75, 1].map(f => (
          <polygon key={f} points={gridPoly(f)} fill="none"
            stroke={f === 1 ? 'rgba(255,255,255,0.14)' : 'rgba(255,255,255,0.06)'}
            strokeWidth={f === 1 ? '0.8' : '0.6'} />
        ))}
        {RADAR_AXES.map((_, i) => {
          const p = pt(i, R)
          return <line key={i} x1={cx} y1={cy} x2={p.x.toFixed(1)} y2={p.y.toFixed(1)} stroke="rgba(255,255,255,0.1)" strokeWidth="0.7" />
        })}
        <polygon points={dataPoly} fill="rgba(0,230,118,0.2)" stroke="#00e676" strokeWidth="1.5" />
        {avgs.map((v, i) => {
          const p = pt(i, R * (v / 99))
          return <circle key={i} cx={p.x.toFixed(1)} cy={p.y.toFixed(1)} r="3" fill="#00e676" />
        })}
        {RADAR_AXES.map(({ label }, i) => {
          const p = pt(i, R + 14)
          return (
            <text key={i} x={p.x.toFixed(1)} y={p.y.toFixed(1)}
              textAnchor="middle" dominantBaseline="middle"
              fill="var(--text-secondary)" fontSize="10" fontFamily="var(--font-display)" fontWeight="700">
              {label}
            </text>
          )
        })}
      </svg>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '3px 12px', width: '100%', padding: '0 4px' }}>
        {RADAR_AXES.map(({ label }, i) => (
          <div key={label} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
            <span style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: 'var(--text-muted)', fontWeight: 600 }}>
              {label}
            </span>
            <span style={{ fontFamily: 'var(--font-display)', fontSize: 11, color: 'var(--text-primary)', fontWeight: 700 }}>
              {Math.round(avgs[i])}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

function FieldMarkings() {
  return (
    <svg viewBox="0 0 100 100" preserveAspectRatio="none"
      style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }}>
      {[0,1,2,3,4,5,6,7,8].map(i => (
        <rect key={i} x="0" y={i * 11.2} width="100" height="5.6"
          fill={i % 2 === 0 ? 'rgba(255,255,255,0.025)' : 'transparent'} />
      ))}
      <rect x="3.5" y="2" width="93" height="96" fill="none"
        stroke="rgba(255,255,255,0.5)" strokeWidth="0.6" />
      <line x1="3.5" y1="50" x2="96.5" y2="50"
        stroke="rgba(255,255,255,0.45)" strokeWidth="0.5" />
      <circle cx="50" cy="50" r="12"
        fill="none" stroke="rgba(255,255,255,0.45)" strokeWidth="0.5" />
      <circle cx="50" cy="50" r="1.2" fill="rgba(255,255,255,0.6)" />
      <rect x="26" y="2" width="48" height="18" fill="none"
        stroke="rgba(255,255,255,0.35)" strokeWidth="0.5" />
      <rect x="37" y="2" width="26" height="7" fill="none"
        stroke="rgba(255,255,255,0.25)" strokeWidth="0.4" />
      <circle cx="50" cy="14" r="0.7" fill="rgba(255,255,255,0.4)" />
      <path d="M 37,20 A 12,12 0 0,1 63,20" fill="none"
        stroke="rgba(255,255,255,0.25)" strokeWidth="0.4" />
      <rect x="26" y="80" width="48" height="18" fill="none"
        stroke="rgba(255,255,255,0.35)" strokeWidth="0.5" />
      <rect x="37" y="91" width="26" height="7" fill="none"
        stroke="rgba(255,255,255,0.25)" strokeWidth="0.4" />
      <circle cx="50" cy="86" r="0.7" fill="rgba(255,255,255,0.4)" />
      <path d="M 37,80 A 12,12 0 0,0 63,80" fill="none"
        stroke="rgba(255,255,255,0.25)" strokeWidth="0.4" />
      <rect x="42" y="2" width="16" height="2.5" fill="rgba(255,255,255,0.12)" />
      <rect x="42" y="95.5" width="16" height="2.5" fill="rgba(255,255,255,0.12)" />
      <path d="M 3.5,5  A 2.5,2.5 0 0,1 6,2"  fill="none" stroke="rgba(255,255,255,0.25)" strokeWidth="0.4" />
      <path d="M 97,5  A 2.5,2.5 0 0,0 94,2"  fill="none" stroke="rgba(255,255,255,0.25)" strokeWidth="0.4" />
      <path d="M 3.5,95 A 2.5,2.5 0 0,0 6,98" fill="none" stroke="rgba(255,255,255,0.25)" strokeWidth="0.4" />
      <path d="M 97,95 A 2.5,2.5 0 0,1 94,98" fill="none" stroke="rgba(255,255,255,0.25)" strokeWidth="0.4" />
    </svg>
  )
}

// ─── Main Component ───────────────────────────────────────────────────────────

export default function TacticsPage({ navigate, onResume, leagueContext, controlledSide = 'home', controlledTeamId = null, liveEvents = null }) {
  const store = useMatchStore()
  const {
    homeTeam, awayTeam, homePlayers, awayPlayers,
    setHomeTeam, setHomePlayers, setAwayTeam, setAwayPlayers,
    setSelectedFormation, setSelectedStrategy, setShouldAutoSimulate,
    setPendingSimulation,
    resetMatch,
    playerRatings, currentMinute, staminaSnapshots,
    markingStyle, setMarkingStyle,
    attackingFocus, setAttackingFocus,
    matchEvents,
  } = store

  const managedSide = controlledSide === 'away' ? 'away' : 'home'
  const managedTeam = managedSide === 'away' ? awayTeam : homeTeam
  const managedPlayers = managedSide === 'away' ? awayPlayers : homePlayers
  const setManagedPlayers = managedSide === 'away' ? setAwayPlayers : setHomePlayers

  useEffect(() => {
    async function loadUserTeam() {
      console.log('[LEAGUE] leagueContext:', JSON.stringify(leagueContext))
      setLeagueLoading(true)
      if (onResume) { setLeagueLoading(false); return }
      if (homeTeam && !leagueContext) { setLeagueLoading(false); return }
      try {
        const utRes = await userTeamAPI.get(leagueContext?.saveId)
        const ut = utRes.data
        if (!ut?.team_id) { setLeagueLoading(false); return }
        if (ut.marking_style) setMarkingStyle(ut.marking_style)
        if (ut.attacking_focus) setAttackingFocus(ut.attacking_focus)

        const teamRes = await teamsAPI.getById(ut.team_id, { world_id: leagueContext?.saveId || 'legacy' })
        setHomeTeam(teamRes.data)

        const leagueId = getLeagueContextId(leagueContext)
        const rosterContext = leagueId && leagueContext?.roundNumber
          ? { league_id: leagueId, round_number: leagueContext.roundNumber, world_id: leagueContext?.saveId || 'legacy' }
          : {}

        const playersRes = await teamsAPI.getPlayers(ut.team_id, rosterContext)
        setHomePlayers(playersRes.data)

        if (leagueId) {
          const leagueRes = await leagueAPI.getById(leagueId, leagueContext?.saveId)
          const league = leagueRes.data
          const round = league.rounds?.find(
            r => r.round_number === leagueContext.roundNumber
          )
          if (round) {
            const myMatch = round.matches?.find(
              m => m.home_team_id === ut.team_id || m.away_team_id === ut.team_id
            )
            if (myMatch) {
              const oppId = myMatch.home_team_id === ut.team_id
                ? myMatch.away_team_id
                : myMatch.home_team_id
              const oppTeamRes = await teamsAPI.getById(oppId, { world_id: leagueContext?.saveId || 'legacy' })
              setAwayTeam(oppTeamRes.data)
              const oppPlayersRes = await teamsAPI.getPlayers(oppId, rosterContext)
              setAwayPlayers(oppPlayersRes.data)
            }
          }
        } else {
          setLeagueLoading(false)
        }
        setLeagueLoading(false)
      } catch (e) {
        console.error('Erro ao carregar time:', e)
        setLeagueLoading(false)
      }
    }
    loadUserTeam()
  }, [])

  const initialFormation = store.selectedFormation || managedTeam?.current_formation || managedTeam?.coach?.preferred_formation || '4-3-3'

  const [leagueLoading, setLeagueLoading]    = useState(true)
  const [formation, setFormationState]       = useState(initialFormation)
  const [playerXY, setPlayerXY]              = useState({})
  const [playerRoles, setPlayerRoles]        = useState({})
  const [orderedStarters, setOrderedStarters] = useState(null)
  const [localBench, setLocalBench]          = useState(null)
  const [selectedPlayerId, setSelectedPlayerId] = useState(null)
  const [popoverAnchor, setPopoverAnchor]       = useState({ x: 0, y: 0 })
  const [subHighlightPos, setSubHighlightPos]   = useState(null)
  const [substitutedOutIds, setSubstitutedOutIds] = useState(new Set())
  const [showStrategies, setShowStrategies]     = useState(false)
  const [strategy, setStrategyState]         = useState(store.selectedStrategy ?? null)
  const [showToast, setShowToast]            = useState(false)
  const toastTimer  = useRef(null)
  const paddedAreaRef = useRef(null)
  const dragInfoRef   = useRef(null)
  const isDragging    = useRef(false)
  const lineupDraftRef = useRef(null)

  const isModal = !!onResume
  const cardEvents = (liveEvents ?? matchEvents ?? []).filter(event =>
    event?.team === managedSide && (event.minute ?? 0) <= currentMinute
  )
  const playerCards = cardEvents.reduce((acc, event) => {
    if (!event.player_name) return acc
    const current = acc[event.player_name] ?? { yellow: 0, red: false }
    if (event.type === 'yellow_card') current.yellow += 1
    if (event.type === 'red_card') current.red = true
    acc[event.player_name] = current
    return acc
  }, {})
  const sentOffNames = new Set(Object.entries(playerCards).filter(([, status]) => status.red).map(([name]) => name))

  const substitutedOutNames = new Set(
    (liveEvents ?? matchEvents ?? [])
      .filter(e => e.type === 'substitution' && e.team === managedSide && e.detail)
      .map(e => { const m = e.detail.match(/^Saiu: (.+)$/) ; return m ? m[1] : null })
      .filter(Boolean)
  )

  const rawStarters = (orderedStarters ?? sortPlayersForFormation(managedPlayers?.starters ?? []))
    .filter(player => !sentOffNames.has(player.name))
  const rawBench    = localBench     ?? (managedPlayers?.bench    ?? [])
  const completedRoster = isModal
    ? { starters: rawStarters, bench: rawBench }
    : completeStartersWithBench(rawStarters, rawBench)
  const starters = completedRoster.starters
  const bench    = completedRoster.bench
  const sentOffUnavailable = (managedPlayers?.starters ?? [])
    .filter(player => sentOffNames.has(player.name))
    .map(player => ({ ...player, unavailable_reason: 'Expulso - time com um a menos' }))
  const unavailable = [...(managedPlayers?.unavailable ?? []), ...sentOffUnavailable]
    .filter((player, index, list) => list.findIndex(item => item._id === player._id) === index)

  useEffect(() => {
    lineupDraftRef.current = { starters, bench }
  }, [starters, bench])

  const formationPositions = computeFormationPositions(starters, formation, playerRoles)

  const fieldPositions = formationPositions.map(pos => {
    if (!pos.player) return pos
    const override = playerXY[pos.player._id]
    return override ? { ...pos, x: override.x, y: override.y } : pos
  })

  const connectionLines = (() => {
    const rows = {}
    formationPositions.forEach(pos => {
      if (!rows[pos.rowIdx]) rows[pos.rowIdx] = []
      rows[pos.rowIdx].push(pos)
    })
    const rowKeys = Object.keys(rows).map(Number).sort((a, b) => a - b)
    const lines = []
    rowKeys.slice(0, -1).forEach(rk => {
      const from = rows[rk], to = rows[rk + 1]
      if (!to) return
      from.forEach((f, fi) => {
        const fRatio = from.length > 1 ? fi / (from.length - 1) : 0.5
        to.forEach((t, ti) => {
          const tRatio = to.length > 1 ? ti / (to.length - 1) : 0.5
          if (Math.abs(fRatio - tRatio) <= 0.4) {
            const fp = playerXY[f.player?._id] ?? f
            const tp = playerXY[t.player?._id] ?? t
            lines.push({ x1: fp.x, y1: fp.y, x2: tp.x, y2: tp.y })
          }
        })
      })
    })
    return lines
  })()

  // ── Persist helper ────────────────────────────────────────────────────────

  function persistTactics(stratOverride, formOverride, focusOverride) {
    const teamId = controlledTeamId || managedTeam?._id
    if (!teamId) return
    const strat = stratOverride !== undefined ? stratOverride : strategy
    const form  = formOverride  !== undefined ? formOverride  : formation
    const focus = focusOverride !== undefined ? focusOverride : attackingFocus
    userTeamAPI.select(teamId, strat || null, form, markingStyle, focus, leagueContext?.saveId || 'legacy').catch(console.error)
  }

  function getCurrentLineup() {
    const draft = lineupDraftRef.current ?? { starters, bench }
    return {
      starter_ids: draft.starters.map(p => p._id),
      bench_ids: draft.bench.map(p => p._id),
    }
  }

  function getPlayerRoleOverrides() {
    const draft = lineupDraftRef.current ?? { starters, bench }
    const rosterIds = new Set([...draft.starters, ...draft.bench].map(player => player._id))
    return Object.fromEntries(
      Object.entries(playerRoles).filter(([playerId, role]) => rosterIds.has(playerId) && role)
    )
  }

  async function persistLineup() {
    if (!managedTeam?._id) return null
    const lineup = getCurrentLineup()
    if (isModal) {
      setManagedPlayers({
        ...(managedPlayers ?? {}),
        starters: lineupDraftRef.current?.starters ?? starters,
        bench: lineupDraftRef.current?.bench ?? bench,
      })
      return lineup
    }
    await teamsAPI.update(managedTeam._id, lineup, leagueContext?.saveId || 'legacy')
    setManagedPlayers({
      ...(managedPlayers ?? {}),
      starters: lineupDraftRef.current?.starters ?? starters,
      bench: lineupDraftRef.current?.bench ?? bench,
    })
    return lineup
  }

  // ── Handlers ──────────────────────────────────────────────────────────────

  // Changing formation only reflows the SAME 11 starters into the new slot grid
  // (every formation has exactly 11 slots) — it never swaps or re-picks players;
  // the user chooses who plays where via drag or the role popover.
  function handleFormationChange(f) {
    setFormationState(f)
    setPlayerXY({})
    persistTactics(undefined, f)
  }

  function handleDragStart(e, playerId, source = 'field') {
    const player = [...starters, ...bench].find(p => p._id === playerId)
    if (player && sentOffNames.has(player.name)) {
      e.preventDefault()
      dragInfoRef.current = null
      return
    }
    dragInfoRef.current = { id: playerId, source }
    isDragging.current = true
    e.dataTransfer.effectAllowed = 'move'
  }

  function handleDragEnd() {
    setTimeout(() => { isDragging.current = false }, 80)
  }

  function handleDragOver(e) {
    e.preventDefault()
    e.dataTransfer.dropEffect = 'move'
  }

  // Drop on empty field — free reposition for field players only
  function handleDrop(e) {
    e.preventDefault()
    // Reset here (not only in handleDragEnd): if the drop causes the dragged
    // source node to unmount before its native dragend fires, that event is
    // lost and isDragging would stay stuck true, blocking every later click.
    isDragging.current = false
    const info = dragInfoRef.current
    if (!info || info.source !== 'field' || !paddedAreaRef.current) return
    const rect = paddedAreaRef.current.getBoundingClientRect()
    const x = Math.max(2, Math.min(98, ((e.clientX - rect.left) / rect.width) * 100))
    const y = Math.max(2, Math.min(98, ((e.clientY - rect.top) / rect.height) * 100))
    setPlayerXY(prev => ({ ...prev, [info.id]: { x, y } }))
    dragInfoRef.current = null
    persistTactics()
  }

  // Drop on a player token — swap (field→field) or substitute (bench→field)
  function handleDropOnPlayer(e, targetPos) {
    e.preventDefault()
    e.stopPropagation()
    isDragging.current = false
    const info = dragInfoRef.current
    if (!info || !targetPos.player) { dragInfoRef.current = null; return }
    const targetId = targetPos.player._id

    if (info.source === 'field') {
      const draggedId = info.id
      if (draggedId === targetId) { dragInfoRef.current = null; return }

      const nextStarters = starters.map(p => {
        if (p._id === draggedId) return targetPos.player
        if (p._id === targetId) return starters.find(sp => sp._id === draggedId)
        return p
      }).filter(Boolean)
      lineupDraftRef.current = { starters: nextStarters, bench }
      setOrderedStarters(nextStarters)

      const draggedFP = fieldPositions.find(p => p.player?._id === draggedId)
      const draggedXY = playerXY[draggedId] ?? { x: draggedFP?.x ?? 50, y: draggedFP?.y ?? 50 }
      const targetXY  = playerXY[targetId]  ?? { x: targetPos.x, y: targetPos.y }

      setPlayerXY(prev => ({
        ...prev,
        [draggedId]: { x: targetXY.x,  y: targetXY.y  },
        [targetId]:  { x: draggedXY.x, y: draggedXY.y },
      }))

      // roles are not swapped — each player keeps their own tactical_role

    } else if (info.source === 'bench') {
      const benchPlayer = bench.find(p => p._id === info.id)
      if (!benchPlayer) { dragInfoRef.current = null; return }

      const targetPlayer = targetPos.player
      const targetXY  = playerXY[targetId] ?? { x: targetPos.x, y: targetPos.y }

      if (isModal) {
        setSubstitutedOutIds(prev => new Set([...prev, targetPlayer._id]))
      }

      const nextStarters = starters.map(p => p._id === targetId ? benchPlayer : p)
      const nextBench = bench.map(p => p._id === info.id ? targetPlayer : p)
      lineupDraftRef.current = { starters: nextStarters, bench: nextBench }
      setOrderedStarters(nextStarters)
      setLocalBench(nextBench)
      setPlayerXY(prev => ({ ...prev, [benchPlayer._id]: targetXY }))
      setPlayerRoles(prev => ({
        ...prev,
        [benchPlayer._id]: prev[benchPlayer._id] ?? benchPlayer.tactical_role ?? availableRolesForPlayer(benchPlayer)[0],
      }))
      setSelectedPlayerId(benchPlayer._id)
      setSubHighlightPos(benchPlayer.position)
      setPopoverAnchor({
        x: Math.min(Math.max(e.clientX + 12, 12), window.innerWidth - 210),
        y: Math.min(Math.max(e.clientY - 40, 12), window.innerHeight - 300),
      })
      persistTactics()
      dragInfoRef.current = null
      return
    }

    dragInfoRef.current = null
    persistTactics()
  }

  // Drop on a bench/out-of-squad card — reorder within the full bench list,
  // so a reserve beyond the 12-man limit can swap into the matchday squad.
  function handleDropOnBench(e, targetId) {
    e.preventDefault()
    e.stopPropagation()
    isDragging.current = false
    const info = dragInfoRef.current
    dragInfoRef.current = null
    if (!info || info.source !== 'bench' || info.id === targetId) return
    const draggedIdx = bench.findIndex(p => p._id === info.id)
    const targetIdx = bench.findIndex(p => p._id === targetId)
    if (draggedIdx === -1 || targetIdx === -1) return
    const nextBench = [...bench]
    ;[nextBench[draggedIdx], nextBench[targetIdx]] = [nextBench[targetIdx], nextBench[draggedIdx]]
    lineupDraftRef.current = { starters, bench: nextBench }
    setLocalBench(nextBench)
    persistTactics()
  }

  function handlePlayerClick(e, pos) {
    if (isDragging.current) return
    e.stopPropagation()
    const rect = e.currentTarget.getBoundingClientRect()
    const winW = window.innerWidth
    const popX = rect.right + 10 > winW - 180 ? rect.left - 188 : rect.right + 8
    setSelectedPlayerId(pos.player._id)
    setSubHighlightPos(pos.player.position)
    setPopoverAnchor({ x: popX, y: Math.min(rect.top, window.innerHeight - 280) })
  }

  function handleRoleSelect(playerId, role) {
    setPlayerRoles(prev => ({ ...prev, [playerId]: role }))
    setSelectedPlayerId(null)
    setSubHighlightPos(null)
  }

  function handleAutoLineup() {
    const { starters: nextStarters, bench: nextBench } = pickStartersForFormation(starters, bench, formation)
    lineupDraftRef.current = { starters: nextStarters, bench: nextBench }
    setOrderedStarters(nextStarters)
    setLocalBench(nextBench)
    setPlayerXY({})
  }

  async function handleConfirmTactics() {
    setSelectedFormation(formation)
    if (strategy) setSelectedStrategy(strategy)
    persistTactics()
    await persistLineup()
    clearTimeout(toastTimer.current)
    setShowToast(true)
    toastTimer.current = setTimeout(() => setShowToast(false), 2200)
  }

  async function handleSimulate() {
    console.log('[LEAGUE] leagueContext:', leagueContext)
    setSelectedFormation(formation)
    if (strategy) setSelectedStrategy(strategy)
    persistTactics()
    const userLineup = await persistLineup()
    const playerRolesForMatch = getPlayerRoleOverrides()
    resetMatch()
    setShouldAutoSimulate(true)
    const leagueId = getLeagueContextId(leagueContext)
    const pending = leagueId && leagueContext?.roundNumber
      ? { type: 'league-user-match', leagueId, roundNumber: leagueContext.roundNumber, autoSimulate: true, userLineup, playerRoles: playerRolesForMatch }
      : { type: 'friendly', autoSimulate: true, userLineup, playerRoles: playerRolesForMatch }
    console.log('[MATCH_START] pendingSimulation:', pending)
    setPendingSimulation(pending)
    navigate('match', leagueId
      ? { leagueId, roundNumber: leagueContext.roundNumber, autoSimulate: true, saveId: leagueContext?.saveId }
      : { autoSimulate: true, saveId: leagueContext?.saveId })
  }

  // Called from RETOMAR JOGO in modal mode
  async function handleResume() {
    setSelectedFormation(formation)
    if (strategy) setSelectedStrategy(strategy)
    persistTactics()
    await persistLineup()
    onResume?.()
  }

  // ── Shared button style ───────────────────────────────────────────────────

  const btnBase = {
    cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 700,
    textTransform: 'uppercase', letterSpacing: '0.1em',
    border: 'none', background: 'transparent',
  }
  const matchBench = bench.slice(0, BENCH_LIMIT)
  const outOfSquad = bench.slice(BENCH_LIMIT)

  const panelStyle = {
    background: 'linear-gradient(180deg, rgba(15,24,33,0.96), rgba(10,16,24,0.88))',
    border: '1px solid rgba(255,255,255,0.08)',
    borderRadius: 12,
    boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.03), 0 10px 22px rgba(0,0,0,0.22)',
  }

  const fieldShellStyle = {
    background: 'linear-gradient(180deg, rgba(13,30,18,1), rgba(8,19,12,1))',
    border: '1px solid rgba(140,255,190,0.18)',
    borderRadius: 14,
    boxShadow: 'inset 0 0 32px rgba(0,0,0,0.18), 0 12px 30px rgba(0,0,0,0.26)',
  }

  // ─────────────────────────────────────────────────────────────────────────
  // ── RENDER ───────────────────────────────────────────────────────────────
  // ─────────────────────────────────────────────────────────────────────────

  return (
    <div style={{ height: '100vh', display: 'flex', flexDirection: 'column', background: 'var(--bg-primary)', overflow: 'hidden' }}>

      {/* ══ HEADER (44px) ══════════════════════════════════════════════════ */}
      <div style={{
        height: 44, minHeight: 44, flexShrink: 0,
        borderBottom: '1px solid rgba(255,255,255,0.07)',
        display: 'flex', alignItems: 'center', gap: 12, padding: '0 16px',
        background: 'var(--bg-secondary)',
      }}>
        {!isModal && (
          <button onClick={() => navigate(
            leagueContext?.saveId || leagueContext?.save_id || leagueContext?.saveID ? 'save' : (leagueContext ? 'league' : 'match'),
            leagueContext?.saveId || leagueContext?.save_id || leagueContext?.saveID
              ? { saveId: leagueContext.saveId ?? leagueContext.save_id ?? leagueContext.saveID, leagueId: getLeagueContextId(leagueContext), roundNumber: leagueContext.roundNumber }
              : (leagueContext ? { leagueId: getLeagueContextId(leagueContext) } : {})
          )} style={{
            ...btnBase, fontSize: 11, padding: '5px 12px',
            border: '1px solid var(--border)', borderRadius: 4,
            color: 'var(--text-secondary)', background: 'var(--bg-card)',
          }}>
            ← Voltar
          </button>
        )}

        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <span style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: 'var(--text-muted)', letterSpacing: '0.12em', textTransform: 'uppercase' }}>
            FM Engine
          </span>
          <span style={{ color: 'var(--text-muted)', fontSize: 10 }}>›</span>
          <span style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: 'var(--text-secondary)', letterSpacing: '0.12em', textTransform: 'uppercase' }}>
            Escalação Tática
          </span>
          {isModal && (
            <>
              <span style={{ color: 'var(--text-muted)', fontSize: 10 }}>›</span>
              <span style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: '#ef9a9a', letterSpacing: '0.12em', textTransform: 'uppercase' }}>
                Em Jogo
              </span>
            </>
          )}
        </div>

        <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 8 }}>
          {strategy && (
            <span style={{
              fontFamily: 'var(--font-display)', fontSize: 9, fontWeight: 700,
              color: 'var(--accent)', border: '1px solid var(--border-accent)',
              borderRadius: 3, padding: '2px 7px', letterSpacing: '0.1em', textTransform: 'uppercase',
            }}>
              {STRATEGIES.find(s => s.id === strategy)?.name ?? strategy}
            </span>
          )}
          <span style={{
            fontFamily: 'var(--font-display)', fontSize: 14, fontWeight: 700,
            color: 'var(--text-primary)', letterSpacing: '0.04em',
          }}>
            {managedTeam?.name ?? '—'}
          </span>
        </div>
      </div>

      {/* ══ THREE COLUMNS ══════════════════════════════════════════════════ */}
      <div style={{ flex: 1, display: 'flex', justifyContent: 'center', padding: '10px 14px 8px', overflow: 'hidden', gap: 12, minHeight: 0 }}>
        <div style={{ display: 'flex', width: '100%', maxWidth: 1160, gap: 12, minHeight: 0 }}>

          {/* ── LEFT SIDEBAR (220px) ─────────────────────────────────────── */}
          <div style={{ width: 220, flexShrink: 0, display: 'flex', flexDirection: 'column', gap: 10, overflowY: 'auto' }}>

            <div style={{ ...panelStyle, padding: '14px 16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 12 }}>
                <div style={{
                  width: 36, height: 36, borderRadius: 8,
                  background: 'linear-gradient(135deg, rgba(255,255,255,0.12), rgba(36,52,64,0.9))',
                  border: '1px solid rgba(255,255,255,0.08)',
                  display: 'grid', placeItems: 'center',
                  color: '#00e676', fontFamily: 'var(--font-display)', fontWeight: 900,
                  fontSize: 13,
                }}>
                  {managedTeam?.name?.slice(0, 2)?.toUpperCase() ?? 'TM'}
                </div>
                <div>
                  <div style={{ fontFamily: 'var(--font-display)', fontSize: 15, fontWeight: 800, color: 'var(--text-primary)', letterSpacing: '0.02em', lineHeight: 1.2 }}>
                    {managedTeam?.name ?? '—'}
                  </div>
                  <div style={{ fontSize: 10, color: 'var(--text-muted)', letterSpacing: '0.08em', textTransform: 'uppercase', marginTop: 2 }}>
                    {managedTeam?.coach?.name ?? '—'}
                  </div>
                </div>
              </div>

              <div style={{ height: 1, background: 'linear-gradient(90deg, rgba(0,230,118,0.64), rgba(255,255,255,0.04))', marginBottom: 12 }} />

              <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 6 }}>
                Formação
              </div>
              <select value={formation} onChange={e => handleFormationChange(e.target.value)} style={{
                width: '100%', padding: '9px 12px', borderRadius: 8,
                background: 'linear-gradient(180deg, rgba(22,32,40,1), rgba(11,16,22,1))',
                border: '1px solid rgba(0,230,118,0.24)',
                color: '#ebf6ee', fontFamily: 'var(--font-display)',
                fontSize: 15, fontWeight: 800, cursor: 'pointer', textAlign: 'center',
                boxShadow: 'inset 0 0 0 1px rgba(255,255,255,0.02)',
              }}>
                {FORMATIONS.map(f => <option key={f} value={f}>{f}</option>)}
              </select>
            </div>

            <div style={{ ...panelStyle, padding: '12px 14px', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 4 }}>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 9, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 4 }}>
                Médias dos Titulares
              </div>
              {starters.length > 0
                ? <HexRadar starters={starters} />
                : <div style={{ height: 120, display: 'flex', alignItems: 'center', color: 'var(--text-muted)', fontSize: 11 }}>Sem dados</div>
              }
            </div>

            <div style={{
              background: 'var(--bg-card)',
              border: '1px solid rgba(255,255,255,0.08)',
              borderRadius: 10, padding: '10px 12px',
            }}>
              <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 8 }}>
                Style
              </div>
              <div style={{ display: 'flex', gap: 5 }}>
                    {MARKING_STYLES.map(({ id, label }) => {
                  const active = markingStyle === id
                  return (
                    <button key={id} onClick={() => {
                      setMarkingStyle(id)
                      userTeamAPI.select(controlledTeamId || managedTeam?._id, strategy, formation, id, attackingFocus, leagueContext?.saveId || 'legacy').catch(console.error)
                    }} style={{
                      ...btnBase, flex: 1, padding: '8px 2px', fontSize: 9,
                      background: active ? 'rgba(0,230,118,0.08)' : 'var(--bg-card)',
                      border: active ? '1px solid rgba(0,230,118,0.4)' : '1px solid rgba(255,255,255,0.08)',
                      borderRadius: 6,
                      color: active ? 'var(--accent)' : 'var(--text-muted)',
                    }}>
                      {label}
                    </button>
                  )
                })}
              </div>
            </div>

            <div style={{
              background: 'var(--bg-card)',
              border: '1px solid rgba(255,255,255,0.08)',
              borderRadius: 10, padding: '10px 12px',
            }}>
              <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 8 }}>
                Foco de ataque
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 5 }}>
                {ATTACKING_FOCUS.map(({ id, label }) => {
                  const active = attackingFocus === id
                  return (
                    <button key={id} onClick={() => {
                      setAttackingFocus(id)
                      persistTactics(undefined, undefined, id)
                    }} style={{
                      ...btnBase, padding: '8px 4px', fontSize: 9,
                      background: active ? 'rgba(0,230,118,0.08)' : 'rgba(255,255,255,0.025)',
                      border: active ? '1px solid rgba(0,230,118,0.4)' : '1px solid rgba(255,255,255,0.08)',
                      borderRadius: 6,
                      color: active ? 'var(--accent)' : 'var(--text-muted)',
                    }}>
                      {label}
                    </button>
                  )
                })}
              </div>
            </div>
          </div>

          {/* ── CENTER — FIELD ───────────────────────────────────────────── */}
          <div style={{ flex: 1, maxWidth: 700, display: 'flex', flexDirection: 'column', gap: 6, minHeight: 0 }}>
            <div style={{
              display: 'flex', alignItems: 'center', justifyContent: 'space-between',
              background: 'linear-gradient(180deg, rgba(16,24,30,0.9), rgba(10,14,18,0.9))',
              border: '1px solid rgba(255,255,255,0.08)',
              borderRadius: '10px 10px 0 0',
              padding: '10px 14px',
              boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.04)',
            }}>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em' }}>
                {managedTeam?.name ?? 'Home'}
              </div>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 13, color: '#00e676', letterSpacing: '0.12em', fontWeight: 900 }}>
                {formation}
              </div>
            </div>

            <div style={{ flex: 1, position: 'relative', maxHeight: 500, minHeight: 0, ...fieldShellStyle }}>
              <div style={{
                position: 'absolute', inset: 0,
                background: `repeating-linear-gradient(180deg, rgba(22,62,20,1) 0px, rgba(22,62,20,1) 30px, rgba(28,76,26,1) 30px, rgba(28,76,26,1) 60px)`,
                borderRadius: 12,
                border: '1px solid rgba(255,255,255,0.08)',
                boxShadow: 'inset 0 0 28px rgba(0,0,0,0.18)',
                overflow: 'hidden',
              }}>
                <FieldMarkings />
              </div>

              {/* Field background drop zone — free reposition only */}
              <div style={{ position: 'absolute', inset: 0, borderRadius: 12 }}
                onDragOver={handleDragOver}
                onDrop={handleDrop}
              />

              {/* Padded player area */}
              <div ref={paddedAreaRef} style={{ position: 'absolute', top: 40, left: 40, right: 40, bottom: 40 }}>

                <svg viewBox="0 0 100 100" preserveAspectRatio="none"
                  style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }}>
                  {connectionLines.map((l, i) => (
                    <line key={i}
                      x1={l.x1.toFixed(1)} y1={l.y1.toFixed(1)}
                      x2={l.x2.toFixed(1)} y2={l.y2.toFixed(1)}
                      stroke="rgba(255,255,255,0.2)" strokeWidth="1" />
                  ))}
                </svg>

                {/* Player tokens */}
                {fieldPositions.map((pos) => {
                  if (!pos.player) return null
                  const isCaptain = pos.player.is_captain
                  const circleColor = clubPrimaryColor(managedTeam?.name)
                  const rating  = playerRatings[pos.player.name] ?? 6.0
                  const stamina = getStaminaAtMinute(pos.player, currentMinute, staminaSnapshots, isModal)
                  const jerseyNumber = pos.player.jersey_number || '?'
                  const overall = formatOverall(pos.player.overall)
                  const cardStatus = playerCards[pos.player.name] ?? { yellow: 0, red: false }
                  const mismatch = getPositionMismatchSeverity(pos.player, pos.expectedPosition)
                  const mismatchColor = mismatch === 'red' ? '#ff5f5f' : mismatch === 'yellow' ? '#ffd166' : 'rgba(255,255,255,0.9)'

                  return (
                    <div
                      key={pos.player._id}
                      draggable
                      onDragStart={e => handleDragStart(e, pos.player._id, 'field')}
                      onDragEnd={handleDragEnd}
                      onDragOver={handleDragOver}
                      onDrop={e => handleDropOnPlayer(e, pos)}
                      onClick={e => handlePlayerClick(e, pos)}
                      style={{
                        position: 'absolute',
                        left: `${pos.x}%`, top: `${pos.y}%`,
                        transform: 'translate(-50%, -50%)',
                        display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 2,
                        cursor: 'grab', userSelect: 'none', zIndex: 3,
                      }}
                    >
                      <div style={{
                        background: 'rgba(255,255,255,0.95)', color: '#0a0e14',
                        borderRadius: 3, padding: '1px 5px',
                        fontSize: 9, fontWeight: 800,
                        fontFamily: 'var(--font-display)', letterSpacing: '0.05em',
                        lineHeight: 1.4, boxShadow: '0 1px 4px rgba(0,0,0,0.4)',
                      }}>
                        {pos.player.position}
                      </div>
                      <div style={{
                        width: 40, height: 40, borderRadius: '50%',
                        background: circleColor,
                        border: `2.5px solid ${mismatchColor}`,
                        boxShadow: mismatch ? `0 0 0 2px ${mismatch === 'red' ? 'rgba(255,95,95,0.5)' : 'rgba(255,209,102,0.45)'}, 0 3px 12px rgba(0,0,0,0.5)` : '0 3px 12px rgba(0,0,0,0.5)',
                        flexShrink: 0,
                        display: 'flex', alignItems: 'center', justifyContent: 'center',
                        color: '#fff',
                        fontFamily: 'var(--font-display)',
                        fontSize: 17,
                        fontWeight: 900,
                        textShadow: '0 1px 4px rgba(0,0,0,0.75)',
                        position: 'relative',
                      }}>
                        {jerseyNumber}
                        {mismatch && (
                          <div style={{
                            position: 'absolute', top: -6, right: -6,
                            width: 12, height: 12, borderRadius: '50%',
                            background: mismatch === 'red' ? '#ff5f5f' : '#ffd166',
                            border: '1px solid rgba(0,0,0,0.4)',
                            color: '#0b1220',
                            fontSize: 9, fontWeight: 900,
                            display: 'flex', alignItems: 'center', justifyContent: 'center',
                            lineHeight: 1,
                          }}>
                            !
                          </div>
                        )}
                      </div>
                      {cardStatus.yellow > 0 && (
                        <div style={{
                          position: 'absolute',
                          top: 24,
                          right: 10,
                          width: 9,
                          height: 14,
                          borderRadius: 2,
                          background: '#ffeb3b',
                          border: '1px solid rgba(0,0,0,0.45)',
                          boxShadow: '0 2px 6px rgba(0,0,0,0.5)',
                        }} />
                      )}
                      <div style={{
                        display: 'flex', alignItems: 'center', gap: 3,
                        background: 'rgba(0,0,0,0.6)',
                        padding: '2px 6px', borderRadius: 4, maxWidth: 70,
                      }}>
                        {isCaptain && (
                          <span style={{ fontSize: 9, color: '#ffd700', lineHeight: 1, flexShrink: 0 }}>★</span>
                        )}
                        <span style={{
                          fontSize: 11, fontWeight: 600, color: '#ffffff',
                          fontFamily: 'var(--font-display)',
                          whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                          lineHeight: 1.3,
                        }}>
                          {lastName(pos.player.name)}
                        </span>
                      </div>
                      <div style={{
                        fontSize: 12, fontWeight: 800, color: '#00e676',
                        fontFamily: 'var(--font-display)',
                        textShadow: '0 1px 4px rgba(0,0,0,0.9)', lineHeight: 1,
                      }}>
                        OVR {overall}
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                        <div style={{
                          width: 44, height: 3, borderRadius: 2,
                          background: 'rgba(255,255,255,0.12)', overflow: 'hidden',
                        }}>
                          <div style={{
                            width: `${stamina}%`, height: '100%',
                            background: staminaColor(stamina), borderRadius: 2,
                          }} />
                        </div>
                        <span style={{
                          fontSize: 9, fontWeight: 700, color: staminaColor(stamina),
                          fontFamily: 'var(--font-display)', textShadow: '0 1px 3px rgba(0,0,0,0.9)',
                          lineHeight: 1,
                        }}>
                          {Math.round(stamina)}%
                        </span>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>

            {outOfSquad.length > 0 && (
              <div style={{
                flexShrink: 0,
                background: 'rgba(255,255,255,0.025)',
                border: '1px solid rgba(255,255,255,0.07)',
                borderRadius: 8,
                padding: '8px 10px',
              }}>
                <div style={{
                  fontFamily: 'var(--font-display)', fontSize: 9, fontWeight: 800,
                  color: 'var(--text-muted)', letterSpacing: '0.14em', textTransform: 'uppercase',
                  marginBottom: 6,
                }}>
                  Fora da relação ({outOfSquad.length})
                </div>
                <div style={{ display: 'flex', gap: 6, overflowX: 'auto', paddingBottom: 2 }}>
                  {outOfSquad.map(player => (
                    <div
                      key={player._id}
                      draggable
                      onDragStart={e => handleDragStart(e, player._id, 'bench')}
                      onDragEnd={handleDragEnd}
                      onDragOver={handleDragOver}
                      onDrop={e => handleDropOnBench(e, player._id)}
                      title="Arraste para o banco ou para um titular para colocar à disposição"
                      style={{
                        minWidth: 92,
                        border: '1px solid rgba(255,255,255,0.06)',
                        borderRadius: 6,
                        padding: '6px 8px',
                        background: 'rgba(0,0,0,0.16)',
                        cursor: 'grab',
                      }}>
                      <div style={{
                        fontFamily: 'var(--font-display)', fontSize: 11, color: 'var(--text-secondary)',
                        whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                      }}>
                        {lastName(player.name)}
                      </div>
                      <div style={{ marginTop: 2, display: 'flex', justifyContent: 'space-between', fontSize: 9, color: 'var(--text-muted)' }}>
                        <span>{player.position}</span>
                        <span>{formatOverall(player.overall)}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* ── RIGHT SIDEBAR (200px) ────────────────────────────────────── */}
          <div style={{ width: 200, flexShrink: 0, display: 'flex', flexDirection: 'column', gap: 8, minHeight: 0 }}>

            <div style={{ ...panelStyle, padding: '10px 12px' }}>
              <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between' }}>
                <span style={{
                  fontFamily: 'var(--font-display)', fontSize: 10, fontWeight: 700,
                  letterSpacing: '0.16em', color: 'var(--text-muted)', textTransform: 'uppercase',
                }}>
                  Banco
                </span>
                <span style={{
                  fontFamily: 'var(--font-display)', fontSize: 10, fontWeight: 700,
                  color: bench.length > BENCH_LIMIT ? '#ffaa00' : 'var(--text-muted)',
                }}>
                  {matchBench.length}/{BENCH_LIMIT}
                </span>
              </div>
            </div>

            {subHighlightPos && (
              <div style={{
                fontSize: 9, color: '#ffd740', fontFamily: 'var(--font-display)',
                letterSpacing: '0.08em', textTransform: 'uppercase',
                padding: '5px 8px', background: 'rgba(255,215,64,0.08)',
                border: '1px solid rgba(255,215,64,0.2)', borderRadius: 6,
              }}>
                Substitutos para {subHighlightPos}
              </div>
            )}

            <div style={{ flex: 1, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 6, minHeight: 0 }}>
              {matchBench.map(player => {
                const stamina = getStaminaAtMinute(player, currentMinute, staminaSnapshots, isModal)
                const jerseyNumber = player.jersey_number || '?'
                const overall = formatOverall(player.overall)
                const cardStatus = playerCards[player.name] ?? { yellow: 0, red: false }
                const isSubbedOff = substitutedOutIds.has(player._id) || substitutedOutNames.has(player.name)
                const compatible = !isSubbedOff && subHighlightPos
                  ? (COMPATIBLE_POSITIONS[subHighlightPos] ?? [subHighlightPos]).includes(player.position)
                  : false

                const baseBg     = isSubbedOff ? 'rgba(255,255,255,0.02)' : compatible ? 'rgba(255,215,64,0.07)' : 'linear-gradient(180deg, rgba(17,24,30,0.94), rgba(12,16,22,0.94))'
                const baseBorder = isSubbedOff ? '1px solid rgba(255,255,255,0.04)' : compatible ? '1px solid rgba(255,215,64,0.35)' : '1px solid rgba(110,130,145,0.18)'
                const hoverBg     = isSubbedOff ? baseBg : compatible ? 'rgba(255,215,64,0.14)' : 'linear-gradient(180deg, rgba(18,30,36,1), rgba(14,18,24,1))'
                const hoverBorder = isSubbedOff ? 'rgba(255,255,255,0.04)' : compatible ? 'rgba(255,215,64,0.65)' : 'rgba(0,230,118,0.3)'
                return (
                <div
                  key={player._id}
                  draggable={!isSubbedOff}
                  onDragStart={e => !isSubbedOff && handleDragStart(e, player._id, 'bench')}
                  onDragEnd={handleDragEnd}
                  onDragOver={handleDragOver}
                  onDrop={e => handleDropOnBench(e, player._id)}
                  style={{
                    flexShrink: 0,
                    background: baseBg,
                    border: baseBorder,
                    borderRadius: 10, padding: '8px 10px',
                    display: 'flex', alignItems: 'center', gap: 8,
                    transition: 'border-color 0.15s, background 0.15s, transform 0.15s',
                    cursor: isSubbedOff ? 'not-allowed' : 'grab',
                    opacity: isSubbedOff ? 0.38 : 1,
                    boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.03)',
                  }}
                  onMouseEnter={e => {
                    if (isSubbedOff) return
                    e.currentTarget.style.borderColor = hoverBorder
                    e.currentTarget.style.background = hoverBg
                    e.currentTarget.style.transform = 'translateY(-1px)'
                  }}
                  onMouseLeave={e => {
                    if (isSubbedOff) return
                    e.currentTarget.style.borderColor = compatible ? 'rgba(255,215,64,0.35)' : 'rgba(110,130,145,0.18)'
                    e.currentTarget.style.background = baseBg
                    e.currentTarget.style.transform = 'translateY(0)'
                  }}
                >
                  <div style={{
                    width: 28, height: 28, borderRadius: '50%', flexShrink: 0,
                    background: isSubbedOff ? 'rgba(255,255,255,0.06)' : compatible ? 'rgba(255,215,64,0.2)' : clubPrimaryColor(managedTeam?.name, 0.9),
                    border: isSubbedOff ? '1.5px solid rgba(255,255,255,0.12)' : compatible ? '1.5px solid rgba(255,215,64,0.7)' : '1.5px solid rgba(255,255,255,0.35)',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontSize: 11, fontWeight: 900,
                    color: isSubbedOff ? 'rgba(255,255,255,0.3)' : compatible ? '#ffd740' : 'rgba(255,255,255,0.95)',
                    fontFamily: 'var(--font-display)',
                  }}>
                    {jerseyNumber}
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 3 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 5, minWidth: 0 }}>
                        <span style={{
                          fontFamily: 'var(--font-display)', fontSize: 14, fontWeight: 700,
                          color: isSubbedOff ? 'rgba(255,255,255,0.25)' : compatible ? '#ffd740' : 'var(--text-primary)',
                          overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                          lineHeight: 1.3,
                        }}>
                          {lastName(player.name)}
                        </span>
                        {isSubbedOff && (
                          <span style={{ fontSize: 9, color: 'rgba(255,255,255,0.25)', flexShrink: 0 }}>↕</span>
                        )}
                        {cardStatus.yellow > 0 && !isSubbedOff && (
                          <span style={{
                            width: 7, height: 10, borderRadius: 1,
                            background: '#ffeb3b', border: '1px solid rgba(0,0,0,0.35)',
                            flexShrink: 0,
                          }} />
                        )}
                      </div>
                      <span style={{
                        fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700,
                        color: isSubbedOff ? 'rgba(255,255,255,0.2)' : compatible ? '#ffd740' : 'var(--text-secondary)',
                        flexShrink: 0, marginLeft: 6,
                      }}>
                        {overall}
                      </span>
                    </div>
                    <div style={{ height: 3, borderRadius: 2, background: 'rgba(255,255,255,0.1)', overflow: 'hidden', marginBottom: 3 }}>
                      <div style={{ width: `${stamina}%`, height: '100%', background: isSubbedOff ? 'rgba(255,255,255,0.15)' : staminaColor(stamina), borderRadius: 2 }} />
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: isSubbedOff ? 'rgba(255,255,255,0.2)' : compatible ? '#ffd740' : 'var(--text-secondary)', lineHeight: 1.2 }}>
                        {player.position}
                      </span>
                      {isSubbedOff
                        ? <span style={{ fontSize: 9, color: 'rgba(255,255,255,0.2)', fontFamily: 'var(--font-display)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>saiu</span>
                        : <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>{Math.round(stamina)}%</span>
                      }
                    </div>
                  </div>
                </div>
                )
              })}

              {bench.length === 0 && (
                <div style={{ color: 'var(--text-muted)', fontSize: 11, textAlign: 'center', padding: '24px 0' }}>
                  Sem reservas
                </div>
              )}
            </div>

            {unavailable.length > 0 && (
              <div style={{
                background: 'rgba(239,83,80,0.08)',
                border: '1px solid rgba(239,83,80,0.22)',
                borderRadius: 8,
                padding: 10,
                flexShrink: 0,
              }}>
                <div style={{
                  fontFamily: 'var(--font-display)', fontSize: 10, fontWeight: 800,
                  color: '#ef9a9a', textTransform: 'uppercase', letterSpacing: '0.12em',
                  marginBottom: 8,
                }}>
                  Indisponíveis ({unavailable.length})
                </div>
                {unavailable.map(player => (
                  <div key={player._id} style={{
                    display: 'flex', justifyContent: 'space-between', gap: 8,
                    padding: '6px 0', borderTop: '1px solid rgba(239,83,80,0.12)',
                  }}>
                    <div style={{ minWidth: 0 }}>
                      <div style={{
                        fontFamily: 'var(--font-display)', fontSize: 12, color: 'var(--text-primary)',
                        overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                        display: 'flex', alignItems: 'center', gap: 5,
                      }}>
                        <span>{lastName(player.name)}</span>
                        {sentOffNames.has(player.name) && (
                          <span style={{
                            width: 7, height: 10, borderRadius: 1,
                            background: '#ff4444', border: '1px solid rgba(0,0,0,0.45)',
                            flexShrink: 0,
                          }} />
                        )}
                      </div>
                      <div style={{ fontSize: 10, color: '#ef9a9a', marginTop: 2 }}>
                        {player.unavailable_reason || 'Indisponível'}
                      </div>
                    </div>
                    <div style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: 'var(--text-muted)', flexShrink: 0 }}>
                      {player.position}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

        </div>
      </div>

      {/* ══ FOOTER (52px) ══════════════════════════════════════════════════ */}
      <div style={{
        minHeight: 44, flexShrink: 0,
        display: 'flex', justifyContent: 'center',
        padding: '0 14px 10px',
        background: 'var(--bg-primary)',
      }}>
        <div style={{
          width: '100%', maxWidth: 1160,
          display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 2fr',
          gap: 8,
        }}>
        <button onClick={handleConfirmTactics} style={{
          ...btnBase, fontSize: 11, letterSpacing: '0.1em',
          color: 'var(--text-secondary)', background: 'var(--bg-card)',
          border: '1px solid rgba(255,255,255,0.08)', borderRadius: 7,
          minHeight: 36,
        }}>
          CONFIRM
        </button>

        <button onClick={() => setShowStrategies(true)} style={{
          ...btnBase, fontSize: 11, letterSpacing: '0.1em',
          color: 'var(--text-secondary)', background: 'var(--bg-card)',
          border: '1px solid rgba(255,255,255,0.08)', borderRadius: 7,
          minHeight: 36,
        }}>
          STRATEGIES
        </button>

        <button onClick={handleAutoLineup} style={{
          ...btnBase, fontSize: 11, letterSpacing: '0.1em',
          color: 'var(--text-secondary)', background: 'var(--bg-card)',
          border: '1px solid rgba(255,255,255,0.08)', borderRadius: 7,
          minHeight: 36,
        }}>
          AUTO LINEUP
        </button>

        {isModal ? (
          <button onClick={handleResume} style={{
            ...btnBase, fontSize: 12, letterSpacing: '0.1em',
            color: '#001a0d', fontWeight: 800,
            background: 'linear-gradient(90deg, #ef9a9a, #e57373)',
            borderRadius: 7,
          }}>
            ▶ RETOMAR JOGO
          </button>
        ) : (
          <button
            onClick={handleSimulate}
            disabled={leagueLoading}
            style={{
              ...btnBase, flex: 2, fontSize: 13, letterSpacing: '0.1em',
              color: '#001a0d', fontWeight: 800,
              background: leagueLoading
                ? '#555'
                : 'linear-gradient(90deg, #00c853, #00e676)',
              cursor: leagueLoading ? 'not-allowed' : 'pointer',
              borderRadius: 7,
            }}>
            {leagueLoading ? 'CARREGANDO...' : 'SIMULAR PARTIDA'}
          </button>
        )}
        </div>
      </div>

      {/* ══ POPOVER (role selector) ════════════════════════════════════════ */}
      {selectedPlayerId && (() => {
        const popoverPlayer = fieldPositions.find(p => p.player?._id === selectedPlayerId)?.player
        if (!popoverPlayer) return null
        const currentRole = playerRoles[selectedPlayerId] ?? popoverPlayer.tactical_role
        const roleOptions = availableRolesForPlayer(popoverPlayer)
        return (
          <>
            <div style={{ position: 'fixed', inset: 0, zIndex: 998 }} onClick={() => { setSelectedPlayerId(null); setSubHighlightPos(null) }} />
            <div style={{
              position: 'fixed', left: popoverAnchor.x, top: popoverAnchor.y,
              zIndex: 999,
              background: '#1a2332', border: '1px solid rgba(0,230,118,0.25)',
              borderRadius: 10, padding: '12px 14px', width: 184,
              boxShadow: '0 10px 32px rgba(0,0,0,0.65)',
            }}>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700, color: 'var(--text-primary)', marginBottom: 1 }}>
                {popoverPlayer.name}
              </div>
              <div style={{ fontSize: 10, color: 'var(--text-muted)', marginBottom: 10 }}>
                {popoverPlayer.position} · {ROLE_LABELS[currentRole] ?? currentRole}
              </div>
              <div style={{ height: 1, background: 'rgba(255,255,255,0.07)', marginBottom: 8 }} />
              <div style={{ fontSize: 8, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 6 }}>
                Função
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                {roleOptions.map(role => {
                  const isCurrent = currentRole === role
                  return (
                    <button key={role} onClick={() => handleRoleSelect(selectedPlayerId, role)} style={{
                      textAlign: 'left', padding: '6px 8px', borderRadius: 5,
                      background: isCurrent ? 'rgba(0,230,118,0.12)' : 'transparent',
                      border: isCurrent ? '1px solid rgba(0,230,118,0.3)' : '1px solid transparent',
                      color: isCurrent ? '#00e676' : 'var(--text-secondary)',
                      fontFamily: 'var(--font-display)', fontSize: 10, fontWeight: 600,
                      cursor: 'pointer', letterSpacing: '0.04em',
                    }}>
                      {ROLE_LABELS[role] ?? role}
                    </button>
                  )
                })}
              </div>
            </div>
          </>
        )
      })()}

      {/* ══ STRATEGIES MODAL ═══════════════════════════════════════════════ */}
      {showStrategies && (
        <>
          <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.75)', zIndex: 998 }}
            onClick={() => setShowStrategies(false)} />
          <div style={{
            position: 'fixed', top: '50%', left: '50%', transform: 'translate(-50%,-50%)',
            zIndex: 999, background: '#111820',
            border: '1px solid rgba(0,230,118,0.2)', borderRadius: 12,
            padding: '22px 26px', width: 390,
            boxShadow: '0 16px 48px rgba(0,0,0,0.7)',
          }}>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 800, letterSpacing: '0.14em', color: 'var(--text-primary)', marginBottom: 16, textTransform: 'uppercase' }}>
              Estratégias
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {STRATEGIES.map(s => {
                const active = strategy === s.id
                return (
                  <button key={s.id} onClick={() => {
                    setStrategyState(s.id)
                    setShowStrategies(false)
                    persistTactics(s.id, undefined)
                  }} style={{
                    display: 'flex', flexDirection: 'column', alignItems: 'flex-start',
                    padding: '13px 16px', borderRadius: 8, cursor: 'pointer',
                    background: active ? 'rgba(0,230,118,0.1)' : 'var(--bg-card)',
                    border: active ? '1px solid rgba(0,230,118,0.35)' : '1px solid rgba(255,255,255,0.07)',
                    textAlign: 'left', transition: 'background 0.15s, border-color 0.15s',
                  }}>
                    <span style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700, color: active ? '#00e676' : 'var(--text-primary)', letterSpacing: '0.08em' }}>
                      {s.name}
                    </span>
                    <span style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 3 }}>
                      {s.desc}
                    </span>
                  </button>
                )
              })}
            </div>
            <button onClick={() => setShowStrategies(false)} style={{
              ...btnBase, marginTop: 16, width: '100%', padding: '10px 0',
              fontSize: 11, background: 'var(--bg-card)',
              border: '1px solid rgba(255,255,255,0.07)', borderRadius: 6,
              color: 'var(--text-muted)',
            }}>
              Fechar
            </button>
          </div>
        </>
      )}

      {/* ══ TOAST ══════════════════════════════════════════════════════════ */}
      {showToast && (
        <div style={{
          position: 'fixed', bottom: 66, left: '50%', transform: 'translateX(-50%)',
          background: 'linear-gradient(90deg, #00c853, #00e676)',
          color: '#001a0d', padding: '10px 28px', borderRadius: 8, zIndex: 1001,
          fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 800,
          letterSpacing: '0.06em', boxShadow: '0 4px 20px rgba(0,230,118,0.35)',
          pointerEvents: 'none',
        }}>
          Táticas salvas ✓
        </div>
      )}

    </div>
  )
}
