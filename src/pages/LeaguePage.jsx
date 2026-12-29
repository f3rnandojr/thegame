import { useEffect, useMemo, useState } from 'react'
import api from '../services/api'
import { gameAPI, leagueAPI, matchAPI, saveAPI, seasonAPI, teamsAPI, userTeamAPI } from '../services/api'
import { useMatchStore } from '../store'

const COUNTRIES = ['Brasil', 'Espanha', 'Inglaterra', 'Alemanha', 'Franca', 'Italia', 'Portugal']
const STATUS_LABEL = { scheduled: 'Agendado', active: 'Ativo', finished: 'Finalizado' }
const TABS = [
  { id: 'summary', label: 'Resumo' },
  { id: 'results', label: 'Resultados' },
  { id: 'calendar', label: 'Calendario' },
  { id: 'standings', label: 'Classificacao' },
]

function formColor(result) {
  if (result === 'W') return '#00e676'
  if (result === 'D') return '#b0bec5'
  return '#ef5350'
}

function fmtDate(iso) {
  if (!iso) return '-'
  const d = new Date(iso)
  return d.toLocaleDateString('pt-BR', { day: '2-digit', month: 'short' })
}

function dateOnly(iso) {
  if (!iso) return null
  const d = new Date(iso)
  return new Date(d.getFullYear(), d.getMonth(), d.getDate())
}

function phaseLabel(phase) {
  if (phase === 'preseason') return 'Pre-temporada'
  if (phase === 'season') return 'Temporada'
  return 'Calendario'
}

function getLeagueId(league) {
  const rawId = league?.id ?? league?._id ?? league?.league_id
  const id = typeof rawId === 'object'
    ? rawId?.$oid ?? rawId?.oid ?? rawId?.id ?? rawId?._id ?? rawId?.league_id ?? rawId?.leagueId
    : rawId
  return id && typeof id !== 'object' ? String(id) : null
}

function divisionLabel(division) {
  if (division === 1) return 'Serie A'
  if (division === 2) return 'Serie B'
  return `Divisao ${division ?? '-'}`
}

function Panel({ title, subtitle, children, minHeight }) {
  return (
    <div style={{
      background: 'var(--bg-card)',
      border: '1px solid rgba(255,255,255,0.08)',
      borderRadius: 12,
      padding: 16,
      minHeight,
    }}>
      {(title || subtitle) && (
        <div style={{ marginBottom: 12 }}>
          {title && (
            <div style={{
              fontFamily: 'var(--font-display)',
              fontSize: 12,
              fontWeight: 800,
              textTransform: 'uppercase',
              letterSpacing: '0.12em',
              color: 'var(--text-primary)',
            }}>
              {title}
            </div>
          )}
          {subtitle && (
            <div style={{ marginTop: 4, fontSize: 11, color: 'var(--text-muted)' }}>
              {subtitle}
            </div>
          )}
        </div>
      )}
      {children}
    </div>
  )
}

