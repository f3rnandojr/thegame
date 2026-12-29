import test from 'node:test'
import assert from 'node:assert/strict'

import {
  pickStartersForFormation,
  getFormationSlotMap,
  getPositionMismatchSeverity,
} from './tacticsFormation.js'

test('picks a GK from the bench when the starter GK is gone', () => {
  const starters = [
    { _id: 'cb1', name: 'Zagueiro', position: 'CB', overall: 73 },
    { _id: 'lb1', name: 'Lateral', position: 'LB', overall: 72 },
    { _id: 'cm1', name: 'Meia', position: 'CM', overall: 70 },
  ]
  const bench = [
    { _id: 'gk2', name: 'Goleiro Reserva', position: 'GK', overall: 76 },
    { _id: 'rw1', name: 'Ponta', position: 'RW', overall: 74 },
  ]

  const { starters: result } = pickStartersForFormation(starters, bench, '4-3-3')
  assert.equal(result[0]._id, 'gk2')
  assert.equal(result[0].position, 'GK')
})

test('detects out-of-position as yellow when the player is close to the slot', () => {
  const mismatch = getPositionMismatchSeverity({ position: 'LB' }, 'CB')
  assert.equal(mismatch, 'yellow')
})

test('detects strong out-of-position as red for a lateral on the wing', () => {
  const mismatch = getPositionMismatchSeverity({ position: 'LB' }, 'RW')
  assert.equal(mismatch, 'red')
})

test('creates fixed expected positions for a 4-3-3 formation', () => {
  const map = getFormationSlotMap('4-3-3')
  assert.deepEqual(map[0], ['GK'])
  assert.deepEqual(map[1], ['LB', 'CB', 'CB', 'RB'])
  assert.deepEqual(map[3], ['LW', 'ST', 'RW'])
})
