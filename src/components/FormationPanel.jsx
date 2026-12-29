import { useState } from 'react'
import { useMatchStore } from '../store'

const FORMATIONS = {
  '4-3-3':   { GK:1, CB:2, LB:1, RB:1, CM:2, CDM:1, LW:1, RW:1, ST:1 },
  '4-4-2':   { GK:1, CB:2, LB:1, RB:1, CM:2, LW:1, RW:1, ST:2 },
  '4-2-3-1': { GK:1, CB:2, LB:1, RB:1, CDM:2, CAM:1, LW:1, RW:1, ST:1 },
  '3-5-2':   { GK:1, CB:3, CM:2, CDM:1, LW:1, RW:1, ST:2 },
  '5-3-2':   { GK:1, CB:3, LB:1, RB:1, CM:3, ST:2 },
  '4-1-4-1': { GK:1, CB:2, LB:1, RB:1, CDM:1, CM:2, LW:1, RW:1, ST:1 },
}

const ROWS = ['attack', 'midfield', 'defense', 'goalkeeper']

const ZONE_POSITIONS = {
  attack:     ['ST', 'LW', 'RW', 'CAM'],
  midfield:   ['CM', 'CDM', 'CAM'],
  defense:    ['CB', 'LB', 'RB'],
  goalkeeper: ['GK'],
}

const KEY_ATTR = {
  GK:  'reflexes', CB: 'defending', LB: 'defending',
  RB:  'defending', CDM: 'tackling', CM: 'passing',
  CAM: 'dribbling', LW: 'dribbling', RW: 'dribbling', ST: 'shooting',
}

function StaminaBar({ value }) {
  const color = value < 20 ? '#ff4444' : value < 40 ? '#ffaa00' : '#00e676'
  return (
    <div style={{ width: '100%', height: 2, background: 'rgba(255,255,255,0.08)', borderRadius: 1, marginTop: 2 }}>
      <div style={{ width: `${value}%`, height: '100%', background: color, borderRadius: 1, transition: 'width 0.5s' }} />
    </div>
  )
}

function PlayerSlot({ player, side, onDragStart, onDrop, onClick, isOver }) {
  const { playerRatings, playerStamina, playerPositions } = useMatchStore()
  const rating  = playerRatings[player._id]  ?? 6.0
  const stamina = playerStamina[player._id]  ?? 100
  const curPos  = playerPositions[player._id] ?? player.position
  const outOfPosition = curPos !== player.position

  const ratingColor = rating >= 7.5 ? '#00e676' : rating >= 6.5 ? '#ffee00' : rating >= 5.5 ? '#ffaa00' : '#ff4444'
  const dotColor    = side === 'home' ? '#4fc3f7' : '#f48fb1'

  return (
    <div
      draggable
      onDragStart={(e) => onDragStart(e, player)}
      onDragOver={(e) => { e.preventDefault() }}
      onDrop={(e) => onDrop(e, player)}
      onClick={() => onClick(player)}
      style={{
        display:        'flex',
        flexDirection:  'column',
        alignItems:     'center',
        padding:        '4px 6px',
        borderRadius:   4,
        background:     isOver ? 'rgba(255,255,255,0.08)' : 'transparent',
        cursor:         'grab',
        minWidth:       60,
        transition:     'background 0.15s',
      }}
    >
      {/* Dot */}
      <div style={{
        width:        10, height: 10,
        borderRadius: '50%',
        background:   stamina < 20 ? '#ff4444' : stamina < 40 ? '#ffaa00' : dotColor,
        marginBottom: 2,
        boxShadow:    `0 0 6px ${dotColor}55`,
      }} />

      {/* Nome */}
      <div style={{
        fontSize:    9,
        color:       'var(--text-primary)',
        whiteSpace:  'nowrap',
        overflow:    'hidden',
        textOverflow:'ellipsis',
        maxWidth:    64,
        textAlign:   'center',
      }}>
        {outOfPosition && <span style={{ color: '#ffaa00' }}>⚠ </span>}
        {player.name.split(' ').pop()}
      </div>

      {/* Rating */}
      <div style={{ fontSize: 9, color: ratingColor, fontWeight: 700, fontFamily: 'var(--font-display)' }}>
        {rating.toFixed(1)}
      </div>

      {/* Stamina bar */}
      <StaminaBar value={stamina} />
    </div>
  )
}

