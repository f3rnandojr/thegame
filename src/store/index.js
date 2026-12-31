import { create } from 'zustand'
import { persist } from 'zustand/middleware'

const DEF_POSITIONS = ['CB', 'LB', 'RB']
const MID_POSITIONS = ['CDM', 'CM', 'CAM']
const ATK_POSITIONS = ['LW', 'RW', 'ST']
const FORMATIONS = new Set(['4-3-3', '4-4-2', '4-2-3-1', '3-5-2', '5-3-2', '4-1-4-1'])
let assistantAlertSeq = 0
const POSITION_ORDER = {
  GK: 0,
  LB: 10, CB: 11, RB: 12,
  CDM: 20, CM: 21, CAM: 22,
  LW: 30, ST: 31, RW: 32,
}

function sortPlayersForFormation(players) {
  return [...(players ?? [])].sort((a, b) => {
    const orderDiff = (POSITION_ORDER[a?.position] ?? 99) - (POSITION_ORDER[b?.position] ?? 99)
    if (orderDiff !== 0) return orderDiff
    return Math.round(Number(b?.overall || 0)) - Math.round(Number(a?.overall || 0))
  })
}

function detectFormation(players, fallback = '4-4-2') {
  const defenders = players.filter(p => DEF_POSITIONS.includes(p?.position)).length
  const mids = players.filter(p => MID_POSITIONS.includes(p?.position)).length
  const forwards = players.filter(p => ATK_POSITIONS.includes(p?.position)).length
  const detected = `${defenders}-${mids}-${forwards}`
  if (FORMATIONS.has(detected)) return detected
  if (defenders === 4 && mids >= 4 && forwards <= 2) return '4-4-2'
  if (defenders === 4 && mids <= 3 && forwards >= 3) return '4-3-3'
  if (defenders === 3 && mids >= 5) return '3-5-2'
  if (defenders >= 5) return '5-3-2'
  return FORMATIONS.has(fallback) ? fallback : '4-4-2'
}

