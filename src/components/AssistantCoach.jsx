import { useEffect } from 'react'
import { useMatchStore } from '../store'

const TYPE_STYLE = {
  urgent:  { bg: 'rgba(255,40,40,0.12)',  border: '#ff4444', icon: '🚨' },
  warning: { bg: 'rgba(255,160,0,0.12)',  border: '#ffaa00', icon: '⚠️' },
  info:    { bg: 'rgba(0,180,255,0.10)',  border: '#00b4ff', icon: '💡' },
}

function AlertCard({ alert, onDismiss }) {
  const style = TYPE_STYLE[alert.urgency] || TYPE_STYLE.info

  useEffect(() => {
    const t = setTimeout(() => onDismiss(alert.id), 8000)
    return () => clearTimeout(t)
  }, [alert.id])

  return (
    <div onClick={() => onDismiss(alert.id)} style={{
      background:   style.bg,
      border:       `1px solid ${style.border}`,
      borderRadius: 6,
      padding:      '10px 14px',
      marginBottom: 8,
      cursor:       'pointer',
      maxWidth:     260,
      pointerEvents: 'auto',
      animation:    'fadeInUp 0.2s ease',
      boxShadow:    '0 10px 28px rgba(0,0,0,0.28)',
      backdropFilter: 'blur(8px)',
      WebkitBackdropFilter: 'blur(8px)',
    }}>
      <div style={{
        fontFamily: 'var(--font-display)',
        fontSize:   11,
        letterSpacing: '0.08em',
        color:      style.border,
        textTransform: 'uppercase',
        marginBottom: 4,
      }}>
        {style.icon} Auxiliar Técnico
      </div>
      <div style={{ fontSize: 12, color: 'var(--text-primary)', lineHeight: 1.35 }}>
        {alert.message}
      </div>
      {alert.suggestion && (
        <div style={{ fontSize: 11, color: 'var(--text-secondary)', marginTop: 4 }}>
          → {alert.suggestion}
        </div>
      )}
    </div>
  )
}

export default function AssistantCoach() {
  const { assistantAlerts, dismissAlert } = useMatchStore()
  if (assistantAlerts.length === 0) return null
  const visibleAlerts = assistantAlerts.slice(-3)

  return (
    <div style={{
      position:   'fixed',
      top:        86,
      right:      24,
      zIndex:     1000,
      display:    'flex',
      flexDirection: 'column',
      gap:        8,
      maxWidth:   260,
      pointerEvents: 'none',
    }}>
      {visibleAlerts.map(alert => (
        <AlertCard key={alert.id} alert={alert} onDismiss={dismissAlert} />
      ))}
    </div>
  )
}
