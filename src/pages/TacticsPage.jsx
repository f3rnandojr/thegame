import { useState, useRef, useEffect } from 'react'
import { useMatchStore } from '../store'
import { useTacticsVisualStore, DEFAULT_TACTICS_VISUAL, getFieldColors } from '../store/tacticsVisual'
import { userTeamAPI, teamsAPI, leagueAPI } from '../services/api'
import {
  getPositionMismatchSeverity,
  pickStartersForFormation,
  getPlayerSlotScore,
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

// Cada formacao usa exatamente 11 das 22 areas fixas (sempre 1 GK). Os ids
// batem com a grade de store/tacticsVisual.js (DEFAULT_POSITION_SLOTS):
// "10-n" = ataque (LW/ST/ST/ST/RW), "28-n" = CAM, "46-n" = LM/CM/CM/CM/RM,
// "62-n" = CDM, "78-n" = LB/CB/CB/CB/RB, "92-0" = GK.
const FORMATION_AREA_IDS = {
  '4-3-3':   ['92-0', '78-0', '78-1', '78-3', '78-4', '46-1', '46-3', '28-1', '10-0', '10-2', '10-4'],
  '4-4-2':   ['92-0', '78-0', '78-1', '78-3', '78-4', '46-0', '46-1', '46-3', '46-4', '10-1', '10-3'],
  '4-2-3-1': ['92-0', '78-0', '78-1', '78-3', '78-4', '62-0', '62-2', '28-1', '10-0', '10-2', '10-4'],
  '3-5-2':   ['92-0', '78-1', '78-2', '78-3', '46-0', '46-1', '46-2', '46-3', '46-4', '10-1', '10-3'],
  '5-3-2':   ['92-0', '78-0', '78-1', '78-2', '78-3', '78-4', '46-1', '46-3', '28-1', '10-1', '10-3'],
  '4-1-4-1': ['92-0', '78-0', '78-1', '78-3', '78-4', '62-1', '46-1', '46-3', '10-0', '10-2', '10-4'],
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
  stopper: 'Defensor', libero: 'Líbero', ball_playing: 'Zagueiro Construtor', no_nonsense: 'Zagueiro Linha-Dura',
  full_back: 'Lateral', wing_back: 'Ala Lateral',
  defensive_fullback: 'Lateral Defensivo', attacking_fullback: 'Lateral Ofensivo', inverted_fullback: 'Ala Invertido',
  anchor: 'Âncora', defensive: 'Volante', ball_winner: 'Volante Combativo', deep_lying_playmaker: 'Armador Recuado',
  box_to_box: 'Box to Box', ritmista: 'Meia de Ligação', advanced_playmaker: 'Meia Avançado',
  armador_ofensivo: 'Armador Ofensivo', shadow_striker: 'Atacante Sombra',
  winger: 'Ponta', inside_forward: 'Ponta Invertido', wide_forward: 'Ala',
  attacking: 'Attacking MF', pressing_forward: 'Pressing FW', target_man: 'Centro Avante',
  advanced_forward: 'Atacante Avançado', poacher: 'Matador', false_nine: 'Falso 9',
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

// Posiciona os titulares nas 22 areas configuraveis (Configuracao > Tatica).
// Cada area tem uma "position" (rotulo do motor, ex.: CM) independente do seu
// rotulo visual (ex.: "LM"). A atribuicao e "sticky" (zoneAssignments) para
// nao saltar de area a cada re-render.
function computeZonePositions(starters, slots, sticky = {}) {
  const used = new Set()
  const assignment = {}
  const starterIds = new Set(starters.map(p => p._id))

  Object.entries(sticky).forEach(([playerId, slotId]) => {
    if (!starterIds.has(playerId) || used.has(slotId)) return
    const slot = slots.find(s => s.id === slotId)
    if (!slot) return
    const player = starters.find(p => p._id === playerId)
    const isGK = player?.position === 'GK'
    if (isGK !== (slot.position === 'GK')) return
    assignment[playerId] = slot
    used.add(slot.id)
  })

  starters.forEach(player => {
    if (assignment[player._id]) return
    const isGK = player.position === 'GK'
    let slot = slots.find(s => !used.has(s.id) && s.position === player.position && (s.position === 'GK') === isGK)
    if (!slot) slot = slots.find(s => !used.has(s.id) && (s.position === 'GK') === isGK)
    if (!slot && !isGK) slot = slots.find(s => !used.has(s.id) && s.position !== 'GK')
    if (slot) { assignment[player._id] = slot; used.add(slot.id) }
  })

  return starters.map(player => {
    const slot = assignment[player._id]
    if (!slot) return { x: 50, y: 50, player, slotId: null, expectedPosition: player.position }
    return { x: slot.x, y: slot.y, player, slotId: slot.id, expectedPosition: slot.position }
  })
}

function nearestSlot(slots, x, y) {
  let best = null
  let bestDist = Infinity
  slots.forEach(slot => {
    const dist = (slot.x - x) ** 2 + (slot.y - y) ** 2
    if (dist < bestDist) { bestDist = dist; best = slot }
  })
  return best
}

// Reconstroi zoneAssignments (playerId -> slotId) a partir do que veio salvo
// do backend (tactical_positions: playerId -> Position), pra hidratar a tela
// ao carregar. Nunca olha Player.position alem de checar GK.
function buildZoneAssignmentsFromTactical(starters, slots, tacticalPositions) {
  if (!tacticalPositions) return {}
  const used = new Set()
  const assignments = {}
  starters.forEach(player => {
    const taticalPos = tacticalPositions[player._id]
    if (!taticalPos || taticalPos === player.position) return
    const isGK = player.position === 'GK'
    const slot = slots.find(s => !used.has(s.id) && s.position === taticalPos && (s.position === 'GK') === isGK)
    if (slot) { assignments[player._id] = slot.id; used.add(slot.id) }
  })
  return assignments
}

// Ao trocar de formacao: os 11 titulares vao para as 11 areas dessa formacao,
// cada um na area mais proxima da sua posicao natural (GK sempre no GK).
function assignAreasForFormation(starters, allSlots, formation) {
  const areaIds = FORMATION_AREA_IDS[formation] ?? FORMATION_AREA_IDS['4-3-3']
  const areas = areaIds.map(id => allSlots.find(s => s.id === id)).filter(Boolean)
  const assignment = {}
  const usedAreaIds = new Set()
  const usedPlayerIds = new Set()

  const gkArea = areas.find(a => a.position === 'GK')
  const gkPlayer = starters.find(p => p.position === 'GK')
  if (gkArea && gkPlayer) {
    assignment[gkPlayer._id] = gkArea.id
    usedAreaIds.add(gkArea.id)
    usedPlayerIds.add(gkPlayer._id)
  }

  areas.filter(a => a.position !== 'GK').forEach(area => {
    let best = null
    let bestScore = -1
    starters.forEach(player => {
      if (usedPlayerIds.has(player._id) || player.position === 'GK') return
      const score = getPlayerSlotScore(player, area.position)
      if (score > bestScore) { bestScore = score; best = player }
    })
    if (best) {
      assignment[best._id] = area.id
      usedAreaIds.add(area.id)
      usedPlayerIds.add(best._id)
    }
  })

  return assignment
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

function flatButtonStyle(active, extra = {}) {
  return {
    cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 700,
    textTransform: 'uppercase', letterSpacing: '0.08em',
    height: 32, padding: '0 10px', fontSize: 10,
    display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6,
    background: '#0b0b0f',
    border: active ? '1px solid rgba(255,255,255,0.4)' : '1px solid rgba(255,255,255,0.08)',
    borderRadius: 6,
    color: '#ffffff',
    ...extra,
  }
}

function sectorColor(position) {
  if (position === 'GK') return '#4a4266'
  if (['CB', 'LB', 'RB'].includes(position)) return '#0f6e68'
  if (position === 'CDM') return '#1f7a45'
  if (['CM', 'CAM'].includes(position)) return '#1f4e8c'
  if (['LW', 'RW', 'ST'].includes(position)) return '#7a2670'
  return '#3a3a40'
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

function heartColor(s) {
  if (s >= 70) return '#3ddc84'
  if (s >= 40) return '#e6c84a'
  return '#ef5350'
}

function ratingStars(value) {
  const n = Number(value) || 0
  if (n >= 85) return 5
  if (n >= 80) return 4.5
  if (n >= 76) return 4
  if (n >= 72) return 3.5
  if (n >= 68) return 3
  if (n >= 64) return 2.5
  if (n >= 60) return 2
  return 1.5
}

// Dropdown tema escuro — substitui <select> nativo (lista branca/ilegivel).
function ToolbarDropdown({ id, label, value, options, onSelect, openId, setOpenId, align = 'left', width }) {
  const open = openId === id
  return (
    <div style={{ position: 'relative' }}>
      <button
        onClick={() => setOpenId(open ? null : id)}
        style={{
          display: 'flex', alignItems: 'center', gap: 6,
          padding: '7px 12px', borderRadius: 7, cursor: 'pointer',
          background: open ? 'rgba(59,130,246,0.14)' : 'rgba(255,255,255,0.04)',
          border: `1px solid ${open ? 'rgba(59,130,246,0.5)' : 'rgba(255,255,255,0.1)'}`,
          color: '#ebf6ee', fontFamily: 'var(--font-display)', fontSize: 11,
          fontWeight: 700, whiteSpace: 'nowrap', width,
        }}
      >
        {label && <span style={{ color: 'var(--text-muted)', fontWeight: 600, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.06em' }}>{label}</span>}
        <span>{value}</span>
        <span style={{ fontSize: 8, color: 'var(--text-muted)', marginLeft: 'auto' }}>▾</span>
      </button>
      {open && (
        <>
          <div onClick={() => setOpenId(null)} style={{ position: 'fixed', inset: 0, zIndex: 40 }} />
          <div style={{
            position: 'absolute', top: '100%', marginTop: 4, zIndex: 41,
            [align === 'right' ? 'right' : 'left']: 0,
            minWidth: '100%', background: '#15151b',
            border: '1px solid rgba(255,255,255,0.12)', borderRadius: 8,
            boxShadow: '0 12px 28px rgba(0,0,0,0.45)', overflow: 'hidden', padding: 4,
          }}>
            {options.map(opt => (
              <div
                key={opt.id}
                onClick={() => { onSelect(opt.id); setOpenId(null) }}
                style={{
                  padding: '7px 10px', borderRadius: 5, cursor: 'pointer',
                  fontFamily: 'var(--font-display)', fontSize: 11, fontWeight: 700,
                  whiteSpace: 'nowrap',
                  color: opt.id === value ? '#fff' : '#c7ccd1',
                  background: opt.id === value ? 'rgba(59,130,246,0.28)' : 'transparent',
                }}
                onMouseEnter={e => { if (opt.id !== value) e.currentTarget.style.background = 'rgba(255,255,255,0.06)' }}
                onMouseLeave={e => { if (opt.id !== value) e.currentTarget.style.background = 'transparent' }}
              >
                {opt.label}
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  )
}

function StarRating({ value, size = 11 }) {
  const pct = (ratingStars(value) / 5) * 100
  return (
    <span title={String(Math.round(Number(value) || 0))} style={{ position: 'relative', display: 'inline-block', fontSize: size, lineHeight: 1, letterSpacing: 1, cursor: 'default' }}>
      <span style={{ color: 'rgba(255,255,255,0.14)' }}>★★★★★</span>
      <span style={{ position: 'absolute', top: 0, left: 0, overflow: 'hidden', width: `${pct}%`, whiteSpace: 'nowrap', color: '#c9a227' }}>★★★★★</span>
    </span>
  )
}

function HeartIcon({ value, size = 13 }) {
  const color = heartColor(value)
  return (
    <svg title={`${Math.round(value)}%`} width={size} height={size} viewBox="0 0 24 24" style={{ flexShrink: 0 }}>
      <path
        d="M12 21s-7.5-4.6-10.2-9.3C-0.1 7.9 1.6 4 5.4 4c2.1 0 3.7 1.1 4.6 2.6C10.9 5.1 12.5 4 14.6 4c3.8 0 5.5 3.9 3.6 7.7C19.5 16.4 12 21 12 21z"
        fill={color} stroke="rgba(0,0,0,0.35)" strokeWidth="0.5"
      />
    </svg>
  )
}

function JerseyIcon({ number, isGK, size = 42 }) {
  const fill = isGK ? '#e6c84a' : '#f2f2f4'
  const stroke = isGK ? '#8a6d10' : '#1a1a1f'
  const textColor = '#14141a'
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" style={{ flexShrink: 0, filter: 'drop-shadow(0 3px 6px rgba(0,0,0,0.5))' }}>
      <path
        d="M14 4 L19 8 L24 10 L29 8 L34 4 L44 12 L38 20 L34 17 L34 44 L14 44 L14 17 L10 20 L4 12 Z"
        fill={fill} stroke={stroke} strokeWidth="1.4" strokeLinejoin="round"
      />
      <text x="24" y="31" textAnchor="middle" fontSize="15" fontWeight="900"
        fontFamily="var(--font-display)" fill={textColor}>
        {number}
      </text>
    </svg>
  )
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
        <polygon points={dataPoly} fill="rgba(59,130,246,0.2)" stroke="#3b82f6" strokeWidth="1.5" />
        {avgs.map((v, i) => {
          const p = pt(i, R * (v / 99))
          return <circle key={i} cx={p.x.toFixed(1)} cy={p.y.toFixed(1)} r="3" fill="#3b82f6" />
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

export default function TacticsPage({ navigate, onResume, leagueContext, controlledSide = 'home', controlledTeamId = null, liveEvents = null, previewOnly = false, areaEditMode = false, onAreaSlotsChange = null }) {
  const store = useMatchStore()
  const visualConfig = useTacticsVisualStore(s => s.config) || DEFAULT_TACTICS_VISUAL
  useEffect(() => {
    if (!useTacticsVisualStore.getState().loaded) useTacticsVisualStore.getState().load()
  }, [])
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
          : { world_id: leagueContext?.saveId || 'legacy' }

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
  const [zoneAssignments, setZoneAssignments] = useState({})
  const [dragHoverSlotId, setDragHoverSlotId] = useState(null)
  const [fieldDragActive, setFieldDragActive] = useState(false)
  const [playerRoles, setPlayerRoles]        = useState({})
  const [orderedStarters, setOrderedStarters] = useState(null)
  const [localBench, setLocalBench]          = useState(null)
  const [selectedPlayerId, setSelectedPlayerId] = useState(null)
  const [popoverAnchor, setPopoverAnchor]       = useState({ x: 0, y: 0 })
  const [subHighlightPos, setSubHighlightPos]   = useState(null)
  const [substitutedOutIds, setSubstitutedOutIds] = useState(new Set())
  const [showStrategies, setShowStrategies]     = useState(false)
  const [lineupDirty, setLineupDirty]           = useState(false)
  const [strategy, setStrategyState]         = useState(store.selectedStrategy ?? null)
  const [showToast, setShowToast]            = useState(false)
  const [openToolbarMenu, setOpenToolbarMenu] = useState(null)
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

  // allPositionSlots = as 22 areas fisicas (editadas em "Ajustar areas").
  // positionSlots = so as 11 areas da formacao atual — e o que o jogo usa.
  const allPositionSlots = visualConfig.position_slots?.length ? visualConfig.position_slots : DEFAULT_TACTICS_VISUAL.position_slots
  const fieldColors = getFieldColors(visualConfig)
  const activeAreaIds = FORMATION_AREA_IDS[formation] ?? FORMATION_AREA_IDS['4-3-3']
  const positionSlots = allPositionSlots.filter(s => activeAreaIds.includes(s.id))
  const fieldPositions = computeZonePositions(starters, positionSlots, zoneAssignments)

  const worldIdForPosition = leagueContext?.saveId || 'legacy'

  // Hidrata zoneAssignments com o que ja foi salvo (tactical_positions), uma
  // unica vez por carregamento de time — nunca toca Player.position.
  const tacticalHydratedRef = useRef(false)
  useEffect(() => {
    if (tacticalHydratedRef.current) return
    if (!managedPlayers?.tactical_positions || starters.length === 0) return
    setZoneAssignments(prev => ({
      ...buildZoneAssignmentsFromTactical(starters, positionSlots, managedPlayers.tactical_positions),
      ...prev,
    }))
    tacticalHydratedRef.current = true
  }, [managedPlayers, starters.length])

  // Publica a posicao tatica (Team.tactical_positions) no backend — nunca
  // escreve em Player.position. Sem previewOnly: o modo previa nao publica.
  function persistTacticalPositions(nextAssignments, roster = starters, slots = positionSlots) {
    if (previewOnly) return
    const teamId = controlledTeamId || managedTeam?._id
    if (!teamId) return
    const tactical = {}
    roster.forEach(player => {
      const slotId = nextAssignments[player._id]
      const slot = slotId ? slots.find(s => s.id === slotId) : null
      if (slot && slot.position !== player.position) tactical[player._id] = slot.position
    })
    teamsAPI.update(teamId, { tactical_positions: tactical }, worldIdForPosition).catch(console.error)
  }

  function applyZoneMove(draggedId, targetSlot) {
    if (!targetSlot) return
    const draggedPlayer = starters.find(p => p._id === draggedId)
    if (!draggedPlayer) return
    const draggedIsGK = draggedPlayer.position === 'GK'
    if (draggedIsGK !== (targetSlot.position === 'GK')) return // so goleiro no gol

    const occupantEntry = fieldPositions.find(fp => fp.slotId === targetSlot.id && fp.player?._id !== draggedId)
    const occupant = occupantEntry?.player ?? null
    const draggedSlotId = fieldPositions.find(fp => fp.player?._id === draggedId)?.slotId ?? null

    setZoneAssignments(prev => {
      const next = { ...prev }
      next[draggedId] = targetSlot.id
      if (occupant && draggedSlotId) next[occupant._id] = draggedSlotId
      else if (occupant) delete next[occupant._id]
      persistTacticalPositions(next)
      return next
    })
    setLineupDirty(true)
  }

  // ── Persist helper ────────────────────────────────────────────────────────

  function persistTactics(stratOverride, formOverride, focusOverride) {
    const teamId = controlledTeamId || managedTeam?._id
    if (!teamId) return
    const strat = stratOverride !== undefined ? stratOverride : strategy
    const form  = formOverride  !== undefined ? formOverride  : formation
    const focus = focusOverride !== undefined ? focusOverride : attackingFocus
    if (!previewOnly) {
      userTeamAPI.select(teamId, strat || null, form, markingStyle, focus, leagueContext?.saveId || 'legacy').catch(console.error)
    }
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
      setLineupDirty(false)
      return lineup
    }
    if (!previewOnly) {
      await teamsAPI.update(managedTeam._id, lineup, leagueContext?.saveId || 'legacy')
    }
    setManagedPlayers({
      ...(managedPlayers ?? {}),
      starters: lineupDraftRef.current?.starters ?? starters,
      bench: lineupDraftRef.current?.bench ?? bench,
    })
    setLineupDirty(false)
    return lineup
  }

  // ── Handlers ──────────────────────────────────────────────────────────────

  // Trocar de formacao reflui os MESMOS 11 titulares para as 11 areas da nova
  // formacao, cada um na mais proxima da posicao natural (GK sempre no GK).
  function handleFormationChange(f) {
    setFormationState(f)
    const nextAssignment = assignAreasForFormation(starters, allPositionSlots, f)
    setZoneAssignments(nextAssignment)
    persistTacticalPositions(nextAssignment, starters, allPositionSlots)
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
    if (source === 'field') setFieldDragActive(true)
    e.dataTransfer.effectAllowed = 'move'
  }

  function handleDragEnd() {
    setTimeout(() => { isDragging.current = false }, 80)
    setFieldDragActive(false)
    setDragHoverSlotId(null)
  }

  function handleDragOver(e) {
    e.preventDefault()
    e.dataTransfer.dropEffect = 'move'
    const info = dragInfoRef.current
    if (info?.source === 'field' && paddedAreaRef.current) {
      const rect = paddedAreaRef.current.getBoundingClientRect()
      const x = Math.max(2, Math.min(98, ((e.clientX - rect.left) / rect.width) * 100))
      const y = Math.max(2, Math.min(98, ((e.clientY - rect.top) / rect.height) * 100))
      const slot = nearestSlot(positionSlots, x, y)
      if (slot && slot.id !== dragHoverSlotId) setDragHoverSlotId(slot.id)
    }
  }

  // Drop on empty field — snap to the nearest area (move ou troca)
  function handleDrop(e) {
    e.preventDefault()
    // Reset here (not only in handleDragEnd): if the drop causes the dragged
    // source node to unmount before its native dragend fires, that event is
    // lost and isDragging would stay stuck true, blocking every later click.
    isDragging.current = false
    setFieldDragActive(false)
    setDragHoverSlotId(null)
    const info = dragInfoRef.current
    if (!info || !paddedAreaRef.current) return
    const rect = paddedAreaRef.current.getBoundingClientRect()
    const x = Math.max(2, Math.min(98, ((e.clientX - rect.left) / rect.width) * 100))
    const y = Math.max(2, Math.min(98, ((e.clientY - rect.top) / rect.height) * 100))

    if (info.source === 'area') {
      dragInfoRef.current = null
      const nextSlots = allPositionSlots.map(s => s.id === info.id ? { ...s, x, y } : s)
      onAreaSlotsChange?.(nextSlots)
      return
    }

    if (info.source !== 'field') return
    const slot = nearestSlot(positionSlots, x, y)
    applyZoneMove(info.id, slot)
    dragInfoRef.current = null
    persistTactics()
  }

  // Drop on a player token — swap (field→field) or substitute (bench→field)
  function handleDropOnPlayer(e, targetPos) {
    e.preventDefault()
    e.stopPropagation()
    isDragging.current = false
    setFieldDragActive(false)
    setDragHoverSlotId(null)
    const info = dragInfoRef.current
    if (!info || !targetPos.player) { dragInfoRef.current = null; return }
    const targetId = targetPos.player._id

    if (info.source === 'field') {
      const draggedId = info.id
      if (draggedId === targetId) { dragInfoRef.current = null; return }

      const targetSlot = positionSlots.find(s => s.id === targetPos.slotId)
      applyZoneMove(draggedId, targetSlot)

    } else if (info.source === 'bench') {
      const benchPlayer = bench.find(p => p._id === info.id)
      if (!benchPlayer) { dragInfoRef.current = null; return }

      const targetPlayer = targetPos.player
      const targetSlot = positionSlots.find(s => s.id === targetPos.slotId)

      if (isModal) {
        setSubstitutedOutIds(prev => new Set([...prev, targetPlayer._id]))
      }

      // incomingPosition e so a posicao tatica (area) — Player.position do
      // jogador que entra nunca muda, continua o que era no banco.
      const incomingPosition = targetSlot && targetSlot.position !== 'GK' && benchPlayer.position !== 'GK'
        ? targetSlot.position
        : benchPlayer.position

      const nextStarters = starters.map(p => p._id === targetId ? benchPlayer : p)
      const nextBench = bench.map(p => p._id === info.id ? targetPlayer : p)
      lineupDraftRef.current = { starters: nextStarters, bench: nextBench }
      setOrderedStarters(nextStarters)
      setLocalBench(nextBench)
      if (targetSlot) {
        setZoneAssignments(prev => {
          const next = { ...prev, [benchPlayer._id]: targetSlot.id }
          delete next[targetId]
          persistTacticalPositions(next, nextStarters)
          return next
        })
      }
      setPlayerRoles(prev => ({
        ...prev,
        [benchPlayer._id]: prev[benchPlayer._id] ?? benchPlayer.tactical_role ?? availableRolesForPlayer(benchPlayer)[0],
      }))
      setSelectedPlayerId(benchPlayer._id)
      setSubHighlightPos(incomingPosition)
      setPopoverAnchor({
        x: Math.min(Math.max(e.clientX + 12, 12), window.innerWidth - 210),
        y: Math.min(Math.max(e.clientY - 40, 12), window.innerHeight - 300),
      })
      setLineupDirty(true)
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
    setLineupDirty(true)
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
    const nextAssignment = assignAreasForFormation(nextStarters, allPositionSlots, formation)
    setZoneAssignments(nextAssignment)
    persistTacticalPositions(nextAssignment, nextStarters, allPositionSlots)
    setLineupDirty(true)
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
    background: '#101014',
    border: '1px solid rgba(255,255,255,0.08)',
    borderRadius: 12,
    boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.03), 0 10px 22px rgba(0,0,0,0.22)',
  }

  const fieldShellStyle = {
    background: '#0b0b0f',
    border: '1px solid rgba(255,255,255,0.1)',
    borderRadius: 14,
    boxShadow: 'inset 0 0 32px rgba(0,0,0,0.3), 0 12px 30px rgba(0,0,0,0.26)',
  }

  // ─────────────────────────────────────────────────────────────────────────
  // ── RENDER ───────────────────────────────────────────────────────────────
  // ─────────────────────────────────────────────────────────────────────────

  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', background: 'var(--bg-primary)' }}>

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

      {/* ══ COLUMNS ════════════════════════════════════════════════════════ */}
      <div style={{ flex: 1, display: 'flex', justifyContent: 'center', padding: '10px 14px 24px', gap: 12 }}>
        <div style={{ display: 'flex', width: '100%', maxWidth: 820, gap: 12 }}>

          {/* ── LEFT SIDEBAR (220px) ─────────────────────────────────────── */}
          <div style={{ width: 220, flexShrink: 0, display: 'flex', flexDirection: 'column', gap: 10 }}>

            <div style={{ ...panelStyle, padding: '14px 16px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 12 }}>
                <div style={{
                  width: 36, height: 36, borderRadius: 8,
                  background: 'linear-gradient(135deg, rgba(255,255,255,0.12), rgba(36,52,64,0.9))',
                  border: '1px solid rgba(255,255,255,0.08)',
                  display: 'grid', placeItems: 'center',
                  color: '#3b82f6', fontFamily: 'var(--font-display)', fontWeight: 900,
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

              <div style={{ height: 1, background: 'linear-gradient(90deg, rgba(59,130,246,0.64), rgba(255,255,255,0.04))' }} />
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
          </div>

          {/* ── CENTER — FIELD ───────────────────────────────────────────── */}
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 6, minHeight: 0 }}>

            {/* ── TOOLBAR (largura do campo) ──────────────────────────────── */}
            <div style={{
              width: '100%', maxWidth: 560, display: 'flex', alignItems: 'center',
              justifyContent: 'space-between', gap: 8, flexWrap: 'wrap',
              background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.08)',
              borderRadius: 10, padding: 6,
            }}>
              <div style={{ display: 'flex', gap: 6 }}>
                <ToolbarDropdown
                  id="formation" label="Formação" value={formation}
                  options={FORMATIONS.map(f => ({ id: f, label: f }))}
                  onSelect={handleFormationChange}
                  openId={openToolbarMenu} setOpenId={setOpenToolbarMenu}
                />
                <ToolbarDropdown
                  id="style" label="Estilo" value={MARKING_STYLES.find(s => s.id === markingStyle)?.label ?? markingStyle}
                  options={MARKING_STYLES}
                  onSelect={id => {
                    setMarkingStyle(id)
                    if (!previewOnly) {
                      userTeamAPI.select(controlledTeamId || managedTeam?._id, strategy, formation, id, attackingFocus, leagueContext?.saveId || 'legacy').catch(console.error)
                    }
                  }}
                  openId={openToolbarMenu} setOpenId={setOpenToolbarMenu}
                />
                <ToolbarDropdown
                  id="focus" label="Foco" value={ATTACKING_FOCUS.find(f => f.id === attackingFocus)?.label ?? attackingFocus}
                  options={ATTACKING_FOCUS}
                  onSelect={id => { setAttackingFocus(id); persistTactics(undefined, undefined, id) }}
                  openId={openToolbarMenu} setOpenId={setOpenToolbarMenu}
                />
              </div>

              <div style={{ display: 'flex', gap: 6 }}>
                <ToolbarDropdown
                  id="escalar" value="Escalar"
                  options={[{ id: 'auto', label: 'Auto' }, { id: 'auto_lineup', label: 'Auto Lineup' }]}
                  onSelect={handleAutoLineup}
                  openId={openToolbarMenu} setOpenId={setOpenToolbarMenu}
                  align="right"
                />
                <button onClick={() => setShowStrategies(true)} style={flatButtonStyle(false, { fontSize: 11, padding: '7px 12px' })}>
                  Estratégias
                </button>
                <button onClick={handleConfirmTactics} style={flatButtonStyle(false, { fontSize: 11, padding: '7px 12px' })}>
                  Confirmar Táticas
                  {lineupDirty && (
                    <span style={{ width: 6, height: 6, borderRadius: '50%', background: '#ffd740', flexShrink: 0 }} />
                  )}
                </button>
                {isModal ? (
                  <button onClick={handleResume} style={flatButtonStyle(false, { fontSize: 11, padding: '7px 12px' })}>
                    Retomar Jogo
                  </button>
                ) : (
                  <button
                    onClick={handleSimulate}
                    disabled={leagueLoading}
                    style={flatButtonStyle(false, {
                      fontSize: 11, padding: '7px 12px',
                      opacity: leagueLoading ? 0.5 : 1,
                      cursor: leagueLoading ? 'not-allowed' : 'pointer',
                    })}>
                    {leagueLoading ? 'Carregando...' : 'Simular Partida'}
                  </button>
                )}
              </div>
            </div>

            <div style={{
              width: '100%', maxWidth: 560, aspectRatio: '560 / 580',
              position: 'relative', flexShrink: 0, ...fieldShellStyle,
            }}>
              <div style={{
                position: 'absolute', inset: 0,
                background: visualConfig.field_image_data_url
                  ? undefined
                  : fieldColors.stripes
                    ? `repeating-linear-gradient(180deg, ${fieldColors.base} 0px, ${fieldColors.base} 30px, ${fieldColors.stripe} 30px, ${fieldColors.stripe} 60px)`
                    : fieldColors.base,
                borderRadius: 12,
                border: '1px solid rgba(255,255,255,0.08)',
                boxShadow: 'inset 0 0 28px rgba(0,0,0,0.18)',
                overflow: 'hidden',
              }}>
                {visualConfig.field_image_data_url && (
                  <img src={visualConfig.field_image_data_url} alt="" style={{
                    position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover',
                  }} />
                )}
                <FieldMarkings />
              </div>

              {/* Field background drop zone — free reposition only */}
              <div style={{ position: 'absolute', inset: 0, borderRadius: 12 }}
                onDragOver={handleDragOver}
                onDrop={handleDrop}
              />

              {/* Padded player area */}
              <div ref={paddedAreaRef} style={{ position: 'absolute', top: 40, left: 24, right: 24, bottom: 40 }}>

                {/* Area overlay: "Ajustar áreas" (config) ou destaque durante o arraste (jogo) */}
                {areaEditMode ? (
                  allPositionSlots.map(slot => (
                    <div
                      key={slot.id}
                      draggable
                      onDragStart={() => { dragInfoRef.current = { id: slot.id, source: 'area' } }}
                      style={{
                        position: 'absolute', left: `${slot.x}%`, top: `${slot.y}%`,
                        transform: 'translate(-50%, -50%)', cursor: 'grab', zIndex: 4,
                        width: 40, height: 40, borderRadius: 8,
                        border: '2px dashed rgba(59,130,246,0.85)',
                        background: 'rgba(59,130,246,0.18)',
                        display: 'flex', alignItems: 'center', justifyContent: 'center',
                        fontSize: 9, fontWeight: 800, color: '#fff', fontFamily: 'var(--font-display)',
                        userSelect: 'none',
                      }}
                    >
                      {slot.label}
                    </div>
                  ))
                ) : fieldDragActive && (
                  positionSlots.map(slot => (
                    <div key={slot.id} style={{
                      position: 'absolute', left: `${slot.x}%`, top: `${slot.y}%`,
                      transform: 'translate(-50%, -50%)', pointerEvents: 'none', zIndex: 2,
                      width: 34, height: 34, borderRadius: 8,
                      border: dragHoverSlotId === slot.id ? '2px solid #ffd166' : '1px dashed rgba(255,255,255,0.35)',
                      background: dragHoverSlotId === slot.id ? 'rgba(255,209,102,0.18)' : 'transparent',
                    }} />
                  ))
                )}

                {/* Player tokens */}
                {!areaEditMode && fieldPositions.map((pos) => {
                  const tokenWidth = Math.min(132, Math.max(90, visualConfig.jersey_size * 2.4, visualConfig.name_font_size * 7.5))
                  if (!pos.player) return null
                  const isCaptain = pos.player.is_captain
                  const isGK = pos.player.position === 'GK'
                  const stamina = getStaminaAtMinute(pos.player, currentMinute, staminaSnapshots, isModal)
                  const jerseyNumber = pos.player.jersey_number || '?'
                  const cardStatus = playerCards[pos.player.name] ?? { yellow: 0, red: false }
                  const mismatch = getPositionMismatchSeverity(pos.player, pos.expectedPosition)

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
                        width: tokenWidth,
                        cursor: 'grab', userSelect: 'none', zIndex: 3,
                      }}
                    >
                      <div style={{ position: 'relative' }}>
                        <JerseyIcon number={jerseyNumber} isGK={isGK} size={visualConfig.jersey_size} />
                        {mismatch && (
                          <div style={{
                            position: 'absolute', top: -4, right: -6,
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
                        {cardStatus.yellow > 0 && (
                          <div style={{
                            position: 'absolute', bottom: -2, right: -6,
                            width: 8, height: 12, borderRadius: 2,
                            background: '#ffeb3b',
                            border: '1px solid rgba(0,0,0,0.45)',
                            boxShadow: '0 2px 6px rgba(0,0,0,0.5)',
                          }} />
                        )}
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                        <span style={{
                          fontSize: 8, fontWeight: 700, color: '#ffffff',
                          fontFamily: 'var(--font-display)', letterSpacing: '0.04em',
                          lineHeight: 1.5, background: sectorColor(pos.player.position),
                          padding: '1px 6px', borderRadius: 3,
                        }}>
                          {pos.player.position}
                        </span>
                        <StarRating value={pos.player.overall} size={8} />
                      </div>
                      <div style={{
                        display: 'flex', alignItems: 'center', gap: 4, justifyContent: 'center',
                        maxWidth: tokenWidth,
                      }}>
                        {isCaptain && (
                          <span style={{ fontSize: 9, color: '#ffd700', lineHeight: 1, flexShrink: 0 }}>★</span>
                        )}
                        <span style={{
                          fontSize: visualConfig.name_font_size, fontWeight: 600, color: '#ffffff',
                          fontFamily: 'var(--font-display)',
                          whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                          lineHeight: 1.1,
                        }}>
                          {lastName(pos.player.name)}
                        </span>
                        <HeartIcon value={stamina} size={visualConfig.heart_size} />
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>

            <div style={{ ...panelStyle, background: fieldColors.base, width: '100%', maxWidth: 560, padding: '10px 8px', flexShrink: 0 }}>
              <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: subHighlightPos ? 8 : 0 }}>
                <span style={{
                  fontFamily: 'var(--font-display)', fontSize: 10, fontWeight: 700,
                  letterSpacing: '0.16em', color: '#9aa0a6', textTransform: 'uppercase',
                }}>
                  Banco
                </span>
                <span style={{
                  fontFamily: 'var(--font-display)', fontSize: 10, fontWeight: 700,
                  color: bench.length > BENCH_LIMIT ? '#ffaa00' : '#9aa0a6',
                }}>
                  {matchBench.length}/{BENCH_LIMIT}
                </span>
              </div>

              {subHighlightPos && (
                <div style={{
                  fontSize: 9, color: '#ffd740', fontFamily: 'var(--font-display)',
                  letterSpacing: '0.08em', textTransform: 'uppercase',
                  padding: '5px 8px', background: 'rgba(255,215,64,0.08)',
                  border: '1px solid rgba(255,215,64,0.2)', borderRadius: 6, marginBottom: 8,
                }}>
                  Substitutos para {subHighlightPos}
                </div>
              )}

              <div style={{ display: 'grid', gridTemplateColumns: `repeat(${visualConfig.bench_columns}, 1fr)`, gap: 4 }}>
                {matchBench.map(player => {
                  const stamina = getStaminaAtMinute(player, currentMinute, staminaSnapshots, isModal)
                  const jerseyNumber = player.jersey_number || '?'
                  const cardStatus = playerCards[player.name] ?? { yellow: 0, red: false }
                  const isSubbedOff = substitutedOutIds.has(player._id) || substitutedOutNames.has(player.name)
                  const compatible = !isSubbedOff && subHighlightPos
                    ? (COMPATIBLE_POSITIONS[subHighlightPos] ?? [subHighlightPos]).includes(player.position)
                    : false

                  const baseBg     = isSubbedOff ? 'rgba(255,255,255,0.02)' : compatible ? 'rgba(255,215,64,0.07)' : fieldColors.stripe
                  const baseBorder = isSubbedOff ? '1px solid rgba(255,255,255,0.04)' : compatible ? '1px solid rgba(255,215,64,0.35)' : '1px solid rgba(255,255,255,0.08)'
                  return (
                    <div
                      key={player._id}
                      draggable={!isSubbedOff}
                      onDragStart={e => !isSubbedOff && handleDragStart(e, player._id, 'bench')}
                      onDragEnd={handleDragEnd}
                      onDragOver={handleDragOver}
                      onDrop={e => handleDropOnBench(e, player._id)}
                      style={{
                        height: visualConfig.bench_card_height,
                        background: baseBg,
                        border: baseBorder,
                        borderRadius: 6, padding: '0 4px',
                        display: 'flex', alignItems: 'center', gap: 2,
                        cursor: isSubbedOff ? 'not-allowed' : 'grab',
                        opacity: isSubbedOff ? 0.38 : 1,
                        overflow: 'hidden',
                      }}
                    >
                      <span style={{
                        fontSize: 9, fontWeight: 900, color: compatible ? '#ffd740' : '#9aa0a6',
                        fontFamily: 'var(--font-display)', flexShrink: 0,
                      }}>
                        {jerseyNumber}
                      </span>
                      <span style={{
                        fontFamily: 'var(--font-display)', fontSize: 10, fontWeight: 600,
                        color: isSubbedOff ? 'rgba(255,255,255,0.25)' : compatible ? '#ffd740' : '#e8e8ea',
                        overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                        flex: 1, minWidth: 0,
                      }}>
                        {lastName(player.name)}
                      </span>
                      <span style={{
                        fontSize: 8, color: '#ffffff', fontFamily: 'var(--font-display)', flexShrink: 0,
                        background: sectorColor(player.position), padding: '1px 4px', borderRadius: 3,
                      }}>{player.position}</span>
                      <StarRating value={player.overall} size={7} />
                      {cardStatus.yellow > 0 && !isSubbedOff && (
                        <span style={{ width: 4, height: 7, borderRadius: 1, background: '#ffeb3b', border: '1px solid rgba(0,0,0,0.35)', flexShrink: 0 }} />
                      )}
                      <HeartIcon value={stamina} size={Math.max(6, visualConfig.heart_size - 1)} />
                    </div>
                  )
                })}

                {bench.length === 0 && (
                  <div style={{ gridColumn: '1 / -1', color: '#9aa0a6', fontSize: 11, textAlign: 'center', padding: '10px 0' }}>
                    Sem reservas
                  </div>
                )}
              </div>
            </div>

            {(outOfSquad.length > 0 || unavailable.length > 0) && (
              <div style={{
                width: '100%', maxWidth: 560, flexShrink: 0,
                background: '#0b0b0f',
                border: '1px solid rgba(255,255,255,0.07)',
                borderRadius: 8,
                padding: '8px 8px',
              }}>
                <div style={{
                  fontFamily: 'var(--font-display)', fontSize: 9, fontWeight: 800,
                  color: '#9aa0a6', letterSpacing: '0.14em', textTransform: 'uppercase',
                  marginBottom: 6,
                }}>
                  Fora da relação ({outOfSquad.length + unavailable.length})
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: 3 }}>
                  {unavailable.map(player => {
                    const isSuspended = sentOffNames.has(player.name) || /suspen|cart/i.test(player.unavailable_reason || '')
                    const label = isSuspended ? 'Indisponível' : 'Lesionado'
                    return (
                      <div
                        key={player._id}
                        title={player.unavailable_reason || label}
                        style={{
                          height: 32,
                          border: '1px solid rgba(239,83,80,0.18)',
                          borderRadius: 6,
                          padding: '0 4px',
                          background: 'rgba(239,83,80,0.05)',
                          display: 'flex', alignItems: 'center', gap: 2,
                          cursor: 'default',
                          opacity: 0.75,
                          overflow: 'hidden',
                        }}>
                        <span style={{
                          fontFamily: 'var(--font-display)', fontSize: 10, color: '#e8e8ea',
                          whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                          flex: 1, minWidth: 0,
                        }}>
                          {lastName(player.name)}
                        </span>
                        <span style={{
                          fontSize: 8, color: '#ef9a9a', fontFamily: 'var(--font-display)', flexShrink: 0,
                          background: 'rgba(239,83,80,0.14)', padding: '1px 4px', borderRadius: 3,
                        }}>{label}</span>
                      </div>
                    )
                  })}
                  {outOfSquad.map(player => {
                    const stamina = getStaminaAtMinute(player, currentMinute, staminaSnapshots, isModal)
                    return (
                    <div
                      key={player._id}
                      draggable
                      onDragStart={e => handleDragStart(e, player._id, 'bench')}
                      onDragEnd={handleDragEnd}
                      onDragOver={handleDragOver}
                      onDrop={e => handleDropOnBench(e, player._id)}
                      title="Arraste para o banco ou para um titular para colocar à disposição"
                      style={{
                        height: 32,
                        border: '1px solid rgba(255,255,255,0.06)',
                        borderRadius: 6,
                        padding: '0 4px',
                        background: 'rgba(0,0,0,0.3)',
                        display: 'flex', alignItems: 'center', gap: 2,
                        cursor: 'grab',
                        overflow: 'hidden',
                      }}>
                      <span style={{
                        fontFamily: 'var(--font-display)', fontSize: 10, color: '#e8e8ea',
                        whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
                        flex: 1, minWidth: 0,
                      }}>
                        {lastName(player.name)}
                      </span>
                      <span style={{
                        fontSize: 8, color: '#ffffff', fontFamily: 'var(--font-display)', flexShrink: 0,
                        background: sectorColor(player.position), padding: '1px 4px', borderRadius: 3,
                      }}>{player.position}</span>
                      <StarRating value={player.overall} size={7} />
                      <HeartIcon value={stamina} size={9} />
                    </div>
                    )
                  })}
                </div>
              </div>
            )}
          </div>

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
              background: '#101014', border: '1px solid rgba(255,255,255,0.12)',
              borderRadius: 10, padding: '12px 14px', width: 184,
              boxShadow: '0 10px 32px rgba(0,0,0,0.65)',
            }}>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700, color: '#ffffff', marginBottom: 1 }}>
                {popoverPlayer.name}
              </div>
              <div style={{ fontSize: 10, color: '#9aa0a6', marginBottom: 10 }}>
                {popoverPlayer.position} · {ROLE_LABELS[currentRole] ?? currentRole}
              </div>
              <div style={{ height: 1, background: 'rgba(255,255,255,0.07)', marginBottom: 8 }} />
              <div style={{ fontSize: 8, color: '#9aa0a6', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 6 }}>
                Função
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                {roleOptions.map(role => {
                  const isCurrent = currentRole === role
                  return (
                    <button key={role} onClick={() => handleRoleSelect(selectedPlayerId, role)}
                      style={flatButtonStyle(isCurrent, { width: '100%', justifyContent: 'flex-start', fontSize: 10 })}>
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
            border: '1px solid rgba(59,130,246,0.2)', borderRadius: 12,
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
                    background: active ? 'rgba(59,130,246,0.1)' : 'var(--bg-card)',
                    border: active ? '1px solid rgba(59,130,246,0.35)' : '1px solid rgba(255,255,255,0.07)',
                    textAlign: 'left', transition: 'background 0.15s, border-color 0.15s',
                  }}>
                    <span style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700, color: active ? '#3b82f6' : 'var(--text-primary)', letterSpacing: '0.08em' }}>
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
          background: 'linear-gradient(90deg, #1e3a8a, #3b82f6)',
          color: '#ffffff', padding: '10px 28px', borderRadius: 8, zIndex: 1001,
          fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 800,
          letterSpacing: '0.06em', boxShadow: '0 4px 20px rgba(59,130,246,0.35)',
          pointerEvents: 'none',
        }}>
          Táticas salvas ✓
        </div>
      )}

    </div>
  )
}