export const useMatchStore = create(persist((set, get) => ({
  // Times
  homeTeam: null,
  awayTeam: null,
  homePlayers: { starters: [], bench: [] },
  awayPlayers: { starters: [], bench: [] },

  // Partida
  matchEvents:  [],
  matchStatus:  'idle', // idle | simulating | halftime | finished
  score:        { home: 0, away: 0 },
  currentMinute: 0,
  possession:   null,

  // Jogadores — estado em tempo real
  playerRatings:   {}, // { playerId: float } live + { playerName: float } from API
  playerStamina:   {}, // { playerId: float 0-100 }
  playerPositions: {}, // { playerId: position } — posição atual (pode ser diferente da natural)
  staminaSnapshots: {}, // { "45": { playerName: float }, "60": ..., "75": ..., "90": ... }
  substitutionsLeft: { home: 3, away: 3 },

  // Auxiliar técnico
  assistantAlerts: [],

  // Save ativo
  activeSaveId: null,
  activeLeagueId: null,

  // Sub-aba da Liga (Resumo/Resultados/Calendario/Classificacao) para onde
  // "Voltar para Liga" (ex.: ao sair de uma partida) deve retornar.
  leagueReturnTab: 'summary',
  setLeagueReturnTab: (leagueReturnTab) => set({ leagueReturnTab: leagueReturnTab || 'summary' }),

  // Moeda de exibicao (so formatacao, nao converte valor armazenado)
  currency: 'BRL',
  setCurrency: (currency) => set({ currency: currency === 'EUR' ? 'EUR' : 'BRL' }),
  // Moeda em que os dados do save ATUAL estao gravados de fato (save.finance_currency).
  // 'BRL' = save legado (numeros ja em reais, so troca o simbolo). 'EUR' = save novo
  // (numeros em euro de verdade; exibir em BRL multiplica por FX_EUR_BRL).
  financeCurrency: 'BRL',
  setFinanceCurrency: (financeCurrency) => set({ financeCurrency: financeCurrency === 'EUR' ? 'EUR' : 'BRL' }),

  // Setters básicos
  setHomeTeam:    (team) => set({ homeTeam: team }),
  setAwayTeam:    (team) => set({ awayTeam: team }),
  setHomePlayers: (p)    => set({ homePlayers: p }),
  setAwayPlayers: (p)    => set({ awayPlayers: p }),
  setMatchEvents: (e)    => set({ matchEvents: e }),
  setMatchStatus: (s)    => set({ matchStatus: s }),
  setScore:       (s)    => set({ score: s }),
  setCurrentMinute: (m)  => set({ currentMinute: m }),
  setPossession:  (t)    => set({ possession: t }),
  setPlayerRatings:    (r) => set(state => ({ playerRatings: { ...state.playerRatings, ...r } })),
  setStaminaSnapshots: (s) => set({ staminaSnapshots: s }),
  setActiveSave: (saveId, leagueId) => set({
    activeSaveId: saveId ?? null,
    activeLeagueId: leagueId ?? null,
  }),
  setActiveLeagueId: (leagueId) => set({ activeLeagueId: leagueId ?? null }),
  clearActiveSave: () => set({
    activeSaveId: null,
    activeLeagueId: null,
    homeTeam: null,
    awayTeam: null,
    homePlayers: { starters: [], bench: [] },
    awayPlayers: { starters: [], bench: [] },
    matchEvents: [],
    matchStatus: 'idle',
    score: { home: 0, away: 0 },
    currentMinute: 0,
    possession: null,
    assistantAlerts: [],
    staminaSnapshots: {},
    pendingSimulation: null,
  }),

  getPlayerStamina: (playerName, currentMinute) => {
    const snapshots = get().staminaSnapshots
    const minutes = ['90', '75', '60', '45']
    for (const m of minutes) {
      if (parseInt(m) <= currentMinute && snapshots[m]?.[playerName] !== undefined) {
        return snapshots[m][playerName]
      }
    }
    return 100
  },

  // Inicializar ratings e stamina ao carregar jogadores
  initPlayers: (homePlayers, awayPlayers) => {
    const ratings  = {}
    const stamina  = {}
    const positions = {}
    const all = [
      ...homePlayers.starters,
      ...homePlayers.bench,
      ...awayPlayers.starters,
      ...awayPlayers.bench,
    ]
    all.forEach(p => {
      ratings[p._id]   = 6.0
      stamina[p._id]   = 100
      positions[p._id] = p.position
    })
    set({ playerRatings: ratings, playerStamina: stamina, playerPositions: positions })
  },

  // Rating — atualiza baseado no tipo de evento
  updateRating: (playerName, eventType, allPlayers) => {
    const deltas = {
      goal:        +1.5,
      shot:        +0.3,
      tackle:      +0.4,
      save:        +0.5,
      foul:        -0.2,
      yellow_card: -0.5,
      red_card:    -1.0,
    }
    const delta = deltas[eventType]
    if (!delta) return

    const all = [...allPlayers.home.starters, ...allPlayers.away.starters]
    const player = all.find(p => p.name === playerName)
    if (!player) return

    set(state => ({
      playerRatings: {
        ...state.playerRatings,
        [player._id]: Math.max(1.0, Math.min(10.0,
          (state.playerRatings[player._id] || 6.0) + delta
        ))
      }
    }))
  },

  // Stamina — cai após minuto 60
  updateStamina: (minute, allStarters) => {
    if (minute < 60) return
    set(state => {
      const updated = { ...state.playerStamina }
      allStarters.forEach(p => {
        const isGK = p.position === 'GK'
        const age = Number(p.age || 0)
        const isYoung = age > 0 && age <= 23
        const isDeveloping = age >= 24 && age <= 25
        const isBoxToBox = p.tactical_role === 'box_to_box'
        let decay = isBoxToBox ? 1.8 : 1.0
        if (isGK) decay *= 0.1
        else if (isYoung) decay *= 0.55
        else if (isDeveloping) decay *= 0.72
        updated[p._id] = Math.max(0, (updated[p._id] ?? 100) - decay)
      })
      return { playerStamina: updated }
    })
  },

  // Trocar posição de um jogador no painel
  updatePlayerPosition: (playerId, newPosition) => {
    set(state => ({
      playerPositions: { ...state.playerPositions, [playerId]: newPosition }
    }))
  },

  // Substituição
  makeSubstitution: (side, outId, inId) => {
    const state = get()
    const subs  = state.substitutionsLeft[side]
    if (subs <= 0) return false

    const teamKey  = side === 'home' ? 'homePlayers' : 'awayPlayers'
    const players  = { ...state[teamKey] }
    const starters = [...players.starters]
    const bench    = [...players.bench]

    const outIdx  = starters.findIndex(p => p._id === outId)
    const inIdx   = bench.findIndex(p => p._id === inId)
    if (outIdx === -1 || inIdx === -1) return false

    const outPlayer = starters[outIdx]
    const inPlayer  = bench[inIdx]

    starters[outIdx] = { ...inPlayer, is_starter: true }
    bench[inIdx]     = { ...outPlayer, is_starter: false }
    const orderedStarters = sortPlayersForFormation(starters)
    const nextFormation = detectFormation(orderedStarters, state.selectedFormation || '4-3-3')

    set(state => ({
      [teamKey]: { starters: orderedStarters, bench },
      substitutionsLeft: {
        ...state.substitutionsLeft,
        [side]: subs - 1
      },
      playerRatings: { ...state.playerRatings, [inId]: 6.0 },
      playerStamina: { ...state.playerStamina, [inId]: 100 },
      selectedFormation: nextFormation,
    }))
    return true
  },

  // Auxiliar técnico
  addAssistantAlert: (alert) => {
    set(state => ({
      assistantAlerts: state.assistantAlerts.some(a =>
        a.message === alert.message && a.suggestion === alert.suggestion && a.urgency === alert.urgency
      )
        ? state.assistantAlerts
        : [...state.assistantAlerts, { ...alert, id: `${Date.now()}-${assistantAlertSeq++}` }].slice(-5)
    }))
  },
  dismissAlert: (id) => {
    set(state => ({
      assistantAlerts: state.assistantAlerts.filter(a => a.id !== id)
    }))
  },

  // Formação, estratégia e navegação
  selectedFormation: null,
  setSelectedFormation: (f) => set({ selectedFormation: f }),
  selectedStrategy: null,
  setSelectedStrategy: (s) => set({ selectedStrategy: s }),
  markingStyle: 'normal',
  setMarkingStyle: (v) => set({ markingStyle: v }),
  attackingFocus: 'mixed',
  setAttackingFocus: (v) => set({ attackingFocus: v }),
  shouldAutoSimulate: false,
  setShouldAutoSimulate: (v) => set({ shouldAutoSimulate: v }),
  pendingSimulation: null,
  setPendingSimulation: (v) => set({ pendingSimulation: v }),
  clearPendingSimulation: () => set({ pendingSimulation: null }),

  // Reset completo
  resetMatch: () => set({
    matchEvents:       [],
    matchStatus:       'idle',
    score:             { home: 0, away: 0 },
    currentMinute:     0,
    possession:        null,
    assistantAlerts:   [],
    substitutionsLeft: { home: 3, away: 3 },
    staminaSnapshots:  {},
  }),
}), {
  name: 'match-storage',
  getStorage: () => localStorage,
  partialize: (state) => ({
    activeSaveId: state.activeSaveId,
    activeLeagueId: state.activeLeagueId,
    currency: state.currency,
    leagueReturnTab: state.leagueReturnTab,
  }),
}))
