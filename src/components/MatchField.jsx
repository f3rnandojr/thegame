import { useEffect, useRef } from 'react'

const FIELD_W = 600
const FIELD_H = 360

function drawField(ctx) {
  ctx.fillStyle = '#1a3a1a'
  ctx.fillRect(0, 0, FIELD_W, FIELD_H)

  for (let i = 0; i < 10; i++) {
    ctx.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.015)' : 'transparent'
    ctx.fillRect(i * (FIELD_W / 10), 0, FIELD_W / 10, FIELD_H)
  }

  ctx.strokeStyle = 'rgba(255,255,255,0.35)'
  ctx.lineWidth = 1.5

  ctx.strokeRect(20, 20, FIELD_W - 40, FIELD_H - 40)

  ctx.beginPath()
  ctx.moveTo(FIELD_W / 2, 20)
  ctx.lineTo(FIELD_W / 2, FIELD_H - 20)
  ctx.stroke()

  ctx.beginPath()
  ctx.arc(FIELD_W / 2, FIELD_H / 2, 40, 0, Math.PI * 2)
  ctx.stroke()

  ctx.fillStyle = 'rgba(255,255,255,0.35)'
  ctx.beginPath()
  ctx.arc(FIELD_W / 2, FIELD_H / 2, 3, 0, Math.PI * 2)
  ctx.fill()

  ctx.strokeRect(20, FIELD_H / 2 - 66, 88, 132)
  ctx.strokeRect(20, FIELD_H / 2 - 30, 36, 60)
  ctx.strokeRect(FIELD_W - 108, FIELD_H / 2 - 66, 88, 132)
  ctx.strokeRect(FIELD_W - 56, FIELD_H / 2 - 30, 36, 60)

  ctx.strokeStyle = 'rgba(255,255,255,0.5)'
  ctx.lineWidth = 2
  ctx.strokeRect(8, FIELD_H / 2 - 24, 12, 48)
  ctx.strokeRect(FIELD_W - 20, FIELD_H / 2 - 24, 12, 48)
}

function drawTrail(ctx, trail) {
  if (!trail || trail.length < 2) return

  const isHome = trail[trail.length - 1].team === 'home'
  // home = accent green, away = red (per spec)
  const [r, g, b] = isHome ? [0, 230, 118] : [255, 100, 100]

  ctx.save()
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'
  ctx.setLineDash([])

  // Fixed 1.5px line with progressive opacity connecting touch points
  for (let i = 1; i < trail.length; i++) {
    const t = i / trail.length
    const alpha = 0.15 + t * 0.45

    const x1 = (trail[i - 1].x / 100) * FIELD_W
    const y1 = (trail[i - 1].y / 100) * FIELD_H
    const x2 = (trail[i].x / 100) * FIELD_W
    const y2 = (trail[i].y / 100) * FIELD_H

    ctx.strokeStyle = `rgba(${r},${g},${b},${alpha})`
    ctx.lineWidth = 1.5
    ctx.beginPath()
    ctx.moveTo(x1, y1)
    ctx.lineTo(x2, y2)
    ctx.stroke()
  }

  // Faded dots at previous touch points
  for (let i = 0; i < trail.length - 1; i++) {
    const t = i / trail.length
    const alpha = 0.08 + t * 0.22
    const x = (trail[i].x / 100) * FIELD_W
    const y = (trail[i].y / 100) * FIELD_H

    ctx.fillStyle = `rgba(${r},${g},${b},${alpha})`
    ctx.beginPath()
    ctx.arc(x, y, 2, 0, Math.PI * 2)
    ctx.fill()
  }

  ctx.restore()
}

