import { useRef, useState } from 'react'
import { gameAPI } from '../services/api'

export default function MenuPage({ navigate }) {
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')
  const startingRef = useRef(false)

  async function handleNewGame() {
    if (startingRef.current) return
    startingRef.current = true
    setStarting(true)
    setError('')
    try {
      const res = await gameAPI.newGame()
      navigate('league', { leagueId: res.data?.league_id, saveId: res.data?.save_id })
    } catch (err) {
      console.error(err)
      setError('Erro ao iniciar novo jogo.')
    } finally {
      startingRef.current = false
      setStarting(false)
    }
  }

  const btnBase = {
    cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 800,
    textTransform: 'uppercase', letterSpacing: '0.12em', border: 'none',
    width: 300, borderRadius: 8, fontSize: 15,
  }

  return (
    <div style={{
      height: '100vh', display: 'flex', flexDirection: 'column',
      alignItems: 'center', justifyContent: 'center',
      background: 'var(--bg-primary)', gap: 14,
    }}>
      <div style={{ marginBottom: 20, textAlign: 'center' }}>
        <div style={{
          fontFamily: 'var(--font-display)', fontSize: 36, fontWeight: 900,
          color: 'var(--text-primary)', letterSpacing: '0.1em',
        }}>
          FM ENGINE
        </div>
        <div style={{
          fontFamily: 'var(--font-display)', fontSize: 10, color: 'var(--text-muted)',
          letterSpacing: '0.25em', marginTop: 6, textTransform: 'uppercase',
        }}>
          Football Manager Simulator
        </div>
      </div>

      <button disabled={starting} onClick={handleNewGame} style={{
        ...btnBase, padding: '20px 0',
        background: 'linear-gradient(90deg, #00c853, #00e676)',
        color: '#001a0d', boxShadow: '0 4px 24px rgba(0,230,118,0.28)',
        opacity: starting ? 0.7 : 1,
      }}>
        {starting ? 'Iniciando...' : 'Novo Jogo'}
      </button>

      {error && (
        <div style={{ color: '#ef5350', fontSize: 12, fontFamily: 'var(--font-display)' }}>
          {error}
        </div>
      )}

      <button onClick={() => navigate('save')} style={{
        ...btnBase, padding: '20px 0',
        background: 'var(--bg-card)',
        border: '1px solid rgba(255,255,255,0.1)',
        color: 'var(--text-primary)',
      }}>
        Carregar Save
      </button>

      <button onClick={() => navigate('manage')} style={{
        ...btnBase, padding: '20px 0',
        background: 'var(--bg-card)',
        border: '1px solid rgba(255,255,255,0.1)',
        color: 'var(--text-primary)',
      }}>
        Gerenciar
      </button>

      <button onClick={() => navigate('lab')} style={{
        ...btnBase, padding: '18px 0',
        background: 'linear-gradient(135deg, rgba(34,211,127,0.12), rgba(78,168,222,0.12))',
        border: '1px solid var(--border-accent)',
        color: 'var(--accent)',
      }}>
        Laboratório
      </button>
    </div>
  )
}
