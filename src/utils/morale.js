// Faixas de moral do elenco (0-100). Sem um nivel ja nomeado no jogo, usa os
// limiares pedidos: 85+, 70+, 55+, 40+, 25+ e abaixo de 25.
export const MORALE_LEVELS = [
  { min: 85, label: 'Excelente', color: '#00e676' },
  { min: 70, label: 'Muito boa', color: '#00e676' },
  { min: 55, label: 'Boa', color: '#69f0ae' },
  { min: 40, label: 'Regular', color: '#ffd740' },
  { min: 25, label: 'Baixa', color: '#ff8a65' },
  { min: -Infinity, label: 'Muito baixa', color: '#ef5350' },
]

export function moraleLevel(morale) {
  const value = Number(morale || 0)
  return MORALE_LEVELS.find(level => value >= level.min) || MORALE_LEVELS[MORALE_LEVELS.length - 1]
}
