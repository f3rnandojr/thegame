import { useState, useRef, useEffect, useMemo } from 'react'
import { useMatchStore } from '../store'
import { teamsAPI, matchAPI, userTeamAPI, leagueAPI } from '../services/api'
import { getEventSpeed, EVENT_TYPES } from '../engine/matchEngine'
import Scoreboard from '../components/Scoreboard'
import EventBadge from '../components/EventBadge'
import EventTimeline from '../components/EventTimeline'
import AssistantCoach from '../components/AssistantCoach'
import MatchStats from '../components/MatchStats'
import LiveMatchPitch from '../components/LiveMatchPitch'
import TacticsPage from './TacticsPage'

const IMPORTANT_EVENTS = new Set([
  'goal','shot','save','tackle','foul','yellow_card','red_card',
  'offside','corner','free_kick','substitution','injury','cramp',
  'half_time','full_time'
])

const MILESTONES = new Set([45, 60, 75, 90])

const PITCH_EVENT_PRIORITY = [
  'ball_in_net', 'goal',
  'shot_release', 'shot', 'shot_saved', 'save',
  'pass_start', 'pass', 'pass_complete',
  'carry', 'dribble',
  'duel', 'tackle', 'tackle_success',
  'foul', 'foul_committed',
  'set_piece', 'corner', 'free_kick', 'penalty',
  'tactical_adjustment',
  'possession_change', 'restart', 'kickoff',
]

function normalizeId(id) {
  if (!id) return ''
  if (typeof id !== 'object') return String(id)
  return String(id.$oid ?? id.oid ?? id.id ?? id._id ?? id.team_id ?? id.teamId ?? '')
}

