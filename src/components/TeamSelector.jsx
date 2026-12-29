import { useEffect, useState } from 'react'
import { teamsAPI } from '../services/api'

export default function TeamSelector({ label, selected, onSelect }) {
  const [teams, setTeams] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    teamsAPI.getAll()
      .then(r => setTeams(r.data))
      .catch(() => setError('Backend offline'))
      .finally(() => setLoading(false))
  }, [])

  return (
    <div style={{
      background: 'var(--bg-card)',
      border: '1px solid var(--border)',
      borderRadius: 'var(--radius-lg)',
      padding: '14px 16px'
    }}>
      <div style={{
        fontFamily: 'var(--font-display)',
        fontSize: 11,
        letterSpacing: '0.1em',
        color: 'var(--text-muted)',
        textTransform: 'uppercase',
        marginBottom: 10
      }}>
        {label}
      </div>

      {loading && (
        <div style={{ color: 'var(--text-muted)', fontSize: 12 }}>Carregando...</div>
      )}

      {error && (
        <div style={{ color: 'var(--danger)', fontSize: 12 }}>{error}</div>
      )}

      {!loading && !error && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {teams.map(team => (
            <button
              key={team._id}
              onClick={() => onSelect(team)}
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                padding: '8px 12px',
                background: selected?._id === team._id
                  ? 'var(--accent-glow)'
                  : 'transparent',
                border: selected?._id === team._id
                  ? '1px solid var(--border-accent)'
                  : '1px solid var(--border)',
                borderRadius: 'var(--radius)',
                color: selected?._id === team._id
                  ? 'var(--accent)'
                  : 'var(--text-primary)',
                fontFamily: 'var(--font-display)',
                fontSize: 15,
                fontWeight: 600,
                letterSpacing: '0.04em',
                textTransform: 'uppercase',
                cursor: 'pointer',
                transition: 'all 0.15s ease'
              }}
            >
              <span>{team.name}</span>
              <span style={{
                fontSize: 11,
                color: 'var(--text-muted)',
                fontWeight: 400
              }}>
                {team.coach?.preferred_formation || ''}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