function drawBall(ctx, x, y) {
  const px = (x / 100) * FIELD_W
  const py = (y / 100) * FIELD_H

  ctx.fillStyle = 'rgba(0,0,0,0.3)'
  ctx.beginPath()
  ctx.ellipse(px, py + 8, 8, 4, 0, 0, Math.PI * 2)
  ctx.fill()

  ctx.fillStyle = '#ffffff'
  ctx.beginPath()
  ctx.arc(px, py, 7, 0, Math.PI * 2)
  ctx.fill()

  ctx.strokeStyle = '#cccccc'
  ctx.lineWidth = 0.8
  ctx.beginPath()
  ctx.arc(px, py, 7, 0, Math.PI * 2)
  ctx.stroke()

  ctx.shadowColor = '#00e676'
  ctx.shadowBlur = 12
  ctx.fillStyle = 'rgba(0,230,118,0.25)'
  ctx.beginPath()
  ctx.arc(px, py, 7, 0, Math.PI * 2)
  ctx.fill()
  ctx.shadowBlur = 0
}

function drawZoneIndicator(ctx, zone, isHome) {
  const zones = {
    goalkeeper: isHome ? 8 : 92,
    defense: isHome ? 22 : 78,
    midfield: 50,
    attack: isHome ? 78 : 22,
    goal: isHome ? 95 : 5
  }
  const x = ((zones[zone] || 50) / 100) * FIELD_W
  ctx.strokeStyle = 'rgba(0,230,118,0.4)'
  ctx.lineWidth = 1
  ctx.setLineDash([4, 4])
  ctx.beginPath()
  ctx.moveTo(x, 20)
  ctx.lineTo(x, FIELD_H - 20)
  ctx.stroke()
  ctx.setLineDash([])
}

export default function MatchField({
  ballPos, currentEvent, possession,
  homeTeam, awayTeam,
  trail
}) {
  const canvasRef = useRef(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')

    ctx.clearRect(0, 0, FIELD_W, FIELD_H)
    drawField(ctx)

    if (trail?.length > 0) {
      drawTrail(ctx, trail)
    }

    if (currentEvent?.zone) {
      drawZoneIndicator(ctx, currentEvent.zone, possession === 'home')
    }

    if (ballPos) {
      drawBall(ctx, ballPos.x, ballPos.y)
    }
  }, [ballPos, currentEvent, possession, trail])

  // Clamp label so it stays inside field horizontally
  const labelX = ballPos ? Math.min(Math.max(ballPos.x, 6), 94) : 50
  const labelBelow = ballPos && ballPos.y < 18

  return (
    <div style={{ position: 'relative', width: '100%' }}>
      <canvas
        ref={canvasRef}
        width={FIELD_W}
        height={FIELD_H}
        style={{
          width: '100%',
          height: 'auto',
          display: 'block',
          borderRadius: '8px',
          border: '1px solid rgba(255,255,255,0.08)'
        }}
      />

      {/* Jogador em destaque — nome próximo à bola */}
      {currentEvent?.player_name && ballPos && (
        <div style={{
          position: 'absolute',
          left: `${labelX}%`,
          top: `${ballPos.y}%`,
          transform: labelBelow
            ? 'translate(-50%, 12px)'
            : 'translate(-50%, calc(-100% - 14px))',
          background: 'rgba(0,0,0,0.78)',
          color: 'rgba(255,255,255,0.95)',
          fontSize: 9,
          fontFamily: 'var(--font-display)',
          letterSpacing: '0.04em',
          padding: '2px 8px',
          borderRadius: 3,
          whiteSpace: 'nowrap',
          pointerEvents: 'none',
          zIndex: 6,
          border: '1px solid rgba(255,255,255,0.12)'
        }}>
          {currentEvent.player_name}
        </div>
      )}

      {/* Labels dos times */}
      <div style={{
        position: 'absolute', top: 8, left: 16,
        fontFamily: 'var(--font-display)', fontSize: 13,
        color: 'rgba(255,255,255,0.7)', letterSpacing: '0.05em',
        textTransform: 'uppercase', pointerEvents: 'none'
      }}>
        {homeTeam?.name || 'Casa'}
      </div>
      <div style={{
        position: 'absolute', top: 8, right: 16,
        fontFamily: 'var(--font-display)', fontSize: 13,
        color: 'rgba(255,255,255,0.7)', letterSpacing: '0.05em',
        textTransform: 'uppercase', pointerEvents: 'none'
      }}>
        {awayTeam?.name || 'Fora'}
      </div>
    </div>
  )
}
