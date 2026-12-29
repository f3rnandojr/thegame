import { useState } from 'react'
import { teamsAPI, saveAPI } from '../services/api'

export default function ManagePage({ navigate }) {
  const [teams, setTeams] = useState([])
  const [showTeams, setShowTeams] = useState(false)
  const [loading, setLoading] = useState(false)
  const [worldId, setWorldId] = useState('legacy')

  const btnBase = {
    cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 800,
    textTransform: 'uppercase', letterSpacing: '0.1em', border: 'none',
  }

  async function handleEditTeam() {
    if (showTeams) { setShowTeams(false); return }
    setLoading(true)
    try {
      const saves = await saveAPI.list()
      const mostRecentWorldId = saves.data?.[0]?.world_id || 'legacy'
      setWorldId(mostRecentWorldId)
      const r = await teamsAPI.getAll(mostRecentWorldId)
      setTeams(r.data)
      setShowTeams(true)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={{ height: '100vh', display: 'flex', flexDirection: 'column', background: 'var(--bg-primary)', overflow: 'hidden' }}>

      <div style={{
        height: 44, minHeight: 44, flexShrink: 0,
        borderBottom: '1px solid rgba(255,255,255,0.07)',
        display: 'flex', alignItems: 'center', gap: 12, padding: '0 16px',
        background: 'var(--bg-secondary)',
      }}>
        <button onClick={() => navigate('menu')} style={{
          ...btnBase, fontSize: 11, padding: '5px 12px',
          border: '1px solid var(--border)', borderRadius: 4,
          color: 'var(--text-secondary)', background: 'var(--bg-card)', fontWeight: 700,
        }}>
          ← Voltar
        </button>
        <span style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: 'var(--text-muted)', letterSpacing: '0.12em', textTransform: 'uppercase' }}>
          FM Engine › Gerenciar
        </span>
      </div>

      <div style={{
        flex: 1, display: 'flex', flexDirection: 'column',
        alignItems: 'center', justifyContent: 'center',
        gap: 14, padding: 32, overflowY: 'auto',
      }}>
        <div style={{
          fontFamily: 'var(--font-display)', fontSize: 18, fontWeight: 900,
          color: 'var(--text-primary)', letterSpacing: '0.08em',
          textTransform: 'uppercase', marginBottom: 8,
        }}>
          Gerenciamento
        </div>

        <button onClick={() => navigate('create-team')} style={{
          ...btnBase, width: 300, padding: '18px 0', fontSize: 14,
          background: 'linear-gradient(90deg, #00c853, #00e676)',
          color: '#001a0d', borderRadius: 8, boxShadow: '0 4px 20px rgba(0,230,118,0.2)',
        }}>
          Criar Time
        </button>

        <button onClick={handleEditTeam} style={{
          ...btnBase, width: 300, padding: '18px 0', fontSize: 14,
          background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.1)',
          color: loading ? 'var(--text-muted)' : 'var(--text-primary)', borderRadius: 8,
        }}>
          {loading ? 'Carregando...' : 'Editar Time'}
        </button>

        <button disabled style={{
          ...btnBase, width: 300, padding: '18px 0', fontSize: 14,
          background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.06)',
          color: 'var(--text-muted)', borderRadius: 8, cursor: 'not-allowed', opacity: 0.45,
        }}>
          Mercado <span style={{ fontSize: 10, marginLeft: 6 }}>(em breve)</span>
        </button>

        {showTeams && (
          <div style={{ width: 300, display: 'flex', flexDirection: 'column', gap: 6, marginTop: 4 }}>
            <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 2 }}>
              Times cadastrados ({teams.length})
            </div>
            {teams.length === 0 && (
              <div style={{ color: 'var(--text-muted)', fontSize: 12 }}>Nenhum time encontrado.</div>
            )}
            {teams.map(t => (
              <div key={t._id} onClick={() => navigate('edit-team', { teamId: t._id, worldId })} style={{
                background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)',
                borderRadius: 8, padding: '10px 14px',
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
                cursor: 'pointer', transition: 'border-color 0.15s, background 0.15s',
              }}
              onMouseEnter={e => {
                e.currentTarget.style.borderColor = 'rgba(0,230,118,0.3)'
                e.currentTarget.style.background = 'rgba(0,230,118,0.04)'
              }}
              onMouseLeave={e => {
                e.currentTarget.style.borderColor = 'rgba(255,255,255,0.08)'
                e.currentTarget.style.background = 'var(--bg-card)'
              }}>
                <span style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700, color: 'var(--text-primary)' }}>
                  {t.name}
                </span>
                <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>
                  {t.coach?.name ?? '—'} →
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
