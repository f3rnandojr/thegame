import { useEffect, useMemo, useState } from 'react'
import { scoutAPI } from '../services/api'
import FlagBadge from './FlagBadge'

const POSITIONS = [
  { value: '', label: 'Todas' },
  { value: 'GK', label: 'Goleiro' },
  { value: 'CB', label: 'Zagueiro' },
  { value: 'LB', label: 'Lateral Esq.' },
  { value: 'RB', label: 'Lateral Dir.' },
  { value: 'CDM', label: 'Volante' },
  { value: 'CM', label: 'Meia Central' },
  { value: 'CAM', label: 'Meia Ofensivo' },
  { value: 'LW', label: 'Ponta Esq.' },
  { value: 'RW', label: 'Ponta Dir.' },
  { value: 'ST', label: 'Centroavante' },
]

const AVAILABILITY_OPTIONS = [
  { value: '', label: 'Qualquer' },
  { value: 'venda', label: 'À venda' },
  { value: 'emprestimo', label: 'Empréstimo' },
  { value: 'livre', label: 'Livre' },
]

const COLUMNS = [
  { key: 'name', label: 'Nome' },
  { key: 'position', label: 'Pos.' },
  { key: 'age', label: 'Idade' },
  { key: 'overall', label: 'Overall' },
  { key: 'potential', label: 'Potencial' },
  { key: 'minutes_played', label: 'Minutos' },
  { key: 'goals', label: 'Gols' },
  { key: 'assists', label: 'Assist.' },
  { key: 'rating_average', label: 'Nota' },
  { key: 'tackles_completed', label: 'Desarmes' },
  { key: 'pass_accuracy', label: '% Passe' },
  { key: 'market_value', label: 'Valor' },
  { key: 'team_name', label: 'Clube' },
]

const btnBase = {
  cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 800,
  textTransform: 'uppercase', letterSpacing: '0.08em', borderRadius: 6,
  border: '1px solid rgba(255,255,255,0.1)',
}

const labelStyle = {
  fontSize: 11, color: 'var(--text-muted)', fontFamily: 'var(--font-display)',
  textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 6, display: 'block',
}

const inputStyle = {
  background: 'var(--bg-secondary)', border: '1px solid rgba(255,255,255,0.12)',
  borderRadius: 6, padding: '8px 10px', color: 'var(--text-primary)',
  fontFamily: 'var(--font-display)', fontSize: 13, width: '100%', boxSizing: 'border-box',
}

const selectStyle = { ...inputStyle, cursor: 'pointer' }

function formatCurrency(value) {
  if (!value) return '€0'
  return '€' + new Intl.NumberFormat('pt-BR').format(Math.round(value))
}

const EMPTY_FILTERS = {
  position: '', age_min: '', age_max: '', country: '', division: '',
  overall_min: '', overall_max: '', potential_min: '', potential_max: '',
  value_min: '', value_max: '', wage_min: '', wage_max: '',
  contract_months_max: '', availability: '', min_minutes: '', per90: false,
}

