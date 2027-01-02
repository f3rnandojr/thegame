import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  headers: { 'Content-Type': 'application/json' }
})

function normalizeId(id) {
  if (!id) return ''
  if (typeof id !== 'object') return String(id)
  return String(id.$oid ?? id.oid ?? id.id ?? id._id ?? id.league_id ?? id.leagueId ?? '')
}

export const teamsAPI = {
  getAll: (worldId) => api.get('/teams/', { params: worldId ? { world_id: worldId } : {} }),
  getById: (id, context = {}) => api.get(`/teams/${normalizeId(id)}`, { params: context }),
  getWithPlayers: (id, context = {}) => api.get(`/teams/${normalizeId(id)}/players`, { params: context }),
  getPlayers: (id, context = {}) => api.get(`/teams/${normalizeId(id)}/players`, { params: context }),
  createFull: (data) => api.post('/teams/create-full', data),
  update: (id, data, worldId) => api.put(`/teams/${normalizeId(id)}`, data, { params: { world_id: worldId || 'legacy' } }),
  remove: (id, worldId) => api.delete(`/teams/${normalizeId(id)}`, { params: { world_id: worldId || 'legacy' } }),
}

export const clubImportAPI = {
  countries: () => api.get('/club-import/countries'),
  clubs: (country, worldId) => api.get('/club-import/clubs', { params: { country, world_id: worldId || 'legacy' } }),
  importClubs: (worldId, externalIds) => api.post('/club-import/clubs', { world_id: worldId || 'legacy', external_ids: externalIds }),
  refreshSquad: (teamId, worldId) => api.post(`/club-import/teams/${teamId}/refresh-squad`, {}, { params: { world_id: worldId || 'legacy' } }),
}

export const playerImportAPI = {
  preview: (destination, file) => {
    const form = new FormData()
    if (destination.teamId) form.append('destination_team_id', destination.teamId)
    else form.append('destination_external_id', destination.externalId)
    form.append('file', file)
    return api.post('/player-import/preview', form, { headers: { 'Content-Type': 'multipart/form-data' } })
  },
  warnings: (destination, rows) => api.post('/player-import/warnings', {
    destination_external_id: destination.teamId ? null : destination.externalId,
    destination_team_id: destination.teamId || null,
    rows,
  }),
  apply: (destination, rows) => api.post('/player-import/apply', {
    destination_external_id: destination.teamId ? null : destination.externalId,
    destination_team_id: destination.teamId || null,
    rows,
  }),
  customTeams: () => api.get('/player-import/custom-teams'),
  search: (q) => api.get('/player-import/search', { params: { q } }),
  duplicates: () => api.get('/player-import/duplicates'),
  dismissDuplicate: (playerIdA, playerIdB) => api.post('/player-import/duplicates/dismiss', { player_id_a: playerIdA, player_id_b: playerIdB }),
  deleteDuplicate: (playerId) => api.post('/player-import/duplicates/delete', { player_id: playerId }),
}

export const coachAPI = {
  list: (worldId, available) => api.get('/coaches/', { params: { world_id: worldId || 'legacy', ...(available !== undefined ? { available } : {}) } }),
  create: (data, worldId) => api.post('/coaches/', data, { params: { world_id: worldId || 'legacy' } }),
}

export const playersAPI = {
  renew: (id, data, worldId) => api.post(`/players/${normalizeId(id)}/renew`, data, { params: { world_id: worldId || 'legacy' } }),
  terminate: (id, data, worldId) => api.post(`/players/${normalizeId(id)}/terminate`, data, { params: { world_id: worldId || 'legacy' } }),
}

export const leagueAPI = {
  getAll: (worldId) => api.get('/league/', { params: worldId ? { world_id: worldId } : {} }),
  getById: (id, worldId) => api.get(`/league/${normalizeId(id)}`, { params: { world_id: worldId || 'legacy' } }),
  getStandings: (id, worldId) => api.get(`/league/${normalizeId(id)}/standings`, { params: { world_id: worldId || 'legacy' } }),
  getPlayerLeaders: (id, worldId) => api.get(`/league/${normalizeId(id)}/player-leaders`, { params: { world_id: worldId || 'legacy' } }),
  simulateRound: (id, round_number, worldId) => api.post(`/league/${normalizeId(id)}/simulate-round`, { round_number, world_id: worldId || 'legacy' }),
  simulateUserMatch: (id, data) => api.post(`/league/${normalizeId(id)}/simulate-user-match`, data),
}

