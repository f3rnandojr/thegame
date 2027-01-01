import { create } from 'zustand'
import { tacticsVisualAPI } from '../services/api'

export const DEFAULT_TACTICS_VISUAL = {
  field_image_data_url: null,
  jersey_size: 28,
  name_font_size: 11,
  heart_size: 10,
  bench_card_height: 32,
  bench_columns: 4,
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
      set({ config: { ...DEFAULT_TACTICS_VISUAL, ...res.data }, loaded: true })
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
