import { useEffect, useRef, useState } from 'react'
import { saveAPI, financeAPI, teamsAPI, engineAPI, trainingAPI, playersAPI, playerStatsAPI, youthAcademyAPI, transferAPI, notificationsAPI, gameAPI, leagueAPI } from '../services/api'
import { useMatchStore } from '../store'
import LeaguePage from './LeaguePage'
import FinancePage from './FinancePage'
import TransferSearch from '../components/TransferSearch'
import NotificationsInbox from '../components/NotificationsInbox'
import { countUnseen } from '../utils/notificationSeen'
import FlagBadge from '../components/FlagBadge'
import { isWeeklyWageCountry, displayWage, wageLabel, wageToMonthly } from '../utils/wages'
import { moraleLevel } from '../utils/morale'

const FX_EUR_BRL = 6

function money(value) {
  const { currency, financeCurrency } = useMatchStore.getState()
  const displayCurrency = currency || 'BRL'
  // Save legado (financeCurrency 'BRL'): numeros ja sao reais, so troca o simbolo.
  // Save novo (financeCurrency 'EUR'): numeros sao euro de verdade; exibir em
  // R$ multiplica pelo cambio, exibir em € mostra o valor puro.
  const amount = financeCurrency === 'EUR' && displayCurrency === 'BRL'
    ? Number(value || 0) * FX_EUR_BRL
    : Number(value || 0)
  return new Intl.NumberFormat(displayCurrency === 'EUR' ? 'de-DE' : 'pt-BR', {
    style: 'currency',
    currency: displayCurrency,
    maximumFractionDigits: 0,
  }).format(amount)
}