export const coachesAPI = {
  getAll: (worldId) => api.get('/coaches', { params: worldId ? { world_id: worldId } : {} }),
  getById: (id, worldId) => api.get(`/coaches/${id}`, { params: worldId ? { world_id: worldId } : {} })
}

export const matchAPI = {
  simulate: (homeId, awayId, instructions = {}, worldId = 'legacy') =>
    api.post('/match/simulate', { home_team_id: homeId, away_team_id: awayId, world_id: worldId, match_instructions: instructions }),
  getEvents: (matchId, worldId) => api.get(`/match/${matchId}/events`, { params: { world_id: worldId || 'legacy' } }),
  getReplay: (matchId, worldId) => api.get(`/match/${normalizeId(matchId)}/replay`, { params: { world_id: worldId || 'legacy' } }),
  streamUrl: (matchId, params = {}) => {
    const search = new URLSearchParams()
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null) search.set(key, value)
    })
    const query = search.toString()
    return `/api/match/${normalizeId(matchId)}/stream${query ? `?${query}` : ''}`
  },
  pauseLive: (matchId) => api.post(`/match/${normalizeId(matchId)}/live/pause`),
  resumeLive: (matchId) => api.post(`/match/${normalizeId(matchId)}/live/resume`),
  stopLive: (matchId) => api.post(`/match/${normalizeId(matchId)}/live/stop`),
  setLiveSpeed: (matchId, delayMs) => api.patch(`/match/${normalizeId(matchId)}/live/speed`, { delay_ms: delayMs }),
  getLiveStatus: (matchId) => api.get(`/match/${normalizeId(matchId)}/live/status`),
  getLog: (matchId) => api.get(`/match/${matchId}/log`),
  patchInstruction: (matchId, playerId, instruction) =>
    api.patch(`/match/${matchId}/instruction`, { player_id: playerId, instruction }),
}

export const userTeamAPI = {
  select: (teamId, strategy, formation, markingStyle, attackingFocus = 'mixed', worldId = 'legacy') =>
    api.post('/user-team/select', {
      team_id: teamId,
      world_id: worldId,
      selected_strategy: strategy || null,
      selected_formation: formation || null,
      marking_style: markingStyle || 'normal',
      attacking_focus: attackingFocus || 'mixed',
    }),
  get: (worldId) => api.get('/user-team', { params: worldId ? { world_id: worldId } : {} }),
}

export const financeAPI = {
  getSummary: (teamId, context = {}) => api.get('/finance/summary', { params: { team_id: normalizeId(teamId), ...context } }),
  getTeam: (teamId) => api.get(`/finance/team/${normalizeId(teamId)}`),
  getTeamStadium: (teamId, context = {}) => api.get(`/finance/team/${normalizeId(teamId)}/stadium`, { params: context }),
  updateStadiumPrices: (stadiumId, prices, worldId) =>
    api.patch(`/finance/stadium/${normalizeId(stadiumId)}/prices`, prices, { params: { world_id: worldId || 'legacy' } }),
}

export const saveAPI = {
  create: (data = {}) => api.post('/save/create', data),
  list: () => api.get('/save/list'),
  getById: (id) => api.get(`/save/${normalizeId(id)}`),
  load: (id) => api.post(`/save/${normalizeId(id)}/load`),
  update: (id, data = {}) => api.post(`/save/${normalizeId(id)}/update`, data),
  delete: (id) => api.delete(`/save/${normalizeId(id)}`),
  selectTeam: (id, data) => api.post(`/save/${normalizeId(id)}/select-team`, data),
  acceptManagerOffer: (id, teamId) => api.post(`/save/${normalizeId(id)}/manager/accept`, { team_id: normalizeId(teamId) }),
  setDisplayCurrency: (id, displayCurrency) => api.post(`/save/${normalizeId(id)}/display-currency`, { display_currency: displayCurrency }),
}

export const playerStatsAPI = {
  getAll: (params = {}) => api.get('/player-stats', { params }),
}

