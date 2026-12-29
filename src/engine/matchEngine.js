// Motor de simulação frontend
// Recebe os eventos do backend e controla o tempo de exibição

export const EVENT_TYPES = {
  KICKOFF: 'kickoff',
  PASS: 'pass',
  DRIBBLE: 'dribble',
  TACKLE: 'tackle',
  SHOT: 'shot',
  SAVE: 'save',
  GOAL: 'goal',
  FOUL: 'foul',
  YELLOW_CARD: 'yellow_card',
  RED_CARD: 'red_card',
  OFFSIDE: 'offside',
  CORNER: 'corner',
  FREE_KICK: 'free_kick',
  SUBSTITUTION: 'substitution',
  POSSESSION_CHANGE: 'possession_change',
  HALF_TIME: 'half_time',
  FULL_TIME: 'full_time'
}

export const ZONES = {
  GK: 'goalkeeper',
  DEF: 'defense',
  MID: 'midfield',
  ATK: 'attack',
  GOAL: 'goal'
}

export const EVENT_LABELS = {
  kickoff: 'Início',
  pass: 'Passe',
  dribble: 'Drible',
  tackle: 'Desarme',
  shot: 'Finalização',
  save: 'Defesa',
  goal: 'GOL!',
  foul: 'Falta',
  yellow_card: 'Cartão Amarelo',
  red_card: 'Cartão Vermelho',
  offside: 'Impedimento',
  corner: 'Escanteio',
  free_kick: 'Falta',
  substitution: 'Substituição',
  possession_change: 'Posse de bola',
  half_time: 'Intervalo',
  full_time: 'Fim de Jogo',
  tactical_adjustment: 'Ajuste Tático'
}

export const ZONE_POSITIONS = {
  goalkeeper: { x: 10, y: 50 },
  defense:    { x: 25, y: 50 },
  midfield:   { x: 50, y: 50 },
  attack:     { x: 75, y: 50 },
  goal:       { x: 92, y: 50 }
}

// Velocidade de exibição por tipo de evento (ms)
export const EVENT_SPEED = {
  goal: 2000,
  shot: 1200,
  save: 1200,
  half_time: 2000,
  full_time: 2500,
  default: 800
}

export function getEventSpeed(type) {
  return EVENT_SPEED[type] || EVENT_SPEED.default
}

export function getBallPosition(event, isHome) {
  const zone = event.zone || ZONES.MID
  const pos = { ...ZONE_POSITIONS[zone] } || { x: 50, y: 50 }
  // Se é time visitante, inverte o campo
  if (!isHome) pos.x = 100 - pos.x
  return pos
}

export function isGoalEvent(event) {
  return event.type === EVENT_TYPES.GOAL
}

export function isCardEvent(event) {
  return [EVENT_TYPES.YELLOW_CARD, EVENT_TYPES.RED_CARD].includes(event.type)
}

export function isBreakEvent(event) {
  return [EVENT_TYPES.HALF_TIME, EVENT_TYPES.FULL_TIME].includes(event.type)
}
