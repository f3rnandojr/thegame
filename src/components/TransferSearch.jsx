import { useEffect, useState } from 'react'
import { teamsAPI, transferAPI } from '../services/api'
import FlagBadge from './FlagBadge'
import { isWeeklyWageCountry, displayWage, wageToMonthly } from '../utils/wages'
import { moraleLevel } from '../utils/morale'
import ScoutTab from './ScoutTab'

const POSITIONS = [
  { value: '', label: 'Todas as posições' },
  { value: 'GK', label: 'Goleiro' },
  { value: 'CB', label: 'Zagueiro' },
  { value: 'LB', label: 'Lateral Esquerdo' },
  { value: 'RB', label: 'Lateral Direito' },
  { value: 'CDM', label: 'Volante' },
  { value: 'CM', label: 'Meia Central' },
  { value: 'CAM', label: 'Meia Ofensivo' },
  { value: 'LW', label: 'Ponta Esquerda' },
  { value: 'RW', label: 'Ponta Direita' },
  { value: 'ST', label: 'Centroavante' },
]

const STATUS_OPTIONS = [
  { value: '', label: 'Todos' },
  { value: 'contratado', label: 'Contratados' },
  { value: 'emprestado', label: 'Emprestados' },
  { value: 'disponivel_emprestimo', label: 'Disponíveis para empréstimo' },
  { value: 'a_venda', label: 'À venda' },
  { value: 'livre', label: 'Jogadores Livres' },
]

function formatContractEnd(dateStr) {
  if (!dateStr) return '-'
  return new Date(dateStr).toLocaleDateString('pt-BR', { month: 'short', year: 'numeric' })
}

function isBrazilCountry(country) {
  return ['brasil', 'brazil', 'br'].includes(String(country || '').trim().toLowerCase())
}

function formatMoney(value, isBrazil = false) {
  return new Intl.NumberFormat('pt-BR', {
    style: 'currency',
    currency: isBrazil ? 'BRL' : 'EUR',
    maximumFractionDigits: 0,
  }).format(Number(value || 0))
}

// Salario: clubes europeus pagam por semana, o resto por mes (definido pelo
// pais do clube, nao pela moeda exibida acima) -- ver src/utils/wages.js.
function formatSalary(monthlySalary, country, isBrazil = false) {
  return formatMoney(displayWage(monthlySalary, country), isBrazil)
}

function salaryPeriodLabel(country) {
  return isWeeklyWageCountry(country) ? 'semana' : 'mês'
}

function formatCurrency(value) {
  if (!value) return '€0'
  return '€' + new Intl.NumberFormat('pt-BR').format(value)
}

function statusLabel(status) {
  if (status === 'contratado') return 'CONT'
  if (status === 'emprestado') return 'EMP'
  if (status === 'livre') return 'LIVRE'
  return (status ?? '-').toUpperCase()
}

function statusColor(status) {
  if (status === 'livre') return '#ffd740'
  if (status === 'emprestado') return '#40c4ff'
  return 'var(--text-muted)'
}

function attrColor(v) {
  if (v >= 70) return '#00e676'
  if (v >= 60) return '#ffd740'
  return 'var(--text-primary)'
}

const ATTRS = [
  ['Pace', 'pace'],
  ['Shooting', 'shooting'],
  ['Physical', 'physical'],
  ['Aerial', 'aerial'],
  ['Composure', 'composure'],
  ['Positioning', 'positioning'],
  ['Dribbling', 'dribbling'],
  ['Passing', 'passing'],
  ['Defending', 'defending'],
  ['Tackling', 'tackling'],
]

const btnBase = {
  cursor: 'pointer',
  fontFamily: 'var(--font-display)',
  fontWeight: 800,
  textTransform: 'uppercase',
  letterSpacing: '0.08em',
  borderRadius: 6,
  border: '1px solid rgba(255,255,255,0.1)',
}

const selectStyle = {
  background: 'var(--bg-card)',
  color: 'var(--text-primary)',
  border: '1px solid rgba(255,255,255,0.12)',
  borderRadius: 6,
  padding: '8px 28px 8px 12px',
  fontFamily: 'var(--font-display)',
  fontSize: 13,
  cursor: 'pointer',
  appearance: 'none',
  WebkitAppearance: 'none',
  backgroundImage: `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath fill='%23888' d='M6 8L0 0h12z'/%3E%3C/svg%3E")`,
  backgroundRepeat: 'no-repeat',
  backgroundPosition: 'right 10px center',
}

const labelStyle = {
  fontSize: 11,
  color: 'var(--text-muted)',
  fontFamily: 'var(--font-display)',
  textTransform: 'uppercase',
  letterSpacing: '0.08em',
  marginBottom: 6,
  display: 'block',
}

// Menu suspenso que abre ao clicar (sem o <select> nativo do navegador),
// usado nos filtros da aba Realizadas para aproximar do layout do print.
function Dropdown({ label, isOpen, onToggle, onClose, children }) {
  return (
    <div style={{ position: 'relative' }}>
      <button
        type="button"
        onClick={onToggle}
        style={{
          ...btnBase, padding: '9px 14px', fontWeight: 700, fontSize: 12,
          background: 'var(--bg-card)', color: 'var(--text-primary)',
          borderColor: isOpen ? '#3b82f6' : 'rgba(255,255,255,0.12)',
          display: 'flex', alignItems: 'center', gap: 8, whiteSpace: 'nowrap',
        }}
      >
        {label}
        <span style={{ fontSize: 9, opacity: 0.7 }}>▾</span>
      </button>
      {isOpen && (
        <>
          <div onClick={onClose} style={{ position: 'fixed', inset: 0, zIndex: 40 }} />
          <div style={{
            position: 'absolute', top: 'calc(100% + 4px)', left: 0, zIndex: 41,
            background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.14)',
            borderRadius: 6, minWidth: 200, maxHeight: 320, overflowY: 'auto',
            boxShadow: '0 12px 32px rgba(0,0,0,0.5)', padding: 4,
          }}>
            {children}
          </div>
        </>
      )}
    </div>
  )
}

