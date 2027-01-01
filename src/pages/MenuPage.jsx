export default function MenuPage({ navigate }) {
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

      <button onClick={() => navigate('new-game')} style={{
        ...btnBase, padding: '20px 0',
        background: 'linear-gradient(90deg, #1e3a8a, #3b82f6)',
        color: '#ffffff', boxShadow: '0 4px 24px rgba(59,130,246,0.28)',
      }}>
        Novo Jogo
      </button>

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

      <button onClick={() => navigate('settings')} style={{
        ...btnBase, padding: '14px 0', fontSize: 12,
        background: 'transparent',
        border: '1px solid var(--border)',
        color: 'var(--text-secondary)',
      }}>
        Configuração
      </button>
    </div>
  )
}
