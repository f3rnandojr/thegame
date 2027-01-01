export default function SettingsPage({ navigate }) {
  const btnBase = {
    cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 800,
    textTransform: 'uppercase', letterSpacing: '0.12em', border: 'none',
    width: 300, borderRadius: 8, fontSize: 15, padding: '20px 0',
  }

  return (
    <div style={{
      height: '100vh', display: 'flex', flexDirection: 'column',
      alignItems: 'center', justifyContent: 'center',
      background: 'var(--bg-primary)', gap: 14,
    }}>
      <div style={{ marginBottom: 20, textAlign: 'center' }}>
        <div style={{
          fontFamily: 'var(--font-display)', fontSize: 28, fontWeight: 900,
          color: 'var(--text-primary)', letterSpacing: '0.1em',
        }}>
          CONFIGURAÇÃO
        </div>
      </div>

      <button onClick={() => navigate('tactics-config')} style={{
        ...btnBase,
        background: 'var(--bg-card)',
        border: '1px solid rgba(255,255,255,0.1)',
        color: 'var(--text-primary)',
      }}>
        Tática
      </button>

      <button onClick={() => navigate('menu')} style={{
        ...btnBase, padding: '14px 0', marginTop: 8,
        background: 'transparent',
        border: '1px solid var(--border)',
        color: 'var(--text-secondary)',
      }}>
        ← Voltar
      </button>
    </div>
  )
}