export const transferAPI = {
  search: (params = {}) => api.get('/transfers/search', { params }),
  propose: (data = {}) => api.post('/transfers/propose', data),
  history: (params = {}) => api.get('/transfers/history', { params }),
  historyFilters: (params = {}) => api.get('/transfers/history-filters', { params }),
  setListedForLoan: (playerId, listed, worldId) =>
    api.post(`/transfers/players/${normalizeId(playerId)}/listed-for-loan`, { listed, world_id: worldId || 'legacy' }),
  setListedForTransfer: (playerId, listed, worldId) =>
    api.post(`/transfers/players/${normalizeId(playerId)}/listed-for-transfer`, { listed, world_id: worldId || 'legacy' }),
  listProposals: (worldId, limit) => api.get('/transfers/proposals', { params: { world_id: worldId || 'legacy', limit: limit || 50 } }),
  loanWindow: (params = {}) => api.get('/transfers/loan-window', { params }),
}

export const scoutAPI = {
  search: (params = {}) => api.get('/scout/search', { params }),
  presets: (params = {}) => api.get('/scout/presets', { params }),
  savePreset: (data = {}) => api.post('/scout/presets', data),
  deletePreset: (presetId, worldId) => api.delete(`/scout/presets/${presetId}`, { params: { world_id: worldId || 'legacy' } }),
  watchlist: (params = {}) => api.get('/scout/watchlist', { params }),
  toggleWatchlist: (playerId, watch, worldId) =>
    api.post(`/scout/watchlist/${normalizeId(playerId)}`, { watch, world_id: worldId || 'legacy' }),
}

export const gameAPI = {
  newGame: (payload) => api.post('/game/new-game', payload || {}),
  newGameOptions: () => api.get('/game/new-game/options'),
  getState: (worldId) => api.get('/game/state', { params: worldId ? { world_id: worldId } : {} }),
  advanceDay: (worldId) => api.post('/game/advance-day', null, { params: worldId ? { world_id: worldId } : {} }),
}

export const notificationsAPI = {
  list: (params = {}) => api.get('/notifications/', { params }),
  respond: (id, action, worldId) => api.post(`/notifications/${normalizeId(id)}/respond`, { action }, { params: { world_id: worldId || 'legacy' } }),
}

export const engineAPI = {
  processMonthlyGrowth: () => api.post('/engine/process-monthly-growth'),
  updateTraining: (playerId, regimen, worldId) =>
    api.put(`/engine/player/${normalizeId(playerId)}/training`, { training_regimen: regimen }, { params: { world_id: worldId || 'legacy' } }),
}

export const trainingAPI = {
  process: (data) => api.post('/training/process', data),
  status: (teamId, season, round, worldId) =>
    api.get('/training/status', {
      params: { team_id: normalizeId(teamId), current_season: season, current_round: round, world_id: worldId || 'legacy' },
    }),
}

export const labAPI = {
  simulate: (data) => api.post('/lab/simulate', data),
  simulateEurope: (data) => api.post('/lab/simulate-europe', data),
  career: (data) => api.post('/lab/career', data),
  listRuns: () => api.get('/lab/runs'),
  getRun: (id) => api.get(`/lab/runs/${normalizeId(id)}`),
  cancelRun: (id) => api.post(`/lab/runs/${normalizeId(id)}/cancel`),
}

export const seasonAPI = {
  transitionStatus: (leagueId, worldId) => api.get('/season/transition/status', { params: { league_id: normalizeId(leagueId), world_id: worldId || 'legacy' } }),
  transition: (data) => api.post('/season/transition', data),
}

export const youthAcademyAPI = {
  get: (teamId, worldId) => api.get(`/youth-academy/${normalizeId(teamId)}`, { params: { world_id: worldId || 'legacy' } }),
  upgrade: (teamId, toLevel, worldId) => api.post(`/youth-academy/${normalizeId(teamId)}/upgrade`, null, { params: { to_level: toLevel, world_id: worldId || 'legacy' } }),
  generateIntake: (teamId, season, worldId) => api.post(`/youth-academy/${normalizeId(teamId)}/generate-intake`, null, { params: { season, world_id: worldId || 'legacy' } }),
}

export const tacticsVisualAPI = {
  get: () => api.get('/settings/tactics-visual'),
  save: (config) => api.put('/settings/tactics-visual', config),
  reset: () => api.post('/settings/tactics-visual/reset'),
}

export default api