function shortDate(value) {
  if (!value) return '-'
  return new Date(value).toLocaleDateString('pt-BR', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
}

function fmtDateOnly(value) {
  if (!value) return '-'
  return new Date(value).toLocaleDateString('pt-BR', { day: '2-digit', month: 'short' })
}

function phaseLabel(phase) {
  if (phase === 'preseason') return 'Pré-temporada'
  if (phase === 'season') return 'Temporada'
  return 'Calendário'
}

const NAV_GROUPS = [
  {
    id: 'time',
    label: 'Time',
    items: [
      { id: 'squad', label: 'Elenco' },
      { id: 'tactics', label: 'Tática', onlyWhenPendingMatch: true },
      { id: 'training', label: 'Treino' },
      { id: 'youth', label: 'Base' },
    ],
  },
  {
    id: 'competicao',
    label: 'Competição',
    items: [
      { id: 'summary', label: 'Resumo', leagueTab: 'summary' },
      { id: 'calendar', label: 'Calendário', leagueTab: 'calendar' },
      { id: 'standings', label: 'Classificação', leagueTab: 'standings' },
      { id: 'results', label: 'Resultados', leagueTab: 'results' },
    ],
  },
  {
    id: 'clube',
    label: 'Clube',
    items: [
      { id: 'coach', label: 'Treinador' },
      { id: 'finance', label: 'Financeiro' },
      { id: 'transfers', label: 'Transferências' },
      { id: 'tactics-config', label: 'Configuração' },
      { id: 'load', label: 'Trocar save' },
    ],
  },
]

const MANAGER_EVENT_LABELS = {
  appointed: 'Contratado',
  accepted_job: 'Contratado',
  dismissed: 'Demitido',
  dismissal: 'Demitido',
  resigned: 'Pediu demissão',
}
function managerEventLabel(event) {
  return MANAGER_EVENT_LABELS[event] || event
}

export default function SavePage({ navigate, saveId }) {
  const currency = useMatchStore(s => s.currency)
  const setCurrency = useMatchStore(s => s.setCurrency)
  const [tab, setTab] = useState(saveId ? 'league' : 'load')
  const [save, setSave] = useState(null)
  const [saves, setSaves] = useState([])
  const [roster, setRoster] = useState(null)
  const [teamLogoUrl, setTeamLogoUrl] = useState(null)
  const [userTeamCountry, setUserTeamCountry] = useState(null)
  const [loading, setLoading] = useState(true)
  const [message, setMessage] = useState('')
  const [trainingResults, setTrainingResults] = useState(null)
  const [trainingLoading, setTrainingLoading] = useState(false)
  const [trainingProgress, setTrainingProgress] = useState(0)
  const [trainingText, setTrainingText] = useState('')
  const [trainingStatus, setTrainingStatus] = useState({ available: true, already_trained: false })
  const [contractModalPlayer, setContractModalPlayer] = useState(null)
  const [contractAction, setContractAction] = useState('renew')
  const [contractSalary, setContractSalary] = useState(0)
  const [contractYears, setContractYears] = useState(1)
  const [contractSubmitting, setContractSubmitting] = useState(false)
  const [squadStats, setSquadStats] = useState({})
  const [statsYear, setStatsYear] = useState(null)
  const [selectedSquadPlayerId, setSelectedSquadPlayerId] = useState(null)
  const [squadPositionFilter, setSquadPositionFilter] = useState('ALL')
  const [squadSort, setSquadSort] = useState({ key: null, dir: 1 })
  const [squadTeamId, setSquadTeamId] = useState(null)
  const [squadTeamName, setSquadTeamName] = useState(null)
  const [squadTeamLogo, setSquadTeamLogo] = useState(null)
  const leagueReturnTab = useMatchStore(s => s.leagueReturnTab)
  const setLeagueReturnTab = useMatchStore(s => s.setLeagueReturnTab)
  const [matchState, setMatchState] = useState(null)
  const [academy, setAcademy] = useState(null)
  const [academyLoading, setAcademyLoading] = useState(false)
  const [academyMsg, setAcademyMsg] = useState('')
  const [intakeResult, setIntakeResult] = useState(null)
  const [unreadNotifications, setUnreadNotifications] = useState(0)
  const [gameState, setGameState] = useState(null)
  const [advancingDay, setAdvancingDay] = useState(false)
  const [openMenu, setOpenMenu] = useState(null)
  const [simulatingMatch, setSimulatingMatch] = useState(false)
  const [leagueRefreshKey, setLeagueRefreshKey] = useState(0)
  const navRef = useRef(null)
  const simulatingMatchRef = useRef(false)

  // Historico de navegacao (setas < >), so entre as telas do save (tab/leagueReturnTab).
  const navHistoryRef = useRef([])
  const navIndexRef = useRef(-1)
  const skippingNavRef = useRef(false)
  const [navTick, setNavTick] = useState(0)

  useEffect(() => {
    if (skippingNavRef.current) { skippingNavRef.current = false; return }
    const loc = { tab, leagueReturnTab }
    navHistoryRef.current = navHistoryRef.current.slice(0, navIndexRef.current + 1)
    navHistoryRef.current.push(loc)
    navIndexRef.current = navHistoryRef.current.length - 1
    setNavTick(t => t + 1)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, leagueReturnTab])

  function goNavHistory(direction) {
    const nextIndex = navIndexRef.current + direction
    if (nextIndex < 0 || nextIndex >= navHistoryRef.current.length) return
    navIndexRef.current = nextIndex
    const loc = navHistoryRef.current[nextIndex]
    skippingNavRef.current = true
    setOpenMenu(null)
    setLeagueReturnTab(loc.leagueReturnTab)
    setTab(loc.tab)
    setNavTick(t => t + 1)
  }

  useEffect(() => {
    if (!save?.save_id) return
    gameAPI.getState(save.save_id).then(res => setGameState(res.data)).catch(() => {})
  }, [save?.save_id, save?.current_round])

  async function advanceDay() {
    if (advancingDay || !save?.save_id) return
    setAdvancingDay(true)
    try {
      const res = await gameAPI.advanceDay(save.save_id)
      setGameState(res.data)
      if (res.data?.status === 'BLOCKED') {
        setMessage('Você tem uma partida pendente. Jogue-a antes de avançar o dia.')
        return
      }
      const resolved = res.data?.resolved_transfer_proposals?.length ?? 0
      if (resolved > 0) {
        setMessage(`${resolved} nova(s) mensagem(ns) de transferência na caixa de entrada.`)
      } else if (res.data?.can_play_matches) {
        setMessage('Data de jogo alcançada. A próxima rodada está liberada.')
      }
    } catch {
      setMessage('Erro ao avançar dia.')
    } finally {
      setAdvancingDay(false)
    }
  }

  async function handleSimulateMatch() {
    if (simulatingMatchRef.current || !matchState?.canPlay || !save?.save_id || !save?.user_team_id) return
    simulatingMatchRef.current = true
    setSimulatingMatch(true)
    setMessage('')
    try {
      const rosterRes = await teamsAPI.getWithPlayers(save.user_team_id, {
        league_id: matchState.leagueId,
        round_number: matchState.roundNumber,
        world_id: save.save_id,
      })
      const starters = rosterRes.data?.starters ?? []
      const unavailable = rosterRes.data?.unavailable ?? []
      const invalidStarters = unavailable.filter(p => p.is_starter)
      if (starters.length < 11 || invalidStarters.length > 0) {
        const reasons = invalidStarters.map(p => `${p.name} (${p.unavailable_reason})`).join(', ')
        setMessage(
          starters.length < 11
            ? 'Escalação inválida: menos de 11 titulares disponíveis. Ajuste em Tática antes de simular.'
            : `Escalação inválida: ${reasons}. Ajuste em Tática antes de simular.`
        )
        return
      }

      const res = await leagueAPI.simulateUserMatch(matchState.leagueId, {
        round_number: matchState.roundNumber,
        user_team_id: save.user_team_id,
        world_id: save.save_id,
        match_instructions: {},
      })
      const score = res.data?.score
      setMessage(score ? `Partida simulada: ${score.home} x ${score.away}.` : 'Partida simulada.')
      setLeagueRefreshKey(key => key + 1)
      gameAPI.getState(save.save_id).then(r => setGameState(r.data)).catch(() => {})
    } catch (err) {
      setMessage(err?.response?.data?.detail || 'Erro ao simular partida.')
    } finally {
      simulatingMatchRef.current = false
      setSimulatingMatch(false)
    }
  }

  function openSection(groupId, item) {
    setOpenMenu(groupId)
    setSquadTeamId(null)
    setSquadTeamName(null)
    setSquadTeamLogo(null)
    if (item.id === 'tactics') {
      if (matchState?.canPlay) navigate('tactics', { leagueId: matchState.leagueId, roundNumber: matchState.roundNumber, saveId: save.save_id })
      return
    }
    if (item.id === 'tactics-config') {
      navigate('tactics-config', { saveId: save.save_id })
      return
    }
    if (groupId === 'competicao') {
      setLeagueReturnTab(item.leagueTab)
      setTab('league')
      return
    }
    setTab(item.id)
    if (item.id === 'league') setLeagueReturnTab('summary')
  }

  async function refreshUnreadNotifications() {
    if (!save?.user_team_id) return
    try {
      const res = await notificationsAPI.list({
        team_id: save.user_team_id,
        current_round: save.current_round || 1,
        world_id: save.save_id,
      })
      setUnreadNotifications(countUnseen(save.user_team_id, res.data))
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    refreshUnreadNotifications()
  }, [save?.user_team_id, save?.current_round, tab])

  useEffect(() => {
    if (!save) return
    useMatchStore.getState().setFinanceCurrency(save.finance_currency || 'BRL')
    useMatchStore.getState().setCurrency(save.display_currency || 'BRL')
  }, [save?.save_id, save?.finance_currency, save?.display_currency])

  async function loadList() {
    const res = await saveAPI.list()
    setSaves(res.data)
  }

  async function loadSave(id = saveId) {
    if (!id) {
      setLoading(false)
      await loadList()
      return
    }
    setLoading(true)
    try {
      const res = await saveAPI.getById(id)
      setSave(res.data)
      const worldContext = { world_id: res.data.save_id }
      const [playersRes, teamRes] = await Promise.all([
        teamsAPI.getPlayers(res.data.user_team_id, worldContext).catch(() => ({ data: null })),
        teamsAPI.getById(res.data.user_team_id, worldContext).catch(() => ({ data: null })),
      ])
      setRoster(playersRes.data)
      const logo = teamRes.data?.logo_url || localStorage.getItem(`team_logo_${res.data.user_team_id}`) || null
      if (logo) setTeamLogoUrl(logo)
      setUserTeamCountry(teamRes.data?.country || null)
      const statusRes = await trainingAPI.status(
        res.data.user_team_id,
        Number(res.data.season) || 2026,
        Number(res.data.current_round) || 1,
        res.data.save_id,
      ).catch(() => ({ data: { available: true, already_trained: false } }))
      setTrainingStatus(statusRes.data)
      useMatchStore.getState().setActiveSave(res.data.save_id, res.data.league_id)
      await loadList()
    } finally {
      setLoading(false)
    }
  }

  async function acceptManagerOffer(teamId) {
    try {
      const res = await saveAPI.acceptManagerOffer(save.save_id, teamId)
      setSave(res.data)
      setMessage(`Você assumiu o ${res.data.user_team_name}.`)
      await loadSave(save.save_id)
    } catch (err) {
      setMessage(err.response?.data?.detail || 'Não foi possível aceitar a proposta.')
    }
  }

  useEffect(() => {
    loadSave()
  }, [saveId])

  useEffect(() => {
    if (tab !== 'squad' || !save?.user_team_id) return
    const targetTeamId = squadTeamId ?? save.user_team_id
    teamsAPI.getPlayers(targetTeamId, { world_id: save.save_id }).then(res => {
      if (res.data) setRoster(res.data)
    }).catch(console.error)
    if (squadTeamId) {
      teamsAPI.getById(squadTeamId, { world_id: save.save_id }).then(res => {
        setSquadTeamLogo(res.data?.logo_url || localStorage.getItem(`team_logo_${squadTeamId}`) || null)
      }).catch(() => setSquadTeamLogo(null))
    } else {
      setSquadTeamLogo(null)
    }
    playerStatsAPI.getAll({ team_id: targetTeamId, world_id: save.save_id, ...(statsYear ? { year: statsYear } : {}) })
      .then(res => {
        const map = {}
        ;(Array.isArray(res.data) ? res.data : []).forEach(ps => {
          if (ps.player_id) map[ps.player_id] = ps.season_stats
        })
        setSquadStats(map)
      }).catch(console.error)
  }, [tab, save?.user_team_id, squadTeamId, statsYear])

  useEffect(() => {
    if (tab !== 'youth' || !save?.user_team_id) return
    youthAcademyAPI.get(save.user_team_id, save.world_id || save.save_id).then(res => setAcademy(res.data)).catch(console.error)
    setIntakeResult(null)
    setAcademyMsg('')
  }, [tab, save?.user_team_id])

  useEffect(() => {
    if (tab !== 'training' || !save?.save_id) return
    refreshSaveAndTrainingStatus().catch(console.error)
  }, [tab, save?.save_id])

  async function refreshSaveAndTrainingStatus() {
    if (!save?.save_id) return
    const saveRes = await saveAPI.update(save.save_id, { league_id: save.league_id })
    setSave(saveRes.data)
    const statusRes = await trainingAPI.status(
      saveRes.data.user_team_id,
      Number(saveRes.data.season) || 2026,
      Number(saveRes.data.current_round) || 1,
      saveRes.data.save_id,
    ).catch(() => ({ data: { available: true, already_trained: false } }))
    setTrainingStatus(statusRes.data)
  }

  async function handleLoad(id) {
    const res = await saveAPI.load(id)
    useMatchStore.getState().setActiveSave(res.data.save_id, res.data.league_id)
    navigate('save', { saveId: res.data.save_id })
  }

  async function handleDelete(id) {
    await saveAPI.delete(id)
    if (save?.save_id === id) setSave(null)
    await loadList()
  }

  async function handleManualSave() {
    if (!save?.save_id) return
    const res = await saveAPI.update(save.save_id, { league_id: save.league_id })
    setSave(res.data)
    setMessage('Save atualizado.')
    setTimeout(() => setMessage(''), 2000)
  }

  async function refreshRoster() {
    if (!save?.user_team_id) return
    const res = await teamsAPI.getPlayers(save.user_team_id, { world_id: save.save_id })
    if (res.data) setRoster(res.data)
  }

  function viewTeamSquad(teamId, teamName, teamLogo = null) {
    setSquadTeamId(teamId)
    setSquadTeamName(teamName)
    setSquadTeamLogo(teamLogo || localStorage.getItem(`team_logo_${teamId}`) || null)
    setSelectedSquadPlayerId(null)
    setStatsYear(null)
    setSquadStats({})
    setTab('squad')
  }

  function openContractModal(player, action = 'renew') {
    setContractModalPlayer(player)
    setContractAction(action)
    const displayedCurrent = displayWage(player.salary || 0, userTeamCountry)
    const floor = isWeeklyWageCountry(userTeamCountry) ? 3500 : 15000
    setContractSalary(Math.max(displayedCurrent, floor))
    setContractYears(1)
  }

  function terminationPenalty(player) {
    if (!player || player.status === 'emprestado') return 0
    const end = player.contract_end ? new Date(player.contract_end) : null
    if (!end || Number.isNaN(end.getTime()) || end <= new Date()) return 0
    const now = new Date()
    const months = Math.max(1, ((end.getFullYear() - now.getFullYear()) * 12) + end.getMonth() - now.getMonth())
    return Math.round(months * Number(player.salary || 0) * 4 * 0.5)
  }

  async function submitContractAction(event) {
    event?.preventDefault()
    if (!contractModalPlayer || !save?.user_team_id) return
    setContractSubmitting(true)
    try {
      const playerId = contractModalPlayer._id
      const payload = { team_id: save.user_team_id }
      const res = contractAction === 'renew'
        ? await playersAPI.renew(playerId, { ...payload, salary: wageToMonthly(contractSalary, userTeamCountry), years: Number(contractYears || 1) }, save.save_id)
        : await playersAPI.terminate(playerId, payload, save.save_id)
      setMessage(res.data?.message || 'Contrato atualizado.')
      setContractModalPlayer(null)
      await refreshRoster()
      setTimeout(() => setMessage(''), 2500)
    } catch (err) {
      setMessage(err.response?.data?.detail || 'Nao foi possivel atualizar o contrato.')
      setTimeout(() => setMessage(''), 3000)
    } finally {
      setContractSubmitting(false)
    }
  }

  async function handleToggleListedForLoan(player) {
    try {
      await transferAPI.setListedForLoan(player._id, !player.listed_for_loan, save?.world_id || save?.save_id)
      await refreshRoster()
    } catch (err) {
      setMessage(err.response?.data?.detail || 'Nao foi possivel atualizar a disponibilidade para emprestimo.')
      setTimeout(() => setMessage(''), 3000)
    }
  }

  async function handleToggleListedForTransfer(player) {
    try {
      await transferAPI.setListedForTransfer(player._id, !player.listed_for_transfer, save?.world_id || save?.save_id)
      await refreshRoster()
    } catch (err) {
      setMessage(err.response?.data?.detail || 'Nao foi possivel atualizar a disponibilidade para venda.')
      setTimeout(() => setMessage(''), 3000)
    }
  }

  async function handleTrainingChange(playerId, regimen) {
    await engineAPI.updateTraining(playerId, regimen, save?.world_id || save?.save_id)
    setRoster(prev => {
      if (!prev) return prev
      const update = player => player._id === playerId ? { ...player, training_regimen: regimen } : player
      return {
        ...prev,
        starters: (prev.starters ?? []).map(update),
        bench: (prev.bench ?? []).map(update),
        unavailable: (prev.unavailable ?? []).map(update),
      }
    })
  }

  function updateRosterPlayers(updater) {
    setRoster(prev => {
      if (!prev) return prev
      return {
        ...prev,
        starters: (prev.starters ?? []).map(updater),
        bench: (prev.bench ?? []).map(updater),
        unavailable: (prev.unavailable ?? []).map(updater),
      }
    })
  }

  async function handleSuggestTraining() {
    const players = [...(roster?.starters ?? []), ...(roster?.bench ?? []), ...(roster?.unavailable ?? [])]
    const updates = {}
    players.forEach(player => {
      updates[player._id] = player.age > 30 ? 'LIGHT' : player.age <= 21 ? 'HEAVY' : 'BALANCED'
    })
    updateRosterPlayers(player => ({ ...player, training_regimen: updates[player._id] || player.training_regimen || 'BALANCED' }))
    await Promise.all(players.map(player => engineAPI.updateTraining(player._id, updates[player._id], save?.world_id || save?.save_id).catch(() => null)))
    setMessage('Treinos sugeridos pela comissao.')
    setTimeout(() => setMessage(''), 2000)
  }

  function runTrainingLoading() {
    const messages = [
      '[Fisiologia] Analisando desgaste muscular e minutagem do ultimo jogo...',
      '[Comissao] Separando relatorios de desempenho e notas dos atletas...',
      '[DM] Avaliando capacidade de regeneracao dos jogadores acima de 30 anos...',
      '[Preparacao] Aplicando carga de intensidade personalizada para as promessas...',
      '[Tatico] Consolidando relatorios de evolucao tecnica da semana...',
    ]
    setTrainingProgress(0)
    setTrainingText(messages[0])
    return new Promise(resolve => {
      let tick = 0
      const timer = setInterval(() => {
        tick += 1
        setTrainingProgress(Math.min(100, tick * 10))
        if (tick % 2 === 0) setTrainingText(messages[Math.floor(Math.random() * messages.length)])
        if (tick >= 10) {
          clearInterval(timer)
          resolve()
        }
      }, 1000)
    })
  }

  async function handleStartTraining() {
    if (!save?.user_team_id || trainingLoading || !trainingStatus.available) return
    const players = [...(roster?.starters ?? []), ...(roster?.bench ?? []), ...(roster?.unavailable ?? [])]
    const regimens = Object.fromEntries(players.map(p => [p._id, p.training_regimen || 'BALANCED']))
    setTrainingLoading(true)
    setTrainingResults(null)
    try {
      const [res] = await Promise.all([
        trainingAPI.process({
          team_id: save.user_team_id,
          world_id: save.save_id,
          current_season: Number(save.season) || 2026,
          current_round: Number(save.current_round) || 1,
          regimens,
        }),
        runTrainingLoading(),
      ])
      setTrainingResults(res.data.results ?? [])
      setTrainingStatus({ available: false, already_trained: true, training_id: res.data.training_id })
      const refreshed = await teamsAPI.getPlayers(save.user_team_id, { world_id: save.save_id }).catch(() => ({ data: null }))
      if (refreshed.data) setRoster(refreshed.data)
    } catch (error) {
      if (error?.response?.status === 409) {
        setTrainingStatus({ available: false, already_trained: true })
        setMessage('Treino ja realizado nesta rodada.')
        setTimeout(() => setMessage(''), 2200)
      } else {
        throw error
      }
    } finally {
      setTrainingLoading(false)
    }
  }

  const btnBase = {
    cursor: 'pointer',
    fontFamily: 'var(--font-display)',
    fontWeight: 800,
    textTransform: 'uppercase',
    letterSpacing: '0.1em',
    borderRadius: 6,
    border: '1px solid rgba(255,255,255,0.1)',
  }

  if (loading) {
    return <div style={{ minHeight: '100vh', background: 'var(--bg-primary)', color: 'var(--text-primary)', padding: 24 }}>Carregando save...</div>
  }

  const activeGroupId = openMenu || NAV_GROUPS.find(group => (
    group.id === 'competicao' ? tab === 'league' : group.items.some(item => item.id === tab)
  ))?.id || 'time'
  const activeGroup = NAV_GROUPS.find(group => group.id === activeGroupId) || NAV_GROUPS[0]
  const activeGroupItems = activeGroup.items.filter(item => !item.onlyWhenPendingMatch || matchState?.hasUnplayedMatch)
  const headerDate = gameState?.current_date ? new Date(gameState.current_date) : null
  const headerWeekday = headerDate
    ? headerDate.toLocaleDateString('pt-BR', { weekday: 'short' }).replace('.', '').replace(/^\w/, c => c.toUpperCase())
    : null
  const canGoBack = navIndexRef.current > 0
  const canGoForward = navIndexRef.current < navHistoryRef.current.length - 1
  const navDivider = <div style={{ width: 1, height: 22, background: 'rgba(255,255,255,0.12)' }} />

  return (
    <div style={{ minHeight: '100vh', background: 'var(--bg-primary)', color: 'var(--text-primary)' }}>
      <div style={{ background: '#0b0b0d' }}>
        {/* Linha 1: navegacao + escudo + menus | data, moeda, notificacoes, salvar, sair, acao principal */}
        <div style={{
          height: 44, display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          padding: '0 16px', borderBottom: '1px solid rgba(255,255,255,0.12)', gap: 12,
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
            <button onClick={() => navigate('menu')} title="Voltar ao menu" style={{
              ...btnBase, width: 30, height: 30, padding: 0, display: 'grid', placeItems: 'center',
              background: 'transparent', color: 'var(--text-muted)', border: 'none', fontSize: 14,
            }}>
              ☰
            </button>
            <button onClick={() => goNavHistory(-1)} disabled={!canGoBack} title="Voltar" style={{
              ...btnBase, width: 26, height: 26, padding: 0, display: 'grid', placeItems: 'center',
              background: 'transparent', color: canGoBack ? 'var(--text-secondary)' : 'rgba(255,255,255,0.15)',
              border: 'none', fontSize: 14, cursor: canGoBack ? 'pointer' : 'default',
            }}>
              ‹
            </button>
            <button onClick={() => goNavHistory(1)} disabled={!canGoForward} title="Avançar" style={{
              ...btnBase, width: 26, height: 26, padding: 0, display: 'grid', placeItems: 'center',
              background: 'transparent', color: canGoForward ? 'var(--text-secondary)' : 'rgba(255,255,255,0.15)',
              border: 'none', fontSize: 14, cursor: canGoForward ? 'pointer' : 'default',
            }}>
              ›
            </button>

            {save && (
              <>
                {navDivider}
                <div style={{
                  width: 28, height: 28, display: 'grid', placeItems: 'center', flexShrink: 0,
                  fontFamily: 'var(--font-display)', color: 'var(--text-muted)', fontWeight: 900, fontSize: 13,
                }}>
                  {teamLogoUrl
                    ? <img src={teamLogoUrl} alt="" style={{ width: '100%', height: '100%', objectFit: 'contain' }} onError={() => setTeamLogoUrl(null)} />
                    : (save?.user_team_name?.[0] ?? 'S')
                  }
                </div>
                {navDivider}
              </>
            )}

            <div ref={navRef} style={{ display: 'flex', gap: 4, minWidth: 0 }}>
              {NAV_GROUPS.map(group => {
                const items = group.items.filter(item => !item.onlyWhenPendingMatch || matchState?.hasUnplayedMatch)
                if (items.length === 0) return null
                const isActiveGroup = activeGroupId === group.id
                return (
                  <button
                    key={group.id}
                    onClick={() => setOpenMenu(group.id)}
                    style={{
                      ...btnBase, padding: '6px 12px', fontSize: 13,
                      background: 'transparent', border: 'none',
                      color: isActiveGroup ? 'var(--text-primary)' : 'var(--text-muted)',
                    }}
                  >
                    {group.label}
                  </button>
                )
              })}
            </div>
          </div>

          {save && (
            <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexShrink: 0 }}>
              {headerDate && (
                <>
                  <span style={{ fontFamily: 'var(--font-display)', fontSize: 12, color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                    {headerDate.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' })}
                    {' '}· {headerWeekday}
                  </span>
                  {navDivider}
                </>
              )}

              <button
                onClick={() => {
                  const next = currency === 'EUR' ? 'BRL' : 'EUR'
                  setCurrency(next)
                  if (save?.save_id) saveAPI.setDisplayCurrency(save.save_id, next).catch(() => {})
                }}
                title="Moeda de exibicao dos valores"
                style={{
                  ...btnBase, padding: '6px 10px', fontFamily: 'var(--font-display)', fontSize: 12,
                  background: 'transparent', color: 'var(--text-secondary)', border: 'none',
                }}
              >
                {currency === 'EUR' ? '€ EUR' : 'R$ BR'}
              </button>

              <button
                onClick={() => { setTab('notifications') }}
                title="Notificações"
                style={{
                  ...btnBase, position: 'relative', width: 30, height: 30, padding: 0,
                  display: 'grid', placeItems: 'center', fontSize: 14,
                  background: 'transparent', border: 'none',
                  color: tab === 'notifications' ? '#3b82f6' : 'var(--text-secondary)',
                }}
              >
                🔔
                {unreadNotifications > 0 && (
                  <span style={{
                    position: 'absolute', top: -2, right: -2,
                    minWidth: 15, height: 15, padding: '0 3px',
                    borderRadius: 999, background: '#ef5350', color: '#fff',
                    fontSize: 9, fontWeight: 900, lineHeight: '15px',
                    display: 'inline-block', textAlign: 'center',
                  }}>
                    {unreadNotifications}
                  </span>
                )}
              </button>

              {navDivider}

              <button onClick={handleManualSave} style={{
                ...btnBase, padding: '6px 12px', fontSize: 12, background: 'transparent', color: 'var(--text-secondary)', border: 'none',
              }}>
                Salvar
              </button>
              <button onClick={() => {
                useMatchStore.getState().clearActiveSave()
                navigate('menu')
              }} style={{
                ...btnBase, padding: '6px 12px', fontSize: 12, background: 'transparent', color: '#ef5350', border: 'none',
              }}>
                Sair
              </button>

              {navDivider}

              {matchState?.hasUnplayedMatch && matchState?.canPlay && save.manager?.employed ? (
                <>
                  <button
                    onClick={() => matchState.canPlay && navigate('tactics', { leagueId: matchState.leagueId, roundNumber: matchState.roundNumber, saveId: save.save_id })}
                    disabled={!matchState.canPlay}
                    style={{
                      ...btnBase, padding: '8px 16px', fontSize: 12,
                      background: matchState.canPlay ? 'linear-gradient(90deg, #1e3a8a, #3b82f6)' : 'rgba(255,255,255,0.07)',
                      color: matchState.canPlay ? '#ffffff' : 'var(--text-muted)',
                      border: 'none', cursor: matchState.canPlay ? 'pointer' : 'not-allowed',
                    }}
                  >
                    ▶ Jogar Partida
                  </button>
                  <button
                    onClick={handleSimulateMatch}
                    disabled={!matchState.canPlay || simulatingMatch}
                    style={{
                      ...btnBase, padding: '8px 16px', fontSize: 12,
                      background: 'var(--bg-card)',
                      color: (!matchState.canPlay || simulatingMatch) ? 'var(--text-muted)' : 'var(--text-primary)',
                      border: '1px solid rgba(255,255,255,0.12)',
                      cursor: (!matchState.canPlay || simulatingMatch) ? 'not-allowed' : 'pointer',
                    }}
                  >
                    {simulatingMatch ? 'Simulando...' : '⏭ Simular Partida'}
                  </button>
                </>
              ) : (
                <button onClick={advanceDay} disabled={advancingDay} style={{
                  ...btnBase, padding: '8px 18px', fontSize: 12,
                  background: advancingDay ? 'rgba(255,255,255,0.08)' : 'linear-gradient(90deg, #1e3a8a, #3b82f6)',
                  color: advancingDay ? 'var(--text-muted)' : '#ffffff',
                  border: 'none', cursor: advancingDay ? 'not-allowed' : 'pointer',
                }}>
                  {advancingDay ? 'Avançando...' : 'Próximo Dia'}
                </button>
              )}
            </div>
          )}
        </div>

        {/* Linha 2: subitens do menu ativo */}
        <div style={{
          height: 36, display: 'flex', alignItems: 'center', gap: 20,
          padding: '0 16px', borderBottom: '1px solid rgba(255,255,255,0.12)', background: '#111113',
        }}>
          {activeGroupItems.map(item => {
            const itemActive = activeGroup.id === 'competicao'
              ? tab === 'league' && leagueReturnTab === item.leagueTab
              : tab === item.id
            return (
              <button
                key={item.id}
                onClick={() => openSection(activeGroup.id, item)}
                style={{
                  ...btnBase, padding: '8px 0', fontSize: 13, textTransform: 'none', letterSpacing: 0,
                  background: 'transparent', border: 'none', borderRadius: 0,
                  borderBottom: itemActive ? '2px solid #3b82f6' : '2px solid transparent',
                  color: itemActive ? 'var(--text-primary)' : 'var(--text-muted)', fontWeight: itemActive ? 800 : 600,
                }}
              >
                {item.label}
              </button>
            )
          })}
        </div>

        {message && <div style={{ padding: '8px 16px', color: '#00e676', fontSize: 12, borderBottom: '1px solid rgba(255,255,255,0.12)' }}>{message}</div>}
      </div>

      {tab === 'league' && save && (
        <LeaguePage
          key={`${leagueReturnTab}-${leagueRefreshKey}`}
          navigate={navigate}
          embedded
          initialLeagueId={save.league_id}
          initialTab={leagueReturnTab}
          saveId={save.save_id}
          onSaveUpdated={setSave}
          onViewTeamSquad={viewTeamSquad}
          onMatchStateChange={setMatchState}
        />
      )}

      {tab === 'squad' && (() => {
        const isOpponent = !!squadTeamId
        const cellMuted = { color: 'var(--text-muted)', fontSize: 13 }
        const cellNum  = { fontFamily: 'var(--font-display)', fontWeight: 700, fontSize: 14 }
        const allSquadPlayers = [
          ...(roster?.starters ?? []),
          ...(roster?.bench ?? []),
          ...(roster?.unavailable ?? []),
        ]
        const ROLE_LABELS = {
          traditional: 'Tradicional', traditional_keeper: 'Goleiro Tradicional', sweeper_keeper: 'Líbero-goleiro', distributor: 'Distribuidor',
          stopper: 'Stopper', libero: 'Líbero', ball_playing: 'Zagueiro Construtor', no_nonsense: 'Linha Dura',
          full_back: 'Lateral', wing_back: 'Ala', attacking_fullback: 'Lateral Ofensivo', defensive_fullback: 'Lateral Defensivo', inverted_fullback: 'Lateral Invertido',
          anchor: 'Âncora', defensive: 'Volante Defensivo', ball_winner: 'Marcador', deep_lying_playmaker: 'Armador Recuado', box_to_box: 'Box-to-Box',
          ritmista: 'Ritmista', advanced_playmaker: 'Armador Avançado', armador_ofensivo: 'Armador Ofensivo', shadow_striker: 'Segundo Atacante',
          advanced_forward: 'Atacante Avançado', poacher: 'Oportunista', inside_forward: 'Ponta Invertido', winger: 'Ponta', target_man: 'Pivô', false_nine: 'Falso 9', wide_forward: 'Atacante Aberto',
        }
        const roleLabel = role => ROLE_LABELS[role] || (role ? String(role).replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase()) : '-')
        const POSITION_GROUPS = [
          { id: 'ALL', label: 'Todos', positions: null },
          { id: 'GOL', label: 'GOL', positions: ['GK'] },
          { id: 'ZAG', label: 'ZAG', positions: ['CB'] },
          { id: 'LAT', label: 'LAT', positions: ['LB', 'RB'] },
          { id: 'VOL', label: 'VOL', positions: ['CDM'] },
          { id: 'MEI', label: 'MEI', positions: ['CM', 'CAM'] },
          { id: 'ATA', label: 'ATA', positions: ['LW', 'RW', 'ST'] },
        ]
        const moraleColor = morale => moraleLevel(morale).color
        const valueTrend = player => {
          if (player.market_value_trend === 'up') return { icon: '↑', color: '#00e676' }
          if (player.market_value_trend === 'down') return { icon: '↓', color: '#ef5350' }
          return { icon: '→', color: '#b0bec5' }
        }
        const formatContractEnd = value => {
          if (!value) return null
          const end = new Date(value)
          if (Number.isNaN(end.getTime())) return null
          return end.toLocaleDateString('pt-BR', { month: 'short', year: 'numeric' })
        }
        const refNow = gameState?.current_date ? new Date(gameState.current_date) : new Date()
        const isContractSoon = value => {
          if (!value) return false
          const end = new Date(value)
          if (Number.isNaN(end.getTime())) return false
          const months = (end.getTime() - refNow.getTime()) / (1000 * 60 * 60 * 24 * 30)
          return months >= 0 && months <= 6
        }
        const ratingStars = value => {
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
        const StarRating = ({ value }) => {
          const pct = (ratingStars(value) / 5) * 100
          return (
            <span title={String(Math.round(Number(value) || 0))} style={{ position: 'relative', display: 'inline-block', fontSize: 13, lineHeight: 1, letterSpacing: 1, cursor: 'default' }}>
              <span style={{ color: 'rgba(255,255,255,0.14)' }}>★★★★★</span>
              <span style={{ position: 'absolute', top: 0, left: 0, overflow: 'hidden', width: `${pct}%`, whiteSpace: 'nowrap', color: '#c9a227' }}>★★★★★</span>
            </span>
          )
        }

        const COLW = '190px 60px 150px 56px 110px 100px 100px 80px 100px 100px 100px 110px'
        const COLUMNS = [
          { key: 'name',          label: 'Nome' },
          { key: 'position',      label: 'Pos.' },
          { key: 'tactical_role', label: 'Função' },
          { key: 'age',           label: 'Idade' },
          { key: 'nationality',   label: 'País' },
          { key: 'overall',       label: 'Qualidade' },
          { key: 'potential',     label: 'Potencial' },
          { key: 'minutes',       label: 'Minutos' },
          { key: 'morale',        label: 'Moral' },
          { key: 'market_value',  label: 'Valor' },
          { key: 'salary',        label: `Salário ${wageLabel(userTeamCountry)}` },
          { key: 'contract_end',  label: 'Contrato' },
        ]
        const sortValue = (p, key) => {
          const st = squadStats[p._id] || {}
          switch (key) {
            case 'name': return (p.name || '').toLowerCase()
            case 'position': return p.position || ''
            case 'tactical_role': return roleLabel(p.tactical_role)
            case 'age': return Number(p.age || 0)
            case 'nationality': return p.nationality || ''
            case 'overall': return Number(p.overall || 0)
            case 'potential': return Number(p.potential || 0)
            case 'minutes': return Number(st.minutes_played ?? 0)
            case 'morale': return Number(p.morale ?? Math.round(Number(p.moral || 6.5) * 10))
            case 'market_value': return Number(p.market_value || 0)
            case 'salary': return Number(p.salary || 0)
            case 'contract_end': return p.contract_end ? new Date(p.contract_end).getTime() : 0
            default: return 0
          }
        }
        const toggleSort = key => setSquadSort(s => (s.key === key ? { key, dir: -s.dir } : { key, dir: 1 }))

        const activeGroup = POSITION_GROUPS.find(g => g.id === squadPositionFilter) || POSITION_GROUPS[0]
        const filteredPlayers = allSquadPlayers.filter(p => !activeGroup.positions || activeGroup.positions.includes(String(p.position || '').toUpperCase()))
        const sortedPlayers = [...filteredPlayers].sort((a, b) => {
          if (!squadSort.key) return 0
          const av = sortValue(a, squadSort.key)
          const bv = sortValue(b, squadSort.key)
          if (typeof av === 'string') return av.localeCompare(bv) * squadSort.dir
          return (av - bv) * squadSort.dir
        })

        const renderTable = players => !players.length ? null : [
          <div key="cols" style={{
            display: 'grid', gridTemplateColumns: COLW,
            padding: '8px 16px', gap: 0,
            background: '#16161a',
            position: 'sticky', top: 0, zIndex: 2,
            color: '#9aa0a6', fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.08em',
          }}>
            {COLUMNS.map((col, i) => (
              <span
                key={col.key}
                onClick={() => toggleSort(col.key)}
                style={{
                  cursor: 'pointer', userSelect: 'none',
                  position: col.key === 'name' ? 'sticky' : undefined,
                  left: col.key === 'name' ? 0 : undefined,
                  background: col.key === 'name' ? '#16161a' : 'transparent',
                  paddingLeft: col.key === 'name' ? 28 : (i > 0 ? 4 : 0),
                }}
              >
                {col.label}{squadSort.key === col.key ? (squadSort.dir === 1 ? ' ▲' : ' ▼') : ''}
              </span>
            ))}
          </div>,
          ...players.map((p, idx) => {
            const isSelected = selectedSquadPlayerId === p._id
            const isLoan = p.status === 'emprestado'
            const loanFrom = p.loan_from_team_name || p.origin_team_name || p.loan_club || ''
            const loanEnd = (p.loan_end || p.contract_end)
              ? new Date(p.loan_end || p.contract_end).toLocaleDateString('pt-BR', { month: 'short', year: 'numeric' })
              : null
            const contractEnd = formatContractEnd(p.contract_end)
            const st = squadStats[p._id] || {}
            const jogos   = st.matches_played ?? 0
            const minutos = st.minutes_played ?? 0
            const nota    = st.rating_average ?? 0
            const notaColor = nota >= 7 ? '#00e676' : nota >= 6 ? '#ffd740' : nota > 0 ? '#ef9a9a' : null
            const gols    = st.goals ?? 0
            const ass     = st.assists ?? 0
            const am      = st.yellow_cards ?? 0
            const av      = st.red_cards ?? 0
            const num     = p.jersey_number || 0
            const morale = Number(p.morale ?? Math.round(Number(p.moral || 6.5) * 10))
            const trend = valueTrend(p)
            const contractSoon = isContractSoon(p.contract_end)
            const status = p.is_injured
              ? { label: 'Lesionado', color: '#ef5350' }
              : p.unavailable_reason
                ? { label: 'Suspenso', color: '#ff8a65' }
                : null
            const zebraBg = idx % 2 === 0 ? '#101014' : '#0b0b0f'
            const rowBg = isSelected ? '#1a1a1f' : zebraBg
            const stickyBg = rowBg
            const rows = [
              <div
                key={p._id}
                onClick={() => setSelectedSquadPlayerId(isSelected ? null : p._id)}
                style={{
                  display: 'grid', gridTemplateColumns: COLW,
                  alignItems: 'center', padding: '7px 16px',
                  borderBottom: isSelected ? 'none' : '1px solid rgba(255,255,255,0.04)',
                  cursor: 'pointer',
                  background: rowBg,
                  gap: 0,
                  fontSize: 14,
                  color: '#e8e8ea',
                  transition: 'background 0.1s',
                }}
              >
                <div style={{ position: 'sticky', left: 0, background: stickyBg, display: 'flex', alignItems: 'center', gap: 8, minWidth: 0, paddingRight: 8 }}>
                  <div style={{ minWidth: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                      <span style={{ fontSize: 14, fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{p.name}</span>
                      {status && (
                        <span style={{ fontSize: 10, color: status.color, border: `1px solid ${status.color}55`, borderRadius: 999, padding: '1px 6px', flexShrink: 0 }}>{status.label}</span>
                      )}
                    </div>
                    {isLoan && (
                      <div style={{ fontSize: 11, color: '#b0b0b5', fontFamily: 'var(--font-display)' }}>
                        {loanFrom || 'Emprestado'}{loanEnd ? ` · ${loanEnd}` : ''}
                      </div>
                    )}
                  </div>
                </div>
                <span style={{ ...cellMuted, color: '#9aa0a6', fontSize: 13, paddingLeft: 4 }}>{p.position}</span>
                <span style={{ ...cellMuted, color: '#9aa0a6', fontSize: 13, paddingLeft: 4, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{roleLabel(p.tactical_role)}</span>
                <span style={{ ...cellMuted, color: '#9aa0a6', fontSize: 13, paddingLeft: 4 }}>{p.age ?? '-'}</span>
                <span style={{ ...cellMuted, color: '#9aa0a6', fontSize: 13, paddingLeft: 4, display: 'flex', alignItems: 'center', gap: 6 }}>
                  <FlagBadge code={p.nationality_code} nationality={p.nationality} />
                  {(p.nationality_code || '').toUpperCase() || '-'}
                </span>
                <span style={{ paddingLeft: 4 }}><StarRating value={p.overall} /></span>
                <span style={{ paddingLeft: 4 }}><StarRating value={p.potential} /></span>
                <span style={{ ...cellNum, color: '#e8e8ea', paddingLeft: 4 }}>{(squadStats[p._id]?.minutes_played ?? 0) > 0 ? squadStats[p._id].minutes_played : '-'}</span>
                <span title={`${moraleLevel(morale).label} (${morale}%)`} style={{ display: 'flex', alignItems: 'center', minWidth: 0, paddingLeft: 4 }}>
                  <span style={{ width: 40, height: 3, borderRadius: 999, background: 'rgba(255,255,255,0.1)', overflow: 'hidden', display: 'inline-block' }}>
                    <span style={{ display: 'block', height: '100%', width: `${Math.max(0, Math.min(100, morale))}%`, background: moraleLevel(morale).color }} />
                  </span>
                </span>
                <span style={{ ...cellNum, color: '#e8e8ea', whiteSpace: 'nowrap' }}>{money(p.market_value)}</span>
                <span style={{ ...cellNum, color: '#e8e8ea', whiteSpace: 'nowrap' }}>{money(displayWage(p.salary, userTeamCountry))}</span>
                <span style={{ ...cellNum, color: contractSoon ? '#ffd740' : '#9aa0a6', whiteSpace: 'nowrap' }}>{contractEnd || '-'}</span>
              </div>,
            ]
            if (isSelected) {
              const attributes = p.attributes || {}
              const passing = Number(attributes.passing ?? 0)
              const tackling = Number(attributes.tackling ?? 0)
              const defending = Number(attributes.defending ?? 0)
              const dribbling = Number(attributes.dribbling ?? 0)
              const pace = Number(attributes.pace ?? 0)
              const physical = Number(attributes.physical ?? 0)
              const composure = Number(attributes.composure ?? 0)
              const potential = Number(p.potential ?? 0)
              const growthRate = Number(p.growth_rate ?? 0)
              const passesAttempted = Number(st.passes_attempted ?? 0)
              const passesCompleted = Number(st.passes_completed ?? 0)
              const wrongPasses = Math.max(0, passesAttempted - passesCompleted)
              const passAccuracy = passesAttempted > 0 ? ((passesCompleted / passesAttempted) * 100) : 0
              const tacklesCompleted = Number(st.tackles_completed ?? 0)
              const foulsCommitted = Number(st.fouls_committed ?? 0)
              const shots = Number(st.shots ?? 0)
              const rating = Number(st.rating_average ?? 0)
              const goals = Number(st.goals ?? 0)
              const assists = Number(st.assists ?? 0)

              rows.push(
                <div key={`${p._id}-exp`} style={{
                  padding: '12px 16px 12px 60px',
                  borderBottom: '1px solid rgba(255,255,255,0.04)',
                  display: 'flex', flexDirection: 'column', gap: 12,
                  background: 'rgba(255,255,255,0.03)',
                }}>
                  <div style={{ display: 'flex', gap: 16, alignItems: 'center', flexWrap: 'wrap' }}>
                    <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                      Moral: <span style={{ color: moraleColor(morale), fontFamily: 'var(--font-display)', fontWeight: 900, marginLeft: 4 }}>{morale}%</span>
                    </span>
                    <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>{p.position}</span>
                    <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                      Perfil: <span style={{ color: '#3b82f6', fontFamily: 'var(--font-display)', fontWeight: 900, marginLeft: 4 }}>{Math.round(p.overall || 0)}</span>
                    </span>
                    {potential > 0 && (
                      <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                        Potencial: <span style={{ color: '#69f0ae', fontFamily: 'var(--font-display)', fontWeight: 900, marginLeft: 4 }}>{potential}</span>
                      </span>
                    )}
                    {contractEnd && (
                      <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                        Contrato: <span style={{ color: '#ffd740', fontFamily: 'var(--font-display)', fontWeight: 900, marginLeft: 4 }}>{contractEnd}</span>
                      </span>
                    )}
                    <span style={{ fontSize: 11, color: trend.color, fontFamily: 'var(--font-display)', fontWeight: 800 }}>
                      {trend.icon} {money(p.market_value)}
                    </span>
                    {!isOpponent && (
                      <div style={{ marginLeft: 'auto', display: 'flex', gap: 8 }}>
                        {isLoan
                          ? <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>Emprestado — sem ações de contrato</span>
                          : <>
                            <button onClick={e => { e.stopPropagation(); openContractModal(p, 'renew') }} style={{
                              ...btnBase, padding: '5px 14px', fontSize: 10,
                              background: 'rgba(59,130,246,0.1)', color: '#3b82f6', borderColor: 'rgba(59,130,246,0.25)',
                            }}>Renovar</button>
                            <button onClick={e => { e.stopPropagation(); openContractModal(p, 'terminate') }} style={{
                              ...btnBase, padding: '5px 14px', fontSize: 10,
                              background: 'rgba(239,83,80,0.08)', color: '#ef9a9a', borderColor: 'rgba(239,83,80,0.22)',
                            }}>Rescindir</button>
                            <button
                              onClick={e => { e.stopPropagation(); handleToggleListedForLoan(p) }}
                              title="Sinaliza a outros clubes que o jogador pode ser emprestado"
                              style={{
                                ...btnBase, padding: '5px 14px', fontSize: 10,
                                background: p.listed_for_loan ? 'rgba(255,215,64,0.14)' : 'rgba(255,255,255,0.04)',
                                color: p.listed_for_loan ? '#ffd740' : 'var(--text-muted)',
                                borderColor: p.listed_for_loan ? 'rgba(255,215,64,0.35)' : 'rgba(255,255,255,0.1)',
                              }}
                            >{p.listed_for_loan ? 'Disponível p/ Empréstimo ✓' : 'Disponibilizar p/ Empréstimo'}</button>
                            <button
                              onClick={e => { e.stopPropagation(); handleToggleListedForTransfer(p) }}
                              disabled={!p.listed_for_transfer && p.listed_for_loan}
                              title={p.listed_for_loan ? 'Retire do empréstimo pra poder listar pra venda' : 'Coloca o jogador à venda no mercado'}
                              style={{
                                ...btnBase, padding: '5px 14px', fontSize: 10,
                                background: p.listed_for_transfer ? 'rgba(239,154,154,0.14)' : 'rgba(255,255,255,0.04)',
                                color: p.listed_for_transfer ? '#ef9a9a' : 'var(--text-muted)',
                                borderColor: p.listed_for_transfer ? 'rgba(239,154,154,0.35)' : 'rgba(255,255,255,0.1)',
                                opacity: (!p.listed_for_transfer && p.listed_for_loan) ? 0.5 : 1,
                                cursor: (!p.listed_for_transfer && p.listed_for_loan) ? 'not-allowed' : 'pointer',
                              }}
                            >{p.listed_for_transfer ? 'À Venda ✓ (Retirar)' : 'Colocar à Venda'}</button>
                          </>
                        }
                      </div>
                    )}
                  </div>

                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(110px, 1fr))', gap: 8 }}>
                    {[
                      ['Passe', passing],
                      ['Desarme', tackling],
                      ['Defesa', defending],
                      ['Drible', dribbling],
                      ['Pace', pace],
                      ['Físico', physical],
                      ['Cérebro', composure],
                    ].map(([label, value]) => (
                      <div key={label} style={{
                        background: 'rgba(0,0,0,0.22)', border: '1px solid rgba(255,255,255,0.08)',
                        borderRadius: 6, padding: '8px 10px', minHeight: 58,
                      }}>
                        <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 5 }}>{label}</div>
                        <div style={{ fontFamily: 'var(--font-display)', fontWeight: 900, fontSize: 18, color: '#3b82f6' }}>{Math.round(Number(value || 0))}</div>
                      </div>
                    ))}
                  </div>

                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 8 }}>
                    <div style={{ background: 'rgba(0,0,0,0.22)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 6, padding: '8px 10px' }}>
                      <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 4 }}>Passe</div>
                      <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800, color: '#69f0ae', fontSize: 13 }}>
                        {passesAttempted > 0 ? `${passesCompleted} certos / ${wrongPasses} errados` : 'Sem registro'}
                      </div>
                      <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 4 }}>{passesAttempted > 0 ? `${passAccuracy.toFixed(1)}% de precisão` : 'Nenhum passe registrado'}</div>
                    </div>
                    <div style={{ background: 'rgba(0,0,0,0.22)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 6, padding: '8px 10px' }}>
                      <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 4 }}>Desarmes</div>
                      <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800, color: '#ffd740', fontSize: 13 }}>{tacklesCompleted} desarmes</div>
                      <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 4 }}>{foulsCommitted} faltas cometidas</div>
                    </div>
                    <div style={{ background: 'rgba(0,0,0,0.22)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 6, padding: '8px 10px' }}>
                      <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 4 }}>Evolução</div>
                      <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800, color: '#3b82f6', fontSize: 13 }}>{potential > 0 ? `${potential} potencial` : 'Sem potencial cadastrado'}</div>
                      <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 4 }}>{growthRate > 0 ? `Crescimento: ${growthRate.toFixed(2)}/mês` : 'Sem projeção de crescimento'}</div>
                    </div>
                    <div style={{ background: 'rgba(0,0,0,0.22)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 6, padding: '8px 10px' }}>
                      <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 4 }}>Temporada</div>
                      <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800, color: '#3b82f6', fontSize: 13 }}>{jogos} jogos • {minutos} min</div>
                      <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 4 }}>{rating > 0 ? `Nota média ${rating.toFixed(1)} • ${gols} gol(s) • ${assists} assist.` : 'Ainda sem dados da temporada'}</div>
                    </div>
                  </div>
                </div>
              )
            }
            return rows
          }).flat(),
        ]

        return (
          <div style={{ maxWidth: 1320, margin: '0 auto', padding: 24, background: '#0b0b0f' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16, flexWrap: 'wrap', gap: 10 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                {isOpponent && (
                  <button
                    onClick={() => { setSquadTeamId(null); setSquadTeamName(null); setSquadTeamLogo(null); setLeagueReturnTab('standings'); setTab('league') }}
                    style={{ ...btnBase, padding: '6px 14px', fontSize: 14, background: '#16161a', color: '#9aa0a6', borderColor: 'rgba(255,255,255,0.1)' }}
                  >← Classificação</button>
                )}
                {isOpponent && squadTeamLogo && (
                  <img
                    src={squadTeamLogo}
                    alt=""
                    style={{ width: 35, height: 35, objectFit: 'contain', flexShrink: 0 }}
                    onError={e => { e.currentTarget.style.display = 'none' }}
                  />
                )}
                <h2 style={{ fontFamily: 'var(--font-display)', fontSize: 18, textTransform: 'uppercase', margin: 0, color: '#fff' }}>
                  {isOpponent && squadTeamName ? squadTeamName : 'Elenco'}
                </h2>
                <span style={{ fontSize: 14, color: '#9aa0a6' }}>{allSquadPlayers.length} jogador{allSquadPlayers.length === 1 ? '' : 'es'}</span>
              </div>
              {!isOpponent && (
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span style={{ fontSize: 14, color: '#9aa0a6', fontFamily: 'var(--font-display)', textTransform: 'uppercase', letterSpacing: '0.08em' }}>Temporada:</span>
                  {[null, 2026].map(y => (
                    <button key={y ?? 'atual'} onClick={() => { setStatsYear(y); setSelectedSquadPlayerId(null) }} style={{
                      ...btnBase, fontSize: 13, padding: '4px 12px',
                      background: '#16161a',
                      color: statsYear === y ? '#fff' : '#9aa0a6',
                      borderColor: statsYear === y ? 'rgba(255,255,255,0.4)' : 'rgba(255,255,255,0.08)',
                    }}>{y === null ? 'Atual' : y}</button>
                  ))}
                </div>
              )}
            </div>

            <div style={{ display: 'flex', gap: 6, marginBottom: 14, flexWrap: 'wrap' }}>
              {POSITION_GROUPS.map(g => (
                <button key={g.id} onClick={() => setSquadPositionFilter(g.id)} style={{
                  ...btnBase, fontSize: 13, padding: '6px 14px',
                  background: '#16161a',
                  color: squadPositionFilter === g.id ? '#fff' : '#9aa0a6',
                  borderColor: squadPositionFilter === g.id ? 'rgba(255,255,255,0.4)' : 'rgba(255,255,255,0.1)',
                }}>{g.label}</button>
              ))}
            </div>

            <div style={{ overflowX: 'auto', maxHeight: '70vh', overflowY: 'auto', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, background: '#0b0b0f' }}>
              <div style={{ minWidth: 1180 }}>
                {renderTable(sortedPlayers)}
              </div>
            </div>
          </div>
        )
      })()}

      {tab === 'youth' && (() => {
        const LEVELS = ['basico', 'adequado', 'bom', 'excelente', 'top']
        const LEVEL_LABELS = { basico: 'Básico', adequado: 'Adequado', bom: 'Bom', excelente: 'Excelente', top: 'World-Class' }
        const LEVEL_COLOR = { basico: '#78909c', adequado: '#42a5f5', bom: '#66bb6a', excelente: '#ffa726', top: '#ef5350' }
        const allLevels = academy?.all_levels || {}
        const currentLevel = academy?.level || 'basico'
        const currentIdx = LEVELS.indexOf(currentLevel)

        async function handleUpgrade(toLevel) {
          if (academyLoading) return
          setAcademyLoading(true)
          setAcademyMsg('')
          try {
            const res = await youthAcademyAPI.upgrade(save.user_team_id, toLevel, save.world_id || save.save_id)
            setAcademy(res.data.academy)
            setAcademyMsg(`Upgrade realizado! Custo: R$ ${res.data.upgrade_cost.toLocaleString('pt-BR')}`)
          } catch (err) {
            setAcademyMsg(err.response?.data?.detail || 'Erro ao fazer upgrade.')
          } finally {
            setAcademyLoading(false)
            setTimeout(() => setAcademyMsg(''), 3000)
          }
        }

        async function handleIntake() {
          if (academyLoading) return
          setAcademyLoading(true)
          setAcademyMsg('')
          setIntakeResult(null)
          try {
            const season = Number(save?.season || 2027)
            const res = await youthAcademyAPI.generateIntake(save.user_team_id, season, save.world_id || save.save_id)
            setIntakeResult(res.data)
            const refreshed = await youthAcademyAPI.get(save.user_team_id, save.world_id || save.save_id)
            setAcademy(refreshed.data)
          } catch (err) {
            setAcademyMsg(err.response?.data?.detail || 'Erro ao gerar fornada.')
          } finally {
            setAcademyLoading(false)
          }
        }

        return (
          <div style={{ maxWidth: 900, margin: '0 auto', padding: 24 }}>
            <h2 style={{ fontFamily: 'var(--font-display)', fontSize: 18, textTransform: 'uppercase', marginBottom: 24 }}>Categoria de Base</h2>

            {/* ── Current level card ── */}
            <div style={{ background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 10, padding: 24, marginBottom: 20 }}>
              <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', flexWrap: 'wrap', gap: 16 }}>
                <div>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', fontFamily: 'var(--font-display)', textTransform: 'uppercase', letterSpacing: '0.1em', marginBottom: 6 }}>Nível atual</div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <span style={{
                      fontFamily: 'var(--font-display)', fontSize: 22, fontWeight: 900,
                      color: LEVEL_COLOR[currentLevel] || '#00e676',
                    }}>{LEVEL_LABELS[currentLevel]}</span>
                    {/* level dots */}
                    <div style={{ display: 'flex', gap: 4 }}>
                      {LEVELS.map((l, i) => (
                        <div key={l} style={{ width: 8, height: 8, borderRadius: '50%', background: i <= currentIdx ? LEVEL_COLOR[currentLevel] : 'rgba(255,255,255,0.15)' }} />
                      ))}
                    </div>
                  </div>
                  <div style={{ marginTop: 14, display: 'flex', gap: 24, flexWrap: 'wrap' }}>
                    <div>
                      <div style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'var(--font-display)', textTransform: 'uppercase', letterSpacing: '0.08em' }}>Custo Mensal</div>
                      <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800, fontSize: 16, color: '#ef9a9a', marginTop: 4 }}>
                        R$ {(academy?.monthly_cost || 0).toLocaleString('pt-BR')}
                      </div>
                    </div>
                    <div>
                      <div style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'var(--font-display)', textTransform: 'uppercase', letterSpacing: '0.08em' }}>Scout</div>
                      <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800, fontSize: 16, color: '#ffd740', marginTop: 4 }}>
                        {academy?.scout_rating || 0}/100
                      </div>
                    </div>
                    <div>
                      <div style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'var(--font-display)', textTransform: 'uppercase', letterSpacing: '0.08em' }}>OVR dos jovens</div>
                      <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800, fontSize: 16, color: '#3b82f6', marginTop: 4 }}>
                        {academy?.ovr_range?.[0]}–{academy?.ovr_range?.[1]}
                      </div>
                    </div>
                    <div>
                      <div style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'var(--font-display)', textTransform: 'uppercase', letterSpacing: '0.08em' }}>Potencial máx</div>
                      <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800, fontSize: 16, color: '#69f0ae', marginTop: 4 }}>
                        {academy?.max_potential}
                      </div>
                    </div>
                  </div>
                </div>

                {/* Intake button */}
                <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 8 }}>
                  <button
                    onClick={handleIntake}
                    disabled={academyLoading || academy?.last_intake_season === Number(save?.season || 2027)}
                    style={{
                      ...btnBase, padding: '12px 22px', background: '#3b82f6', color: '#ffffff', border: 'none',
                      opacity: (academyLoading || academy?.last_intake_season === Number(save?.season || 2027)) ? 0.45 : 1,
                    }}
                  >
                    {academy?.last_intake_season === Number(save?.season || 2027) ? 'Fornada já gerada' : 'Gerar Fornada'}
                  </button>
                  {academy?.last_intake_season && (
                    <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>
                      Última fornada: temporada {academy.last_intake_season}
                    </div>
                  )}
                </div>
              </div>

              {academyMsg && <div style={{ marginTop: 14, fontSize: 12, color: academyMsg.startsWith('Erro') ? '#ef9a9a' : '#00e676', fontFamily: 'var(--font-display)' }}>{academyMsg}</div>}
            </div>

            {/* ── Upgrade levels ── */}
            <div style={{ fontFamily: 'var(--font-display)', fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.1em', color: 'var(--text-muted)', marginBottom: 10 }}>Planos de Investimento</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: 10, marginBottom: 24 }}>
              {LEVELS.map((lvl, i) => {
                const cfg = allLevels[lvl] || {}
                const isCurrent = lvl === currentLevel
                const isLocked = i < currentIdx
                const isNext = i === currentIdx + 1
                const upgradeCost = cfg.monthly_cost * 6
                return (
                  <div key={lvl} style={{
                    background: isCurrent ? `rgba(${lvl === 'top' ? '239,83,80' : '59,130,246'},0.07)` : 'var(--bg-card)',
                    border: `1px solid ${isCurrent ? LEVEL_COLOR[lvl] : 'rgba(255,255,255,0.07)'}`,
                    borderRadius: 8, padding: 14,
                    opacity: isLocked ? 0.45 : 1,
                  }}>
                    <div style={{ fontFamily: 'var(--font-display)', fontSize: 11, fontWeight: 900, color: LEVEL_COLOR[lvl], textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 8 }}>
                      {LEVEL_LABELS[lvl]}
                      {isCurrent && <span style={{ marginLeft: 6, fontSize: 9, color: '#3b82f6', background: 'rgba(59,130,246,0.15)', padding: '2px 5px', borderRadius: 3 }}>ATUAL</span>}
                    </div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 4 }}>OVR {cfg.ovr_min}–{cfg.ovr_max}</div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 4 }}>Pot. {cfg.max_potential}</div>
                    <div style={{ fontSize: 12, color: '#ef9a9a', fontFamily: 'var(--font-display)', fontWeight: 700, marginBottom: 10 }}>
                      R$ {(cfg.monthly_cost || 0).toLocaleString('pt-BR')}/mês
                    </div>
                    {isNext && (
                      <button
                        onClick={() => handleUpgrade(lvl)}
                        disabled={academyLoading}
                        style={{ ...btnBase, width: '100%', padding: '7px 0', fontSize: 9, background: 'rgba(59,130,246,0.1)', color: '#3b82f6', borderColor: 'rgba(59,130,246,0.3)' }}
                      >
                        Upgrade<br />
                        <span style={{ fontWeight: 400, fontSize: 9 }}>R$ {upgradeCost.toLocaleString('pt-BR')}</span>
                      </button>
                    )}
                  </div>
                )
              })}
            </div>

            {/* ── Intake results ── */}
            {intakeResult && (
              <div style={{ background: 'var(--bg-card)', border: '1px solid rgba(59,130,246,0.2)', borderRadius: 10, padding: 20 }}>
                <div style={{ fontFamily: 'var(--font-display)', fontSize: 13, color: '#3b82f6', marginBottom: 14, textTransform: 'uppercase', letterSpacing: '0.08em' }}>
                  Fornada {intakeResult.season} — {intakeResult.count} jogadores promovidos
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 56px 52px 52px', gap: 0, padding: '5px 12px', fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
                  <span>Nome</span><span>Pos</span><span>OVR</span><span>Pot</span>
                </div>
                {intakeResult.players.map(p => (
                  <div key={p.id} style={{ display: 'grid', gridTemplateColumns: '1fr 56px 52px 52px', gap: 0, padding: '9px 12px', borderBottom: '1px solid rgba(255,255,255,0.04)', alignItems: 'center' }}>
                    <div>
                      <div style={{ fontSize: 13, fontWeight: 600 }}>{p.name}</div>
                      <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>{p.age} anos</div>
                    </div>
                    <span style={{ fontFamily: 'var(--font-display)', color: 'var(--text-muted)', fontSize: 12 }}>{p.position}</span>
                    <span style={{ fontFamily: 'var(--font-display)', fontWeight: 900, color: '#3b82f6' }}>{p.overall}</span>
                    <span style={{ fontFamily: 'var(--font-display)', fontWeight: 700, color: '#69f0ae' }}>{p.potential}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )
      })()}

      {tab === 'training' && (
        <div style={{ maxWidth: 1160, margin: '0 auto', padding: 24 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 18 }}>
            <div>
              <h2 style={{ fontFamily: 'var(--font-display)', fontSize: 18, textTransform: 'uppercase', margin: 0 }}>Treino</h2>
              <div style={{ color: 'var(--text-muted)', fontSize: 12, marginTop: 6 }}>
                Carga semanal, evolucao tecnica, recuperacao fisica e risco de lesao.
              </div>
            </div>
            <div style={{ display: 'flex', gap: 10 }}>
              <button onClick={handleSuggestTraining} disabled={!roster || trainingLoading} style={{
                ...btnBase, padding: '11px 16px', background: 'var(--bg-card)', color: 'var(--text-primary)',
              }}>
                Sugerir Treino
              </button>
              <button onClick={handleStartTraining} disabled={!roster || trainingLoading || !trainingStatus.available} style={{
                ...btnBase, padding: '11px 18px', background: '#3b82f6', color: '#ffffff', border: 'none',
                opacity: (trainingLoading || !trainingStatus.available) ? 0.55 : 1,
              }}>
                {trainingStatus.available ? 'Iniciar Treino' : 'Treino Realizado'}
              </button>
            </div>
          </div>

          {!trainingStatus.available && (
            <div style={{
              background: 'rgba(79,195,247,0.08)',
              border: '1px solid rgba(79,195,247,0.22)',
              borderRadius: 8,
              padding: 12,
              marginBottom: 18,
              color: '#4fc3f7',
              fontSize: 12,
            }}>
              Treino desta rodada ja foi realizado. Novo treino ficara disponivel apos avancar para a proxima rodada.
            </div>
          )}

          {trainingLoading && (
            <div style={{ background: 'var(--bg-card)', border: '1px solid rgba(59,130,246,0.25)', borderRadius: 8, padding: 16, marginBottom: 18 }}>
              <div style={{ color: '#3b82f6', fontFamily: 'var(--font-display)', fontSize: 12, textTransform: 'uppercase', marginBottom: 10 }}>
                Processando treino semanal
              </div>
              <div style={{ height: 8, background: 'rgba(255,255,255,0.08)', borderRadius: 99, overflow: 'hidden', marginBottom: 10 }}>
                <div style={{ width: `${trainingProgress}%`, height: '100%', background: '#3b82f6', transition: 'width 0.8s ease' }} />
              </div>
              <div style={{ color: 'var(--text-secondary)', fontSize: 12 }}>{trainingText}</div>
            </div>
          )}

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(330px, 1fr))', gap: 14 }}>
            {[...(roster?.starters ?? []), ...(roster?.bench ?? []), ...(roster?.unavailable ?? [])].map(player => {
              const stamina = Number(player.stamina ?? 100)
              const regimen = player.training_regimen || 'BALANCED'
              const risk =
                player.is_injured ? 'DM' :
                regimen === 'HEAVY' && (stamina < 60 || player.age > 30) ? 'Alto' :
                regimen === 'BALANCED' && stamina < 40 ? 'Medio' :
                regimen === 'HEAVY' ? 'Moderado' : 'Baixo'
              const riskColor = risk === 'Alto' ? '#ff4444' : risk === 'Medio' || risk === 'Moderado' ? '#ffaa00' : risk === 'DM' ? '#ef9a9a' : '#00e676'
              return (
                <div key={player._id} style={{
                  background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 8, padding: 14,
                  opacity: player.is_injured ? 0.75 : 1,
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, marginBottom: 10 }}>
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontFamily: 'var(--font-display)', fontSize: 15, fontWeight: 900, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {player.name}
                      </div>
                      <div style={{ color: 'var(--text-muted)', fontSize: 11, marginTop: 3 }}>
                        {player.position} - {player.age} anos
                      </div>
                    </div>
                    <div style={{ textAlign: 'right' }}>
                      <div style={{ color: '#3b82f6', fontFamily: 'var(--font-display)', fontWeight: 900 }}>{Number(player.overall || 0).toFixed(1)}</div>
                      <div style={{ color: stamina < 45 ? '#ef9a9a' : '#00e676', fontSize: 11 }}>{Math.round(stamina)}%</div>
                    </div>
                  </div>

                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 82px', gap: 10, alignItems: 'center' }}>
                    <select
                      disabled={player.is_injured || trainingLoading}
                      value={regimen}
                      onChange={e => handleTrainingChange(player._id, e.target.value)}
                      style={{
                        background: 'rgba(0,0,0,0.25)', color: 'var(--text-primary)',
                        border: '1px solid rgba(255,255,255,0.12)', borderRadius: 5,
                        padding: '8px 9px', fontFamily: 'var(--font-display)', fontSize: 12,
                      }}
                    >
                      <option value="LIGHT">Leve</option>
                      <option value="BALANCED">Balanceado</option>
                      <option value="HEAVY">Pesado</option>
                    </select>
                    <div style={{ color: riskColor, fontFamily: 'var(--font-display)', fontSize: 11, fontWeight: 900, textAlign: 'right', textTransform: 'uppercase' }}>
                      {risk}
                    </div>
                  </div>
                  {player.unavailable_reason && (
                    <div style={{ marginTop: 8, color: '#ef9a9a', fontSize: 11 }}>{player.unavailable_reason}</div>
                  )}
                </div>
              )
            })}
          </div>

          {trainingResults && (
            <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.55)', zIndex: 500, display: 'grid', placeItems: 'center', padding: 24 }}>
              <div style={{ width: 'min(860px, 100%)', maxHeight: '86vh', overflowY: 'auto', background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.12)', borderRadius: 8, padding: 20 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
                  <h3 style={{ fontFamily: 'var(--font-display)', textTransform: 'uppercase', margin: 0 }}>Relatorio de Treino</h3>
                  <button onClick={() => setTrainingResults(null)} style={{ ...btnBase, padding: '8px 12px', background: 'transparent', color: 'var(--text-muted)' }}>Fechar</button>
                </div>

                {[
                  ['Departamento Medico', trainingResults.filter(r => r.status === 'INJURED'), '#ff4444', r => `${r.player_name} lesionou no treino ${r.regimen.toLowerCase()} e desfalca por ${r.injury_duration} rodada(s).`],
                  ['Evolucao Semanal', trainingResults.filter(r => r.status === 'EVOLVED'), '#00e676', r => `${r.player_name}: ${Number(r.ovr_before).toFixed(2)} -> ${Number(r.ovr_after).toFixed(2)}`],
                  ['Monitoramento de Energia', trainingResults.filter(r => r.regimen === 'LIGHT' && r.stamina_after - r.stamina_before >= 12), '#4fc3f7', r => `${r.player_name}: fisico ${r.stamina_before}% -> ${r.stamina_after}%`],
                ].map(([title, items, color, formatter]) => (
                  <div key={title} style={{ marginBottom: 18 }}>
                    <div style={{ color, fontFamily: 'var(--font-display)', textTransform: 'uppercase', fontSize: 13, marginBottom: 8 }}>
                      {title} ({items.length})
                    </div>
                    {items.length === 0 ? (
                      <div style={{ color: 'var(--text-muted)', fontSize: 12, padding: '8px 0' }}>Nenhum registro.</div>
                    ) : items.map(item => (
                      <div key={`${title}-${item.player_id}`} style={{ borderTop: '1px solid rgba(255,255,255,0.06)', padding: '9px 0', color: 'var(--text-primary)', fontSize: 13 }}>
                        {formatter(item)}
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'coach' && save?.manager && save?.user_team_id && (
        <div style={{ maxWidth: 900, margin: '0 auto', padding: 24 }}>
          <h2 style={{ fontFamily: 'var(--font-display)', fontSize: 20, marginBottom: 16 }}>Treinador</h2>
          <div style={{ padding: 16, borderRadius: 8, background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.1)' }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px 24px', alignItems: 'center' }}>
              <strong style={{ fontFamily: 'var(--font-display)', textTransform: 'uppercase' }}>
                Treinador {save.manager.employed ? 'em atividade' : 'desempregado'}
              </strong>
              <span>Reputação: <b>{save.manager.reputation}/100</b></span>
              <span>Meta: <b>{save.manager.goal_label}</b></span>
              <span>Diretoria: <b>{save.manager.board_confidence}/100</b></span>
              <span>Torcida: <b>{save.manager.fan_confidence}/100</b></span>
            </div>
            {!save.manager.employed && save.manager.offers?.length > 0 && (
              <div style={{ marginTop: 12, display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
                <span style={{ color: 'var(--text-muted)' }}>Propostas:</span>
                {save.manager.offers.map(offer => (
                  <button key={offer.team_id} onClick={() => acceptManagerOffer(offer.team_id)} style={{ ...btnBase, padding: '7px 11px', background: '#3b82f6', color: '#ffffff', border: 'none' }}>
                    Assumir {offer.team_name}
                  </button>
                ))}
              </div>
            )}
            {!!save.manager.history?.length && (
              <div style={{ marginTop: 10, color: 'var(--text-muted)', fontSize: 12 }}>
                Histórico: {save.manager.history.slice(-10).map(item => `${managerEventLabel(item.event)} — ${item.team_name}`).join(' · ')}
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'finance' && (
        <FinancePage
          navigate={navigate}
          embedded
          leagueId={save?.league_id}
          currentRound={save?.current_round}
          saveId={save?.save_id}
        />
      )}

      {tab === 'transfers' && (
        <TransferSearch userTeamId={save?.user_team_id} leagueId={save?.league_id} worldId={save?.world_id || save?.save_id} />
      )}

      {tab === 'notifications' && (
        <NotificationsInbox
          teamId={save?.user_team_id}
          currentRound={save?.current_round}
          worldId={save?.save_id}
          onChange={setUnreadNotifications}
          onManageContract={playerId => {
            const players = [...(roster?.starters ?? []), ...(roster?.bench ?? []), ...(roster?.unavailable ?? [])]
            const player = players.find(p => p._id === playerId)
            if (player) {
              setTab('squad')
              setSquadTeamId(null)
              setSquadTeamName(null)
              setSquadTeamLogo(null)
              openContractModal(player, 'renew')
            }
          }}
        />
      )}

      {contractModalPlayer && (
        <>
          <div
            onClick={() => !contractSubmitting && setContractModalPlayer(null)}
            style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.72)', zIndex: 800 }}
          />
          <form
            onSubmit={submitContractAction}
            style={{
              position: 'fixed', top: '50%', left: '50%', transform: 'translate(-50%,-50%)',
              zIndex: 801, width: 'min(520px, calc(100vw - 32px))',
              background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.12)',
              borderRadius: 8, overflow: 'hidden', boxShadow: '0 18px 60px rgba(0,0,0,0.55)',
            }}
          >
            <div style={{ padding: 18, borderBottom: '1px solid rgba(255,255,255,0.08)' }}>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 18, fontWeight: 900, textTransform: 'uppercase' }}>
                {contractAction === 'renew' ? 'Renovar contrato' : 'Rescindir contrato'}
              </div>
              <div style={{ marginTop: 6, color: 'var(--text-muted)', fontSize: 12 }}>
                {contractModalPlayer.name} - {contractModalPlayer.position} - OVR {Math.round(Number(contractModalPlayer.overall || 0))}
              </div>
              <div style={{ marginTop: 4, color: '#ffd740', fontFamily: 'var(--font-display)', fontSize: 12 }}>
                {contractModalPlayer.status === 'emprestado'
                  ? `Emprestado ate ${contractModalPlayer.loan_end ? shortDate(contractModalPlayer.loan_end) : '-'}`
                  : `Contrato ate ${contractModalPlayer.contract_end ? shortDate(contractModalPlayer.contract_end) : '-'}`}
              </div>
            </div>

            <div style={{ padding: 18, display: 'flex', flexDirection: 'column', gap: 14 }}>
              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  type="button"
                  onClick={() => setContractAction('renew')}
                  style={{
                    ...btnBase, flex: 1, padding: '10px',
                    background: contractAction === 'renew' ? '#3b82f6' : 'transparent',
                    color: contractAction === 'renew' ? '#ffffff' : 'var(--text-muted)',
                    borderColor: contractAction === 'renew' ? '#3b82f6' : 'rgba(255,255,255,0.12)',
                  }}
                >
                  Renovar
                </button>
                <button
                  type="button"
                  onClick={() => setContractAction('terminate')}
                  style={{
                    ...btnBase, flex: 1, padding: '10px',
                    background: contractAction === 'terminate' ? '#ef5350' : 'transparent',
                    color: contractAction === 'terminate' ? '#190707' : '#ef9a9a',
                    borderColor: contractAction === 'terminate' ? '#ef5350' : 'rgba(239,83,80,0.25)',
                  }}
                >
                  Rescindir
                </button>
              </div>

              {contractAction === 'renew' ? (
                <>
                  <div>
                    <label style={{ fontFamily: 'var(--font-display)', color: 'var(--text-muted)', fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.1em', display: 'block', marginBottom: 7 }}>
                      Salário {isWeeklyWageCountry(userTeamCountry) ? 'semanal' : 'mensal'} proposto
                    </label>
                    <input
                      type="number"
                      min="0"
                      value={contractSalary}
                      onChange={e => setContractSalary(e.target.value)}
                      style={{ width: '100%', boxSizing: 'border-box', background: 'var(--bg-secondary)', border: '1px solid rgba(255,255,255,0.12)', borderRadius: 6, padding: '11px 12px', color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontWeight: 800 }}
                    />
                  </div>
                  <div>
                    <label style={{ fontFamily: 'var(--font-display)', color: 'var(--text-muted)', fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.1em', display: 'block', marginBottom: 7 }}>
                      Tempo
                    </label>
                    <select
                      value={contractYears}
                      onChange={e => setContractYears(e.target.value)}
                      style={{ width: '100%', background: 'var(--bg-secondary)', border: '1px solid rgba(255,255,255,0.12)', borderRadius: 6, padding: '11px 12px', color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontWeight: 800 }}
                    >
                      {[1, 2, 3, 4, 5].map(year => <option key={year} value={year}>{year} {year === 1 ? 'Ano' : 'Anos'}</option>)}
                    </select>
                    <div style={{ marginTop: 8, color: 'var(--text-muted)', fontSize: 12 }}>
                      Compromisso salarial: {money(Number(contractSalary || 0) * Number(contractYears || 1) * (isWeeklyWageCountry(userTeamCountry) ? 52 : 12))}
                    </div>
                  </div>
                </>
              ) : (
                <div style={{ color: 'var(--text-secondary)', fontSize: 13, lineHeight: 1.6 }}>
                  {contractModalPlayer.status === 'emprestado'
                    ? 'Encerrar o emprestimo devolve o jogador ao clube de origem e remove ele do seu elenco.'
                    : `Multa estimada: ${money(terminationPenalty(contractModalPlayer))}. O jogador ficara livre e sera removido do elenco.`}
                </div>
              )}
            </div>

            <div style={{ padding: 18, borderTop: '1px solid rgba(255,255,255,0.08)', display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
              <button
                type="button"
                onClick={() => setContractModalPlayer(null)}
                disabled={contractSubmitting}
                style={{ ...btnBase, padding: '10px 14px', background: 'transparent', color: 'var(--text-muted)' }}
              >
                Cancelar
              </button>
              <button
                type="submit"
                disabled={contractSubmitting}
                style={{
                  ...btnBase, padding: '10px 18px',
                  background: contractAction === 'renew' ? '#3b82f6' : '#ef5350',
                  color: contractAction === 'renew' ? '#ffffff' : '#190707',
                  border: 'none', opacity: contractSubmitting ? 0.7 : 1,
                }}
              >
                {contractSubmitting ? 'Enviando...' : contractAction === 'renew' ? 'Enviar proposta' : 'Confirmar rescisao'}
              </button>
            </div>
          </form>
        </>
      )}

      {tab === 'load' && (
        <div style={{ maxWidth: 900, margin: '0 auto', padding: 24 }}>
          <h2 style={{ fontFamily: 'var(--font-display)', fontSize: 18, textTransform: 'uppercase' }}>Saves</h2>
          {saves.length === 0 && <div style={{ color: 'var(--text-muted)' }}>Nenhum save criado ainda.</div>}
          {saves.map(item => (
            <div key={item.save_id} style={{
              display: 'flex', alignItems: 'center', gap: 12,
              background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)',
              borderRadius: 8, padding: 14, marginBottom: 10,
            }}>
              <div style={{ flex: 1 }}>
                <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800 }}>{item.save_name}</div>
                <div style={{ color: 'var(--text-muted)', fontSize: 12, marginTop: 4 }}>
                  {item.user_team_name} - {item.season} - Rodada {item.current_round} - {shortDate(item.updated_at)}
                </div>
              </div>
              <button onClick={() => handleLoad(item.save_id)} style={{ ...btnBase, padding: '9px 14px', background: '#3b82f6', color: '#ffffff', border: 'none' }}>Carregar</button>
              <button onClick={() => handleDelete(item.save_id)} style={{ ...btnBase, padding: '9px 14px', background: 'transparent', color: '#ef5350', borderColor: 'rgba(239,83,80,0.35)' }}>Deletar</button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