export default function ScoutTab({ userTeamId, worldId }) {
  const [filters, setFilters] = useState(EMPTY_FILTERS)
  const [sort, setSort] = useState({ key: 'overall', dir: -1 })
  const [page, setPage] = useState(1)
  const [results, setResults] = useState([])
  const [total, setTotal] = useState(0)
  const [queryTime, setQueryTime] = useState(null)
  const [loading, setLoading] = useState(false)
  const [watchlistIds, setWatchlistIds] = useState(new Set())
  const [builtinPresets, setBuiltinPresets] = useState([])
  const [customPresets, setCustomPresets] = useState([])
  const [showSavePreset, setShowSavePreset] = useState(false)
  const [presetName, setPresetName] = useState('')
  const [onlyWatchlist, setOnlyWatchlist] = useState(false)

  function setFilter(key, value) {
    setFilters(f => ({ ...f, [key]: value }))
    setPage(1)
  }

  async function loadPresets() {
    try {
      const res = await scoutAPI.presets({ world_id: worldId || 'legacy' })
      setBuiltinPresets(res.data?.builtin || [])
      setCustomPresets(res.data?.custom || [])
    } catch (err) {
      console.error('Erro ao carregar perfis do olheiro:', err)
    }
  }

  async function loadWatchlist() {
    try {
      const res = await scoutAPI.watchlist({ world_id: worldId || 'legacy' })
      setWatchlistIds(new Set(res.data?.player_ids || []))
    } catch (err) {
      console.error('Erro ao carregar lista de observacao:', err)
    }
  }

  useEffect(() => { loadPresets(); loadWatchlist() }, [worldId])

  async function runSearch() {
    setLoading(true)
    try {
      const params = { world_id: worldId || 'legacy', exclude_team_id: userTeamId || undefined, page, page_size: 50, sort_by: sort.key, sort_dir: sort.dir }
      Object.entries(filters).forEach(([k, v]) => {
        if (v === '' || v === null || v === undefined) return
        params[k] = v
      })
      const res = await scoutAPI.search(params)
      let list = res.data?.results || []
      if (onlyWatchlist) list = list.filter(p => watchlistIds.has(p.id))
      setResults(list)
      setTotal(res.data?.total || 0)
      setQueryTime(res.data?.query_time_ms ?? null)
    } catch (err) {
      console.error('Erro na busca do olheiro:', err)
      setResults([])
      setTotal(0)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { runSearch() }, [filters, sort, page, worldId, onlyWatchlist])

  function toggleSort(key) {
    setSort(s => (s.key === key ? { key, dir: -s.dir } : { key, dir: -1 }))
  }

  async function toggleWatch(player) {
    const watching = !watchlistIds.has(player.id)
    setWatchlistIds(prev => {
      const next = new Set(prev)
      if (watching) next.add(player.id); else next.delete(player.id)
      return next
    })
    try {
      await scoutAPI.toggleWatchlist(player.id, watching, worldId || 'legacy')
    } catch (err) {
      console.error('Erro ao atualizar lista de observacao:', err)
    }
  }

  function applyPreset(presetFilters) {
    setFilters({ ...EMPTY_FILTERS, ...presetFilters })
    if (presetFilters.sort_by) setSort({ key: presetFilters.sort_by, dir: presetFilters.sort_dir ?? -1 })
    setPage(1)
  }

  async function saveCurrentAsPreset() {
    if (!presetName.trim()) return
    try {
      const cleaned = { ...filters, sort_by: sort.key, sort_dir: sort.dir }
      await scoutAPI.savePreset({ world_id: worldId || 'legacy', name: presetName.trim(), filters: cleaned })
      setPresetName('')
      setShowSavePreset(false)
      await loadPresets()
    } catch (err) {
      console.error('Erro ao salvar perfil:', err)
    }
  }

  async function removePreset(presetId) {
    try {
      await scoutAPI.deletePreset(presetId, worldId || 'legacy')
      await loadPresets()
    } catch (err) {
      console.error('Erro ao remover perfil:', err)
    }
  }

  const isGK = filters.position === 'GK'
  const totalPages = Math.max(1, Math.ceil(total / 50))

  const statCols = useMemo(() => {
    if (!isGK) return COLUMNS
    return COLUMNS.map(c => {
      if (c.key === 'goals') return { key: 'save_percentage', label: '% Defesa' }
      if (c.key === 'assists') return { key: 'clean_sheets', label: 'Sem sofrer' }
      return c
    })
  }, [isGK])

  return (
    <div>
      {/* Perfis prontos */}
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 14, alignItems: 'center' }}>
        {builtinPresets.map(p => (
          <button key={p.key} onClick={() => applyPreset(p.filters)} style={{ ...btnBase, padding: '7px 12px', fontSize: 11, background: 'var(--bg-card)', color: 'var(--text-primary)' }}>
            {p.name}
          </button>
        ))}
        {customPresets.map(p => (
          <span key={p.id} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
            <button onClick={() => applyPreset(p.filters)} style={{ ...btnBase, padding: '7px 12px', fontSize: 11, background: 'rgba(59,130,246,0.15)', color: '#3b82f6' }}>
              {p.name}
            </button>
            <button onClick={() => removePreset(p.id)} title="Remover perfil" style={{ ...btnBase, padding: '4px 7px', fontSize: 10, background: 'transparent', color: 'var(--text-muted)' }}>×</button>
          </span>
        ))}
        {!showSavePreset ? (
          <button onClick={() => setShowSavePreset(true)} style={{ ...btnBase, padding: '7px 12px', fontSize: 11, background: 'transparent', color: 'var(--text-muted)' }}>
            + Salvar perfil atual
          </button>
        ) : (
          <span style={{ display: 'inline-flex', gap: 6 }}>
            <input value={presetName} onChange={e => setPresetName(e.target.value)} placeholder="Nome do perfil" style={{ ...inputStyle, width: 160 }} />
            <button onClick={saveCurrentAsPreset} style={{ ...btnBase, padding: '7px 12px', fontSize: 11, background: '#3b82f6', color: '#fff', border: 'none' }}>Salvar</button>
            <button onClick={() => setShowSavePreset(false)} style={{ ...btnBase, padding: '7px 12px', fontSize: 11, background: 'transparent', color: 'var(--text-muted)' }}>Cancelar</button>
          </span>
        )}
      </div>

      {/* Filtros */}
      <div style={{ background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, padding: 16, marginBottom: 16 }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: 10, marginBottom: 12 }}>
          <div>
            <label style={labelStyle}>Posição</label>
            <select value={filters.position} onChange={e => setFilter('position', e.target.value)} style={selectStyle}>
              {POSITIONS.map(p => <option key={p.value} value={p.value}>{p.label}</option>)}
            </select>
          </div>
          <div>
            <label style={labelStyle}>Idade mín.</label>
            <input type="number" value={filters.age_min} onChange={e => setFilter('age_min', e.target.value)} style={inputStyle} />
          </div>
          <div>
            <label style={labelStyle}>Idade máx.</label>
            <input type="number" value={filters.age_max} onChange={e => setFilter('age_max', e.target.value)} style={inputStyle} />
          </div>
          <div>
            <label style={labelStyle}>País</label>
            <input type="text" value={filters.country} onChange={e => setFilter('country', e.target.value)} style={inputStyle} placeholder="Ex: Alemanha" />
          </div>
          <div>
            <label style={labelStyle}>Divisão</label>
            <input type="number" value={filters.division} onChange={e => setFilter('division', e.target.value)} style={inputStyle} placeholder="1" />
          </div>
          <div>
            <label style={labelStyle}>Disponível</label>
            <select value={filters.availability} onChange={e => setFilter('availability', e.target.value)} style={selectStyle}>
              {AVAILABILITY_OPTIONS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </div>
          <div>
            <label style={labelStyle}>Overall mín.</label>
            <input type="number" value={filters.overall_min} onChange={e => setFilter('overall_min', e.target.value)} style={inputStyle} />
          </div>
          <div>
            <label style={labelStyle}>Overall máx.</label>
            <input type="number" value={filters.overall_max} onChange={e => setFilter('overall_max', e.target.value)} style={inputStyle} />
          </div>
          <div>
            <label style={labelStyle}>Potencial mín.</label>
            <input type="number" value={filters.potential_min} onChange={e => setFilter('potential_min', e.target.value)} style={inputStyle} />
          </div>
          <div>
            <label style={labelStyle}>Potencial máx.</label>
            <input type="number" value={filters.potential_max} onChange={e => setFilter('potential_max', e.target.value)} style={inputStyle} />
          </div>
          <div>
            <label style={labelStyle}>Valor mín. (€)</label>
            <input type="number" value={filters.value_min} onChange={e => setFilter('value_min', e.target.value)} style={inputStyle} />
          </div>
          <div>
            <label style={labelStyle}>Valor máx. (€)</label>
            <input type="number" value={filters.value_max} onChange={e => setFilter('value_max', e.target.value)} style={inputStyle} />
          </div>
          <div>
            <label style={labelStyle}>Salário mín.</label>
            <input type="number" value={filters.wage_min} onChange={e => setFilter('wage_min', e.target.value)} style={inputStyle} />
          </div>
          <div>
            <label style={labelStyle}>Salário máx.</label>
            <input type="number" value={filters.wage_max} onChange={e => setFilter('wage_max', e.target.value)} style={inputStyle} />
          </div>
          <div>
            <label style={labelStyle}>Contrato acaba em (meses)</label>
            <input type="number" value={filters.contract_months_max} onChange={e => setFilter('contract_months_max', e.target.value)} style={inputStyle} />
          </div>
          <div>
            <label style={labelStyle}>Minutos mín. (temporada)</label>
            <input type="number" value={filters.min_minutes} onChange={e => setFilter('min_minutes', e.target.value)} style={inputStyle} />
          </div>
        </div>
        <div style={{ display: 'flex', gap: 16, alignItems: 'center', flexWrap: 'wrap' }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: 'var(--text-secondary)', cursor: 'pointer' }}>
            <input type="checkbox" checked={filters.per90} onChange={e => setFilter('per90', e.target.checked)} />
            Estatísticas por 90 min (em vez de total)
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: 'var(--text-secondary)', cursor: 'pointer' }}>
            <input type="checkbox" checked={onlyWatchlist} onChange={e => setOnlyWatchlist(e.target.checked)} />
            Só lista de observação
          </label>
          <button onClick={() => { setFilters(EMPTY_FILTERS); setPage(1) }} style={{ ...btnBase, padding: '7px 14px', fontSize: 11, background: 'transparent', color: 'var(--text-muted)' }}>
            Limpar filtros
          </button>
        </div>
      </div>

      {/* Resultados */}
      <div style={{ background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, overflow: 'hidden' }}>
        <div style={{ padding: '14px 16px', borderBottom: '1px solid rgba(255,255,255,0.06)', fontFamily: 'var(--font-display)', fontSize: 11, color: 'var(--text-muted)', letterSpacing: '0.1em', display: 'flex', justifyContent: 'space-between' }}>
          <span>RESULTADOS ({total} jogadores)</span>
          <span>{loading ? 'buscando...' : queryTime != null ? `busca: ${queryTime} ms` : ''}</span>
        </div>

        {!loading && results.length === 0 && (
          <div style={{ padding: 40, textAlign: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
            Nenhum jogador encontrado com esses filtros
          </div>
        )}

        {results.length > 0 && (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
              <thead>
                <tr style={{ background: '#16161a' }}>
                  <th style={{ padding: '8px 10px' }}></th>
                  {statCols.map(col => (
                    <th
                      key={col.key}
                      onClick={() => toggleSort(col.key)}
                      style={{ padding: '8px 10px', textAlign: 'left', cursor: 'pointer', userSelect: 'none', color: '#9aa0a6', fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em', whiteSpace: 'nowrap' }}
                    >
                      {col.label}{sort.key === col.key ? (sort.dir === 1 ? ' ▲' : ' ▼') : ''}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {results.map((p, idx) => (
                  <tr key={p.id} style={{ background: idx % 2 === 0 ? '#101014' : '#0b0b0f', borderBottom: '1px solid rgba(255,255,255,0.04)' }}>
                    <td style={{ padding: '7px 10px' }}>
                      <button onClick={() => toggleWatch(p)} title="Lista de observação" style={{ background: 'transparent', border: 'none', cursor: 'pointer', fontSize: 15, color: watchlistIds.has(p.id) ? '#ffd740' : 'rgba(255,255,255,0.25)' }}>
                        ★
                      </button>
                    </td>
                    <td style={{ padding: '7px 10px', fontWeight: 600, whiteSpace: 'nowrap' }}>
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                        <FlagBadge code={p.nationality_code} nationality={p.nationality} />
                        {p.name}
                        {p.listed_for_transfer && <span title="À venda" style={{ fontSize: 9, color: '#ef9a9a', border: '1px solid rgba(239,154,154,0.35)', borderRadius: 999, padding: '1px 5px' }}>VENDA</span>}
                        {p.listed_for_loan && <span title="Empréstimo" style={{ fontSize: 9, color: '#ffd740', border: '1px solid rgba(255,215,64,0.35)', borderRadius: 999, padding: '1px 5px' }}>EMP</span>}
                      </span>
                    </td>
                    <td style={{ padding: '7px 10px', color: '#9aa0a6' }}>{p.position}</td>
                    <td style={{ padding: '7px 10px', color: '#9aa0a6' }}>{p.age ?? '-'}</td>
                    <td style={{ padding: '7px 10px' }}>{p.overall ?? '-'}</td>
                    <td style={{ padding: '7px 10px' }}>{p.potential ?? '-'}</td>
                    <td style={{ padding: '7px 10px' }}>{p.minutes_played ?? 0}</td>
                    {isGK ? (
                      <>
                        <td style={{ padding: '7px 10px' }}>{Number(p.save_percentage || 0).toFixed(0)}%</td>
                        <td style={{ padding: '7px 10px' }}>{p.clean_sheets ?? 0}</td>
                      </>
                    ) : (
                      <>
                        <td style={{ padding: '7px 10px' }}>{Number(p.goals || 0).toFixed(filters.per90 ? 2 : 0)}</td>
                        <td style={{ padding: '7px 10px' }}>{Number(p.assists || 0).toFixed(filters.per90 ? 2 : 0)}</td>
                      </>
                    )}
                    <td style={{ padding: '7px 10px' }}>{Number(p.rating_average || 0).toFixed(1)}</td>
                    <td style={{ padding: '7px 10px' }}>{Number(p.tackles_completed || 0).toFixed(filters.per90 ? 2 : 0)}</td>
                    <td style={{ padding: '7px 10px' }}>{Number(p.pass_accuracy || 0).toFixed(0)}%</td>
                    <td style={{ padding: '7px 10px', whiteSpace: 'nowrap' }}>{formatCurrency(p.market_value)}</td>
                    <td style={{ padding: '7px 10px', color: '#9aa0a6' }}>{p.team_name || 'Livre'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {totalPages > 1 && (
          <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 12, padding: 14 }}>
            <button disabled={page <= 1} onClick={() => setPage(p => Math.max(1, p - 1))} style={{ ...btnBase, padding: '6px 14px', fontSize: 12, background: 'transparent', color: 'var(--text-muted)', opacity: page <= 1 ? 0.4 : 1 }}>‹ Anterior</button>
            <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Página {page} de {totalPages}</span>
            <button disabled={page >= totalPages} onClick={() => setPage(p => Math.min(totalPages, p + 1))} style={{ ...btnBase, padding: '6px 14px', fontSize: 12, background: 'transparent', color: 'var(--text-muted)', opacity: page >= totalPages ? 0.4 : 1 }}>Próxima ›</button>
          </div>
        )}
      </div>
    </div>
  )
}