export default function LeaguePage({
  navigate,
  embedded = false,
  initialLeagueId = null,
  initialTab = 'summary',
  saveId = null,
  onSaveUpdated = null,
  onViewTeamSquad = null,
  onMatchStateChange = null,
}) {
  const [country, setCountry] = useState('')
  const [leagues, setLeagues] = useState([])
  const [selected, setSelected] = useState(null)
  const [tab, setTab] = useState(initialTab || 'summary')
  const [standings, setStandings] = useState([])
  const [teamNames, setTeamNames] = useState({})
  const [matchScores, setMatchScores] = useState({})
  const [scoresLoaded, setScoresLoaded] = useState(false)
  const [userTeamId, setUserTeamId] = useState(null)
  const [showModal, setShowModal] = useState(false)
  const [modalTeams, setModalTeams] = useState([])
  const [matchDetail, setMatchDetail] = useState(null)
  const [matchDetailLoading, setMatchDetailLoading] = useState(false)
  const [simulating, setSimulating] = useState(false)
  const [msg, setMsg] = useState('')
  const [topScorers, setTopScorers] = useState([])
  const [topAssists, setTopAssists] = useState([])
  const [topPassAttempts, setTopPassAttempts] = useState([])
  const [topPassCompleted, setTopPassCompleted] = useState([])
  const [topTackles, setTopTackles] = useState([])
  const [topYellowCards, setTopYellowCards] = useState([])
  const [topFouls, setTopFouls] = useState([])
  const [topRatings, setTopRatings] = useState([])
  const [seasonTransitioning, setSeasonTransitioning] = useState(false)
  const [gameState, setGameState] = useState(null)
  const [advancingDay, setAdvancingDay] = useState(false)

  useEffect(() => {
    leagueAPI.getAll(saveId).then(r => setLeagues(r.data)).catch(() => {})
    userTeamAPI.get(saveId).then(r => setUserTeamId(r.data?.team_id ?? null)).catch(() => {})
    gameAPI.getState(saveId).then(r => setGameState(r.data)).catch(() => {})
  }, [saveId])

  useEffect(() => {
    if (!initialLeagueId) return
    async function loadInitialLeague() {
      if (saveId) useMatchStore.getState().setActiveSave(saveId, initialLeagueId)
      const res = await leagueAPI.getById(initialLeagueId, saveId)
      await selectLeague(res.data, false)
    }
    loadInitialLeague().catch(console.error)
  }, [initialLeagueId])

  async function hydrateTeamsMap() {
      const tr = await teamsAPI.getAll(saveId).catch(() => ({ data: [] }))
    const map = {}
    ;(tr.data ?? []).forEach(team => {
      map[team._id] = team.name
    })
    setTeamNames(map)
  }

  async function selectLeague(league, resetTab = true) {
    const leagueId = getLeagueId(league)
    if (!leagueId) return
    setSelected(league)
    if (resetTab) setTab('summary')
    setMsg('')
    setScoresLoaded(false)
    setMatchScores({})
    setTopScorers([])
    setTopAssists([])
    setTopPassAttempts([])
    setTopPassCompleted([])
    setTopTackles([])
    setTopYellowCards([])
    setTopFouls([])
    setTopRatings([])

    const standingsRes = await leagueAPI.getStandings(leagueId, saveId).catch(() => ({ data: [] }))
    setStandings(standingsRes.data)
    await hydrateTeamsMap()
  }

  const selectedLeagueId = getLeagueId(selected)
  const filteredLeagues = country ? leagues.filter(league => league.country === country) : leagues
  const siblingLeagues = selected
    ? leagues
        .filter(league => league.country === selected.country && String(league.season) === String(selected.season))
        .sort((a, b) => Number(a.division || 99) - Number(b.division || 99))
    : []

  const currentRound = selected?.rounds?.find(round => round.status !== 'played')
    ?? selected?.rounds?.[selected.rounds.length - 1]
  const userMatch = userTeamId && currentRound
    ? currentRound.matches?.find(match => match.home_team_id === userTeamId || match.away_team_id === userTeamId)
    : null
  const hasUnplayedUserMatch = !!(userMatch && !userMatch.played)
  const seasonComplete = !!selected?.rounds?.length && selected.rounds.every(round => round.status === 'played')
  const currentRoundDate = currentRound?.matches?.[0]?.scheduled_date ?? null
  const currentDate = gameState?.current_date ?? null
  const canPlayCurrentRound = !currentRoundDate || !currentDate || dateOnly(currentDate) >= dateOnly(currentRoundDate)
  const playedRounds = selected?.rounds?.filter(round => round.status === 'played').length ?? 0
  const totalRounds = selected?.rounds?.length ?? 0
  const progress = totalRounds > 0 ? (playedRounds / totalRounds) * 100 : 0
  const userStanding = standings.find(row => row.team_id === userTeamId) ?? null
  const summaryStandings = standings.slice(0, Math.min(5, standings.length))

  useEffect(() => {
    if (!embedded || !onMatchStateChange) return
    onMatchStateChange({
      hasUnplayedMatch: hasUnplayedUserMatch,
      canPlay: canPlayCurrentRound,
      leagueId: selectedLeagueId,
      roundNumber: currentRound?.round_number ?? null,
    })
  }, [embedded, onMatchStateChange, hasUnplayedUserMatch, canPlayCurrentRound, selectedLeagueId, currentRound?.round_number])

  async function handleCalendarChange(leagueId) {
    const league = leagues.find(item => getLeagueId(item) === leagueId)
    if (league) await selectLeague(league)
  }

  async function simulateRound() {
    if (!selected || !currentRound) return
    if (!canPlayCurrentRound) {
      setMsg(`Avance os dias ate ${fmtDate(currentRoundDate)} para jogar esta rodada.`)
      return
    }
    setSimulating(true)
    setMsg('')
    try {
      const response = await api.post(`/league/${selectedLeagueId}/simulate-round`, {
        round_number: currentRound.round_number,
        user_team_id: userTeamId || undefined,
        world_id: saveId || 'legacy',
      })
      const nextScores = { ...matchScores }
      response.data.results?.forEach(result => {
        if (result.match_id) nextScores[result.match_id] = result.score
      })
      setMatchScores(nextScores)

      const [leagueRes, standingsRes, leaguesRes] = await Promise.all([
        leagueAPI.getById(selectedLeagueId, saveId),
        leagueAPI.getStandings(selectedLeagueId, saveId),
        leagueAPI.getAll(saveId).catch(() => ({ data: leagues })),
      ])
      setSelected(leagueRes.data)
      setStandings(standingsRes.data)
      setLeagues(leaguesRes.data)
      if (saveId) {
        const saveRes = await saveAPI.update(saveId, { league_id: selectedLeagueId }).catch(() => null)
        if (saveRes?.data && onSaveUpdated) onSaveUpdated(saveRes.data)
      }
      setMsg(`Rodada ${currentRound.round_number} simulada - ${response.data.results?.length ?? 0} partida(s).`)
    } catch {
      setMsg('Erro ao simular rodada.')
    } finally {
      if (tab === 'standings') await loadPlayerLeaders(selected)
      setSimulating(false)
    }
  }

  async function advanceDay() {
    if (advancingDay) return
    setAdvancingDay(true)
    setMsg('')
    try {
      const res = await gameAPI.advanceDay(saveId)
      setGameState(res.data)
      const resolved = res.data?.resolved_transfer_proposals?.length ?? 0
      if (resolved > 0) {
        setMsg(`${resolved} nova(s) mensagem(ns) de transferencia na caixa de entrada.`)
      } else if (res.data?.can_play_matches) {
        setMsg('Data de jogo alcancada. A proxima rodada esta liberada.')
      }
    } catch {
      setMsg('Erro ao avancar dia.')
    } finally {
      setAdvancingDay(false)
    }
  }

  async function handleSeasonTransition() {
    if (!selected || seasonTransitioning) return
    setSeasonTransitioning(true)
    setMsg('')
    try {
      const nextSeason = String((Number(String(selected.season).slice(0, 4)) || 2026) + 1)
      const res = await seasonAPI.transition({ league_id: selectedLeagueId, next_season: nextSeason, relegation_slots: 2, world_id: saveId || 'legacy' })
      const nextLeague = await leagueAPI.getById(res.data.next_league_id, saveId)
      await selectLeague(nextLeague.data)
      if (saveId) {
        const saveRes = await saveAPI.update(saveId, { league_id: res.data.next_league_id }).catch(() => null)
        if (saveRes?.data && onSaveUpdated) onSaveUpdated(saveRes.data)
      }
      setMsg(`Campeonato ${nextSeason} iniciado.`)
    } catch (err) {
      setMsg(err?.response?.data?.detail || 'Erro ao iniciar nova temporada.')
    } finally {
      setSeasonTransitioning(false)
    }
  }

  async function loadScores() {
    if (scoresLoaded || !selected) return
    const ids = []
    selected.rounds?.forEach(round => {
      round.matches?.forEach(match => {
        if (match.played && match.match_id) ids.push(match.match_id)
      })
    })
    const nextScores = { ...matchScores }
    await Promise.all(ids.map(async id => {
      if (nextScores[id]) return
      try {
        const res = await api.get(`/match/${id}/events`)
        nextScores[id] = res.data.score
      } catch {}
    }))
    setMatchScores(nextScores)
    setScoresLoaded(true)
  }

  function handleTabChange(id) {
    setTab(id)
    if (id === 'results') loadScores()
    if (id === 'standings') loadPlayerLeaders()
  }

  async function loadPlayerLeaders(league = selected) {
    const leagueId = getLeagueId(league)
    if (!leagueId) return
    try {
      const res = await leagueAPI.getPlayerLeaders(leagueId, saveId)
      setTopScorers(res.data.goals ?? [])
      setTopAssists(res.data.assists ?? [])
      setTopPassAttempts(res.data.passes_attempted ?? [])
      setTopPassCompleted(res.data.passes_completed ?? [])
      setTopTackles(res.data.tackles ?? [])
      setTopYellowCards(res.data.yellow_cards ?? [])
      setTopFouls(res.data.fouls ?? [])
      setTopRatings(res.data.ratings ?? [])
    } catch (err) {
      console.error(err)
    }
  }

  async function openModal() {
    if (!selected) return
    const res = await teamsAPI.getAll(saveId).catch(() => ({ data: [] }))
    setModalTeams((res.data ?? []).filter(team => selected.teams?.includes(team._id)))
    setShowModal(true)
  }

  async function chooseTeam(teamId) {
    if (saveId) {
      await saveAPI.selectTeam(saveId, { league_id: selectedLeagueId, team_id: teamId })
    } else {
      await userTeamAPI.select(teamId, null, null, 'normal')
    }
    setUserTeamId(teamId)
    setShowModal(false)
    if (!embedded && selected) {
      if (saveId) {
        useMatchStore.getState().setActiveSave(saveId, selectedLeagueId)
        navigate('save', { saveId })
        return
      }
      const saveRes = await saveAPI.create({ league_id: selectedLeagueId, user_team_id: teamId })
      useMatchStore.getState().setActiveSave(saveRes.data.save_id, selectedLeagueId)
      navigate('save', { saveId: saveRes.data.save_id })
      return
    }
    setMsg('Time selecionado!')
  }

  function teamName(id) {
    return teamNames[id] || id?.slice(-6) || '?'
  }

  function buildMatchStatRows(replay, homeTeamId, awayTeamId) {
    const rows = new Map()
    const ratings = replay?.player_ratings || {}
    const events = replay?.events || []

    Object.entries(ratings).forEach(([playerName, rating]) => {
      rows.set(playerName, {
        name: playerName,
        rating: Number(rating) || 0,
        goals: 0,
        assists: 0,
        fouls: 0,
        yellow_cards: 0,
        red_cards: 0,
        shots: 0,
        saves: 0,
        team: null,
      })
    })

    events.forEach(event => {
      const playerName = event.player_name || event.target_player_name || event.related_player_name
      if (!playerName) return
      const row = rows.get(playerName) || {
        name: playerName,
        rating: 0,
        goals: 0,
        assists: 0,
        fouls: 0,
        yellow_cards: 0,
        red_cards: 0,
        shots: 0,
        saves: 0,
        team: null,
      }
      rows.set(playerName, row)
      if (event.team === 'home' || event.team === 'away') row.team = event.team
      if (event.type === 'goal') row.goals += 1
      if (event.type === 'assist') row.assists += 1
      if (event.type === 'foul') row.fouls += 1
      if (event.type === 'yellow_card') row.yellow_cards += 1
      if (event.type === 'red_card') row.red_cards += 1
      if (event.type === 'shot') row.shots += 1
      if (event.type === 'save') row.saves += 1
    })

    const all = [...rows.values()].sort((a, b) => (b.rating || 0) - (a.rating || 0) || (b.goals || 0) - (a.goals || 0))
    return {
      home: all.filter(player => player.team === 'home'),
      away: all.filter(player => player.team === 'away'),
      all,
      homeTeamId,
      awayTeamId,
    }
  }

  async function openMatchDetail(match) {
    if (!match?.match_id) return
    setMatchDetailLoading(true)
    setMatchDetail(null)
    try {
      const replay = await matchAPI.getReplay(match.match_id, saveId)
      const details = buildMatchStatRows(replay.data, match.home_team_id, match.away_team_id)
      setMatchDetail({
        match,
        score: replay.data?.final_score || matchScores[match.match_id],
        details,
      })
    } catch (err) {
      console.error('Erro ao carregar historico da partida:', err)
      setMatchDetail({
        match,
        score: matchScores[match.match_id],
        details: { home: [], away: [], all: [] },
        error: 'Nao foi possivel carregar as estatisticas desta partida.',
      })
    } finally {
      setMatchDetailLoading(false)
    }
  }

  function MatchRow({ match, showScore }) {
    const home = teamName(match.home_team_id)
    const away = teamName(match.away_team_id)
    const score = matchScores[match.match_id]
    const isUser = userTeamId && (match.home_team_id === userTeamId || match.away_team_id === userTeamId)

    return (
      <div style={{
        display: 'grid',
        gridTemplateColumns: '1fr 96px 1fr auto',
        alignItems: 'center',
        gap: 10,
        padding: '11px 14px',
        borderRadius: 10,
        background: isUser ? 'rgba(0,230,118,0.06)' : 'rgba(255,255,255,0.02)',
        border: `1px solid ${isUser ? 'rgba(0,230,118,0.18)' : 'rgba(255,255,255,0.06)'}`,
        marginBottom: 6,
      }}>
        <span style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700, textAlign: 'right' }}>{home}</span>
        <div style={{ textAlign: 'center' }}>
          {match.played && showScore ? (
            <span style={{ fontFamily: 'var(--font-display)', fontSize: 15, fontWeight: 900 }}>
              {score ? `${score.home} x ${score.away}` : '? x ?'}
            </span>
          ) : match.played ? (
            <span style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em' }}>Simulado</span>
          ) : (
            <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>{fmtDate(match.scheduled_date)}</span>
          )}
        </div>
        <span style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700 }}>{away}</span>
        {match.played ? (
          <button onClick={() => openMatchDetail(match)} style={{
            ...btnBase,
            fontSize: 9,
            padding: '4px 8px',
            letterSpacing: '0.08em',
            borderRadius: 999,
            color: '#00e676',
            background: 'rgba(0,230,118,0.06)',
            border: '1px solid rgba(0,230,118,0.2)',
          }}>
            Estatísticas
          </button>
        ) : isUser ? (
          <span style={{
            fontSize: 9,
            fontWeight: 800,
            color: '#00e676',
            border: '1px solid rgba(0,230,118,0.35)',
            borderRadius: 999,
            padding: '4px 8px',
            letterSpacing: '0.08em',
            textTransform: 'uppercase',
          }}>
            Seu jogo
          </span>
        ) : <span />}
      </div>
    )
  }

  const btnBase = useMemo(() => ({
    cursor: 'pointer',
    fontFamily: 'var(--font-display)',
    fontWeight: 700,
    textTransform: 'uppercase',
    letterSpacing: '0.1em',
    border: 'none',
  }), [])

  const inputSel = {
    padding: '8px 10px',
    borderRadius: 6,
    width: '100%',
    boxSizing: 'border-box',
    background: 'var(--bg-card)',
    border: '1px solid rgba(255,255,255,0.1)',
    color: 'var(--text-primary)',
    fontFamily: 'var(--font-display)',
    fontSize: 13,
    cursor: 'pointer',
  }

  return (
    <div style={{ height: embedded ? 'auto' : '100vh', minHeight: embedded ? 520 : undefined, display: 'flex', flexDirection: 'column', background: 'var(--bg-primary)', overflow: 'hidden' }}>
      <div style={{
        height: 44,
        minHeight: 44,
        flexShrink: 0,
        borderBottom: '1px solid rgba(255,255,255,0.07)',
        display: embedded ? 'none' : 'flex',
        alignItems: 'center',
        gap: 12,
        padding: '0 16px',
        background: 'var(--bg-secondary)',
      }}>
        <button onClick={() => navigate('menu')} style={{
          ...btnBase,
          fontSize: 11,
          padding: '5px 12px',
          border: '1px solid rgba(255,255,255,0.08)',
          borderRadius: 6,
          color: 'var(--text-secondary)',
          background: 'var(--bg-card)',
        }}>Voltar</button>
        {saveId && (
          <button onClick={() => {
            useMatchStore.getState().clearActiveSave()
            navigate('menu')
          }} style={{
            ...btnBase,
            fontSize: 11,
            padding: '5px 12px',
            border: '1px solid rgba(239,83,80,0.35)',
            borderRadius: 6,
            color: '#ef5350',
            background: 'var(--bg-card)',
          }}>Sair</button>
        )}
        <span style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: 'var(--text-muted)', letterSpacing: '0.12em', textTransform: 'uppercase' }}>
          {selected ? `${selected.name} / ${selected.country}` : 'Selecione uma liga'}
        </span>
      </div>

      <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
        {!embedded && (
          <div style={{
            width: 270,
            flexShrink: 0,
            borderRight: '1px solid rgba(255,255,255,0.07)',
            display: 'flex',
            flexDirection: 'column',
            padding: '14px 12px',
            gap: 8,
            overflowY: 'auto',
            background: 'var(--bg-secondary)',
          }}>
            <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em' }}>Pais</div>
            <select value={country} onChange={event => setCountry(event.target.value)} style={inputSel}>
              <option value="">Todos</option>
              {COUNTRIES.map(item => <option key={item} value={item}>{item}</option>)}
            </select>

            <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginTop: 8 }}>
              Ligas ({filteredLeagues.length})
            </div>

            {filteredLeagues.map(league => {
              const leagueId = getLeagueId(league)
              const active = selectedLeagueId === leagueId
              return (
                <button key={leagueId} onClick={() => selectLeague(league)} style={{
                  ...btnBase,
                  padding: '12px',
                  borderRadius: 10,
                  textAlign: 'left',
                  textTransform: 'none',
                  letterSpacing: 0,
                  background: active ? 'rgba(0,230,118,0.08)' : 'var(--bg-card)',
                  border: `1px solid ${active ? 'rgba(0,230,118,0.28)' : 'rgba(255,255,255,0.07)'}`,
                  color: active ? '#00e676' : 'var(--text-primary)',
                }}>
                  <div style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700 }}>{league.name}</div>
                  <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 4 }}>
                    {league.country} / {divisionLabel(league.division)} / {league.season}
                  </div>
                </button>
              )
            })}
          </div>
        )}

        {!selected ? (
          <div style={{ flex: 1, display: 'grid', placeItems: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
            Selecione uma liga para continuar.
          </div>
        ) : (
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
            <div style={{ padding: '18px 24px 0', borderBottom: '1px solid rgba(255,255,255,0.07)', background: 'var(--bg-secondary)', flexShrink: 0 }}>
              <div style={{ display: 'flex', alignItems: 'flex-start', gap: 16, marginBottom: 16 }}>
                <div style={{
                  width: 56,
                  height: 56,
                  borderRadius: 12,
                  flexShrink: 0,
                  background: 'rgba(255,255,255,0.06)',
                  border: '1px solid rgba(255,255,255,0.1)',
                  display: 'grid',
                  placeItems: 'center',
                  fontFamily: 'var(--font-display)',
                  fontSize: 18,
                  fontWeight: 900,
                  color: 'rgba(255,255,255,0.3)',
                }}>
                  {selected.name?.[0] ?? '?'}
                </div>

                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.16em', marginBottom: 6 }}>
                    {embedded ? 'Central da Competicao' : 'Painel da Liga'}
                  </div>
                  <div style={{ fontFamily: 'var(--font-display)', fontSize: 20, fontWeight: 900, letterSpacing: '0.04em' }}>
                    {selected.name}
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 3 }}>
                    {selected.country} / {divisionLabel(selected.division)} / Temporada {selected.season} / {selected.teams?.length ?? 0} times
                    <span style={{
                      marginLeft: 8,
                      fontSize: 9,
                      fontWeight: 700,
                      letterSpacing: '0.1em',
                      color: selected.status === 'active' ? '#00e676' : selected.status === 'finished' ? '#b0bec5' : '#ffca28',
                    }}>
                      {STATUS_LABEL[selected.status] ?? selected.status}
                    </span>
                  </div>

                  <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
                    <div style={{
                      padding: '5px 8px',
                      borderRadius: 999,
                      background: 'rgba(255,255,255,0.05)',
                      border: '1px solid rgba(255,255,255,0.08)',
                      fontSize: 10,
                      color: 'var(--text-secondary)',
                    }}>
                      Competicao em foco
                    </div>
                    {userStanding && (
                      <div style={{
                        padding: '5px 8px',
                        borderRadius: 999,
                        background: 'rgba(0,230,118,0.08)',
                        border: '1px solid rgba(0,230,118,0.2)',
                        fontSize: 10,
                        color: '#00e676',
                      }}>
                        Seu clube: {userStanding.team_name}
                      </div>
                    )}
                  </div>

                  <div style={{ marginTop: 12 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 9, color: 'var(--text-muted)', marginBottom: 4, fontFamily: 'var(--font-display)', letterSpacing: '0.08em' }}>
                      <span>Progresso da temporada</span>
                      <span>{playedRounds} / {totalRounds} rodadas</span>
                    </div>
                    <div style={{ height: 4, borderRadius: 2, background: 'rgba(255,255,255,0.08)', overflow: 'hidden' }}>
                      <div style={{ width: `${progress}%`, height: '100%', background: 'linear-gradient(90deg, #00c853, #00e676)', borderRadius: 2, transition: 'width 0.4s' }} />
                    </div>
                  </div>
                </div>

                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                  {!embedded && siblingLeagues.length > 1 && (
                    <div style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      padding: '4px',
                      borderRadius: 8,
                      background: 'var(--bg-card)',
                      border: '1px solid rgba(255,255,255,0.1)',
                    }}>
                      {siblingLeagues.map(league => {
                        const leagueId = getLeagueId(league)
                        const active = leagueId === selectedLeagueId
                        return (
                          <button key={leagueId} onClick={() => handleCalendarChange(leagueId)} style={{
                            ...btnBase,
                            padding: '6px 10px',
                            fontSize: 10,
                            borderRadius: 6,
                            background: active ? '#00e676' : 'transparent',
                            color: active ? '#001a0d' : 'var(--text-muted)',
                          }}>
                            {divisionLabel(league.division)}
                          </button>
                        )
                      })}
                    </div>
                  )}

                  {gameState && (
                    <div style={{
                      minWidth: 170,
                      padding: '8px 10px',
                      borderRadius: 8,
                      background: 'var(--bg-card)',
                      border: '1px solid rgba(255,255,255,0.1)',
                    }}>
                      <div style={{
                        fontFamily: 'var(--font-display)',
                        fontSize: 10,
                        color: gameState.current_phase === 'preseason' ? '#40c4ff' : '#00e676',
                        textTransform: 'uppercase',
                        letterSpacing: '0.1em',
                      }}>
                        Dia {gameState.current_day} / {phaseLabel(gameState.current_phase)}
                      </div>
                      <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 3 }}>
                        {fmtDate(gameState.current_date)}
                        {gameState.next_match_day ? ` / jogo em ${gameState.next_match_day} dia(s)` : ''}
                      </div>
                    </div>
                  )}

                  <button onClick={advanceDay} disabled={advancingDay} style={{
                    ...btnBase,
                    padding: '8px 14px',
                    fontSize: 11,
                    borderRadius: 8,
                    background: advancingDay ? 'rgba(255,255,255,0.08)' : 'var(--bg-card)',
                    border: '1px solid rgba(64,196,255,0.3)',
                    color: advancingDay ? 'var(--text-muted)' : '#40c4ff',
                    cursor: advancingDay ? 'not-allowed' : 'pointer',
                  }}>
                    {advancingDay ? 'Avancando...' : 'Proximo dia'}
                  </button>

                  <button onClick={() => navigate('finance')} style={{
                    ...btnBase,
                    padding: '8px 14px',
                    fontSize: 11,
                    borderRadius: 8,
                    background: 'var(--bg-card)',
                    border: '1px solid rgba(255,255,255,0.12)',
                    color: 'var(--text-primary)',
                  }}>
                    Financas
                  </button>

                  {seasonComplete ? (
                    <button onClick={handleSeasonTransition} disabled={seasonTransitioning} style={{
                      ...btnBase,
                      padding: '8px 14px',
                      fontSize: 11,
                      borderRadius: 8,
                      background: seasonTransitioning ? 'rgba(255,255,255,0.08)' : 'linear-gradient(90deg, #00c853, #00e676)',
                      color: seasonTransitioning ? 'var(--text-muted)' : '#001a0d',
                      cursor: seasonTransitioning ? 'not-allowed' : 'pointer',
                    }}>
                      {seasonTransitioning ? 'Criando...' : 'Iniciar proximo campeonato'}
                    </button>
                  ) : (
                    <button onClick={openModal} style={{
                      ...btnBase,
                      padding: '8px 14px',
                      fontSize: 11,
                      borderRadius: 8,
                      background: 'linear-gradient(90deg, #00c853, #00e676)',
                      color: '#001a0d',
                    }}>
                      Escolher clube
                    </button>
                  )}
                </div>
              </div>

              {embedded && (
                <div style={{
                  display: 'grid',
                  gridTemplateColumns: 'minmax(0, 1.65fr) minmax(280px, 0.95fr)',
                  gap: 14,
                  marginBottom: 16,
                }}>
                  <Panel title="Competicao em foco" subtitle="A navegacao principal fica concentrada na liga do seu clube.">
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 12 }}>
                      <div>
                        <div style={{ color: 'var(--text-muted)', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em' }}>Pais</div>
                        <div style={{ fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 800, marginTop: 4 }}>{selected.country}</div>
                      </div>
                      <div>
                        <div style={{ color: 'var(--text-muted)', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em' }}>Divisao</div>
                        <div style={{ fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 800, marginTop: 4 }}>{divisionLabel(selected.division)}</div>
                      </div>
                      <div>
                        <div style={{ color: 'var(--text-muted)', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em' }}>Clubes</div>
                        <div style={{ fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 800, marginTop: 4 }}>{selected.teams?.length ?? 0}</div>
                      </div>
                    </div>
                  </Panel>

                  <Panel title="Seu contexto" subtitle="Leitura rapida da situacao atual do seu clube.">
                    <div style={{ display: 'grid', gap: 10 }}>
                      <div>
                        <div style={{ color: 'var(--text-muted)', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em' }}>Clube atual</div>
                        <div style={{ fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 800, marginTop: 4 }}>
                          {userStanding?.team_name ?? 'Ainda nao selecionado'}
                        </div>
                      </div>
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                        <div>
                          <div style={{ color: 'var(--text-muted)', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em' }}>Posicao</div>
                          <div style={{ fontFamily: 'var(--font-display)', fontSize: 15, fontWeight: 800, marginTop: 4 }}>
                            {userStanding ? `${standings.findIndex(row => row.team_id === userStanding.team_id) + 1}o` : '-'}
                          </div>
                        </div>
                        <div>
                          <div style={{ color: 'var(--text-muted)', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.08em' }}>Pontos</div>
                          <div style={{ fontFamily: 'var(--font-display)', fontSize: 15, fontWeight: 800, marginTop: 4 }}>
                            {userStanding?.points ?? 0}
                          </div>
                        </div>
                      </div>
                    </div>
                  </Panel>
                </div>
              )}

              <div style={{ display: 'flex', gap: 2 }}>
                {TABS.map(item => (
                  <button key={item.id} onClick={() => handleTabChange(item.id)} style={{
                    ...btnBase,
                    padding: '9px 16px',
                    fontSize: 11,
                    borderRadius: '8px 8px 0 0',
                    background: tab === item.id ? 'var(--bg-primary)' : 'transparent',
                    borderTop: tab === item.id ? '2px solid #00e676' : '2px solid transparent',
                    color: tab === item.id ? 'var(--text-primary)' : 'var(--text-muted)',
                  }}>
                    {item.label}
                  </button>
                ))}
              </div>
            </div>

            {msg && (
              <div style={{
                padding: '8px 24px',
                fontSize: 12,
                fontFamily: 'var(--font-display)',
                flexShrink: 0,
                background: msg.startsWith('Erro') ? 'rgba(231,76,60,0.1)' : 'rgba(0,230,118,0.08)',
                borderBottom: `1px solid ${msg.startsWith('Erro') ? 'rgba(231,76,60,0.2)' : 'rgba(0,230,118,0.15)'}`,
                color: msg.startsWith('Erro') ? '#ef5350' : '#00e676',
              }}>
                {msg}
              </div>
            )}

            <div style={{ flex: 1, overflowY: 'auto', padding: '20px 24px' }}>
              {tab === 'summary' && (
                <div style={{ display: 'grid', gridTemplateColumns: embedded ? 'minmax(0, 1.5fr) minmax(300px, 0.9fr)' : 'minmax(0, 1fr)', gap: 18, alignItems: 'start' }}>
                  <Panel title={currentRound ? `Rodada ${currentRound.round_number}` : 'Rodada'} subtitle={currentRound ? `${currentRound.matches?.length ?? 0} partidas` : 'Sem rodadas disponiveis.'}>
                    {!currentRound ? (
                      <div style={{ color: 'var(--text-muted)', fontSize: 13 }}>Sem rodadas disponiveis.</div>
                    ) : (
                      <>
                        {currentRound.matches?.map((match, index) => (
                          <MatchRow key={`${match.home_team_id}-${match.away_team_id}-${index}`} match={match} showScore={false} />
                        ))}
                        <div style={{ display: 'flex', gap: 10, marginTop: 18 }}>
                          <button onClick={simulateRound} disabled={simulating || currentRound.status === 'played' || !canPlayCurrentRound} style={{
                            ...btnBase,
                            flex: 1,
                            padding: '13px 0',
                            fontSize: 12,
                            borderRadius: 8,
                            background: (simulating || currentRound.status === 'played' || !canPlayCurrentRound) ? 'rgba(255,255,255,0.06)' : 'var(--bg-secondary)',
                            border: '1px solid rgba(255,255,255,0.12)',
                            color: (simulating || currentRound.status === 'played' || !canPlayCurrentRound) ? 'var(--text-muted)' : 'var(--text-primary)',
                            cursor: (simulating || currentRound.status === 'played' || !canPlayCurrentRound) ? 'not-allowed' : 'pointer',
                          }}>
                            {simulating ? 'Simulando...' : currentRound.status === 'played' ? 'Rodada concluida' : !canPlayCurrentRound ? `Disponivel em ${fmtDate(currentRoundDate)}` : 'Simular rodada'}
                          </button>

                          {hasUnplayedUserMatch && (
                            <button disabled={!canPlayCurrentRound} onClick={() => canPlayCurrentRound && navigate('tactics', { leagueId: selectedLeagueId, saveId, roundNumber: currentRound.round_number })} style={{
                              ...btnBase,
                              flex: 1,
                              padding: '13px 0',
                              fontSize: 12,
                              borderRadius: 8,
                              background: canPlayCurrentRound ? 'linear-gradient(90deg, #00c853, #00e676)' : 'rgba(255,255,255,0.06)',
                              color: canPlayCurrentRound ? '#001a0d' : 'var(--text-muted)',
                              cursor: canPlayCurrentRound ? 'pointer' : 'not-allowed',
                            }}>
                              Jogar minha partida
                            </button>
                          )}
                        </div>
                      </>
                    )}
                  </Panel>

                  {embedded && (
                    <div style={{ display: 'grid', gap: 14 }}>
                      <Panel title="Snapshot da liga">
                        <div style={{ display: 'grid', gap: 10 }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                            <span style={{ color: 'var(--text-muted)' }}>Status</span>
                            <span style={{ fontFamily: 'var(--font-display)', color: selected.status === 'active' ? '#00e676' : 'var(--text-primary)' }}>
                              {STATUS_LABEL[selected.status] ?? selected.status}
                            </span>
                          </div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                            <span style={{ color: 'var(--text-muted)' }}>Rodada atual</span>
                            <span style={{ fontFamily: 'var(--font-display)' }}>{currentRound?.round_number ?? '-'}</span>
                          </div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                            <span style={{ color: 'var(--text-muted)' }}>Data</span>
                            <span style={{ fontFamily: 'var(--font-display)' }}>{fmtDate(currentRoundDate)}</span>
                          </div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                            <span style={{ color: 'var(--text-muted)' }}>Sua partida</span>
                            <span style={{ fontFamily: 'var(--font-display)', color: hasUnplayedUserMatch ? '#00e676' : 'var(--text-primary)' }}>
                              {hasUnplayedUserMatch ? 'Disponivel' : 'Sem pendencia'}
                            </span>
                          </div>
                        </div>
                      </Panel>

                      <Panel title="Topo da tabela">
                        {summaryStandings.length === 0 ? (
                          <div style={{ color: 'var(--text-muted)', fontSize: 12 }}>Classificacao ainda indisponivel.</div>
                        ) : (
                          <div style={{ display: 'grid', gap: 8 }}>
                            {summaryStandings.map((row, index) => {
                              const isUser = row.team_id === userTeamId
                              return (
                                <div key={`${row.team_id}-${index}`} style={{
                                  display: 'grid',
                                  gridTemplateColumns: '28px 1fr 36px',
                                  gap: 10,
                                  alignItems: 'center',
                                  padding: '8px 10px',
                                  borderRadius: 8,
                                  background: isUser ? 'rgba(0,230,118,0.08)' : 'rgba(255,255,255,0.03)',
                                  border: `1px solid ${isUser ? 'rgba(0,230,118,0.18)' : 'rgba(255,255,255,0.04)'}`,
                                }}>
                                  <span style={{ fontFamily: 'var(--font-display)', color: 'var(--text-muted)', textAlign: 'center' }}>{index + 1}</span>
                                  <span style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: isUser ? 800 : 600, color: isUser ? '#00e676' : 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                    {row.team_name}
                                  </span>
                                  <span style={{ fontFamily: 'var(--font-display)', fontWeight: 900, textAlign: 'right' }}>{row.points}</span>
                                </div>
                              )
                            })}
                          </div>
                        )}
                      </Panel>
                    </div>
                  )}
                </div>
              )}

              {tab === 'results' && (
                <div style={{ maxWidth: 760 }}>
                  {selected.rounds?.filter(round => round.status === 'played').length === 0 && (
                    <div style={{ color: 'var(--text-muted)', fontSize: 13 }}>Nenhuma rodada jogada ainda.</div>
                  )}
                  {[...(selected.rounds ?? [])].reverse().filter(round => round.status === 'played').map(round => (
                    <Panel key={round.round_number} title={`Rodada ${round.round_number}`}>
                      {round.matches?.map((match, index) => (
                        <MatchRow key={`${match.home_team_id}-${match.away_team_id}-${index}`} match={match} showScore />
                      ))}
                    </Panel>
                  ))}
                </div>
              )}

              {tab === 'calendar' && (
                <div style={{ maxWidth: 760 }}>
                  {selected.rounds?.map(round => (
                    <Panel key={round.round_number} title={`Rodada ${round.round_number}`} subtitle={round.status === 'played' ? 'Concluida' : 'Agendada'}>
                      {round.matches?.map((match, index) => {
                        const score = matchScores[match.match_id]
                        const home = teamName(match.home_team_id)
                        const away = teamName(match.away_team_id)
                        const isUser = userTeamId && (match.home_team_id === userTeamId || match.away_team_id === userTeamId)
                        return (
                          <div key={`${match.home_team_id}-${match.away_team_id}-${index}`} style={{
                            display: 'flex',
                            alignItems: 'center',
                            gap: 8,
                            padding: '6px 10px',
                            borderRadius: 8,
                            marginBottom: 4,
                            background: isUser ? 'rgba(0,230,118,0.05)' : 'transparent',
                            border: `1px solid ${isUser ? 'rgba(0,230,118,0.12)' : 'transparent'}`,
                          }}>
                            <span style={{ flex: 1, fontSize: 12, color: 'var(--text-secondary)', textAlign: 'right', fontFamily: 'var(--font-display)', fontWeight: isUser ? 700 : 400 }}>{home}</span>
                            <span style={{ width: 72, textAlign: 'center', fontSize: 12, color: match.played ? 'var(--text-primary)' : 'var(--text-muted)', fontFamily: 'var(--font-display)', fontWeight: 700 }}>
                              {match.played ? (score ? `${score.home} - ${score.away}` : '-') : fmtDate(match.scheduled_date)}
                            </span>
                            <span style={{ flex: 1, fontSize: 12, color: 'var(--text-secondary)', fontFamily: 'var(--font-display)', fontWeight: isUser ? 700 : 400 }}>{away}</span>
                          </div>
                        )
                      })}
                    </Panel>
                  ))}
                </div>
              )}

              {tab === 'standings' && (
                <div style={{ maxWidth: 1180 }}>
                  <Panel title="Classificacao" subtitle="Panorama da competicao e destaques individuais.">
                    {standings.length === 0 ? (
                      <div style={{ color: 'var(--text-muted)', fontSize: 13 }}>Sem classificacao disponivel.</div>
                    ) : (
                      <>
                        <div style={{ border: '1px solid rgba(255,255,255,0.08)', borderRadius: 10, overflow: 'hidden' }}>
                          <div style={{ display: 'grid', gridTemplateColumns: '32px 1fr 36px 36px 36px 36px 46px 46px auto', padding: '8px 12px', borderBottom: '1px solid rgba(255,255,255,0.07)', background: 'rgba(255,255,255,0.02)' }}>
                            {['#', 'Equipe', 'J', 'V', 'E', 'D', 'SG', 'P', 'Forma'].map(header => (
                              <span key={header} style={{ fontFamily: 'var(--font-display)', fontSize: 9, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.1em', textAlign: header === 'Equipe' ? 'left' : 'center' }}>
                                {header}
                              </span>
                            ))}
                          </div>

                          {standings.map((row, index) => {
                            const total = standings.length
                            const isUser = row.team_id === userTeamId
                            const zoneAccess = index < 4
                            const zoneRel = index >= total - 4
                            return (
                              <div key={`${row.team_id}-${index}`} style={{
                                display: 'grid',
                                gridTemplateColumns: '32px 1fr 36px 36px 36px 36px 46px 46px auto',
                                padding: '9px 12px',
                                borderBottom: '1px solid rgba(255,255,255,0.04)',
                                background: isUser ? 'rgba(0,230,118,0.06)' : index % 2 === 0 ? 'transparent' : 'rgba(255,255,255,0.01)',
                                borderLeft: zoneAccess ? '2px solid rgba(0,230,118,0.5)' : zoneRel ? '2px solid rgba(231,76,60,0.5)' : '2px solid transparent',
                              }}>
                                <span style={{ fontFamily: 'var(--font-display)', fontSize: 12, color: 'var(--text-muted)', textAlign: 'center' }}>{index + 1}</span>
                                {onViewTeamSquad ? (
                                  <button onClick={() => onViewTeamSquad(row.team_id, row.team_name, row.logo_url)} style={{
                                    background: 'none',
                                    border: 'none',
                                    cursor: 'pointer',
                                    padding: 0,
                                    fontFamily: 'var(--font-display)',
                                    fontSize: 13,
                                    fontWeight: isUser ? 800 : 600,
                                    color: isUser ? '#00e676' : 'var(--text-primary)',
                                    overflow: 'hidden',
                                    textOverflow: 'ellipsis',
                                    whiteSpace: 'nowrap',
                                    textAlign: 'left',
                                    textDecoration: 'underline',
                                    textDecorationStyle: 'dotted',
                                    textUnderlineOffset: 3,
                                  }}>
                                    {row.team_name}
                                  </button>
                                ) : (
                                  <span style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: isUser ? 800 : 600, color: isUser ? '#00e676' : 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                    {row.team_name}
                                  </span>
                                )}
                                {[row.played, row.won, row.drawn, row.lost].map((value, innerIndex) => (
                                  <span key={innerIndex} style={{ fontFamily: 'var(--font-display)', fontSize: 12, color: 'var(--text-secondary)', textAlign: 'center' }}>{value}</span>
                                ))}
                                <span style={{ fontFamily: 'var(--font-display)', fontSize: 12, color: row.goal_difference > 0 ? '#00e676' : row.goal_difference < 0 ? '#ef5350' : 'var(--text-secondary)', textAlign: 'center' }}>
                                  {row.goal_difference > 0 ? `+${row.goal_difference}` : row.goal_difference}
                                </span>
                                <span style={{ fontFamily: 'var(--font-display)', fontSize: 14, fontWeight: 900, color: isUser ? '#00e676' : 'var(--text-primary)', textAlign: 'center' }}>{row.points}</span>
                                <div style={{ display: 'flex', gap: 3, alignItems: 'center', paddingLeft: 6 }}>
                                  {(row.form ?? []).map((form, innerIndex) => (
                                    <div key={innerIndex} style={{
                                      width: 14,
                                      height: 14,
                                      borderRadius: 3,
                                      background: formColor(form),
                                      display: 'grid',
                                      placeItems: 'center',
                                      fontSize: 8,
                                      fontWeight: 800,
                                      color: '#000',
                                    }}>{form}</div>
                                  ))}
                                </div>
                              </div>
                            )
                          })}
                        </div>

                        <div style={{ display: 'flex', gap: 16, marginTop: 12, fontSize: 10, color: 'var(--text-muted)' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                            <div style={{ width: 10, height: 10, borderRadius: 2, background: 'rgba(0,230,118,0.5)' }} />
                            Zona de acesso
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                            <div style={{ width: 10, height: 10, borderRadius: 2, background: 'rgba(231,76,60,0.5)' }} />
                            Zona de rebaixamento
                          </div>
                        </div>

                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(220px, 1fr))', gap: 12, marginTop: 16 }}>
                          {[
                            ['Artilharia', topScorers, 'goals'],
                            ['Assistencias', topAssists, 'assists'],
                            ['Cartoes amarelos', topYellowCards, 'yellow_cards'],
                            ['Mais faltas', topFouls, 'fouls'],
                            ['Passes tentados', topPassAttempts, 'passes_attempted'],
                            ['Passes concluidos', topPassCompleted, 'passes_completed'],
                            ['Desarmes', topTackles, 'tackles'],
                            ['Melhor pontuacao', topRatings, 'rating_average'],
                          ].map(([title, rows, statKey]) => (
                            <div key={title} style={{ background: 'rgba(255,255,255,0.02)', border: '1px solid rgba(255,255,255,0.06)', borderRadius: 10, overflow: 'hidden' }}>
                              <div style={{ padding: '11px 14px', borderBottom: '1px solid rgba(255,255,255,0.07)', fontFamily: 'var(--font-display)', fontSize: 12, fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.12em' }}>
                                {title}
                              </div>
                              {rows.length === 0 ? (
                                <div style={{ padding: 12, fontSize: 11, color: 'var(--text-muted)' }}>Sem dados ainda.</div>
                              ) : rows.map((player, index) => (
                                <div key={`${title}-${player.player_id ?? player.player_name}`} style={{ display: 'grid', gridTemplateColumns: '24px 1fr 40px', gap: 8, padding: '9px 14px', borderBottom: '1px solid rgba(255,255,255,0.04)' }}>
                                  <span style={{ fontFamily: 'var(--font-display)', fontSize: 12, color: 'var(--text-muted)' }}>{index + 1}</span>
                                  <div style={{ minWidth: 0 }}>
                                    <div style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                      {player.player_name}
                                    </div>
                                    <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 3 }}>
                                      {(player.team_name || teamName(player.current_team_id))} / {player.position || '-'}
                                    </div>
                                  </div>
                                  <span style={{ fontFamily: 'var(--font-display)', fontSize: 17, fontWeight: 900, color: '#00e676', textAlign: 'right' }}>
                                    {statKey === 'rating_average' ? Number(player[statKey] ?? 0).toFixed(2) : player[statKey] ?? 0}
                                  </span>
                                </div>
                              ))}
                            </div>
                          ))}
                        </div>
                      </>
                    )}
                  </Panel>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {matchDetail && (
        <>
          <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.78)', zIndex: 1000 }} onClick={() => setMatchDetail(null)} />
          <div style={{
            position: 'fixed',
            top: '50%',
            left: '50%',
            transform: 'translate(-50%,-50%)',
            zIndex: 1001,
            background: '#0d1721',
            border: '1px solid rgba(0,230,118,0.25)',
            borderRadius: 16,
            width: 'min(900px, 92vw)',
            maxHeight: '86vh',
            overflowY: 'auto',
            boxShadow: '0 18px 52px rgba(0,0,0,0.8)',
            padding: 0,
          }}>
            <div style={{ position: 'sticky', top: 0, padding: '18px 18px 12px', background: 'rgba(13,23,33,0.96)', borderBottom: '1px solid rgba(255,255,255,0.08)', zIndex: 1 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
                <div style={{ fontFamily: 'var(--font-display)', fontSize: 15, fontWeight: 900, textTransform: 'uppercase', color: 'var(--text-primary)' }}>
                  {teamName(matchDetail.match.home_team_id)} {matchDetail.score ? `${matchDetail.score.home} - ${matchDetail.score.away}` : '? - ?'} {teamName(matchDetail.match.away_team_id)}
                </div>
                <button onClick={() => setMatchDetail(null)} style={{ ...btnBase, padding: '6px 12px', fontSize: 10, borderRadius: 8, background: 'rgba(255,255,255,0.05)', color: 'var(--text-secondary)' }}>
                  Fechar
                </button>
              </div>
            </div>

            <div style={{ padding: 18 }}>
              {matchDetailLoading ? (
                <div style={{ color: 'var(--text-muted)', fontSize: 12 }}>Carregando estatisticas da partida...</div>
              ) : matchDetail.error ? (
                <div style={{ color: '#ef5350', fontSize: 12 }}>{matchDetail.error}</div>
              ) : (
                <div style={{ display: 'grid', gap: 18 }}>
                  {['home', 'away'].map(side => {
                    const players = matchDetail.details?.[side] || []
                    const teamId = side === 'home' ? matchDetail.match.home_team_id : matchDetail.match.away_team_id
                    return (
                      <div key={side} style={{ background: 'rgba(255,255,255,0.02)', border: '1px solid rgba(255,255,255,0.07)', borderRadius: 12, overflow: 'hidden' }}>
                        <div style={{ padding: '12px 14px', borderBottom: '1px solid rgba(255,255,255,0.06)', fontFamily: 'var(--font-display)', fontSize: 12, fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.12em', color: 'var(--text-primary)' }}>
                          {teamName(teamId)}
                        </div>
                        {players.length === 0 ? (
                          <div style={{ padding: 14, fontSize: 12, color: 'var(--text-muted)' }}>Nenhum jogador com registro de partida encontrado.</div>
                        ) : (
                          <div style={{ overflowX: 'auto' }}>
                            <div style={{ display: 'grid', gridTemplateColumns: 'minmax(120px, 1.5fr) 52px 42px 42px 42px 42px 42px 42px', minWidth: 520, padding: '10px 12px', fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.08em', borderBottom: '1px solid rgba(255,255,255,0.06)' }}>
                              <span>Jogador</span>
                              <span>Nota</span>
                              <span>G</span>
                              <span>A</span>
                              <span>F</span>
                              <span>AM</span>
                              <span>VM</span>
                              <span>SS</span>
                            </div>
                            {players.map(player => (
                              <div key={`${teamId}-${player.name}`} style={{ display: 'grid', gridTemplateColumns: 'minmax(120px, 1.5fr) 52px 42px 42px 42px 42px 42px 42px', minWidth: 520, padding: '10px 12px', borderBottom: '1px solid rgba(255,255,255,0.04)', alignItems: 'center' }}>
                                <span style={{ fontSize: 12, color: 'var(--text-primary)', fontWeight: 700 }}>{player.name}</span>
                                <span style={{ fontSize: 12, color: '#00e676', fontFamily: 'var(--font-display)', fontWeight: 800 }}>{Number(player.rating || 0).toFixed(1)}</span>
                                <span style={{ fontSize: 12, color: 'var(--text-primary)' }}>{player.goals}</span>
                                <span style={{ fontSize: 12, color: 'var(--text-primary)' }}>{player.assists}</span>
                                <span style={{ fontSize: 12, color: 'var(--text-primary)' }}>{player.fouls}</span>
                                <span style={{ fontSize: 12, color: '#ffd740' }}>{player.yellow_cards}</span>
                                <span style={{ fontSize: 12, color: '#ef5350' }}>{player.red_cards}</span>
                                <span style={{ fontSize: 12, color: '#69f0ae' }}>{player.saves}</span>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          </div>
        </>
      )}

      {showModal && (
        <>
          <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.75)', zIndex: 998 }} onClick={() => setShowModal(false)} />
          <div style={{
            position: 'fixed',
            top: '50%',
            left: '50%',
            transform: 'translate(-50%,-50%)',
            zIndex: 999,
            background: '#111820',
            border: '1px solid rgba(0,230,118,0.2)',
            borderRadius: 12,
            padding: '22px 26px',
            width: 360,
            maxHeight: '80vh',
            overflowY: 'auto',
            boxShadow: '0 16px 48px rgba(0,0,0,0.7)',
          }}>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 800, letterSpacing: '0.14em', color: 'var(--text-primary)', marginBottom: 14, textTransform: 'uppercase' }}>
              Escolha seu time
            </div>
            {modalTeams.length === 0 && (
              <div style={{ color: 'var(--text-muted)', fontSize: 12, marginBottom: 12 }}>Nenhum time encontrado na liga.</div>
            )}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 14 }}>
              {modalTeams.map(team => (
                <button key={team._id} onClick={() => chooseTeam(team._id)} style={{
                  ...btnBase,
                  padding: '12px 16px',
                  borderRadius: 8,
                  textAlign: 'left',
                  background: team._id === userTeamId ? 'rgba(0,230,118,0.1)' : 'var(--bg-card)',
                  border: `1px solid ${team._id === userTeamId ? 'rgba(0,230,118,0.35)' : 'rgba(255,255,255,0.08)'}`,
                  color: team._id === userTeamId ? '#00e676' : 'var(--text-primary)',
                  textTransform: 'none',
                  letterSpacing: 0,
                  fontSize: 14,
                  fontWeight: 700,
                }}>
                  {team.name}
                </button>
              ))}
            </div>
            <button onClick={() => setShowModal(false)} style={{
              ...btnBase,
              width: '100%',
              padding: '10px 0',
              fontSize: 11,
              background: 'transparent',
              border: '1px solid rgba(255,255,255,0.07)',
              borderRadius: 6,
              color: 'var(--text-muted)',
            }}>Fechar</button>
          </div>
        </>
      )}
    </div>
  )
}
