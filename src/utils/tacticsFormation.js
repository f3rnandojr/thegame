export const FORMATION_SLOT_MAP = {
  '4-3-3': [
    ['GK'],
    ['LB', 'CB', 'CB', 'RB'],
    ['CM', 'CAM', 'CM'],
    ['LW', 'ST', 'RW'],
  ],
  '4-4-2': [
    ['GK'],
    ['LB', 'CB', 'CB', 'RB'],
    ['LM', 'CM', 'CM', 'RM'],
    ['ST', 'ST'],
  ],
  '4-2-3-1': [
    ['GK'],
    ['LB', 'CB', 'CB', 'RB'],
    ['CDM', 'CDM'],
    ['LW', 'CAM', 'RW'],
    ['ST'],
  ],
  '3-5-2': [
    ['GK'],
    ['CB', 'CB', 'CB'],
    ['LB', 'CM', 'CM', 'CM', 'RB'],
    ['ST', 'ST'],
  ],
  '5-3-2': [
    ['GK'],
    ['LB', 'CB', 'CB', 'CB', 'RB'],
    ['CM', 'CM', 'CAM'],
    ['ST', 'ST'],
  ],
  '4-1-4-1': [
    ['GK'],
    ['LB', 'CB', 'CB', 'RB'],
    ['CDM'],
    ['LW', 'CM', 'CM', 'RW'],
    ['ST'],
  ],
}

const POSITION_FAMILIES = {
  GK: ['GK'],
  CB: ['CB', 'LB', 'RB'],
  LB: ['LB', 'CB', 'RB'],
  RB: ['RB', 'CB', 'LB'],
  CDM: ['CDM', 'CM', 'CAM'],
  CM: ['CM', 'CDM', 'CAM'],
  CAM: ['CAM', 'CM', 'CDM'],
  LM: ['LM', 'LW', 'CM', 'AM'],
  RM: ['RM', 'RW', 'CM', 'AM'],
  LW: ['LW', 'RW', 'ST', 'CAM'],
  RW: ['RW', 'LW', 'ST', 'CAM'],
  ST: ['ST', 'LW', 'RW'],
}

export function getFormationSlotMap(formation) {
  return (FORMATION_SLOT_MAP[formation] ?? FORMATION_SLOT_MAP['4-3-3']).map(row => [...row])
}

export function getPositionMismatchSeverity(player, expectedPosition) {
  if (!player || !expectedPosition) return null
  const actual = player.position
  if (!actual || actual === expectedPosition) return null

  const expectedFamily = POSITION_FAMILIES[expectedPosition] ?? [expectedPosition]
  const actualFamily = POSITION_FAMILIES[actual] ?? [actual]
  const isNearby = expectedFamily.includes(actual) || actualFamily.includes(expectedPosition)

  if (isNearby) {
    const strongRed = ['LB', 'RB', 'CB', 'CDM', 'CM', 'CAM', 'LW', 'RW', 'ST']
    const severeMismatch =
      (['LB', 'RB', 'CB'].includes(expectedPosition) && ['LW', 'RW', 'ST'].includes(actual)) ||
      (['LW', 'RW', 'ST'].includes(expectedPosition) && ['LB', 'RB', 'CB', 'CDM', 'CM'].includes(actual)) ||
      (expectedPosition === 'GK' && actual !== 'GK') ||
      (expectedPosition !== 'GK' && actual === 'GK')

    if (severeMismatch || !strongRed.includes(actual) || !strongRed.includes(expectedPosition)) {
      return 'red'
    }

    return 'yellow'
  }

  return 'red'
}

export function getPlayerSlotScore(player, expectedPosition) {
  if (!player || !expectedPosition) return -1

  if (expectedPosition === 'GK') {
    if (player.position === 'GK') return 1000 + (player.overall ?? 0)
    return -1
  }

  if (player.position === expectedPosition) return 100 + (player.overall ?? 0)

  const expectedFamily = POSITION_FAMILIES[expectedPosition] ?? [expectedPosition]
  const actualFamily = POSITION_FAMILIES[player.position] ?? [player.position]

  if (expectedFamily.includes(player.position)) return 75 + (player.overall ?? 0)
  if (actualFamily.includes(expectedPosition)) return 60 + (player.overall ?? 0)

  return 0
}

export function pickStartersForFormation(currentStarters = [], bench = [], formation = '4-3-3') {
  const players = [...currentStarters, ...bench]
  const remaining = [...players]
  const selectedIds = new Set()
  const starters = []
  const slots = getFormationSlotMap(formation).flat()

  for (const expectedPosition of slots) {
    let chosen = null
    for (const player of remaining) {
      if (selectedIds.has(player._id)) continue
      const score = getPlayerSlotScore(player, expectedPosition)
      if (score <= 0) continue
      if (!chosen || score > getPlayerSlotScore(chosen, expectedPosition) ||
          ((score === getPlayerSlotScore(chosen, expectedPosition)) && (player.overall ?? 0) > (chosen.overall ?? 0))) {
        chosen = player
      }
    }

    if (!chosen) {
      const fallback = remaining.find(player => !selectedIds.has(player._id))
      if (fallback) chosen = fallback
    }

    if (chosen) {
      starters.push(chosen)
      selectedIds.add(chosen._id)
    }
  }

  const nextBench = players.filter(player => !selectedIds.has(player._id))
  return { starters, bench: nextBench }
}
