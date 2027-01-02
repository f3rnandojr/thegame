import { useEffect, useState } from 'react'
import { playerImportAPI } from '../services/api'

const btnBase = {
  cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 800,
  textTransform: 'uppercase', letterSpacing: '0.08em', borderRadius: 6,
  border: '1px solid rgba(255,255,255,0.1)',
}

function Side({ p }) {
  return (
    <div style={{ flex: 1, padding: 10 }}>
      <div style={{ fontWeight: 700, fontSize: 13 }}>{p.name}</div>
      <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>{p.club_name}</div>
      <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>{p.age}a · {p.position} · {p.nationality}</div>
      <div style={{ fontSize: 12, marginTop: 4 }}>Overall: <b>{p.overall}</b></div>
    </div>
  )
}

export default function DuplicatePlayersPanel() {
  const [pairs, setPairs] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [confirming, setConfirming] = useState(null)

  async function load() {
    setLoading(true)
    setError('')
    try {
      const r = await playerImportAPI.duplicates()
      setPairs(r.data.pairs || [])
    } catch {
      setError('Erro ao carregar jogadores duplicados.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  async function handleNotDuplicate(pair) {
    await playerImportAPI.dismissDuplicate(pair.a.player_id, pair.b.player_id)
    setPairs(p => p.filter(x => x !== pair))
  }

  async function handleDelete(pair, side) {
    const target = side === 'a' ? pair.a : pair.b
    await playerImportAPI.deleteDuplicate(target.player_id)
    setConfirming(null)
    setPairs(p => p.filter(x => x !== pair))
  }

  return (
    <div style={{ width: 760, maxWidth: '100%', display: 'flex', flexDirection: 'column', gap: 12, marginTop: 4 }}>
      <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em' }}>
        Jogadores duplicados na base — nunca exclui sozinho, só por confirmação
      </div>

      {error && <div style={{ color: '#ef5350', fontSize: 12 }}>{error}</div>}
      {loading && <div style={{ color: 'var(--text-muted)', fontSize: 12 }}>Carregando...</div>}
      {!loading && pairs.length === 0 && <div style={{ color: 'var(--text-muted)', fontSize: 12 }}>Nenhum duplicado encontrado.</div>}

      {pairs.map((pair, i) => (
        <div key={i} style={{ background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, overflow: 'hidden' }}>
          <div style={{ display: 'flex' }}>
            <Side p={pair.a} />
            <div style={{ width: 1, background: 'rgba(255,255,255,0.08)' }} />
            <Side p={pair.b} />
          </div>
          <div style={{ padding: '8px 10px', fontSize: 10, color: 'var(--text-muted)', borderTop: '1px solid rgba(255,255,255,0.05)' }}>
            Similaridade de nome: {Math.round(pair.similarity * 100)}%
          </div>
          <div style={{ display: 'flex', gap: 8, padding: 10, borderTop: '1px solid rgba(255,255,255,0.05)' }}>
            {confirming === i ? (
              <>
                <span style={{ fontSize: 11, color: 'var(--text-muted)', alignSelf: 'center' }}>Excluir qual?</span>
                <button onClick={() => handleDelete(pair, 'a')} style={{ ...btnBase, fontSize: 10, padding: '6px 10px', background: 'rgba(239,83,80,0.15)', color: '#ef5350' }}>
                  {pair.a.name} ({pair.a.club_name})
                </button>
                <button onClick={() => handleDelete(pair, 'b')} style={{ ...btnBase, fontSize: 10, padding: '6px 10px', background: 'rgba(239,83,80,0.15)', color: '#ef5350' }}>
                  {pair.b.name} ({pair.b.club_name})
                </button>
                <button onClick={() => setConfirming(null)} style={{ ...btnBase, fontSize: 10, padding: '6px 10px', background: 'rgba(255,255,255,0.05)', color: 'var(--text-muted)' }}>
                  Cancelar
                </button>
              </>
            ) : (
              <>
                <button onClick={() => setConfirming(i)} style={{ ...btnBase, fontSize: 10, padding: '6px 10px', background: 'rgba(239,83,80,0.12)', color: '#ef5350' }}>
                  Excluir
                </button>
                <button onClick={() => handleNotDuplicate(pair)} style={{ ...btnBase, fontSize: 10, padding: '6px 10px', background: 'rgba(255,255,255,0.05)', color: 'var(--text-muted)' }}>
                  Não é duplicado
                </button>
              </>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}
