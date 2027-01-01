import { useEffect, useRef, useState } from 'react'
import TacticsPage from './TacticsPage'
import { useMatchStore } from '../store'
import {
  useTacticsVisualStore,
  DEFAULT_TACTICS_VISUAL,
  TACTICS_VISUAL_LIMITS,
  FIELD_RECOMMENDED_SIZE,
  MAX_FIELD_IMAGE_BYTES,
  FIELD_COLOR_PRESETS,
} from '../store/tacticsVisual'

const COLOR_OPTIONS = [
  { id: 'black', label: 'Preto', swatch: FIELD_COLOR_PRESETS.black.base },
  { id: 'green', label: 'Verde', swatch: FIELD_COLOR_PRESETS.green.base },
  { id: 'navy', label: 'Azul marinho', swatch: FIELD_COLOR_PRESETS.navy.base },
  { id: 'custom', label: 'Personalizada', swatch: null },
]

const FIELD_ASPECT = FIELD_RECOMMENDED_SIZE.width / FIELD_RECOMMENDED_SIZE.height
const ASPECT_TOLERANCE = 0.02

function sliderRow(label, field, value, onChange, step = 1) {
  const [min, max] = TACTICS_VISUAL_LIMITS[field]
  return (
    <div style={{ marginBottom: 16 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
        <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>{label}</span>
        <span style={{ fontSize: 12, color: 'var(--text-primary)', fontWeight: 700 }}>{value}</span>
      </div>
      <input
        type="range" min={min} max={max} step={step} value={value}
        onChange={e => onChange(Number(e.target.value))}
        style={{ width: '100%' }}
      />
    </div>
  )
}

export default function TacticsConfigPage({ navigate }) {
  const config = useTacticsVisualStore(s => s.config)
  const loaded = useTacticsVisualStore(s => s.loaded)
  const { load, setConfig, save, reset } = useTacticsVisualStore.getState()

  const [draft, setDraft] = useState(config)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [dirty, setDirty] = useState(false)
  const [areaEditMode, setAreaEditMode] = useState(false)
  const fileInputRef = useRef(null)
  // Ultimo valor realmente salvo no backend -- e para ele que revertemos ao
  // sair sem salvar, nao para o que esta (possivelmente) editado no store.
  const savedSnapshotRef = useRef(config)

  const activeSaveId = useMatchStore(s => s.activeSaveId)

  useEffect(() => {
    if (!loaded) load()
  }, [])

  useEffect(() => {
    setDraft(config)
    savedSnapshotRef.current = config
  }, [loaded])

  // O jogo so muda quando "Salvar" e clicado: ao desmontar (Sair, navegar para
  // outra tela, etc.), o store global volta ao ultimo valor salvo no backend.
  useEffect(() => {
    return () => {
      useTacticsVisualStore.getState().setConfig(savedSnapshotRef.current)
    }
  }, [])

  // Restaura o estado global de time/tatica ao sair, ja que a previa usa o mesmo store.
  useEffect(() => {
    const snapshot = useMatchStore.getState()
    const keep = {
      homeTeam: snapshot.homeTeam, homePlayers: snapshot.homePlayers,
      awayTeam: snapshot.awayTeam, awayPlayers: snapshot.awayPlayers,
      selectedFormation: snapshot.selectedFormation, selectedStrategy: snapshot.selectedStrategy,
      markingStyle: snapshot.markingStyle, attackingFocus: snapshot.attackingFocus,
    }
    return () => { useMatchStore.setState(keep) }
  }, [])

  function applyDraft(partial) {
    setDraft(d => ({ ...d, ...partial }))
    setConfig(partial)
    setDirty(true)
    setError('')
  }

  function handleFile(e) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      setError('Formato invalido. Use PNG, JPG ou WebP.')
      return
    }
    if (file.size > MAX_FIELD_IMAGE_BYTES) {
      setError('Imagem maior que 2 MB.')
      return
    }
    const reader = new FileReader()
    reader.onload = () => {
      const dataUrl = reader.result
      const img = new Image()
      img.onload = () => {
        const ratio = img.naturalWidth / img.naturalHeight
        if (Math.abs(ratio - FIELD_ASPECT) > ASPECT_TOLERANCE) {
          setError(`Proporcao incorreta (${img.naturalWidth}x${img.naturalHeight}). Use ${FIELD_RECOMMENDED_SIZE.width}x${FIELD_RECOMMENDED_SIZE.height} px ou a mesma proporcao.`)
          return
        }
        applyDraft({ field_image_data_url: dataUrl })
      }
      img.onerror = () => setError('Nao foi possivel ler a imagem.')
      img.src = dataUrl
    }
    reader.readAsDataURL(file)
  }

  async function handleSave() {
    setSaving(true)
    setError('')
    try {
      await save()
      savedSnapshotRef.current = useTacticsVisualStore.getState().config
      setDirty(false)
    } catch (e) {
      setError(e?.response?.data?.detail || 'Erro ao salvar configuracao.')
    } finally {
      setSaving(false)
    }
  }

  async function handleReset() {
    setSaving(true)
    setError('')
    try {
      await reset()
      const resetConfig = useTacticsVisualStore.getState().config
      setDraft(resetConfig)
      savedSnapshotRef.current = resetConfig
      setDirty(false)
    } catch (e) {
      setError('Erro ao restaurar padrao.')
    } finally {
      setSaving(false)
    }
  }

  function handleExit() {
    navigate('save', activeSaveId ? { saveId: activeSaveId } : {})
  }

  const labelStyle = { fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', letterSpacing: '0.08em', textTransform: 'uppercase', marginBottom: 10, display: 'block' }

  return (
    <div style={{ display: 'flex', justifyContent: 'center', height: '100vh', background: 'var(--bg-primary)', overflow: 'hidden' }}>
      <div style={{ width: 860, flexShrink: 0, overflow: 'auto' }}>
        {activeSaveId ? (
          <TacticsPage
            navigate={() => {}}
            leagueContext={{ saveId: activeSaveId }}
            previewOnly
            areaEditMode={areaEditMode}
            onAreaSlotsChange={slots => applyDraft({ position_slots: slots })}
          />
        ) : (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', color: 'var(--text-muted)' }}>
            Carregue um save para ver a previa do elenco.
          </div>
        )}
      </div>

      <div style={{
        width: 300, flexShrink: 0, borderLeft: '1px solid rgba(255,255,255,0.1)',
        background: 'var(--bg-secondary)', display: 'flex', flexDirection: 'column',
      }}>
        <div style={{ flex: 1, minHeight: 0, overflowY: 'auto', padding: 16 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <span style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 800, color: 'var(--text-primary)' }}>
            Configuração {'>'} Tática
          </span>
          <button onClick={handleExit} style={{
            fontSize: 11, color: 'var(--text-secondary)', background: 'transparent',
            border: '1px solid var(--border)', borderRadius: 4, padding: '4px 8px', cursor: 'pointer',
          }}>
            Sair
          </button>
        </div>

        <div style={{ marginBottom: 20 }}>
          <span style={labelStyle}>Campo</span>
          <button onClick={() => fileInputRef.current?.click()} style={{
            width: '100%', padding: '8px 0', fontSize: 12, fontWeight: 700,
            background: 'var(--bg-card)', color: 'var(--text-primary)',
            border: '1px solid var(--border)', borderRadius: 6, cursor: 'pointer', marginBottom: 6,
          }}>
            Importar imagem
          </button>
          <input ref={fileInputRef} type="file" accept="image/png,image/jpeg,image/webp" onChange={handleFile} style={{ display: 'none' }} />
          <div style={{ fontSize: 10, color: 'var(--text-muted)', lineHeight: 1.4 }}>
            PNG, JPG ou WebP, até 2 MB. Tamanho recomendado: {FIELD_RECOMMENDED_SIZE.width}×{FIELD_RECOMMENDED_SIZE.height} px (mesma proporção do campo atual). Proporção diferente é recusada.
          </div>
          {draft.field_image_data_url && (
            <button onClick={() => applyDraft({ field_image_data_url: null })} style={{
              marginTop: 6, fontSize: 10, color: '#ef9a9a', background: 'transparent',
              border: 'none', cursor: 'pointer', textDecoration: 'underline', padding: 0,
            }}>
              Remover imagem
            </button>
          )}
        </div>

        <div style={{ marginBottom: 4 }}>
          <span style={labelStyle}>Formação em campo</span>
          {sliderRow('Camisa', 'jersey_size', draft.jersey_size, v => applyDraft({ jersey_size: v }))}
          {sliderRow('Nome do jogador', 'name_font_size', draft.name_font_size, v => applyDraft({ name_font_size: v }))}
          {sliderRow('Stamina (coração)', 'heart_size', draft.heart_size, v => applyDraft({ heart_size: v }))}
        </div>

        <div style={{ marginBottom: 20 }}>
          <span style={labelStyle}>Banco</span>
          {sliderRow('Tamanho dos cartões', 'bench_card_height', draft.bench_card_height, v => applyDraft({ bench_card_height: v }))}
          {sliderRow('Colunas', 'bench_columns', draft.bench_columns, v => applyDraft({ bench_columns: v }))}
        </div>

        <div style={{ marginBottom: 20 }}>
          <span style={labelStyle}>Cores</span>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6, marginBottom: 8 }}>
            {COLOR_OPTIONS.map(opt => {
              const active = draft.field_color === opt.id
              return (
                <button key={opt.id} onClick={() => applyDraft({ field_color: opt.id })} style={{
                  display: 'flex', alignItems: 'center', gap: 6, padding: '6px 8px', fontSize: 11, fontWeight: 700,
                  background: active ? 'rgba(59,130,246,0.18)' : 'var(--bg-card)',
                  color: active ? '#fff' : 'var(--text-secondary)',
                  border: active ? '1px solid rgba(59,130,246,0.6)' : '1px solid var(--border)',
                  borderRadius: 6, cursor: 'pointer',
                }}>
                  <span style={{
                    width: 14, height: 14, borderRadius: 4, flexShrink: 0,
                    background: opt.id === 'custom' ? (draft.field_color_custom || '#0b0b0f') : opt.swatch,
                    border: '1px solid rgba(255,255,255,0.25)',
                  }} />
                  {opt.label}
                </button>
              )
            })}
          </div>
          {draft.field_color === 'custom' && (
            <input
              type="color"
              value={draft.field_color_custom || '#0b0b0f'}
              onChange={e => applyDraft({ field_color_custom: e.target.value })}
              style={{ width: '100%', height: 32, border: '1px solid var(--border)', borderRadius: 6, background: 'transparent', cursor: 'pointer', marginBottom: 8 }}
            />
          )}
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span style={{ fontSize: 12, color: 'var(--text-secondary)' }}>Listras</span>
            <button onClick={() => applyDraft({ field_stripes: !draft.field_stripes })} style={{
              width: 40, height: 22, borderRadius: 11, border: 'none', cursor: 'pointer', position: 'relative',
              background: draft.field_stripes ? '#3b82f6' : 'var(--bg-card)',
              transition: 'background 0.15s',
            }}>
              <span style={{
                position: 'absolute', top: 2, left: draft.field_stripes ? 20 : 2,
                width: 18, height: 18, borderRadius: '50%', background: '#fff',
                transition: 'left 0.15s',
              }} />
            </button>
          </div>
          <div style={{ fontSize: 10, color: 'var(--text-muted)', lineHeight: 1.4, marginTop: 6 }}>
            Vale para gramado e banco. Imagem importada tem prioridade sobre a cor.
          </div>
        </div>

        <div style={{ marginBottom: 4 }}>
          <span style={labelStyle}>Áreas de posição</span>
          <button onClick={() => setAreaEditMode(v => !v)} style={{
            width: '100%', padding: '8px 0', fontSize: 12, fontWeight: 700,
            background: areaEditMode ? 'linear-gradient(90deg, #1e3a8a, #3b82f6)' : 'var(--bg-card)',
            color: areaEditMode ? '#fff' : 'var(--text-primary)',
            border: '1px solid var(--border)', borderRadius: 6, cursor: 'pointer', marginBottom: 6,
          }}>
            {areaEditMode ? 'Concluir ajuste de áreas' : 'Ajustar áreas'}
          </button>
          <div style={{ fontSize: 10, color: 'var(--text-muted)', lineHeight: 1.4 }}>
            {areaEditMode
              ? 'Arraste os marcadores para reposicionar cada área. LM e RM gravam a posição CM.'
              : '22 áreas fixas (ataque → goleiro). Arrastar um jogador nelas, no jogo, grava a posição dele.'}
          </div>
        </div>
        </div>

        <div style={{ flexShrink: 0, borderTop: '1px solid rgba(255,255,255,0.1)', padding: 16 }}>
          {error && (
            <div style={{ fontSize: 11, color: '#ef9a9a', marginBottom: 12, lineHeight: 1.4 }}>{error}</div>
          )}
          <div style={{ display: 'flex', gap: 8 }}>
            <button onClick={handleReset} disabled={saving} style={{
              flex: 1, padding: '9px 0', fontSize: 12, fontWeight: 700,
              background: 'var(--bg-card)', color: 'var(--text-secondary)',
              border: '1px solid var(--border)', borderRadius: 6, cursor: saving ? 'default' : 'pointer',
            }}>
              Restaurar padrão
            </button>
            <button onClick={handleSave} disabled={saving} style={{
              flex: 1, padding: '9px 0', fontSize: 12, fontWeight: 700,
              background: 'linear-gradient(90deg, #1e3a8a, #3b82f6)', color: '#fff',
              border: 'none', borderRadius: 6, cursor: saving ? 'default' : 'pointer',
            }}>
              {saving ? 'Salvando...' : 'Salvar'}
            </button>
          </div>
          {dirty && !saving && (
            <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 6, textAlign: 'center' }}>
              Alterações não salvas serão descartadas ao sair.
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
