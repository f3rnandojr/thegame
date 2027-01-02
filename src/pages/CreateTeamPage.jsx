import { useState, useEffect } from 'react'
import { teamsAPI } from '../services/api'
import api from '../services/api'

// ── Constants ──────────────────────────────────────────────────────────────────

const POSITIONS = ['GK','CB','LB','RB','CDM','CM','CAM','LW','RW','ST']

const POSITION_ROLES = {
  GK:  ['traditional_keeper','distributor'],
  CB:  ['stopper','libero'],
  LB:  ['attacking_fullback','defensive_fullback','inverted_fullback'],
  RB:  ['attacking_fullback','defensive_fullback','inverted_fullback'],
  CDM: ['defensive','ball_winner','deep_lying_playmaker'],
  CM:  ['box_to_box','ritmista','advanced_playmaker','armador_ofensivo'],
  CAM: ['advanced_playmaker','armador_ofensivo'],
  LW:  ['wide_forward','target_man','false_nine'],
  RW:  ['wide_forward','target_man','false_nine'],
  ST:  ['target_man','false_nine','wide_forward'],
}

const ROLE_LABELS = {
  traditional_keeper:'Goleiro Tradicional', distributor:'Goleiro Distribuidor',
  stopper:'Defensor', libero:'Líbero',
  attacking_fullback:'Lateral Ofensivo', defensive_fullback:'Lateral Defensivo', inverted_fullback:'Ala Invertido',
  defensive:'Volante', ball_winner:'Volante Combativo', deep_lying_playmaker:'Armador Recuado',
  box_to_box:'Box to Box', ritmista:'Meia de Ligação', advanced_playmaker:'Meia Avançado', armador_ofensivo:'Armador Ofensivo',
  wide_forward:'Ala', target_man:'Centro Avante', false_nine:'Falso 9',
}

const PLAY_STYLES    = ['counter_attack','possession','direct','high_press','park_the_bus']
const PLAY_STYLE_LBL = { counter_attack:'Counter Attack', possession:'Possession', direct:'Direct', high_press:'High Press', park_the_bus:'Park the Bus' }
const ATTACKING_FOCUS = ['mixed','central','wide','left','right','direct']
const ATTACKING_FOCUS_LBL = {
  mixed:'Misto', central:'Pelo Meio', wide:'Pelas Laterais',
  left:'Lado Esquerdo', right:'Lado Direito', direct:'Direto',
}
const FORMATIONS     = ['4-3-3','4-4-2','4-2-3-1','3-5-2','5-3-2','4-1-4-1']
const COUNTRIES      = ['Brasil','Espanha','Inglaterra','Alemanha','França','Itália','Portugal']

const BASE_ATTRS = ['pace','passing','dribbling','shooting','defending','tackling','aerial','physical','stamina','composure','positioning']
const GK_EXTRA   = ['reflexes','handling','distribution']
const ATTR_LBL   = {
  pace:'Velocidade', passing:'Passes', dribbling:'Drible', shooting:'Finalização',
  defending:'Defesa', tackling:'Carrinho', aerial:'Aéreo', physical:'Físico',
  stamina:'Resistência', composure:'Compostura', positioning:'Posicionamento',
  reflexes:'Reflexos', handling:'Mãos', distribution:'Distribuição',
}

// ── Helpers ────────────────────────────────────────────────────────────────────