function DropdownItem({ active, onClick, children }) {
  return (
    <div
      onClick={onClick}
      style={{
        padding: '8px 12px', borderRadius: 4, cursor: 'pointer', fontSize: 13,
        color: active ? '#3b82f6' : 'var(--text-primary)',
        background: active ? 'rgba(59,130,246,0.1)' : 'transparent',
        fontWeight: active ? 700 : 400,
      }}
      onMouseEnter={e => { if (!active) e.currentTarget.style.background = 'rgba(255,255,255,0.05)' }}
      onMouseLeave={e => { if (!active) e.currentTarget.style.background = 'transparent' }}
    >
      {children}
    </div>
  )
}

function ratingStars(value) {
  const n = Number(value) || 0
  if (n >= 85) return 5
  if (n >= 80) return 4.5
  if (n >= 76) return 4
  if (n >= 72) return 3.5
  if (n >= 68) return 3
  if (n >= 64) return 2.5
  if (n >= 60) return 2
  return 1.5
}

function StarRating({ value }) {
  const pct = (ratingStars(value) / 5) * 100
  return (
    <span title={String(Math.round(Number(value) || 0))} style={{ position: 'relative', display: 'inline-block', fontSize: 13, lineHeight: 1, letterSpacing: 1, cursor: 'default' }}>
      <span style={{ color: 'rgba(255,255,255,0.14)' }}>★★★★★</span>
      <span style={{ position: 'absolute', top: 0, left: 0, overflow: 'hidden', width: `${pct}%`, whiteSpace: 'nowrap', color: '#c9a227' }}>★★★★★</span>
    </span>
  )
}

const MARKET_PAGE_SIZE = 50

const MARKET_GRID_COLS = '170px 40px 44px 50px 66px 66px 54px 52px 82px 86px 70px 1fr'

const MARKET_COLUMNS = [
  { key: 'name', label: 'Nome' },
  { key: 'position', label: 'Pos.' },
  { key: 'age', label: 'Idade' },
  { key: 'nationality', label: 'País' },
  { key: 'overall', label: 'Qualidade' },
  { key: 'potential', label: 'Potencial' },
  { key: 'minutes_played', label: 'Minutos' },
  { key: 'moral', label: 'Moral' },
  { key: 'market_value', label: 'Valor' },
  { key: 'salary', label: 'Salário' },
  { key: 'contract_end', label: 'Contrato' },
  { key: 'team_name', label: 'Clube' },
]

function marketSortValue(p, key) {
  switch (key) {
    case 'name': return (p.name || '').toLowerCase()
    case 'position': return p.position || ''
    case 'age': return Number(p.age || 0)
    case 'nationality': return p.nationality || ''
    case 'overall': return Number(p.overall || 0)
    case 'potential': return Number(p.potential || 0)
    case 'minutes_played': return Number(p.minutes_played || 0)
    case 'moral': return Number(p.moral || 0)
    case 'market_value': return Number(p.market_value || 0)
    case 'salary': return Number(p.salary || 0)
    case 'contract_end': return p.contract_end ? new Date(p.contract_end).getTime() : 0
    case 'team_name': return (p.team_name || '').toLowerCase()
    default: return 0
  }
}

function ClubCell({ name, logo }) {
  if (!name) return <span>—</span>
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
      {logo ? (
        <img src={logo} alt="" style={{ width: 18, height: 18, objectFit: 'contain', flexShrink: 0 }} />
      ) : (
        <span style={{
          width: 18, height: 18, borderRadius: 4, flexShrink: 0,
          background: 'rgba(255,255,255,0.08)', display: 'inline-block',
        }} />
      )}
      <span>{name}</span>
    </div>
  )
}

