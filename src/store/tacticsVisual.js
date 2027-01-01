import { create } from 'zustand'
import { tacticsVisualAPI } from '../services/api'

function row(y, items) {
  return items.map(([label, position, x], i) => ({ id: `${y}-${i}`, label, position, x, y }))
}

// Grade fixa de 22 areas (de cima/ataque para baixo/defesa). LM e RM sao so
// rotulos visuais -- a posicao gravada no jogador e sempre CM.
export const DEFAULT_POSITION_SLOTS = [
  ...row(10, [['LW', 'LW', 10], ['ST', 'ST', 30], ['ST', 'ST', 50], ['ST', 'ST', 70], ['RW', 'RW', 90]]),
  ...row(28, [['CAM', 'CAM', 30], ['CAM', 'CAM', 50], ['CAM', 'CAM', 70]]),
  ...row(46, [['LM', 'CM', 10], ['CM', 'CM', 30], ['CM', 'CM', 50], ['CM', 'CM', 70], ['RM', 'CM', 90]]),
  ...row(62, [['CDM', 'CDM', 30], ['CDM', 'CDM', 50], ['CDM', 'CDM', 70]]),
  ...row(78, [['LB', 'LB', 10], ['CB', 'CB', 30], ['CB', 'CB', 50], ['CB', 'CB', 70], ['RB', 'RB', 90]]),
  ...row(92, [['GK', 'GK', 50]]),
]

export const DEFAULT_TACTICS_VISUAL = {
  field_image_data_url: null,
  jersey_size: 28,
  name_font_size: 11,
  heart_size: 10,
  bench_card_height: 32,
  bench_columns: 4,
  position_slots: DEFAULT_POSITION_SLOTS,
}

export const TACTICS_VISUAL_LIMITS = {
  jersey_size: [8, 48],
  name_font_size: [8, 18],
  heart_size: [6, 18],
  bench_card_height: [24, 48],
  bench_columns: [3, 6],
}

// Proporcao atual do campo (TacticsPage): 560 x 580 px.
export const FIELD_RECOMMENDED_SIZE = { width: 560, height: 580 }
export const MAX_FIELD_IMAGE_BYTES = 2 * 1024 * 1024

export const useTacticsVisualStore = create((set, get) => ({
  config: DEFAULT_TACTICS_VISUAL,
  loaded: false,

  async load() {
    try {
      const res = await tacticsVisualAPI.get()
      const data = res.data
      set({
        config: {
          ...DEFAULT_TACTICS_VISUAL,
          ...data,
          position_slots: data.position_slots?.length ? data.position_slots : DEFAULT_POSITION_SLOTS,
        },
        loaded: true,
      })
    } catch {
      set({ config: DEFAULT_TACTICS_VISUAL, loaded: true })
    }
  },

  setConfig(partial) {
    set({ config: { ...get().config, ...partial } })
  },

  async save() {
    const res = await tacticsVisualAPI.save(get().config)
    set({ config: { ...DEFAULT_TACTICS_VISUAL, ...res.data } })
  },

  async reset() {
    const res = await tacticsVisualAPI.reset()
    set({ config: { ...DEFAULT_TACTICS_VISUAL, ...res.data } })
  },
}))