function calcOverall(position, attrs) {
  const p = position.toUpperCase()
  const g = (k) => attrs[k] ?? 50
  if (p === 'GK') {
    if (!attrs.reflexes || !attrs.handling) return 0
    return Math.round(g('reflexes')*0.3 + g('handling')*0.3 + g('composure')*0.2 + g('distribution')*0.2)
  }
  if (p === 'CB')           return Math.round(g('defending')*0.3 + g('tackling')*0.3 + g('aerial')*0.2 + g('physical')*0.2)
  if (p === 'LB' || p === 'RB') return Math.round(g('tackling')*0.25 + g('pace')*0.25 + g('defending')*0.25 + g('passing')*0.25)
  if (p === 'CDM')          return Math.round(g('tackling')*0.3 + g('defending')*0.3 + g('passing')*0.2 + g('stamina')*0.2)
  if (p === 'CM')           return Math.round(g('passing')*0.3 + g('stamina')*0.25 + g('tackling')*0.2 + g('composure')*0.25)
  if (p === 'CAM')          return Math.round(g('passing')*0.3 + g('dribbling')*0.3 + g('shooting')*0.2 + g('composure')*0.2)
  if (p === 'LW' || p === 'RW') return Math.round(g('pace')*0.3 + g('dribbling')*0.3 + g('shooting')*0.2 + g('passing')*0.2)
  if (p === 'ST')           return Math.round(g('shooting')*0.35 + g('positioning')*0.3 + g('pace')*0.2 + g('composure')*0.15)
  return 0
}

function defaultAttrs(pos) {
  const base = Object.fromEntries(BASE_ATTRS.map(k => [k, 50]))
  if (pos === 'GK') return { ...base, reflexes: 50, handling: 50, distribution: 50 }
  return base
}

function newPlayer(pos = 'ST') {
  return {
    _id: Date.now() + Math.random(),
    name: '', age: 22, nationality: '', nationality_code: '',
    position: pos,
    tactical_role: POSITION_ROLES[pos]?.[0] ?? '',
    aerial_threat: 'normal',
    injury_proneness: 5,
    attributes: defaultAttrs(pos),
  }
}

function posColor(pos) {
  if (pos === 'GK') return 'rgba(231,116,27,0.9)'
  if (['CB','LB','RB'].includes(pos)) return 'rgba(52,152,219,0.9)'
  if (['CDM','CM','CAM'].includes(pos)) return 'rgba(39,174,96,0.9)'
  return 'rgba(231,76,60,0.9)'
}

function overallColor(v) {
  if (v >= 85) return '#00e676'
  if (v >= 75) return '#ffee00'
  if (v >= 65) return '#ffaa00'
  return '#aaa'
}

// ── Component ──────────────────────────────────────────────────────────────────