function PlayerCard({ player, onClose }) {
  const { playerRatings, playerStamina } = useMatchStore()
  const rating  = playerRatings[player._id] ?? 6.0
  const stamina = playerStamina[player._id] ?? 100
  const keyAttr = KEY_ATTR[player.position] || 'passing'
  const attrs   = player.attributes || {}

  const mainAttrs = {
    GK:  ['reflexes','handling','composure'],
    CB:  ['defending','tackling','pace'],
    LB:  ['defending','tackling','pace'],
    RB:  ['defending','tackling','pace'],
    CDM: ['tackling','passing','stamina'],
    CM:  ['passing','tackling','stamina'],
    CAM: ['dribbling','passing','pace'],
    LW:  ['dribbling','passing','pace'],
    RW:  ['dribbling','passing','pace'],
    ST:  ['shooting','positioning','composure'],
  }

  const show = mainAttrs[player.position] || ['passing','shooting','defending']

  return (
    <div onClick={onClose} style={{
      position:   'fixed', inset: 0, zIndex: 2000,
      display:    'flex', alignItems: 'center', justifyContent: 'center',
      background: 'rgba(0,0,0,0.4)',
    }}>
      <div onClick={e => e.stopPropagation()} style={{
        background:   'var(--bg-card)',
        border:       '1px solid var(--border)',
        borderRadius: 8,
        padding:      '16px 20px',
        minWidth:     200,
      }}>
        <div style={{ fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 700, marginBottom: 4 }}>
          {player.name}
        </div>
        <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginBottom: 12 }}>
          {player.position} · {player.tactical_role || '—'} · {player.age} anos
        </div>
        <div style={{ fontSize: 12, color: '#ffee00', marginBottom: 8 }}>
          Rating: {rating.toFixed(1)} &nbsp;|&nbsp; Stamina: {Math.round(stamina)}%
        </div>
        {show.map(attr => (
          <div key={attr} style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
            <span style={{ fontSize: 11, color: 'var(--text-secondary)', textTransform: 'capitalize' }}>{attr}</span>
            <span style={{ fontSize: 11, fontWeight: 700, color: 'var(--text-primary)' }}>
              {attrs[attr] ?? '—'}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

export default function FormationPanel({ team, players, side, formation: initialFormation }) {
  const { makeSubstitution, substitutionsLeft } = useMatchStore()
  const [formation, setFormation]   = useState(initialFormation || '4-3-3')
  const [dragPlayer, setDragPlayer] = useState(null)
  const [selected, setSelected]     = useState(null)

  const starters = players?.starters || []
  const bench    = players?.bench    || []
  const subs     = substitutionsLeft[side]
  const color    = side === 'home' ? '#4fc3f7' : '#f48fb1'

  // Organiza titulares por zona conforme formação
  function getRow(zone) {
    const positions = ZONE_POSITIONS[zone] || []
    return starters.filter(p => positions.includes(p.position))
  }

  function handleDragStart(e, player) {
    setDragPlayer(player)
  }

  function handleDropOnStarter(e, target) {
    e.preventDefault()
    if (!dragPlayer || dragPlayer._id === target._id) return

    // Reserva dropado em titular = substituição
    const isFromBench = bench.find(p => p._id === dragPlayer._id)
    if (isFromBench) {
      if (subs > 0) makeSubstitution(side, target._id, dragPlayer._id)
    }
    setDragPlayer(null)
  }

  function handleDropOnBench(e, target) {
    e.preventDefault()
    if (!dragPlayer) return
    const isStarter = starters.find(p => p._id === dragPlayer._id)
    if (isStarter && subs > 0) {
      makeSubstitution(side, dragPlayer._id, target._id)
    }
    setDragPlayer(null)
  }

  return (
    <div style={{ width: 280, flexShrink: 0 }}>
      {selected && <PlayerCard player={selected} onClose={() => setSelected(null)} />}

      <div style={{
        background:   'var(--bg-card)',
        border:       '1px solid var(--border)',
        borderRadius: 8,
        padding:      12,
        marginBottom: 8,
      }}>
        {/* Header */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
          <div style={{ width: 8, height: 8, borderRadius: '50%', background: color }} />
          <span style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700,
            textTransform: 'uppercase', letterSpacing: '0.06em' }}>
            {team?.name}
          </span>
        </div>

        {/* Dropdown formação */}
        <select
          value={formation}
          onChange={e => setFormation(e.target.value)}
          style={{
            width: '100%', marginBottom: 12,
            background: 'var(--bg-secondary)', color: 'var(--text-primary)',
            border: '1px solid var(--border)', borderRadius: 4,
            padding: '4px 8px', fontSize: 12,
            fontFamily: 'var(--font-display)', cursor: 'pointer',
          }}
        >
          {Object.keys(FORMATIONS).map(f => <option key={f} value={f}>{f}</option>)}
        </select>

        {/* Campo de formação */}
        <div style={{
          background:   'rgba(26,58,26,0.6)',
          borderRadius: 6,
          padding:      '10px 4px',
          minHeight:    320,
          display:      'flex',
          flexDirection:'column',
          justifyContent:'space-between',
          gap:          4,
        }}>
          {ROWS.map(zone => {
            const row = getRow(zone)
            if (row.length === 0) return null
            return (
              <div key={zone} style={{ display: 'flex', justifyContent: 'space-around', alignItems: 'center' }}>
                {row.map(p => (
                  <PlayerSlot
                    key={p._id}
                    player={p}
                    side={side}
                    onDragStart={handleDragStart}
                    onDrop={handleDropOnStarter}
                    onClick={setSelected}
                    isOver={false}
                  />
                ))}
              </div>
            )
          })}
        </div>
      </div>

      {/* Reservas */}
      <div style={{
        background:   'var(--bg-card)',
        border:       '1px solid var(--border)',
        borderRadius: 8,
        padding:      12,
      }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
          <span style={{ fontSize: 10, letterSpacing: '0.1em', color: 'var(--text-muted)', textTransform: 'uppercase' }}>
            Reservas
          </span>
          <span style={{ fontSize: 10, color: subs > 0 ? '#00e676' : '#ff4444', fontFamily: 'var(--font-display)' }}>
            {subs} subs
          </span>
        </div>
        {bench.map(p => {
          const attr = KEY_ATTR[p.position] || 'passing'
          const val  = p.attributes?.[attr] ?? '—'
          return (
            <div
              key={p._id}
              draggable
              onDragStart={e => handleDragStart(e, p)}
              onDrop={e => handleDropOnBench(e, p)}
              onDragOver={e => e.preventDefault()}
              onClick={() => setSelected(p)}
              style={{
                display:       'flex',
                alignItems:    'center',
                gap:           8,
                padding:       '5px 6px',
                borderRadius:  4,
                cursor:        'grab',
                marginBottom:  2,
              }}
            >
              <span style={{ fontSize: 9, color, fontFamily: 'var(--font-display)', minWidth: 28 }}>
                {p.position}
              </span>
              <span style={{ fontSize: 11, color: 'var(--text-primary)', flex: 1 }}>
                {p.name.split(' ').pop()}
              </span>
              <span style={{ fontSize: 10, color: 'var(--text-secondary)' }}>
                {attr.slice(0,3).toUpperCase()} {val}
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}