export default function TransferSearch({ userTeamId, leagueId, worldId }) {
  const [selectedPosition, setSelectedPosition] = useState('')
  const [selectedStatus, setSelectedStatus] = useState('')
  const [overallMin, setOverallMin] = useState(0)
  const [overallMax, setOverallMax] = useState(99)
  const [searchName, setSearchName] = useState('')
  const [results, setResults] = useState([])
  const [searched, setSearched] = useState(false)
  const [loading, setLoading] = useState(false)
  const [selectedPlayer, setSelectedPlayer] = useState(null)
  const [toast, setToast] = useState('')
  const [error, setError] = useState('')
  const [proposalModal, setProposalModal] = useState(null)
  const [proposalSubmitting, setProposalSubmitting] = useState(false)
  const [purchaseValue, setPurchaseValue] = useState(0)
  const [freeAgentSalary, setFreeAgentSalary] = useState(35000)
  const [contractYears, setContractYears] = useState(1)
  const [viewMode, setViewMode] = useState('market')
  const [history, setHistory] = useState([])
  const [historyLoading, setHistoryLoading] = useState(false)
  const [historyLoaded, setHistoryLoaded] = useState(false)
  const [userTeamCountry, setUserTeamCountry] = useState('')
  const [expandedPlayerId, setExpandedPlayerId] = useState(null)
  const [marketSort, setMarketSort] = useState({ key: 'overall', dir: -1 })
  const [marketPage, setMarketPage] = useState(1)
  const [loanWindow, setLoanWindow] = useState({ open: true, next_open: null })

  const [histLeagues, setHistLeagues] = useState([])
  const [histSeasons, setHistSeasons] = useState([])
  const [histTeams, setHistTeams] = useState([])
  const [histLeagueId, setHistLeagueId] = useState('')
  const [histTeamId, setHistTeamId] = useState('')
  const [histSeason, setHistSeason] = useState('')
  const [histType, setHistType] = useState('all')
  const [openDropdown, setOpenDropdown] = useState(null)

  useEffect(() => {
    const id = normalizeId(userTeamId)
    if (!id) return
    teamsAPI.getById(id, { world_id: worldId || 'legacy' })
      .then(res => setUserTeamCountry(res.data?.country || ''))
      .catch(() => setUserTeamCountry(''))
  }, [userTeamId, worldId])

  useEffect(() => {
    if (!userTeamCountry) return
    transferAPI.loanWindow({ world_id: worldId || 'legacy', country: userTeamCountry })
      .then(res => setLoanWindow(res.data || { open: false, next_open: null }))
      .catch(() => {})
  }, [userTeamCountry, worldId])

  function normalizeId(id) {
    if (!id) return ''
    if (typeof id !== 'object') return String(id)
    return String(id.$oid ?? id.oid ?? id.id ?? id._id ?? id.team_id ?? id.teamId ?? '')
  }

  async function handleSearch(event) {
    event?.preventDefault()
    setLoading(true)
    setError('')
    try {
      const min = Math.min(Number(overallMin), Number(overallMax))
      const max = Math.max(Number(overallMin), Number(overallMax))
      const name = searchName.trim()
      const res = await transferAPI.search({
        position: selectedPosition || undefined,
        status: selectedStatus || undefined,
        overall_min: min,
        overall_max: max,
        name: name || undefined,
        exclude_team_id: normalizeId(userTeamId) || undefined,
        world_id: worldId || 'legacy',
      })
      setResults(Array.isArray(res.data) ? res.data : [])
      setSearched(true)
      setSelectedPlayer(null)
      setExpandedPlayerId(null)
      setMarketPage(1)
    } catch (err) {
      console.error('Erro ao buscar transferencias:', err)
      setResults([])
      setSearched(true)
      setSelectedPlayer(null)
      setExpandedPlayerId(null)
      setMarketPage(1)
      setError('Nao foi possivel buscar jogadores com esses filtros.')
    } finally {
      setLoading(false)
    }
  }

  function showToast(message, accepted = true) {
    setToast({ message, accepted })
    setTimeout(() => setToast(''), 3000)
  }

  function isFreeAgent(player) {
    return player?.status === 'livre' || !player?.team_id
  }

  function suggestedPurchaseValue(player) {
    if (!player) return 0
    const end = player.contract_end ? new Date(player.contract_end) : null
    const currentYear = new Date().getFullYear()
    const multiplier = end && end.getFullYear() <= currentYear ? 0.3 : 1
    return Math.round(Number(player.market_value || 0) * multiplier)
  }

  function signingBonusValue(player) {
    return Math.round(Number(player?.market_value || 0) * 0.5)
  }

  function signingBonusMonthly(player, years) {
    const months = Math.max(1, Number(years || 1) * 12)
    return Math.round(signingBonusValue(player) / months)
  }

  function playerSalaryIsBrazil(player) {
    return isBrazilCountry(player?.team_country || userTeamCountry)
  }

  function userSalaryIsBrazil() {
    return isBrazilCountry(userTeamCountry)
  }

  function guaranteedContractValue() {
    // freeAgentSalary ja esta na unidade exibida (semana na Europa, mes no resto).
    const periods = isWeeklyWageCountry(userTeamCountry) ? 52 : 12
    return (Number(freeAgentSalary || 0) * Number(contractYears || 1) * periods) + signingBonusValue(selectedPlayer)
  }

  function openProposal(type) {
    if (!selectedPlayer) return
    setProposalModal(type)
    if (type === 'buy') setPurchaseValue(suggestedPurchaseValue(selectedPlayer))
    if (type === 'free_agent') {
      const displayedCurrent = displayWage(selectedPlayer.salary || 0, userTeamCountry)
      const floor = isWeeklyWageCountry(userTeamCountry) ? 8000 : 35000
      setFreeAgentSalary(Math.max(displayedCurrent, floor))
      setContractYears(1)
    }
  }

  async function submitProposal(event) {
    event?.preventDefault()
    if (!selectedPlayer) return
    setProposalSubmitting(true)
    try {
      const payload = {
        player_id: selectedPlayer.id,
        proposal_type: proposalModal,
        user_team_id: normalizeId(userTeamId),
        world_id: worldId || 'legacy',
        league_id: normalizeId(leagueId) || undefined,
      }
      if (proposalModal === 'buy') payload.offered_value = Number(purchaseValue || 0)
      if (proposalModal === 'free_agent') {
        payload.offered_salary = wageToMonthly(freeAgentSalary, userTeamCountry)
        payload.offered_signing_bonus = signingBonusValue(selectedPlayer)
        payload.contract_duration_years = Number(contractYears || 1)
      }
      const res = await transferAPI.propose(payload)
      const accepted = ['ACCEPTED', 'PENDING'].includes(res.data?.status)
      showToast(res.data?.message || 'Proposta respondida.', accepted)
      setProposalModal(null)
      if (accepted || proposalModal === 'free_agent') {
        await handleSearch()
        setSelectedPlayer(null)
      }
    } catch (err) {
      console.error('Erro ao enviar proposta:', err)
      showToast(err.response?.data?.detail || 'Nao foi possivel enviar a proposta.', false)
    } finally {
      setProposalSubmitting(false)
    }
  }

  async function loadHistoryFilters(selectedLeagueId) {
    try {
      const res = await transferAPI.historyFilters({ world_id: worldId || 'legacy', league_id: selectedLeagueId || undefined })
      setHistLeagues(res.data?.leagues || [])
      setHistSeasons(res.data?.seasons || [])
      setHistTeams(res.data?.teams || [])
      if (!histSeason && res.data?.seasons?.length) setHistSeason(res.data.seasons[0])
      return res.data
    } catch (err) {
      console.error('Erro ao carregar filtros de transferencias:', err)
      return null
    }
  }

  async function loadHistory(overrides = {}) {
    setHistoryLoading(true)
    try {
      const params = {
        limit: 120,
        world_id: worldId || 'legacy',
        league_id: (overrides.leagueId ?? histLeagueId) || undefined,
        team_id: (overrides.teamId ?? histTeamId) || undefined,
        season: (overrides.season ?? histSeason) || undefined,
        type: (overrides.type ?? histType) || undefined,
      }
      const res = await transferAPI.history(params)
      setHistory(Array.isArray(res.data) ? res.data : [])
      setHistoryLoaded(true)
    } catch (err) {
      console.error('Erro ao carregar transferencias realizadas:', err)
      showToast('Nao foi possivel carregar as transferencias realizadas.', false)
    } finally {
      setHistoryLoading(false)
    }
  }

  async function switchView(mode) {
    setViewMode(mode)
    if (mode === 'history' && !historyLoaded) {
      const defaultLeagueId = normalizeId(leagueId)
      setHistLeagueId(defaultLeagueId)
      const filters = await loadHistoryFilters(defaultLeagueId)
      await loadHistory({ leagueId: defaultLeagueId, season: filters?.seasons?.[0] })
    }
  }

  async function selectLeague(id) {
    setHistLeagueId(id)
    setHistTeamId('')
    setOpenDropdown(null)
    await loadHistoryFilters(id)
    await loadHistory({ leagueId: id, teamId: '' })
  }

  async function selectTeam(id) {
    setHistTeamId(id)
    setOpenDropdown(null)
    await loadHistory({ teamId: id })
  }

  async function selectSeason(season) {
    setHistSeason(season)
    setOpenDropdown(null)
    await loadHistory({ season })
  }

  async function selectType(type) {
    setHistType(type)
    setOpenDropdown(null)
    await loadHistory({ type })
  }

  async function stepSeason(direction) {
    const idx = histSeasons.indexOf(histSeason)
    const nextIdx = idx + direction
    if (nextIdx < 0 || nextIdx >= histSeasons.length) return
    await selectSeason(histSeasons[nextIdx])
  }

  function formatDateDMY(value) {
    if (!value) return '-'
    return new Date(value).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' })
  }

  function formatFeeAbbrev(value) {
    const v = Math.abs(Number(value || 0))
    if (v >= 1_000_000) {
      const m = v / 1_000_000
      return `€${m % 1 === 0 ? m.toFixed(0) : m.toFixed(1)}M`
    }
    if (v >= 1_000) return `€${Math.round(v / 1000)}K`
    return `€${v}`
  }

  function dealFeeLabel(deal) {
    if (deal.is_loan) return 'Empréstimo'
    if (deal.is_free) return 'Livre'
    return formatFeeAbbrev(deal.fee)
  }

  function initialsOf(name) {
    const parts = String(name || '').trim().split(/\s+/).filter(Boolean)
    if (!parts.length) return '?'
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
  }

  const HIST_TYPE_OPTIONS = [
    ['all', 'Todos'],
    ['buy_sell', 'Compras e vendas'],
    ['free_agent', 'Jogadores livres'],
    ['loan', 'Empréstimos'],
  ]

  return (
    <div style={{ maxWidth: 1100, margin: '0 auto', padding: 24 }}>
      <h2 style={{ fontFamily: 'var(--font-display)', fontSize: 18, textTransform: 'uppercase', letterSpacing: '0.1em', marginBottom: 20 }}>
        Transferências
      </h2>

      <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
        {[
          ['market', 'Mercado'],
          ['scout', 'Olheiro'],
          ['history', 'Realizadas'],
        ].map(([mode, label]) => (
          <button
            key={mode}
            onClick={() => switchView(mode)}
            style={{
              ...btnBase,
              padding: '10px 16px',
              background: viewMode === mode ? '#3b82f6' : 'transparent',
              color: viewMode === mode ? '#ffffff' : 'var(--text-muted)',
              borderColor: viewMode === mode ? '#3b82f6' : 'rgba(255,255,255,0.12)',
            }}
          >
            {label}
          </button>
        ))}
      </div>

      {viewMode === 'market' && (
        <>
      {/* Filters */}
      <form onSubmit={handleSearch} style={{ background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, padding: 20, marginBottom: 20 }}>
        <div style={{ fontFamily: 'var(--font-display)', fontSize: 11, color: 'var(--text-muted)', letterSpacing: '0.12em', marginBottom: 14 }}>FILTROS</div>

        <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', alignItems: 'flex-end', marginBottom: 12 }}>
          <div>
            <label style={labelStyle}>Posição</label>
            <select value={selectedPosition} onChange={e => setSelectedPosition(e.target.value)} style={selectStyle}>
              {POSITIONS.map(p => <option key={p.value} value={p.value}>{p.label}</option>)}
            </select>
          </div>

          <div>
            <label style={labelStyle}>Status</label>
            <select value={selectedStatus} onChange={e => setSelectedStatus(e.target.value)} style={selectStyle}>
              {STATUS_OPTIONS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
            </select>
          </div>

          <div style={{ flex: 1, minWidth: 220 }}>
            <label style={labelStyle}>Overall: {overallMin} — {overallMax}</label>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <input
                type="range" min={0} max={99} value={overallMin}
                onChange={e => setOverallMin(Math.min(Number(e.target.value), overallMax))}
                style={{ flex: 1, accentColor: '#3b82f6', cursor: 'pointer' }}
              />
              <input
                type="range" min={0} max={99} value={overallMax}
                onChange={e => setOverallMax(Math.max(Number(e.target.value), overallMin))}
                style={{ flex: 1, accentColor: '#3b82f6', cursor: 'pointer' }}
              />
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
          <input
            type="text"
            placeholder="Buscar por nome..."
            value={searchName}
            onChange={e => setSearchName(e.target.value)}
            style={{
              flex: 1,
              background: 'var(--bg-secondary)',
              border: '1px solid rgba(255,255,255,0.12)',
              borderRadius: 6,
              padding: '10px 14px',
              color: 'var(--text-primary)',
              fontFamily: 'var(--font-display)',
              fontSize: 14,
              outline: 'none',
            }}
          />
          <button
            type="submit"
            disabled={loading}
            style={{ ...btnBase, padding: '10px 22px', background: '#3b82f6', color: '#ffffff', border: 'none', opacity: loading ? 0.7 : 1 }}
          >
            {loading ? 'Buscando...' : 'Buscar'}
          </button>
        </div>
        {error && (
          <div style={{ marginTop: 10, color: '#ef5350', fontSize: 12 }}>
            {error}
          </div>
        )}
      </form>

      {/* Resultados: mesmas colunas e linha expansivel do Elenco */}
      {(() => {
        const sorted = [...results].sort((a, b) => {
          const av = marketSortValue(a, marketSort.key)
          const bv = marketSortValue(b, marketSort.key)
          if (typeof av === 'string') return av.localeCompare(bv) * marketSort.dir
          return (av - bv) * marketSort.dir
        })
        const totalPages = Math.max(1, Math.ceil(sorted.length / MARKET_PAGE_SIZE))
        const page = Math.min(marketPage, totalPages)
        const pageItems = sorted.slice((page - 1) * MARKET_PAGE_SIZE, page * MARKET_PAGE_SIZE)
        const toggleSort = key => setMarketSort(s => (s.key === key ? { key, dir: -s.dir } : { key, dir: 1 }))
        const canRequestLoan = p => p.listed_for_loan && !isFreeAgent(p) && loanWindow.open
        const loanButtonTitle = p => {
          if (!p.listed_for_loan) return 'Jogador nao esta disponivel para emprestimo'
          if (!loanWindow.open) {
            return loanWindow.next_open
              ? `Janela fechada. Abre em ${formatContractEnd(loanWindow.next_open)}`
              : 'Janela de emprestimos fechada'
          }
          return ''
        }

        return (
          <div style={{ background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, overflow: 'hidden' }}>
            <div style={{ padding: '14px 16px', borderBottom: '1px solid rgba(255,255,255,0.06)', fontFamily: 'var(--font-display)', fontSize: 11, color: 'var(--text-muted)', letterSpacing: '0.1em' }}>
              RESULTADOS {searched ? `(${results.length} jogadores)` : ''}
            </div>

            {!searched && (
              <div style={{ padding: 40, textAlign: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
                Use os filtros acima e clique em Buscar
              </div>
            )}

            {searched && results.length === 0 && (
              <div style={{ padding: 40, textAlign: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
                Nenhum jogador encontrado com esses filtros
              </div>
            )}

            {results.length > 0 && (
              <div>
                <div>
                  <div style={{
                    display: 'grid',
                    gridTemplateColumns: MARKET_GRID_COLS,
                    padding: '8px 16px', background: '#16161a',
                    color: '#9aa0a6', fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.08em',
                  }}>
                    {MARKET_COLUMNS.map(col => (
                      <span key={col.key} onClick={() => toggleSort(col.key)} style={{ cursor: 'pointer', userSelect: 'none', paddingLeft: 4 }}>
                        {col.label}{marketSort.key === col.key ? (marketSort.dir === 1 ? ' ▲' : ' ▼') : ''}
                      </span>
                    ))}
                  </div>

                  {pageItems.map((p, idx) => {
                    const isExpanded = expandedPlayerId === p.id
                    const zebraBg = idx % 2 === 0 ? '#101014' : '#0b0b0f'
                    const morale = Number(p.moral ? p.moral * 10 : 65)
                    return (
                      <div key={p.id}>
                        <div
                          onClick={() => setExpandedPlayerId(isExpanded ? null : p.id)}
                          style={{
                            display: 'grid',
                            gridTemplateColumns: MARKET_GRID_COLS,
                            alignItems: 'center', padding: '7px 16px',
                            borderBottom: '1px solid rgba(255,255,255,0.04)',
                            cursor: 'pointer', background: isExpanded ? '#1a1a1f' : zebraBg,
                            fontSize: 13, color: '#e8e8ea',
                          }}
                        >
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
                            <FlagBadge code={p.nationality_code} nationality={p.nationality} />
                            <span style={{ fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{p.name}</span>
                            {p.listed_for_loan && (
                              <span title="Disponivel para emprestimo" style={{ fontSize: 9, color: '#ffd740', border: '1px solid rgba(255,215,64,0.35)', borderRadius: 999, padding: '1px 5px', flexShrink: 0 }}>EMP</span>
                            )}
                            {p.listed_for_transfer && (
                              <span title="À venda" style={{ fontSize: 9, color: '#ef9a9a', border: '1px solid rgba(239,154,154,0.35)', borderRadius: 999, padding: '1px 5px', flexShrink: 0 }}>À VENDA</span>
                            )}
                          </div>
                          <span style={{ color: '#9aa0a6' }}>{p.position}</span>
                          <span style={{ color: '#9aa0a6' }}>{p.age ?? '-'}</span>
                          <span style={{ color: '#9aa0a6' }}>{(p.nationality_code || '').toUpperCase() || '-'}</span>
                          <span><StarRating value={p.overall} /></span>
                          <span><StarRating value={p.potential} /></span>
                          <span style={{ fontFamily: 'var(--font-display)' }}>{p.minutes_played > 0 ? p.minutes_played : '-'}</span>
                          <span title={`${moraleLevel(morale).label} (${Math.round(morale)}%)`}>
                            <span style={{ width: 36, height: 3, borderRadius: 999, background: 'rgba(255,255,255,0.1)', overflow: 'hidden', display: 'inline-block' }}>
                              <span style={{ display: 'block', height: '100%', width: `${Math.max(0, Math.min(100, morale))}%`, background: moraleLevel(morale).color }} />
                            </span>
                          </span>
                          <span style={{ fontFamily: 'var(--font-display)', whiteSpace: 'nowrap' }}>{formatCurrency(p.market_value)}</span>
                          <span style={{ fontFamily: 'var(--font-display)', whiteSpace: 'nowrap' }}>{formatSalary(p.salary, p.team_country, playerSalaryIsBrazil(p))}/{salaryPeriodLabel(p.team_country)}</span>
                          <span style={{ color: '#9aa0a6', whiteSpace: 'nowrap' }}>{formatContractEnd(p.contract_end)}</span>
                          <span style={{ color: '#9aa0a6' }}>{p.team_name || 'Livre'}</span>
                        </div>

                        {isExpanded && (
                          <div style={{ padding: '12px 16px', borderBottom: '1px solid rgba(255,255,255,0.04)', background: 'rgba(255,255,255,0.03)', display: 'flex', flexDirection: 'column', gap: 12, width: '100%', boxSizing: 'border-box', overflow: 'hidden' }}>
                            <div style={{ display: 'flex', justifyContent: 'flex-end', flexWrap: 'wrap', gap: 8 }}>
                              {isFreeAgent(p) ? (
                                <button onClick={e => { e.stopPropagation(); setSelectedPlayer(p); openProposal('free_agent') }} style={{ ...btnBase, padding: '7px 16px', fontSize: 11, background: '#3b82f6', color: '#fff', border: 'none' }}>
                                  Realizar Proposta ao Jogador
                                </button>
                              ) : (
                                <>
                                  <button
                                    disabled={!canRequestLoan(p)}
                                    title={loanButtonTitle(p)}
                                    onClick={e => { e.stopPropagation(); if (canRequestLoan(p)) { setSelectedPlayer(p); openProposal('loan') } }}
                                    style={{
                                      ...btnBase, padding: '7px 16px', fontSize: 11,
                                      background: 'transparent', color: canRequestLoan(p) ? '#40c4ff' : 'var(--text-muted)',
                                      borderColor: canRequestLoan(p) ? 'rgba(64,196,255,0.3)' : 'rgba(255,255,255,0.1)',
                                      cursor: canRequestLoan(p) ? 'pointer' : 'not-allowed', opacity: canRequestLoan(p) ? 1 : 0.6,
                                    }}
                                  >
                                    {loanWindow.open ? 'Solicitar empréstimo' : `Janela fecha · abre ${formatContractEnd(loanWindow.next_open)}`}
                                  </button>
                                  <button onClick={e => { e.stopPropagation(); setSelectedPlayer(p); openProposal('buy') }} style={{ ...btnBase, padding: '7px 16px', fontSize: 11, background: '#3b82f6', color: '#fff', border: 'none' }}>
                                    Fazer proposta de compra
                                  </button>
                                </>
                              )}
                            </div>
                            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 8 }}>
                              <div style={{ background: 'rgba(0,0,0,0.22)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 6, padding: '8px 10px' }}>
                                <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 4 }}>Temporada</div>
                                <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800, color: '#3b82f6', fontSize: 13 }}>
                                  {p.matches_played > 0 ? `${p.matches_played} jogos • ${p.minutes_played} min` : '—'}
                                </div>
                                <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 4 }}>
                                  {p.matches_played > 0 ? `Nota média ${Number(p.rating_average || 0).toFixed(1)} • ${p.goals || 0} gol(s) • ${p.assists || 0} assist.` : 'Ainda sem dados da temporada'}
                                </div>
                              </div>
                            </div>
                            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(110px, 1fr))', gap: 8 }}>
                              {ATTRS.map(([label, key]) => {
                                const val = p.attributes?.[key]
                                if (val == null) return null
                                return (
                                  <div key={key} style={{ background: 'rgba(0,0,0,0.22)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 6, padding: '8px 10px' }}>
                                    <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 5 }}>{label}</div>
                                    <div style={{ fontFamily: 'var(--font-display)', fontWeight: 900, fontSize: 18, color: attrColor(val) }}>{val}</div>
                                  </div>
                                )
                              })}
                            </div>
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>
              </div>
            )}

            {results.length > MARKET_PAGE_SIZE && (
              <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 12, padding: 14 }}>
                <button disabled={page <= 1} onClick={() => setMarketPage(p => Math.max(1, p - 1))} style={{ ...btnBase, padding: '6px 14px', fontSize: 12, background: 'transparent', color: 'var(--text-muted)', opacity: page <= 1 ? 0.4 : 1 }}>‹ Anterior</button>
                <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>Página {page} de {totalPages}</span>
                <button disabled={page >= totalPages} onClick={() => setMarketPage(p => Math.min(totalPages, p + 1))} style={{ ...btnBase, padding: '6px 14px', fontSize: 12, background: 'transparent', color: 'var(--text-muted)', opacity: page >= totalPages ? 0.4 : 1 }}>Próxima ›</button>
              </div>
            )}
          </div>
        )
      })()}
        </>
      )}

      {viewMode === 'scout' && (
        <ScoutTab userTeamId={normalizeId(userTeamId)} worldId={worldId} />
      )}

      {viewMode === 'history' && (
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12, flexWrap: 'wrap', gap: 8 }}>
            <div style={{ display: 'flex', gap: 8 }}>
              <Dropdown
                label={histLeagues.find(l => l.id === histLeagueId)?.name || 'Liga'}
                isOpen={openDropdown === 'league'}
                onToggle={() => setOpenDropdown(openDropdown === 'league' ? null : 'league')}
                onClose={() => setOpenDropdown(null)}
              >
                {histLeagues.map(l => (
                  <DropdownItem key={l.id} active={l.id === histLeagueId} onClick={() => selectLeague(l.id)}>
                    {l.name}
                  </DropdownItem>
                ))}
              </Dropdown>
              <Dropdown
                label={histTeamId ? (histTeams.find(t => t.id === histTeamId)?.name || 'Clube') : 'Todos os clubes'}
                isOpen={openDropdown === 'team'}
                onToggle={() => setOpenDropdown(openDropdown === 'team' ? null : 'team')}
                onClose={() => setOpenDropdown(null)}
              >
                <DropdownItem active={!histTeamId} onClick={() => selectTeam('')}>Todos os clubes</DropdownItem>
                {histTeams.map(t => (
                  <DropdownItem key={t.id} active={t.id === histTeamId} onClick={() => selectTeam(t.id)}>
                    {t.name}
                  </DropdownItem>
                ))}
              </Dropdown>
            </div>

            <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <Dropdown
                label={histSeason ? `Temporada ${histSeason}` : 'Temporada'}
                isOpen={openDropdown === 'season'}
                onToggle={() => setOpenDropdown(openDropdown === 'season' ? null : 'season')}
                onClose={() => setOpenDropdown(null)}
              >
                {histSeasons.map(s => (
                  <DropdownItem key={s} active={s === histSeason} onClick={() => selectSeason(s)}>
                    Temporada {s}
                  </DropdownItem>
                ))}
              </Dropdown>
              <button onClick={() => stepSeason(1)} style={{ ...btnBase, padding: '8px 10px', background: 'transparent', color: 'var(--text-muted)' }}>‹</button>
              <button onClick={() => stepSeason(-1)} style={{ ...btnBase, padding: '8px 10px', background: 'transparent', color: 'var(--text-muted)' }}>›</button>
              <Dropdown
                label={HIST_TYPE_OPTIONS.find(([v]) => v === histType)?.[1] || 'Todos'}
                isOpen={openDropdown === 'type'}
                onToggle={() => setOpenDropdown(openDropdown === 'type' ? null : 'type')}
                onClose={() => setOpenDropdown(null)}
              >
                {HIST_TYPE_OPTIONS.map(([value, label]) => (
                  <DropdownItem key={value} active={value === histType} onClick={() => selectType(value)}>
                    {label}
                  </DropdownItem>
                ))}
              </Dropdown>
            </div>
          </div>

          <div style={{ background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, overflow: 'hidden' }}>
            {historyLoading && (
              <div style={{ padding: 34, textAlign: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
                Carregando transferências...
              </div>
            )}

            {!historyLoading && history.length === 0 && (
              <div style={{ padding: 34, textAlign: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
                Nenhuma transferência encontrada com esses filtros.
              </div>
            )}

            {!historyLoading && history.length > 0 && (
              <div style={{ maxHeight: 560, overflowY: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid rgba(255,255,255,0.06)', position: 'sticky', top: 0, background: 'var(--bg-card)', zIndex: 1 }}>
                      {['Data', 'Jogador', 'De', 'Para', 'Valor'].map(h => (
                        <th key={h} style={{ padding: '10px 16px', textAlign: 'left', fontFamily: 'var(--font-display)', fontSize: 11, color: 'var(--text-muted)', fontWeight: 700, letterSpacing: '0.08em', textTransform: 'uppercase' }}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {history.map((deal, idx) => (
                      <tr key={deal._id} style={{ background: idx % 2 === 0 ? 'transparent' : 'rgba(255,255,255,0.02)', borderBottom: '1px solid rgba(255,255,255,0.04)' }}>
                        <td style={{ padding: '9px 16px', color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>{formatDateDMY(deal.date)}</td>
                        <td style={{ padding: '9px 16px' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <span style={{
                              width: 22, height: 22, borderRadius: '50%', flexShrink: 0,
                              background: 'rgba(255,255,255,0.08)', color: 'var(--text-secondary)',
                              display: 'flex', alignItems: 'center', justifyContent: 'center',
                              fontSize: 10, fontWeight: 800, fontFamily: 'var(--font-display)',
                            }}>
                              {initialsOf(deal.player_name)}
                            </span>
                            <span style={{ fontWeight: 700 }}>{deal.player_name || '-'}</span>
                            {histTeamId && deal.to_team_id === histTeamId && (
                              <span title="Entrada" style={{ color: '#00e676', fontSize: 13, lineHeight: 1 }}>▲</span>
                            )}
                            {histTeamId && deal.from_team_id === histTeamId && (
                              <span title="Saída" style={{ color: '#ef5350', fontSize: 13, lineHeight: 1 }}>▼</span>
                            )}
                          </div>
                        </td>
                        <td style={{ padding: '9px 16px', color: 'var(--text-secondary)' }}>
                          <ClubCell name={deal.from_team_name} logo={deal.from_team_logo} />
                        </td>
                        <td style={{ padding: '9px 16px', color: 'var(--text-secondary)' }}>
                          <ClubCell name={deal.to_team_name} logo={deal.to_team_logo} />
                        </td>
                        <td style={{ padding: '9px 16px', fontFamily: 'var(--font-display)', fontWeight: 800, color: deal.is_free ? '#ffd740' : deal.is_loan ? '#40c4ff' : 'var(--text-primary)' }}>
                          {dealFeeLabel(deal)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {proposalModal && selectedPlayer && (
        <>
          <div
            onClick={() => !proposalSubmitting && setProposalModal(null)}
            style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.72)', zIndex: 998 }}
          />
          <form
            onSubmit={submitProposal}
            style={{
              position: 'fixed', top: '50%', left: '50%', transform: 'translate(-50%,-50%)',
              zIndex: 999, width: 'min(520px, calc(100vw - 32px))',
              background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.12)',
              borderRadius: 8, overflow: 'hidden', boxShadow: '0 18px 60px rgba(0,0,0,0.55)',
            }}
          >
            <div style={{ padding: 18, borderBottom: '1px solid rgba(255,255,255,0.08)' }}>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 18, fontWeight: 900 }}>
                {proposalModal === 'free_agent'
                  ? `Oferecer Contrato: ${selectedPlayer.name}`
                  : `Proposta para ${selectedPlayer.team_name || 'Clube'} por ${selectedPlayer.name}`}
              </div>
              <div style={{ marginTop: 6, color: 'var(--text-muted)', fontSize: 12 }}>
                {proposalModal === 'loan'
                  ? 'Empréstimo até o fim da temporada'
                  : proposalModal === 'buy'
                    ? `Valor de mercado: ${formatCurrency(selectedPlayer.market_value)}`
                    : 'O jogador avaliará sua oferta contra propostas simuladas da liga.'}
              </div>
              {selectedPlayer.salary > 0 && (
                <div style={{ marginTop: 4, fontSize: 12, color: '#ffd740', fontFamily: 'var(--font-display)' }}>
                  Salário atual: {formatSalary(selectedPlayer.salary, selectedPlayer.team_country, playerSalaryIsBrazil(selectedPlayer))}/{salaryPeriodLabel(selectedPlayer.team_country)}
                </div>
              )}
            </div>

            <div style={{ padding: 18, display: 'flex', flexDirection: 'column', gap: 14 }}>
              {proposalModal === 'buy' && (
                <div>
                  <label style={labelStyle}>Valor da Proposta</label>
                  <input
                    type="number"
                    min="0"
                    value={purchaseValue}
                    onChange={e => setPurchaseValue(e.target.value)}
                    style={{
                      width: '100%', boxSizing: 'border-box', background: 'var(--bg-secondary)',
                      border: '1px solid rgba(255,255,255,0.12)', borderRadius: 6,
                      padding: '11px 12px', color: 'var(--text-primary)',
                      fontFamily: 'var(--font-display)', fontWeight: 800,
                    }}
                  />
                  <div style={{ marginTop: 8, color: 'var(--text-muted)', fontSize: 12 }}>
                    Sugestão: {formatCurrency(suggestedPurchaseValue(selectedPlayer))}
                  </div>
                </div>
              )}

              {proposalModal === 'loan' && (
                <div style={{ color: 'var(--text-secondary)', fontSize: 13, lineHeight: 1.6 }}>
                  O clube recusará automaticamente se o jogador for titular ou essencial. Reservas com overall abaixo da média do setor tendem a ser liberados.
                </div>
              )}

              {proposalModal === 'free_agent' && (
                <>
                  <div>
                    <label style={labelStyle}>Salário {isWeeklyWageCountry(userTeamCountry) ? 'Semanal' : 'Mensal'} Proposto</label>
                    <input
                      type="number"
                      min="0"
                      value={freeAgentSalary}
                      onChange={e => setFreeAgentSalary(e.target.value)}
                      style={{
                        width: '100%', boxSizing: 'border-box', background: 'var(--bg-secondary)',
                        border: '1px solid rgba(255,255,255,0.12)', borderRadius: 6,
                        padding: '11px 12px', color: 'var(--text-primary)',
                        fontFamily: 'var(--font-display)', fontWeight: 800,
                      }}
                    />
                  </div>
                  <div>
                    <label style={labelStyle}>Tempo de Contrato</label>
                    <select value={contractYears} onChange={e => setContractYears(e.target.value)} style={{ ...selectStyle, width: '100%' }}>
                      {[1, 2, 3, 4, 5].map(year => (
                        <option key={year} value={year}>{year} {year === 1 ? 'Ano' : 'Anos'}</option>
                      ))}
                    </select>
                    <div style={{ marginTop: 8, color: 'var(--text-muted)', fontSize: 12 }}>
                      Ganho garantido: {formatMoney(guaranteedContractValue(), userSalaryIsBrazil())}
                    </div>
                    <div style={{ marginTop: 6, color: '#ffd740', fontSize: 12, fontFamily: 'var(--font-display)' }}>
                      Luvas: {formatMoney(signingBonusValue(selectedPlayer), userSalaryIsBrazil())} em {Number(contractYears || 1) * 12} meses
                    </div>
                    <div style={{ marginTop: 4, color: 'var(--text-muted)', fontSize: 12 }}>
                      Parcela mensal das luvas: {formatMoney(signingBonusMonthly(selectedPlayer, contractYears), userSalaryIsBrazil())}
                    </div>
                  </div>
                </>
              )}
            </div>

            <div style={{ padding: 18, borderTop: '1px solid rgba(255,255,255,0.08)', display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
              <button
                type="button"
                onClick={() => setProposalModal(null)}
                disabled={proposalSubmitting}
                style={{ ...btnBase, padding: '10px 14px', background: 'transparent', color: 'var(--text-muted)' }}
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={proposalSubmitting}
                style={{ ...btnBase, padding: '10px 18px', background: '#3b82f6', color: '#ffffff', border: 'none', opacity: proposalSubmitting ? 0.7 : 1 }}
              >
                {proposalSubmitting ? 'Enviando...' : 'Enviar Proposta'}
              </button>
            </div>
          </form>
        </>
      )}

      {toast && (
        <div style={{
          position: 'fixed', bottom: 32, left: '50%', transform: 'translateX(-50%)',
          background: 'var(--bg-card)', border: `1px solid ${toast.accepted ? '#00e676' : '#ef5350'}`,
          borderRadius: 8, padding: '12px 24px',
          fontFamily: 'var(--font-display)', fontSize: 13, color: toast.accepted ? '#00e676' : '#ef5350',
          zIndex: 1000, boxShadow: '0 4px 24px rgba(0,0,0,0.5)',
          whiteSpace: 'nowrap',
        }}>
          {toast.message}
        </div>
      )}
    </div>
  )
}