export default function CreateTeamPage({ navigate, worldId }) {
  const [step, setStep]           = useState(1)
  const [teamData, setTeamData]   = useState({ name: '', country: 'Brasil', division: 1 })
  const [nationalities, setNationalities] = useState([])
  const [coachData, setCoachData] = useState({
    name: '', nationality: '', nationality_code: '',
    play_style: 'counter_attack', preferred_formation: '4-3-3',
    attacking_focus: 'mixed', marking_style: 'normal', game_management: 'balanced',
    pressing: 50, attacking_line: 50, tempo: 50, width: 50, set_pieces: 50, man_management: 50,
  })
  const [players, setPlayers]       = useState([])
  const [current, setCurrent]       = useState(newPlayer())
  const [starters, setStarters]     = useState([])
  const [bench, setBench]           = useState([])
  const [dragging, setDragging]     = useState(null)
  const [error, setError]           = useState('')
  const [saving, setSaving]         = useState(false)
  const [success, setSuccess]       = useState('')

  useEffect(() => {
    api.get('/teams/nationalities')
      .then(r => setNationalities(r.data))
      .catch(() => {})
  }, [])

  const btnBase = {
    cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 700,
    textTransform: 'uppercase', letterSpacing: '0.1em', border: 'none',
  }

  const inputStyle = {
    width: '100%', padding: '9px 12px', borderRadius: 6, boxSizing: 'border-box',
    background: 'var(--bg-secondary)', border: '1px solid rgba(255,255,255,0.1)',
    color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontSize: 13,
  }

  const selectStyle = { ...inputStyle, cursor: 'pointer' }

  // ── Field helper ────────────────────────────────────────────────────────────

  function Field({ label, children }) {
    return (
      <div>
        <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 5 }}>
          {label}
        </div>
        {children}
      </div>
    )
  }

  function Slider({ label, value, onChange, min = 0, max = 100 }) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
        <span style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: 'var(--text-muted)', width: 110, textTransform: 'uppercase', letterSpacing: '0.06em', flexShrink: 0 }}>
          {label}
        </span>
        <input type="range" min={min} max={max} value={value}
          onChange={e => onChange(Number(e.target.value))}
          style={{ flex: 1, accentColor: 'var(--accent)', cursor: 'pointer' }} />
        <span style={{ fontFamily: 'var(--font-display)', fontSize: 12, fontWeight: 700, color: 'var(--text-primary)', width: 26, textAlign: 'right', flexShrink: 0 }}>
          {value}
        </span>
      </div>
    )
  }

  // ── Navigation ──────────────────────────────────────────────────────────────

  function toStep2() {
    if (!teamData.name.trim()) { setError('Informe o nome do time.'); return }
    setError(''); setStep(2)
  }

  function toStep3() {
    if (!coachData.name.trim() || !coachData.nationality.trim()) {
      setError('Preencha nome e nacionalidade do treinador.'); return
    }
    setError(''); setStep(3)
  }

  function toStep4() {
    setStarters(players.slice(0, 11))
    setBench(players.slice(11))
    setStep(4)
  }

  // ── Player form ─────────────────────────────────────────────────────────────

  function handlePositionChange(pos) {
    setCurrent(p => ({
      ...p,
      position: pos,
      tactical_role: POSITION_ROLES[pos]?.[0] ?? '',
      attributes: {
        ...Object.fromEntries(BASE_ATTRS.map(k => [k, p.attributes[k] ?? 50])),
        ...(pos === 'GK' ? { reflexes: p.attributes.reflexes ?? 50, handling: p.attributes.handling ?? 50, distribution: p.attributes.distribution ?? 50 } : {}),
      },
    }))
  }

  function addPlayer() {
    if (!current.name.trim() || !current.nationality.trim()) {
      setError('Preencha nome e nacionalidade do jogador.'); return
    }
    setPlayers(prev => [...prev, { ...current, _id: Date.now() + Math.random() }])
    setCurrent(newPlayer(current.position))
    setError('')
  }

  function removePlayer(id) {
    setPlayers(prev => prev.filter(p => p._id !== id))
  }

  // ── Step 4 drag-and-drop ────────────────────────────────────────────────────

  function onDragStart(player, source) { setDragging({ player, source }) }

  function onDropOnStarters(e) {
    e.preventDefault()
    if (!dragging || dragging.source === 'starters') return
    if (starters.length >= 11) return
    setStarters(s => [...s, dragging.player])
    setBench(b => b.filter(p => p._id !== dragging.player._id))
    setDragging(null)
  }

  function onDropOnBench(e) {
    e.preventDefault()
    if (!dragging || dragging.source === 'bench') return
    setBench(b => [...b, dragging.player])
    setStarters(s => s.filter(p => p._id !== dragging.player._id))
    setDragging(null)
  }

  // ── Submit ──────────────────────────────────────────────────────────────────

  async function handleCreate() {
    setSaving(true); setError('')
    try {
      const playersData = [
        ...starters.map(({ _id, ...p }) => ({ ...p, is_starter: true })),
        ...bench.map(({ _id, ...p })    => ({ ...p, is_starter: false })),
      ]
      const r = await teamsAPI.createFull({
        world_id: worldId || 'legacy',
        team_data:  teamData,
        coach_data: coachData,
        players_data: playersData,
      })
      setSuccess(`Time criado com sucesso! ID: ${r.data.team_id}`)
    } catch (e) {
      setError(e.response?.data?.detail ?? 'Erro ao criar time.')
    } finally {
      setSaving(false)
    }
  }

  // ── Current player overall ──────────────────────────────────────────────────
  const currentOverall = calcOverall(current.position, current.attributes)

  // ── Render ──────────────────────────────────────────────────────────────────

  const STEPS = ['Time','Treinador','Jogadores','Escalação']

  return (
    <div style={{ height: '100vh', display: 'flex', flexDirection: 'column', background: 'var(--bg-primary)', overflow: 'hidden' }}>

      {/* Header */}
      <div style={{
        height: 44, minHeight: 44, flexShrink: 0,
        borderBottom: '1px solid rgba(255,255,255,0.07)',
        display: 'flex', alignItems: 'center', gap: 12, padding: '0 16px',
        background: 'var(--bg-secondary)',
      }}>
        <button onClick={() => step === 1 ? navigate('manage') : setStep(s => s - 1)} style={{
          ...btnBase, fontSize: 11, padding: '5px 12px',
          border: '1px solid var(--border)', borderRadius: 4,
          color: 'var(--text-secondary)', background: 'var(--bg-card)',
        }}>
          ← {step === 1 ? 'Voltar' : 'Anterior'}
        </button>
        <span style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: 'var(--text-muted)', letterSpacing: '0.12em', textTransform: 'uppercase' }}>
          FM Engine › Criar Time
        </span>
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 6 }}>
          {STEPS.map((s, i) => (
            <div key={s} style={{
              padding: '3px 10px', borderRadius: 4,
              fontSize: 10, fontFamily: 'var(--font-display)', fontWeight: 700,
              textTransform: 'uppercase', letterSpacing: '0.08em',
              background: step === i+1 ? 'rgba(59,130,246,0.12)' : 'transparent',
              border: step === i+1 ? '1px solid rgba(59,130,246,0.3)' : '1px solid transparent',
              color: step === i+1 ? '#3b82f6' : step > i+1 ? 'var(--text-secondary)' : 'var(--text-muted)',
            }}>
              {i+1}. {s}
            </div>
          ))}
        </div>
      </div>

      {/* Body */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '24px 16px', display: 'flex', flexDirection: 'column', alignItems: 'center' }}>

        {error && (
          <div style={{
            marginBottom: 12, padding: '10px 16px', borderRadius: 8, width: '100%', maxWidth: 560, boxSizing: 'border-box',
            background: 'rgba(231,76,60,0.1)', border: '1px solid rgba(231,76,60,0.3)',
            color: '#ef5350', fontFamily: 'var(--font-display)', fontSize: 12,
          }}>
            {error}
          </div>
        )}

        {success && (
          <div style={{
            marginBottom: 12, padding: '10px 16px', borderRadius: 8, width: '100%', maxWidth: 560, boxSizing: 'border-box',
            background: 'rgba(59,130,246,0.1)', border: '1px solid rgba(59,130,246,0.3)',
            color: '#3b82f6', fontFamily: 'var(--font-display)', fontSize: 12,
            display: 'flex', alignItems: 'center', justifyContent: 'space-between',
          }}>
            <span>{success}</span>
            <button onClick={() => navigate('manage')} style={{
              ...btnBase, fontSize: 11, padding: '4px 12px',
              border: '1px solid rgba(59,130,246,0.4)', borderRadius: 4,
              color: '#3b82f6', background: 'transparent',
            }}>
              Voltar
            </button>
          </div>
        )}

        {/* ── STEP 1: Team Data ── */}
        {step === 1 && (
          <div style={{ width: '100%', maxWidth: 480, display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 800, color: 'var(--text-primary)', letterSpacing: '0.06em', textTransform: 'uppercase', marginBottom: 4 }}>
              Dados do Time
            </div>
            <Field label="Nome do Time">
              <input value={teamData.name} onChange={e => setTeamData(d => ({...d, name: e.target.value}))}
                placeholder="Ex: Flamengo" style={inputStyle} />
            </Field>
            <Field label="País">
              <select value={teamData.country} onChange={e => setTeamData(d => ({...d, country: e.target.value}))} style={selectStyle}>
                {COUNTRIES.map(c => <option key={c} value={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Divisão">
              <select value={teamData.division} onChange={e => setTeamData(d => ({...d, division: Number(e.target.value)}))} style={selectStyle}>
                <option value={1}>1ª Divisão</option>
                <option value={2}>2ª Divisão</option>
                <option value={3}>3ª Divisão</option>
              </select>
            </Field>
            <button onClick={toStep2} style={{
              ...btnBase, padding: '14px 0', fontSize: 13,
              background: 'linear-gradient(90deg, #1e3a8a, #3b82f6)',
              color: '#ffffff', borderRadius: 8, marginTop: 8,
            }}>
              Próximo →
            </button>
          </div>
        )}

        {/* ── STEP 2: Coach ── */}
        {step === 2 && (
          <div style={{ width: '100%', maxWidth: 520, display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 800, color: 'var(--text-primary)', letterSpacing: '0.06em', textTransform: 'uppercase', marginBottom: 4 }}>
              Treinador
            </div>
            <Field label="Nome">
              <input value={coachData.name} onChange={e => setCoachData(d => ({...d, name: e.target.value}))}
                placeholder="Ex: José Mourinho" style={inputStyle} />
            </Field>
            <Field label="Nacionalidade">
              <select value={coachData.nationality_code}
                onChange={e => {
                  const nat = nationalities.find(n => n.code === e.target.value)
                  setCoachData(d => ({...d, nationality: nat?.name ?? '', nationality_code: e.target.value}))
                }}
                style={selectStyle}>
                <option value="">Selecionar...</option>
                {nationalities.map(n => (
                  <option key={n.code} value={n.code}>{n.name} ({n.code})</option>
                ))}
              </select>
            </Field>
            <Field label="Estilo de Jogo">
              <select value={coachData.play_style} onChange={e => setCoachData(d => ({...d, play_style: e.target.value}))} style={selectStyle}>
                {PLAY_STYLES.map(s => <option key={s} value={s}>{PLAY_STYLE_LBL[s]}</option>)}
              </select>
            </Field>
            <Field label="Formação Preferida">
              <select value={coachData.preferred_formation} onChange={e => setCoachData(d => ({...d, preferred_formation: e.target.value}))} style={selectStyle}>
                {FORMATIONS.map(f => <option key={f} value={f}>{f}</option>)}
              </select>
            </Field>
            <Field label="Foco Ofensivo">
              <select value={coachData.attacking_focus} onChange={e => setCoachData(d => ({...d, attacking_focus: e.target.value}))} style={selectStyle}>
                {ATTACKING_FOCUS.map(f => <option key={f} value={f}>{ATTACKING_FOCUS_LBL[f]}</option>)}
              </select>
            </Field>
            <Field label="Marcação">
              <select value={coachData.marking_style} onChange={e => setCoachData(d => ({...d, marking_style: e.target.value}))} style={selectStyle}>
                <option value="normal">Normal</option>
                <option value="aggressive">Aggressive</option>
                <option value="hard">Hard</option>
              </select>
            </Field>
            <Field label="Gestão">
              <select value={coachData.game_management} onChange={e => setCoachData(d => ({...d, game_management: e.target.value}))} style={selectStyle}>
                <option value="conservative">Conservative</option>
                <option value="balanced">Balanced</option>
                <option value="aggressive">Aggressive</option>
              </select>
            </Field>

            <div style={{ height: 1, background: 'rgba(255,255,255,0.07)', margin: '4px 0' }} />
            <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 4 }}>
              Atributos do Treinador
            </div>
            <Slider label="Pressão"         value={coachData.pressing}       onChange={v => setCoachData(d => ({...d, pressing: v}))} />
            <Slider label="Linha de Ataque" value={coachData.attacking_line} onChange={v => setCoachData(d => ({...d, attacking_line: v}))} />
            <Slider label="Tempo"           value={coachData.tempo}          onChange={v => setCoachData(d => ({...d, tempo: v}))} />
            <Slider label="Largura"         value={coachData.width}          onChange={v => setCoachData(d => ({...d, width: v}))} />
            <Slider label="Bolas Paradas"   value={coachData.set_pieces}     onChange={v => setCoachData(d => ({...d, set_pieces: v}))} />
            <Slider label="Man Management" value={coachData.man_management} onChange={v => setCoachData(d => ({...d, man_management: v}))} />

            <button onClick={toStep3} style={{
              ...btnBase, padding: '14px 0', fontSize: 13,
              background: 'linear-gradient(90deg, #1e3a8a, #3b82f6)',
              color: '#ffffff', borderRadius: 8, marginTop: 4,
            }}>
              Próximo →
            </button>
          </div>
        )}

        {/* ── STEP 3: Players ── */}
        {step === 3 && (
          <div style={{ width: '100%', maxWidth: 640, display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 800, color: 'var(--text-primary)', letterSpacing: '0.06em', textTransform: 'uppercase' }}>
                Jogadores
              </div>
              <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>{players.length} adicionado(s)</span>
            </div>

            {/* Player form */}
            <div style={{ background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 10, padding: 18, display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div style={{ display: 'flex', gap: 10 }}>
                <div style={{ flex: 2 }}>
                  <Field label="Nome">
                    <input value={current.name} onChange={e => setCurrent(p => ({...p, name: e.target.value}))}
                      placeholder="Nome do jogador" style={inputStyle} />
                  </Field>
                </div>
                <div style={{ width: 70 }}>
                  <Field label="Idade">
                    <input type="number" value={current.age} min={16} max={45}
                      onChange={e => setCurrent(p => ({...p, age: Number(e.target.value)}))} style={inputStyle} />
                  </Field>
                </div>
              </div>

              <Field label="Nacionalidade">
                <select value={current.nationality_code}
                  onChange={e => {
                    const nat = nationalities.find(n => n.code === e.target.value)
                    setCurrent(p => ({...p, nationality: nat?.name ?? '', nationality_code: e.target.value}))
                  }}
                  style={selectStyle}>
                  <option value="">Selecionar...</option>
                  {nationalities.map(n => (
                    <option key={n.code} value={n.code}>{n.name} ({n.code})</option>
                  ))}
                </select>
              </Field>

              <div style={{ display: 'flex', gap: 10 }}>
                <div style={{ flex: 1 }}>
                  <Field label="Posição">
                    <select value={current.position} onChange={e => handlePositionChange(e.target.value)} style={selectStyle}>
                      {POSITIONS.map(pos => <option key={pos} value={pos}>{pos}</option>)}
                    </select>
                  </Field>
                </div>
                <div style={{ flex: 2 }}>
                  <Field label="Função Tática">
                    <select value={current.tactical_role} onChange={e => setCurrent(p => ({...p, tactical_role: e.target.value}))} style={selectStyle}>
                      {(POSITION_ROLES[current.position] ?? []).map(r => (
                        <option key={r} value={r}>{ROLE_LABELS[r] ?? r}</option>
                      ))}
                    </select>
                  </Field>
                </div>
              </div>

              <div style={{ display: 'flex', gap: 10 }}>
                <div style={{ flex: 1 }}>
                  <Field label="Ameaça Aérea">
                    <select value={current.aerial_threat} onChange={e => setCurrent(p => ({...p, aerial_threat: e.target.value}))} style={selectStyle}>
                      <option value="low">Baixa</option>
                      <option value="normal">Normal</option>
                      <option value="high">Alta</option>
                      <option value="elite">Elite</option>
                    </select>
                  </Field>
                </div>
                <div style={{ flex: 1 }}>
                  <Slider label="Prop. Lesão" value={current.injury_proneness} min={1} max={20}
                    onChange={v => setCurrent(p => ({...p, injury_proneness: v}))} />
                </div>
              </div>

              <div style={{ height: 1, background: 'rgba(255,255,255,0.07)', margin: '2px 0' }} />
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 }}>
                <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em' }}>Atributos</div>
                <div style={{ fontFamily: 'var(--font-display)', fontSize: 18, fontWeight: 900, color: overallColor(currentOverall) }}>
                  {currentOverall} OVR
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0 20px' }}>
                {BASE_ATTRS.map(k => (
                  <Slider key={k} label={ATTR_LBL[k]} value={current.attributes[k] ?? 50} min={1} max={99}
                    onChange={v => setCurrent(p => ({...p, attributes: {...p.attributes, [k]: v}}))} />
                ))}
                {current.position === 'GK' && GK_EXTRA.map(k => (
                  <Slider key={k} label={ATTR_LBL[k]} value={current.attributes[k] ?? 50} min={1} max={99}
                    onChange={v => setCurrent(p => ({...p, attributes: {...p.attributes, [k]: v}}))} />
                ))}
              </div>

              <button onClick={addPlayer} style={{
                ...btnBase, padding: '11px 0', fontSize: 12, borderRadius: 7, marginTop: 4,
                background: 'rgba(59,130,246,0.1)', border: '1px solid rgba(59,130,246,0.3)',
                color: '#3b82f6',
              }}>
                + Adicionar Jogador
              </button>
            </div>

            {/* Player list */}
            {players.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 2 }}>
                  Lista de Jogadores
                </div>
                {players.map((p, idx) => {
                  const ovr = calcOverall(p.position, p.attributes)
                  return (
                    <div key={p._id} style={{
                      background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.07)',
                      borderRadius: 8, padding: '8px 12px',
                      display: 'flex', alignItems: 'center', gap: 10,
                    }}>
                      <div style={{
                        width: 32, height: 32, borderRadius: '50%', flexShrink: 0,
                        background: posColor(p.position),
                        display: 'flex', alignItems: 'center', justifyContent: 'center',
                        fontSize: 9, fontWeight: 800, color: 'rgba(255,255,255,0.95)',
                        fontFamily: 'var(--font-display)',
                      }}>
                        {p.position}
                      </div>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700, color: 'var(--text-primary)' }}>{p.name}</div>
                        <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>{p.age} anos · {p.nationality} · {ROLE_LABELS[p.tactical_role] ?? p.tactical_role}</div>
                      </div>
                      <div style={{ fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 900, color: overallColor(ovr), flexShrink: 0 }}>{ovr}</div>
                      <button onClick={() => removePlayer(p._id)} style={{
                        ...btnBase, padding: '3px 8px', fontSize: 11, letterSpacing: 0, textTransform: 'none',
                        background: 'transparent', border: '1px solid rgba(231,76,60,0.3)',
                        borderRadius: 4, color: '#ef5350',
                      }}>
                        ×
                      </button>
                    </div>
                  )
                })}
              </div>
            )}

            <button onClick={toStep4} disabled={players.length === 0} style={{
              ...btnBase, padding: '14px 0', fontSize: 13,
              background: players.length > 0 ? 'linear-gradient(90deg, #1e3a8a, #3b82f6)' : 'rgba(255,255,255,0.06)',
              color: players.length > 0 ? '#ffffff' : 'var(--text-muted)',
              borderRadius: 8, marginTop: 4, cursor: players.length > 0 ? 'pointer' : 'not-allowed',
            }}>
              Próximo → ({players.length} jogador{players.length !== 1 ? 'es' : ''})
            </button>
          </div>
        )}

        {/* ── STEP 4: Lineup ── */}
        {step === 4 && (
          <div style={{ width: '100%', maxWidth: 800 }}>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 800, color: 'var(--text-primary)', letterSpacing: '0.06em', textTransform: 'uppercase', marginBottom: 16 }}>
              Escalação
            </div>

            <div style={{ display: 'flex', gap: 16, marginBottom: 20 }}>

              {/* Starters */}
              <div
                style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 8 }}
                onDragOver={e => e.preventDefault()}
                onDrop={onDropOnStarters}
              >
                <div style={{
                  fontSize: 10, fontFamily: 'var(--font-display)', fontWeight: 700,
                  color: starters.length === 11 ? '#3b82f6' : 'var(--text-muted)',
                  textTransform: 'uppercase', letterSpacing: '0.12em',
                  borderBottom: '1px solid rgba(255,255,255,0.07)', paddingBottom: 8,
                }}>
                  Titulares ({starters.length}/11)
                </div>
                {Array.from({ length: 11 }).map((_, i) => {
                  const p = starters[i]
                  if (!p) return (
                    <div key={i} style={{
                      height: 44, borderRadius: 7, border: '1px dashed rgba(255,255,255,0.1)',
                      display: 'flex', alignItems: 'center', justifyContent: 'center',
                      fontSize: 10, color: 'var(--text-muted)',
                    }}>
                      Slot {i + 1}
                    </div>
                  )
                  return (
                    <div
                      key={p._id}
                      draggable
                      onDragStart={() => onDragStart(p, 'starters')}
                      style={{
                        background: 'var(--bg-card)', border: '1px solid rgba(59,130,246,0.2)',
                        borderRadius: 7, padding: '8px 12px',
                        display: 'flex', alignItems: 'center', gap: 10, cursor: 'grab',
                      }}
                    >
                      <div style={{
                        width: 28, height: 28, borderRadius: '50%', flexShrink: 0,
                        background: posColor(p.position),
                        display: 'flex', alignItems: 'center', justifyContent: 'center',
                        fontSize: 8, fontWeight: 800, color: 'rgba(255,255,255,0.95)',
                        fontFamily: 'var(--font-display)',
                      }}>{p.position}</div>
                      <div style={{ flex: 1 }}>
                        <div style={{ fontFamily: 'var(--font-display)', fontSize: 12, fontWeight: 700, color: 'var(--text-primary)' }}>{p.name}</div>
                        <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>{p.nationality} · {p.age}a</div>
                      </div>
                      <div style={{ fontFamily: 'var(--font-display)', fontSize: 14, fontWeight: 900, color: overallColor(calcOverall(p.position, p.attributes)) }}>
                        {calcOverall(p.position, p.attributes)}
                      </div>
                    </div>
                  )
                })}
              </div>

              {/* Bench */}
              <div
                style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 8 }}
                onDragOver={e => e.preventDefault()}
                onDrop={onDropOnBench}
              >
                <div style={{
                  fontSize: 10, fontFamily: 'var(--font-display)', fontWeight: 700,
                  color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em',
                  borderBottom: '1px solid rgba(255,255,255,0.07)', paddingBottom: 8,
                }}>
                  Reservas ({bench.length})
                </div>
                {bench.length === 0 && (
                  <div style={{
                    height: 44, borderRadius: 7, border: '1px dashed rgba(255,255,255,0.1)',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                    fontSize: 10, color: 'var(--text-muted)',
                  }}>
                    Arraste jogadores aqui
                  </div>
                )}
                {bench.map(p => (
                  <div
                    key={p._id}
                    draggable
                    onDragStart={() => onDragStart(p, 'bench')}
                    style={{
                      background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.07)',
                      borderRadius: 7, padding: '8px 12px',
                      display: 'flex', alignItems: 'center', gap: 10, cursor: 'grab',
                    }}
                  >
                    <div style={{
                      width: 28, height: 28, borderRadius: '50%', flexShrink: 0,
                      background: posColor(p.position),
                      display: 'flex', alignItems: 'center', justifyContent: 'center',
                      fontSize: 8, fontWeight: 800, color: 'rgba(255,255,255,0.95)',
                      fontFamily: 'var(--font-display)',
                    }}>{p.position}</div>
                    <div style={{ flex: 1 }}>
                      <div style={{ fontFamily: 'var(--font-display)', fontSize: 12, fontWeight: 700, color: 'var(--text-primary)' }}>{p.name}</div>
                      <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>{p.nationality} · {p.age}a</div>
                    </div>
                    <div style={{ fontFamily: 'var(--font-display)', fontSize: 14, fontWeight: 900, color: overallColor(calcOverall(p.position, p.attributes)) }}>
                      {calcOverall(p.position, p.attributes)}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div style={{ fontSize: 10, color: 'var(--text-muted)', marginBottom: 14, textAlign: 'center' }}>
              Arraste jogadores entre as colunas para montar a escalação.
              Titulares: máximo 11.
            </div>

            <button onClick={handleCreate} disabled={saving} style={{
              ...btnBase, width: '100%', padding: '16px 0', fontSize: 14,
              background: saving ? 'rgba(255,255,255,0.06)' : 'linear-gradient(90deg, #1e3a8a, #3b82f6)',
              color: saving ? 'var(--text-muted)' : '#ffffff',
              borderRadius: 8, cursor: saving ? 'not-allowed' : 'pointer',
            }}>
              {saving ? 'Criando...' : 'Criar Time'}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