export default function MatchPage({ navigate, leagueContext }) {
  const store = useMatchStore()
  const {
    homeTeam, awayTeam, homePlayers, awayPlayers,
    playerRatings,
    score, matchStatus, currentMinute,
    setHomeTeam, setAwayTeam, setHomePlayers, setAwayPlayers,
    setMatchEvents, setMatchStatus, setScore, setCurrentMinute, setPossession,
    initPlayers, updateRating, updateStamina, addAssistantAlert, resetMatch,
    shouldAutoSimulate, setShouldAutoSimulate,
    pendingSimulation, clearPendingSimulation,
    setSelectedStrategy, setSelectedFormation,
    setPlayerRatings, setStaminaSnapshots,
  } = store

  const [teams, setTeams]               = useState([])
  const [currentEvent, setCurrentEvent] = useState(null)
  const [badgeVisible, setBadgeVisible] = useState(false)
  const [allEvents, setAllEvents]       = useState([])
  const [visibleEvents, setVisibleEvents] = useState([])
  const [pitchEvent, setPitchEvent]     = useState(null)
  const [isSimulating, setIsSimulating]     = useState(false)
  const [showTacticsModal, setShowTacticsModal] = useState(false)
  const [leagueUserTeamId, setLeagueUserTeamId] = useState(null)
  const timeoutRef      = useRef(null)
  const alreadyAlerted  = useRef(new Set())
  const simulateFnRef   = useRef(null)
  const simulatingGuardRef = useRef(false)
  const isPausedRef     = useRef(false)
  const nextFnRef       = useRef(null)
  const playingRef      = useRef(false)
  const lineupBeforeModalRef = useRef(null)
  const manualSubstitutionsRef = useRef([])
  const eventSourceRef  = useRef(null)
  const streamResumeRef = useRef(null)
  const liveMatchIdRef   = useRef(null)

  useEffect(() => {
    teamsAPI.getAll().then(r => setTeams(r.data)).catch(console.error)
  }, [])

  useEffect(() => {
  async function loadLeagueMatchContext() {
      const simulation = pendingSimulation?.type === 'league-user-match' ? pendingSimulation : null
      const contextLeagueId = simulation?.leagueId || leagueContext?.leagueId
      const contextRoundNumber = simulation?.roundNumber || leagueContext?.roundNumber
      const contextAutoSimulate = simulation?.autoSimulate || leagueContext?.autoSimulate

      console.log('[MATCH_START] context:', {
        leagueContext,
        pendingSimulation,
        contextLeagueId,
        contextRoundNumber,
        contextAutoSimulate,
        matchStatus,
      })

      if (!contextLeagueId || !contextRoundNumber) return
      if (matchStatus !== 'idle' || simulatingGuardRef.current) return

      try {
        const [utRes, leagueRes] = await Promise.all([
          userTeamAPI.get(leagueContext?.saveId),
          leagueAPI.getById(contextLeagueId, leagueContext?.saveId),
        ])
        const userTeamId = normalizeId(utRes.data?.team_id)
        console.log('[MATCH_START] userTeamId:', userTeamId)
        if (!userTeamId) return
        setLeagueUserTeamId(userTeamId)

        const round = leagueRes.data?.rounds?.find(
          r => Number(r.round_number) === Number(contextRoundNumber)
        )
        console.log('[MATCH_START] round:', round?.round_number, round?.status)
        const scheduledMatch = round?.matches?.find(m =>
          !m.played && [normalizeId(m.home_team_id), normalizeId(m.away_team_id)].includes(userTeamId)
        )
        console.log('[MATCH_START] scheduledMatch:', scheduledMatch)
        if (!scheduledMatch) return

        const homeId = normalizeId(scheduledMatch.home_team_id)
        const awayId = normalizeId(scheduledMatch.away_team_id)
        const needsHome = normalizeId(homeTeam?._id) !== homeId
        const needsAway = normalizeId(awayTeam?._id) !== awayId
        let loadedHomeTeam = homeTeam
        let loadedAwayTeam = awayTeam
        let loadedHomePlayers = homePlayers
        let loadedAwayPlayers = awayPlayers
        const rosterContext = { league_id: contextLeagueId, round_number: contextRoundNumber, world_id: leagueContext?.saveId || 'legacy' }

        if (needsHome) {
          const homeRes = await teamsAPI.getById(homeId, { world_id: leagueContext?.saveId || 'legacy' })
          loadedHomeTeam = homeRes.data
          setHomeTeam(loadedHomeTeam)
          loadedHomePlayers = await loadTeamPlayers(loadedHomeTeam, 'home', rosterContext)
        } else if (!homePlayers.starters?.length) {
          loadedHomePlayers = await loadTeamPlayers(homeTeam, 'home', rosterContext)
        }

        if (needsAway) {
          const awayRes = await teamsAPI.getById(awayId, { world_id: leagueContext?.saveId || 'legacy' })
          loadedAwayTeam = awayRes.data
          setAwayTeam(loadedAwayTeam)
          loadedAwayPlayers = await loadTeamPlayers(loadedAwayTeam, 'away', rosterContext)
        } else if (!awayPlayers.starters?.length) {
          loadedAwayPlayers = await loadTeamPlayers(awayTeam, 'away', rosterContext)
        }

        if ((shouldAutoSimulate || contextAutoSimulate) && !simulatingGuardRef.current) {
          setShouldAutoSimulate(false)
          await runSimulation({
            home: loadedHomeTeam,
            away: loadedAwayTeam,
            homeRoster: loadedHomePlayers,
            awayRoster: loadedAwayPlayers,
            userTeamId,
            leagueId: contextLeagueId,
            roundNumber: contextRoundNumber,
            userLineup: simulation?.userLineup,
            playerRoles: simulation?.playerRoles,
          })
        }
      } catch (e) {
        console.error('Erro ao carregar partida da rodada:', e)
      }
    }

    loadLeagueMatchContext()
  }, [leagueContext?.leagueId, leagueContext?.roundNumber, leagueContext?.autoSimulate, pendingSimulation, matchStatus])

  // Auto-simulate when coming back from TacticsPage
  useEffect(() => {
    const wantsAutoSimulate = shouldAutoSimulate || leagueContext?.autoSimulate
    const rostersReady = homePlayers.starters?.length > 0 && awayPlayers.starters?.length > 0
    if (wantsAutoSimulate && homeTeam && awayTeam && rostersReady && matchStatus === 'idle' && !simulatingGuardRef.current) {
      setShouldAutoSimulate(false)
      simulateFnRef.current?.()
    }
  }, [shouldAutoSimulate, leagueContext?.autoSimulate, homeTeam, awayTeam, homePlayers, awayPlayers, matchStatus])

  async function loadTeamPlayers(team, side, context = {}) {
    try {
      const res = await teamsAPI.getWithPlayers(team._id, context)
      const { starters, bench, unavailable = [] } = res.data
      if (side === 'home') setHomePlayers({ starters, bench, unavailable })
      else setAwayPlayers({ starters, bench, unavailable })
      return { starters, bench, unavailable }
    } catch (e) {
      console.error(e)
      return { starters: [], bench: [] }
    }
  }

  async function selectHome(team) {
    setHomeTeam(team)
    await loadTeamPlayers(team, 'home')
  }

  async function selectAway(team) {
    setAwayTeam(team)
    await loadTeamPlayers(team, 'away')
  }

  async function runSimulation({
    home = homeTeam,
    away = awayTeam,
    homeRoster = homePlayers,
    awayRoster = awayPlayers,
    userTeamId = leagueUserTeamId,
    leagueId = leagueContext?.leagueId,
    roundNumber = leagueContext?.roundNumber,
    userLineup = pendingSimulation?.userLineup,
    playerRoles = pendingSimulation?.playerRoles,
  } = {}) {
    console.log('[MATCH_START] runSimulation input:', {
      home: home?.name,
      away: away?.name,
      homeStarters: homeRoster.starters?.length,
      awayStarters: awayRoster.starters?.length,
      leagueId,
      roundNumber,
      userTeamId,
      userLineup,
      playerRoles,
    })
    if (!home || !away || simulatingGuardRef.current) return
    if (!homeRoster.starters?.length || !awayRoster.starters?.length) return
    simulatingGuardRef.current = true
    clearTimeout(timeoutRef.current)
    eventSourceRef.current?.close()
    eventSourceRef.current = null
    streamResumeRef.current = null
    liveMatchIdRef.current = null
    isPausedRef.current = false
    setIsSimulating(true)
    resetMatch()
    manualSubstitutionsRef.current = []
    lineupBeforeModalRef.current = null
    alreadyAlerted.current.clear()
    setAllEvents([])
    setVisibleEvents([])
    setPitchEvent(null)
    setMatchStatus('simulating')
    initPlayers(homeRoster, awayRoster)

    try {
      const res = leagueId && roundNumber
        ? await leagueAPI.simulateUserMatch(leagueId, {
            round_number: roundNumber,
            user_team_id: userTeamId || home._id,
            world_id: leagueContext?.saveId || 'legacy',
            match_instructions: { user_lineup: userLineup, player_roles: playerRoles ?? {} },
          })
        : await matchAPI.simulate(home._id, away._id, { user_lineup: userLineup, player_roles: playerRoles ?? {} }, leagueContext?.saveId || 'legacy')
      clearPendingSimulation()
      let replay = null
      if (res.data.match_id) {
        try {
          replay = (await matchAPI.getReplay(res.data.match_id, leagueContext?.saveId)).data
        } catch (e) {
          console.warn('Replay minuto a minuto indisponivel, usando eventos diretos.', e)
        }
      }

      const events = res.data.events || replay?.events || []
      // player_positions já vem dentro de cada evento
      // não precisa extrair separado — só garantir
      // que o sorted preserva todos os campos:
      const sorted = [...events].sort((a, b) => {
        if (a.minute !== b.minute) return a.minute - b.minute
        return (a.event_index || 0) - (b.event_index || 0)
      })
      console.log('[PITCH] primeiro evento com player_positions:', sorted.find(e => e.player_positions?.length > 0))
      setMatchEvents(sorted)
      setAllEvents(sorted)
      if (replay?.player_ratings || res.data.player_ratings) {
        setPlayerRatings(replay?.player_ratings || res.data.player_ratings)
      }
      if (replay?.stamina_snapshots || res.data.stamina_snapshots) {
        setStaminaSnapshots(replay?.stamina_snapshots || res.data.stamina_snapshots)
      }
      if (res.data.match_id && replay?.timeline?.length) {
        liveMatchIdRef.current = res.data.match_id
        playReplayStream(res.data.match_id, replay.timeline, sorted)
      }
      else if (replay?.timeline?.length) playReplayTimeline(replay.timeline, sorted)
      else playEvents(sorted)
    } catch (e) {
      console.error(e)
      setMatchStatus('idle')
      setIsSimulating(false)
      simulatingGuardRef.current = false
      playingRef.current = false
    }
  }

  async function handleSimulate() {
    await runSimulation()
  }

  // Keep ref always pointing to the latest handleSimulate closure
  simulateFnRef.current = handleSimulate

  function sortMatchEvents(events) {
    return [...(events || [])].sort((a, b) => {
      if (a.minute !== b.minute) return a.minute - b.minute
      if ((a.event_index || 0) !== (b.event_index || 0)) return (a.event_index || 0) - (b.event_index || 0)
      if (a.type === 'half_time') return 1
      if (b.type === 'half_time') return -1
      if (a.type === 'full_time') return 1
      if (b.type === 'full_time') return -1
      return 0
    })
  }

  function pickPitchEvent(events) {
    const withCoords = (events || []).filter(e => e && e.x != null && e.y != null)
    if (!withCoords.length) return null
    return [...withCoords].sort((a, b) => {
      const ai = PITCH_EVENT_PRIORITY.indexOf(a.type)
      const bi = PITCH_EVENT_PRIORITY.indexOf(b.type)
      const ap = ai === -1 ? 999 : ai
      const bp = bi === -1 ? 999 : bi
      if (ap !== bp) return ap - bp
      return (b.event_index || 0) - (a.event_index || 0)
    })[0]
  }

  function checkAssistantAlerts(minute) {
    if (!MILESTONES.has(minute)) return
    const key = `milestone_${minute}`
    if (alreadyAlerted.current.has(key)) return
    alreadyAlerted.current.add(key)

    const liveState = useMatchStore.getState()
    const ratings = liveState.playerRatings
    const stamina = liveState.playerStamina
    const allStart = [...liveState.homePlayers.starters, ...liveState.awayPlayers.starters]

    allStart.forEach(p => {
      const r = ratings[p._id] ?? 6.0
      const s = stamina[p._id] ?? 100
      if (s < 20) {
        addAssistantAlert({
          urgency: 'urgent',
          message: `${p.name.split(' ').pop()} no limite físico.`,
          suggestion: 'Substituição urgente recomendada.',
        })
      } else if (r < 5.5 && s < 40) {
        addAssistantAlert({
          urgency: 'warning',
          message: `${p.name.split(' ').pop()} caindo de rendimento.`,
          suggestion: 'Considere uma substituição.',
        })
      }
    })
  }

  function playEvents(events, initialHome = 0, initialAway = 0) {
    if (playingRef.current) return
    playingRef.current = true
    let i = 0
    let homeScore = initialHome
    let awayScore = initialAway

    function next() {
      nextFnRef.current = next
      if (isPausedRef.current) return

      if (i >= events.length) {
        setIsSimulating(false)
        simulatingGuardRef.current = false
        playingRef.current = false
        setMatchStatus('finished')
        return
      }

      const event = events[i++]
      const minute = event.minute || 0

      const blockedByManualSub = manualSubstitutionsRef.current.some(sub =>
        event.player_name === sub.outName && minute >= sub.minute
      )
      if (blockedByManualSub) {
        timeoutRef.current = setTimeout(next, 0)
        return
      }

      if (event.type === 'half_time') {
        setCurrentEvent(event)
        setMatchStatus('halftime')
        setBadgeVisible(false)
        setCurrentMinute(45)
        setVisibleEvents(prev => [...prev, event])
        playingRef.current = false
        return
      }

      setCurrentMinute(minute)
      setPossession(event.team)
      setCurrentEvent(event)
      if (event.x != null && event.y != null) setPitchEvent(event)  // já inclui player_positions
      setBadgeVisible(true)

      if (event.type === 'goal') {
        console.log('[GOAL]', event.player_name, event.minute, event.team)
        if (event.team === 'home') homeScore++
        else awayScore++
        setScore({ home: homeScore, away: awayScore })
      }

      if (minute >= 60) {
        const liveState = useMatchStore.getState()
        updateStamina(minute, [...liveState.homePlayers.starters, ...liveState.awayPlayers.starters])
      }

      if (event.player_name && event.type) {
        const liveState = useMatchStore.getState()
        updateRating(event.player_name, event.type, {
          home: liveState.homePlayers,
          away: liveState.awayPlayers,
        })
      }

      checkAssistantAlerts(minute)

      if (IMPORTANT_EVENTS.has(event.type)) {
        setVisibleEvents(prev => [...prev, event])
      }

      const speed = getEventSpeed(event.type)
      timeoutRef.current = setTimeout(() => {
        setBadgeVisible(false)
        timeoutRef.current = setTimeout(next, 120)
      }, speed)
    }

    next()
  }

  function applyReplayEvent(event, minute) {
    const blockedByManualSub = manualSubstitutionsRef.current.some(sub =>
      event.player_name === sub.outName && minute >= sub.minute
    )
    if (blockedByManualSub) return false

    setPossession(event.team)

    if (event.player_name && event.type) {
      const liveState = useMatchStore.getState()
      updateRating(event.player_name, event.type, {
        home: liveState.homePlayers,
        away: liveState.awayPlayers,
      })
    }

    return true
  }

  function applyReplayFrame(frame) {
    const minute = frame.minute || 0
    const frameEvents = sortMatchEvents(frame.events || [])
    const visibleFrameEvents = []
    let featuredEvent = null
    const nextPitchEvent = pickPitchEvent(frameEvents)

    setCurrentMinute(minute)
    setScore(frame.score || useMatchStore.getState().score)
    if (nextPitchEvent) setPitchEvent(nextPitchEvent)

    if (minute >= 60) {
      const liveState = useMatchStore.getState()
      updateStamina(minute, [...liveState.homePlayers.starters, ...liveState.awayPlayers.starters])
    }

    for (const event of frameEvents) {
      if (!applyReplayEvent(event, minute)) continue
      if (IMPORTANT_EVENTS.has(event.type)) {
        visibleFrameEvents.push(event)
        featuredEvent = event
      }
    }

    if (visibleFrameEvents.length) {
      setVisibleEvents(prev => [...prev, ...visibleFrameEvents])
    }

    checkAssistantAlerts(minute)

    if (featuredEvent && featuredEvent.type !== 'half_time') {
      setCurrentEvent(featuredEvent)
      setBadgeVisible(true)
      clearTimeout(timeoutRef.current)
      timeoutRef.current = setTimeout(() => setBadgeVisible(false), Math.min(getEventSpeed(featuredEvent.type), 900))
    } else {
      setBadgeVisible(false)
    }

    return { frameEvents, featuredEvent }
  }

  function playReplayStream(matchId, fallbackTimeline = [], allSortedEvents = [], startMinute = 1) {
    eventSourceRef.current?.close()
    eventSourceRef.current = null
    playingRef.current = true
    setMatchStatus('simulating')
    if (allSortedEvents.length) setAllEvents(allSortedEvents)

    const source = new EventSource(matchAPI.streamUrl(matchId, {
      start_minute: startMinute,
      delay_ms: 1000,
    }))
    eventSourceRef.current = source
    liveMatchIdRef.current = matchId

    source.addEventListener('frame', (message) => {
      if (isPausedRef.current) return
      const frame = JSON.parse(message.data)
      const { frameEvents } = applyReplayFrame(frame)

      if (frameEvents.some(event => event.type === 'half_time')) {
        source.close()
        if (eventSourceRef.current === source) eventSourceRef.current = null
        streamResumeRef.current = { matchId, nextMinute: 46 }
        setCurrentEvent(frameEvents.find(event => event.type === 'half_time') || null)
        setMatchStatus('halftime')
        setBadgeVisible(false)
        setCurrentMinute(45)
        playingRef.current = false
      }
    })

    source.addEventListener('finished', (message) => {
      const payload = JSON.parse(message.data || '{}')
      if (payload.score) setScore(payload.score)
      source.close()
      if (eventSourceRef.current === source) eventSourceRef.current = null
      setIsSimulating(false)
      simulatingGuardRef.current = false
      playingRef.current = false
      streamResumeRef.current = null
      liveMatchIdRef.current = null
      setMatchStatus('finished')
      setCurrentMinute(90)
    })

    source.onerror = () => {
      source.close()
      if (eventSourceRef.current === source) eventSourceRef.current = null
      streamResumeRef.current = null
      liveMatchIdRef.current = null
      playingRef.current = false
      if (fallbackTimeline.length) playReplayTimeline(fallbackTimeline.filter(frame => frame.minute >= startMinute), allSortedEvents)
      else {
        setIsSimulating(false)
        simulatingGuardRef.current = false
        setMatchStatus('finished')
      }
    }
  }

  function playReplayTimeline(timeline, allSortedEvents = []) {
    if (playingRef.current) return
    playingRef.current = true
    let i = 0

    function next() {
      nextFnRef.current = next
      if (isPausedRef.current) return

      if (i >= timeline.length) {
        setScore(timeline[timeline.length - 1]?.score || useMatchStore.getState().score)
        setIsSimulating(false)
        simulatingGuardRef.current = false
        playingRef.current = false
        setMatchStatus('finished')
        setCurrentMinute(90)
        return
      }

      const frame = timeline[i++]
      const { frameEvents, featuredEvent } = applyReplayFrame(frame)

      if (frameEvents.some(event => event.type === 'half_time')) {
        setCurrentEvent(frameEvents.find(event => event.type === 'half_time') || featuredEvent)
        setMatchStatus('halftime')
        setBadgeVisible(false)
        setCurrentMinute(45)
        playingRef.current = false
        return
      }

      const speed = featuredEvent ? Math.min(getEventSpeed(featuredEvent.type), 900) : 180
      timeoutRef.current = setTimeout(() => {
        if (featuredEvent) setBadgeVisible(false)
        timeoutRef.current = setTimeout(next, 40)
      }, speed)
    }

    if (allSortedEvents.length) setAllEvents(allSortedEvents)
    next()
  }

  async function handleOpenTactics() {
    isPausedRef.current = true
    clearTimeout(timeoutRef.current)
    if (liveMatchIdRef.current) {
      try {
        await matchAPI.pauseLive(liveMatchIdRef.current)
      } catch (e) {
        console.warn('Nao foi possivel pausar a sessao ao vivo no backend.', e)
      }
    }
    const side = userControlledSide
    const liveState = useMatchStore.getState()
    const players = side === 'away' ? liveState.awayPlayers : liveState.homePlayers
    lineupBeforeModalRef.current = {
      side,
      starters: players.starters.map(p => ({ id: p._id, name: p.name })),
    }
    setShowTacticsModal(true)
  }

  async function handleCloseModal() {
    setShowTacticsModal(false)
    isPausedRef.current = false
    if (liveMatchIdRef.current) {
      try {
        await matchAPI.resumeLive(liveMatchIdRef.current)
      } catch (e) {
        console.warn('Nao foi possivel retomar a sessao ao vivo no backend.', e)
      }
    }
    nextFnRef.current?.()
  }

  async function handleResumeTactics() {
    setShowTacticsModal(false)
    try {
      const res = await userTeamAPI.get(leagueContext?.saveId)
      const ut = res.data
      if (ut) {
        if (ut.selected_strategy)  setSelectedStrategy(ut.selected_strategy)
        if (ut.selected_formation) setSelectedFormation(ut.selected_formation)
      }
    } catch (e) {
      console.error(e)
    }
    registerManualLineupChanges()
    isPausedRef.current = false
    if (liveMatchIdRef.current) {
      try {
        await matchAPI.resumeLive(liveMatchIdRef.current)
      } catch (e) {
        console.warn('Nao foi possivel retomar a sessao ao vivo no backend.', e)
      }
    }
    nextFnRef.current?.()
  }

  function registerManualLineupChanges() {
    const before = lineupBeforeModalRef.current
    if (!before) return

    const liveState = useMatchStore.getState()
    const players = before.side === 'away' ? liveState.awayPlayers : liveState.homePlayers
    const afterStarters = players.starters.map(p => ({ id: p._id, name: p.name }))
    const beforeIds = new Set(before.starters.map(p => p.id))
    const afterIds = new Set(afterStarters.map(p => p.id))
    const removed = before.starters.filter(p => !afterIds.has(p.id))
    const added = afterStarters.filter(p => !beforeIds.has(p.id))
    const minute = Math.max(1, currentMinute || useMatchStore.getState().currentMinute || 1)

    removed.forEach((outPlayer, idx) => {
      const inPlayer = added[idx]
      if (!inPlayer) return
      const subEvent = {
        minute,
        type: 'substitution',
        team: before.side,
        zone: 'midfield',
        player_name: inPlayer.name,
        detail: `Saiu: ${outPlayer.name}`,
      }
      manualSubstitutionsRef.current.push({
        minute,
        side: before.side,
        outName: outPlayer.name,
        inName: inPlayer.name,
      })
      setVisibleEvents(prev => [...prev, subEvent])
      setAllEvents(prev => [...prev, subEvent].sort((a, b) => (a.minute || 0) - (b.minute || 0)))
    })

    lineupBeforeModalRef.current = null
  }

  function handleContinueSecondHalf() {
    setMatchStatus('simulating')
    setBadgeVisible(false)
    const streamResume = streamResumeRef.current
    if (streamResume?.matchId) {
      streamResumeRef.current = null
      liveMatchIdRef.current = streamResume.matchId
      playReplayStream(streamResume.matchId, [], allEvents, streamResume.nextMinute || 46)
      return
    }
    playingRef.current = true
    nextFnRef.current?.()
  }

  useEffect(() => () => {
    if (timeoutRef.current) clearTimeout(timeoutRef.current)
    eventSourceRef.current?.close()
    if (liveMatchIdRef.current) matchAPI.stopLive(liveMatchIdRef.current).catch(() => {})
  }, [])

  // Compute live match stats from visible events
  const liveStats = useMemo(() => {
    const s = {
      home: { shots: 0, onTarget: 0, fouls: 0, offsides: 0, tackles: 0, corners: 0, cards: 0 },
      away: { shots: 0, onTarget: 0, fouls: 0, offsides: 0, tackles: 0, corners: 0, cards: 0 },
    }
    visibleEvents.forEach(e => {
      const side = e.team
      const opp  = side === 'home' ? 'away' : 'home'
      if (!side || !s[side]) return
      switch (e.type) {
        case 'shot':        s[side].shots++;     break
        case 'goal':        s[side].shots++; s[side].onTarget++; break
        case 'save':        s[opp].shots++; s[opp].onTarget++; break
        case 'foul':        s[side].fouls++;     break
        case 'offside':     s[side].offsides++;  break
        case 'tackle':      s[side].tackles++;   break
        case 'corner':      s[side].corners++;   break
        case 'yellow_card':
        case 'red_card':    s[side].cards++;     break
        default: break
      }
    })
    return s
  }, [visibleEvents])

  const possessionPct = useMemo(() => {
    const relevant = allEvents.filter(e =>
      e.team && e.minute <= currentMinute && ['pass', 'possession_change'].includes(e.type)
    )
    const total = relevant.length
    const homeN = relevant.filter(e => e.team === 'home').length
    if (total === 0) return { home: 50, away: 50 }
    const hp = Math.round(homeN / total * 100)
    return { home: hp, away: 100 - hp }
  }, [allEvents, currentMinute])

  const canSimulate = homeTeam && awayTeam && homeTeam._id !== awayTeam._id
  const userControlledSide =
    leagueUserTeamId && normalizeId(awayTeam?._id) === normalizeId(leagueUserTeamId)
      ? 'away'
      : 'home'

  return (
    <div className="match-shell">
      <div className="match-container">
      <div className="match-kicker">
        FM Engine — Match Simulator
      </div>

      {/* Seleção de times */}
      {matchStatus === 'idle' && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 12 }}>
          {['home', 'away'].map(side => (
            <div key={side} style={{ background: 'var(--bg-card)', border: '1px solid var(--border)',
              borderRadius: 8, padding: 12 }}>
              <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase',
                letterSpacing: '0.1em', marginBottom: 8 }}>
                {side === 'home' ? 'Time da Casa' : 'Time Visitante'}
              </div>
              {teams.map(t => (
                <button key={t._id}
                  onClick={() => side === 'home' ? selectHome(t) : selectAway(t)}
                  style={{
                    display: 'flex', justifyContent: 'space-between', width: '100%',
                    padding: '8px 12px', marginBottom: 4, borderRadius: 4,
                    background: (side === 'home' ? homeTeam : awayTeam)?._id === t._id
                      ? 'var(--accent-glow)' : 'transparent',
                    border: (side === 'home' ? homeTeam : awayTeam)?._id === t._id
                      ? '1px solid var(--border-accent)' : '1px solid var(--border)',
                    color: (side === 'home' ? homeTeam : awayTeam)?._id === t._id
                      ? 'var(--accent)' : 'var(--text-primary)',
                    fontFamily: 'var(--font-display)', fontSize: 14, fontWeight: 600,
                    textTransform: 'uppercase', cursor: 'pointer',
                  }}>
                  <span>{t.name}</span>
                  <span style={{ fontSize: 11, color: 'var(--text-muted)', fontWeight: 400 }}>
                    {t.coach?.preferred_formation}
                  </span>
                </button>
              ))}
            </div>
          ))}
        </div>
      )}

      {/* Layout em jogo */}
      {matchStatus !== 'idle' && (
        <div className="match-live-grid" style={{ marginBottom: 10 }}>
          <div style={{ position: 'relative' }}>
            <Scoreboard homeTeam={homeTeam} awayTeam={awayTeam} />
            {matchStatus === 'simulating' && (
              <button
                onClick={handleOpenTactics}
                onMouseEnter={e => {
                  e.currentTarget.style.background = 'rgba(34,211,127,0.2)'
                  e.currentTarget.style.transform = 'translateY(-1px)'
                  e.currentTarget.style.boxShadow = '0 10px 24px rgba(0,0,0,0.22)'
                }}
                onMouseLeave={e => {
                  e.currentTarget.style.background = 'rgba(255,255,255,0.08)'
                  e.currentTarget.style.transform = 'translateY(0)'
                  e.currentTarget.style.boxShadow = 'none'
                }}
                style={{
                  position: 'absolute', top: 12, right: 12,
                  padding: '9px 13px', borderRadius: 7, border: '1px solid rgba(255,255,255,0.1)',
                  background: 'rgba(255,255,255,0.08)', color: 'var(--text-primary)',
                  fontFamily: 'var(--font-display)', fontSize: 12, fontWeight: 700,
                  letterSpacing: '0.1em', textTransform: 'uppercase', cursor: 'pointer',
                  transition: 'background 0.15s, transform 0.15s, box-shadow 0.15s',
                }}
              >
                ⚙ Táticas
              </button>
            )}
          </div>

          {/* Badge do evento atual */}
          <div style={{ display: 'flex', justifyContent: 'center' }}>
            <EventBadge event={currentEvent} visible={badgeVisible && matchStatus !== 'halftime'} />
          </div>

          <LiveMatchPitch
            event={pitchEvent || currentEvent}
            homeTeam={homeTeam}
            awayTeam={awayTeam}
            userTeamSide={userControlledSide}
            playerRatings={playerRatings}
          />

          {/* Intervalo */}
          {matchStatus === 'halftime' && (
            <div style={{ background: 'var(--bg-card)', border: '1px solid var(--border)',
              borderRadius: 8, padding: 20, textAlign: 'center' }}>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 13,
                color: 'var(--text-muted)', letterSpacing: '0.1em', marginBottom: 8 }}>
                INTERVALO — 45'
              </div>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 28, fontWeight: 700, marginBottom: 16 }}>
                {score.home} : {score.away}
              </div>
              <div style={{ display: 'flex', gap: 12, justifyContent: 'center' }}>
                <button onClick={handleOpenTactics} style={{
                  padding: '12px 24px', background: 'rgba(255,255,255,0.08)', color: 'var(--text-primary)',
                  fontFamily: 'var(--font-display)', fontSize: 15, fontWeight: 700,
                  letterSpacing: '0.08em', textTransform: 'uppercase',
                  borderRadius: 6, border: '1px solid rgba(255,255,255,0.1)', cursor: 'pointer',
                }}>
                  ⚙ Táticas / Escalação
                </button>
                <button onClick={handleContinueSecondHalf} style={{
                  padding: '12px 32px', background: 'var(--accent)', color: '#001a0d',
                  fontFamily: 'var(--font-display)', fontSize: 15, fontWeight: 700,
                  letterSpacing: '0.08em', textTransform: 'uppercase',
                  borderRadius: 6, border: 'none', cursor: 'pointer',
                }}>
                  Iniciar 2º Tempo →
                </button>
              </div>
            </div>
          )}

          {matchStatus === 'finished' && (
            <div style={{ display: 'flex', gap: 10 }}>
              {leagueContext?.leagueId && (
                <button onClick={() => {
                  const active = useMatchStore.getState()
                  const leagueId = active.activeLeagueId || leagueContext.leagueId
                  const saveId = active.activeSaveId || leagueContext.saveId || leagueContext.save_id || leagueContext.saveID
                  active.setActiveLeagueId(leagueId)
                  // Volta pela SavePage (aba "Liga"), que preserva a sub-aba
                  // (leagueReturnTab) em que o usuario estava antes da partida.
                  navigate('save', { saveId })
                }} style={{
                    padding: '12px 24px', borderRadius: 6, border: 'none', cursor: 'pointer',
                    background: 'linear-gradient(90deg, #00c853, #00e676)', color: '#001a0d',
                    fontFamily: 'var(--font-display)', fontSize: 14, fontWeight: 700,
                    letterSpacing: '0.08em', textTransform: 'uppercase',
                  }}>
                  ← Voltar para Liga
                </button>
              )}
              <button onClick={() => { clearTimeout(timeoutRef.current); resetMatch(); setAllEvents([]); setVisibleEvents([]); setPitchEvent(null) }}
                style={{
                  padding: '12px 24px', borderRadius: 6, border: 'none', cursor: 'pointer',
                  background: 'var(--accent)', color: '#001a0d',
                  fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 700,
                  letterSpacing: '0.08em', textTransform: 'uppercase',
                }}>
                Nova Partida
              </button>
            </div>
          )}

          <div className="match-bottom-grid">
            <EventTimeline events={visibleEvents} />

            <MatchStats
              homeTeam={homeTeam}
              awayTeam={awayTeam}
              liveStats={liveStats}
              possessionPct={possessionPct}
            />
          </div>
        </div>
      )}

      {/* Botão escalação → Tactics */}
      {matchStatus === 'idle' && canSimulate && (
        <button onClick={() => navigate('tactics')} style={{
          marginTop: 12, width: '100%', padding: '14px 24px',
          borderRadius: 6, border: 'none', cursor: 'pointer',
          background: 'var(--accent)', color: '#001a0d',
          fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 700,
          letterSpacing: '0.08em', textTransform: 'uppercase',
        }}>
          Simular Partida
        </button>
      )}

      </div>{/* end centering wrapper */}

      <AssistantCoach />

      {/* ── Tactics modal overlay (pauses game) ── */}
      {showTacticsModal && (
        <div style={{ position: 'fixed', inset: 0, zIndex: 200 }}>
          <TacticsPage
            navigate={handleCloseModal}
            onResume={handleResumeTactics}
            controlledSide={userControlledSide}
            controlledTeamId={leagueUserTeamId}
            liveEvents={visibleEvents}
          />
        </div>
      )}
    </div>
  )
}
