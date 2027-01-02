import { useState, useEffect, useRef } from 'react'
import api from '../services/api'

// ── Constants ──────────────────────────────────────────────────────────────────

const POSITIONS   = ['GK','CB','LB','RB','CDM','CM','CAM','LW','RW','ST']
const PLAY_STYLES = ['counter_attack','possession','direct','high_press','park_the_bus']
const FORMATIONS  = ['4-3-3','4-4-2','4-2-3-1','3-5-2','5-3-2','4-1-4-1']
const ATTACKING_FOCUS = ['mixed','central','wide','left','right','direct']
const COUNTRIES   = ['Brasil','Espanha','Inglaterra','Alemanha','França','Itália','Portugal']

const PLAY_STYLE_LBL = {
  counter_attack:'Counter Attack', possession:'Possession', direct:'Direct',
  high_press:'High Press', park_the_bus:'Park the Bus',
}

const ATTACKING_FOCUS_LBL = {
  mixed:'Misto', central:'Pelo Meio', wide:'Pelas Laterais',
  left:'Lado Esquerdo', right:'Lado Direito', direct:'Direto',
}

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
  attacking_fullback:'Lateral Ofensivo', defensive_fullback:'Lateral Defensivo',
  inverted_fullback:'Ala Invertido', defensive:'Volante', ball_winner:'Volante Combativo',
  deep_lying_playmaker:'Armador Recuado', box_to_box:'Box to Box',
  ritmista:'Meia de Ligação', advanced_playmaker:'Meia Avançado',
  armador_ofensivo:'Armador Ofensivo', wide_forward:'Ala',
  target_man:'Centro Avante', false_nine:'Falso 9',
}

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
  const p = (position || '').toUpperCase()
  const g = k => attrs?.[k] ?? 50
  const baseKeys = p === 'GK' ? [...BASE_ATTRS, ...GK_EXTRA] : BASE_ATTRS
  const general = baseKeys.reduce((sum, key) => sum + g(key), 0) / baseKeys.length
  const blend = roleScore => Math.round(roleScore * 0.8 + general * 0.2)
  if (p === 'GK') {
    if (!attrs?.reflexes || !attrs?.handling) return 0
    return blend(g('reflexes')*0.3 + g('handling')*0.3 + g('composure')*0.2 + g('distribution')*0.2)
  }
  if (p === 'CB')           return blend(g('defending')*0.3 + g('tackling')*0.3 + g('aerial')*0.2 + g('physical')*0.2)
  if (p === 'LB'||p==='RB') return blend(g('tackling')*0.25 + g('pace')*0.25 + g('defending')*0.25 + g('passing')*0.25)
  if (p === 'CDM')          return blend(g('tackling')*0.3 + g('defending')*0.3 + g('passing')*0.2 + g('stamina')*0.2)
  if (p === 'CM')           return blend(g('passing')*0.3 + g('stamina')*0.25 + g('tackling')*0.2 + g('composure')*0.25)
  if (p === 'CAM')          return blend(g('passing')*0.3 + g('dribbling')*0.3 + g('shooting')*0.2 + g('composure')*0.2)
  if (p === 'LW'||p==='RW') return blend(g('pace')*0.3 + g('dribbling')*0.3 + g('shooting')*0.2 + g('passing')*0.2)
  if (p === 'ST')           return blend(g('shooting')*0.35 + g('positioning')*0.3 + g('pace')*0.2 + g('composure')*0.15)
  return 0
}

function posColor(pos) {
  if (pos === 'GK') return 'rgba(231,116,27,0.9)'
  if (['CB','LB','RB'].includes(pos)) return 'rgba(52,152,219,0.9)'
  if (['CDM','CM','CAM'].includes(pos)) return 'rgba(39,174,96,0.9)'
  return 'rgba(231,76,60,0.9)'
}

function ovrColor(v) {
  if (v >= 85) return '#00e676'
  if (v >= 75) return '#ffee00'
  if (v >= 65) return '#ffaa00'
  return '#aaa'
}

function defaultAttrs(pos) {
  const base = Object.fromEntries(BASE_ATTRS.map(k => [k, 50]))
  return pos === 'GK' ? { ...base, reflexes: 50, handling: 50, distribution: 50 } : base
}

function defaultSerieBSalary(pos) {
  const salaries = {
    GK: 42000,
    CB: 35000,
    LB: 30000,
    RB: 30000,
    CDM: 38000,
    CM: 46000,
    CAM: 55000,
    LW: 52000,
    RW: 52000,
    ST: 62000,
  }
  return salaries[pos] ?? 40000
}

// ── Component ──────────────────────────────────────────────────────────────────

function Field({ label, children }) {
  return (
    <div style={{ marginBottom: 10 }}>
      <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 5 }}>{label}</div>
      {children}
    </div>
  )
}

function Slider({ label, value, onChange, min = 0, max = 100 }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 5 }}>
      <span style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: 'var(--text-muted)', width: 108, flexShrink: 0, textTransform: 'uppercase', letterSpacing: '0.06em' }}>{label}</span>
      <input type="range" min={min} max={max} value={value} onChange={e => onChange(Number(e.target.value))}
        style={{ flex: 1, accentColor: 'var(--accent)', cursor: 'pointer' }} />
      <span style={{ fontFamily: 'var(--font-display)', fontSize: 12, fontWeight: 700, color: 'var(--text-primary)', width: 26, textAlign: 'right', flexShrink: 0 }}>{value}</span>
    </div>
  )
}

export default function EditTeamPage({ navigate, teamId, worldId = 'legacy' }) {
  const [loading, setLoading]       = useState(true)
  const [tab, setTab]               = useState('info')
  const [team, setTeam]             = useState(null)
  const [starters, setStarters]     = useState([])
  const [bench, setBench]           = useState([])
  const [nationalities, setNats]    = useState([])
  const [msg, setMsg]               = useState('')
  const [saving, setSaving]         = useState(false)
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false)
  const [deleting, setDeleting]     = useState(false)

  const fileInputRef = useRef(null)

  // Info form
  const [infoForm, setInfo] = useState({ name: '', country: '', division: 1, logo_url: '' })

  // Coach form
  const [coachForm, setCoach] = useState({
    name: '', nationality: '', nationality_code: '',
    play_style: 'counter_attack', preferred_formation: '4-3-3',
    attacking_focus: 'mixed', marking_style: 'normal', game_management: 'balanced',
    pressing: 50, attacking_line: 50, tempo: 50, width: 50, set_pieces: 50, man_management: 50,
  })

  // Player edit modal
  const [editingPlayer, setEditingPlayer]   = useState(null)
  const [editForm, setEditForm]             = useState(null)
  const [editSaving, setEditSaving]         = useState(false)
  const [templateLoading, setTemplateLoading] = useState(false)

  const [refreshingSquad, setRefreshingSquad] = useState(false)

  // Add player form
  const [showAdd, setShowAdd]   = useState(false)
  const [addForm, setAddForm]   = useState({ name: '', age: 22, nationality: '', nationality_code: '', position: 'ST', tactical_role: 'target_man', aerial_threat: 'normal', injury_proneness: 5, salary: defaultSerieBSalary('ST'), attributes: defaultAttrs('ST') })

  // ── Load ──────────────────────────────────────────────────────────────────

  useEffect(() => { if (teamId) fetchAll() }, [teamId, worldId])

  async function fetchAll() {
    setLoading(true)
    try {
      const [tRes, pRes, nRes] = await Promise.all([
        api.get(`/teams/${teamId}`, { params: { world_id: worldId } }),
        api.get(`/teams/${teamId}/players`, { params: { world_id: worldId } }),
        api.get('/teams/nationalities'),
      ])
      const t = tRes.data
      setTeam(t)
      const savedLogo = t.logo_url || localStorage.getItem(`team_logo_${teamId}`) || ''
      setInfo({ name: t.name || '', country: t.country || '', division: t.division || 1, logo_url: savedLogo })
      setStarters(pRes.data.starters || [])
      setBench(pRes.data.bench || [])
      setNats(nRes.data || [])
      if (t.coach) {
        setCoach({
          name:               t.coach.name            || '',
          nationality:        t.coach.nationality      || '',
          nationality_code:   t.coach.nationality_code || '',
          play_style:         t.coach.play_style       || 'counter_attack',
          preferred_formation:t.coach.preferred_formation || '4-3-3',
          attacking_focus:    t.coach.attacking_focus  || 'mixed',
          marking_style:      t.coach.marking_style    || 'normal',
          game_management:    t.coach.game_management  || 'balanced',
          pressing:           t.coach.attributes?.pressing       ?? 50,
          attacking_line:     t.coach.attributes?.attacking_line ?? 50,
          tempo:              t.coach.attributes?.tempo          ?? 50,
          width:              t.coach.attributes?.width          ?? 50,
          set_pieces:         t.coach.attributes?.set_pieces     ?? 50,
          man_management:     t.coach.man_management             ?? 50,
        })
      }
    } catch { setMsg('Erro ao carregar dados do time.') }
    finally { setLoading(false) }
  }

  // ── Info save ─────────────────────────────────────────────────────────────

  async function saveInfo() {
    setSaving(true); setMsg('')
    try {
      await api.put(`/teams/${teamId}`, infoForm, { params: { world_id: worldId } })
      if (infoForm.logo_url) {
        localStorage.setItem(`team_logo_${teamId}`, infoForm.logo_url)
      } else {
        localStorage.removeItem(`team_logo_${teamId}`)
      }
      setMsg('Informações salvas!')
    } catch { setMsg('Erro ao salvar.') }
    finally { setSaving(false) }
  }

  async function handleDeleteTeam() {
    setDeleting(true)
    try {
      await api.delete(`/teams/${teamId}`, { params: { world_id: worldId } })
      navigate('manage')
    } catch {
      setMsg('Erro ao excluir o clube.')
      setShowDeleteConfirm(false)
    } finally {
      setDeleting(false)
    }
  }

  // ── Coach save ────────────────────────────────────────────────────────────

  async function saveCoach() {
    setSaving(true); setMsg('')
    try {
      await api.put(`/coaches/${team.coach_id}`, coachForm, { params: { world_id: worldId } })
      setMsg('Treinador salvo!')
    } catch { setMsg('Erro ao salvar treinador.') }
    finally { setSaving(false) }
  }

  // ── Player move ───────────────────────────────────────────────────────────

  async function moveToBench(player) {
    const newStarters = starters.filter(p => p._id !== player._id)
    const newBench    = [...bench, player]
    await api.put(`/teams/${teamId}`, {
      starter_ids: newStarters.map(p => p._id),
      bench_ids:   newBench.map(p => p._id),
    }, { params: { world_id: worldId } })
    setStarters(newStarters)
    setBench(newBench)
  }

  async function moveToStarters(player) {
    if (starters.length >= 11) { setMsg('Máximo de 11 titulares atingido.'); return }
    const newStarters = [...starters, player]
    const newBench    = bench.filter(p => p._id !== player._id)
    await api.put(`/teams/${teamId}`, {
      starter_ids: newStarters.map(p => p._id),
      bench_ids:   newBench.map(p => p._id),
    }, { params: { world_id: worldId } })
    setStarters(newStarters)
    setBench(newBench)
  }

  // ── Player edit modal ─────────────────────────────────────────────────────

  async function openEdit(player) {
    try {
      const r = await api.get(`/players/${player._id}`, { params: { world_id: worldId } })
      const p = r.data
      setEditForm({
        name:             p.name             || '',
        age:              p.age              ?? 22,
        nationality:      p.nationality      || '',
        nationality_code: p.nationality_code || '',
        position:         p.position         || 'ST',
        tactical_role:    p.tactical_role    || '',
        aerial_threat:    p.aerial_threat    || 'normal',
        injury_proneness: p.injury_proneness ?? 5,
        salary:           p.salary           ?? 0,
        contract_end:     p.contract_end     || '',
        moral:            p.moral            ?? 6.5,
        attributes:       { ...p.attributes },
      })
      setEditingPlayer(player)
    } catch { setMsg('Erro ao carregar jogador.') }
  }

  async function saveEditPlayer() {
    setEditSaving(true)
    try {
      const r = await api.put(`/players/${editingPlayer._id}`, editForm, { params: { world_id: worldId } })
      const newOvr = r.data.overall
      const updPlayer = {
        ...editingPlayer,
        ...editForm,
        overall: newOvr,
        market_value: r.data.market_value ?? editingPlayer.market_value,
        _id: editingPlayer._id,
        is_starter: editingPlayer.is_starter,
      }
      setStarters(s => s.map(p => p._id === editingPlayer._id ? updPlayer : p))
      setBench(b => b.map(p => p._id === editingPlayer._id ? updPlayer : p))
      setEditingPlayer(null)
      setMsg('Jogador salvo!')
    } catch { setMsg('Erro ao salvar jogador.') }
    finally { setEditSaving(false) }
  }

  function handleEditAttr(k, v) {
    setEditForm(f => ({ ...f, attributes: { ...f.attributes, [k]: Number(v) } }))
  }

  function handleEditPosition(pos) {
    setEditForm(f => ({
      ...f, position: pos,
      tactical_role: POSITION_ROLES[pos]?.[0] ?? '',
      attributes: {
        ...Object.fromEntries(BASE_ATTRS.map(k => [k, f.attributes?.[k] ?? 50])),
        ...(pos === 'GK' ? { reflexes: f.attributes?.reflexes ?? 50, handling: f.attributes?.handling ?? 50, distribution: f.attributes?.distribution ?? 50 } : {}),
      },
    }))
  }

  // ── Position template auto-fill ──────────────────────────────────────────

  async function autoFillTemplate(pos, setForm) {
    setTemplateLoading(true)
    try {
      const role = setForm === setAddForm ? addForm.tactical_role : editForm?.tactical_role
      const r = await api.get(`/players/position-template/${pos}`, { params: { role } })
      setForm(f => ({
        ...f,
        salary: Number(r.data.salary || f.salary || defaultSerieBSalary(pos)),
        attributes: { ...f.attributes, ...r.data.attributes },
      }))
    } catch { setMsg('Erro ao carregar template de posição.') }
    finally { setTemplateLoading(false) }
  }

  // ── Add player ────────────────────────────────────────────────────────────

  function handleAddPosition(pos) {
    setAddForm(f => ({
      ...f, position: pos,
      tactical_role: POSITION_ROLES[pos]?.[0] ?? '',
      salary: f.salary && f.salary !== defaultSerieBSalary(f.position) ? f.salary : defaultSerieBSalary(pos),
      attributes: { ...defaultAttrs(pos), ...Object.fromEntries(BASE_ATTRS.map(k => [k, f.attributes?.[k] ?? 50])) },
    }))
  }

  async function submitAddPlayer() {
    if (!addForm.name.trim()) { setMsg('Informe o nome do jogador.'); return }
    setSaving(true)
    try {
      const r = await api.post('/players/create', { ...addForm, team_id: teamId }, { params: { world_id: worldId } })
      const newP = {
        _id: r.data.player_id, name: addForm.name,
        position: addForm.position, overall: r.data.overall,
        tactical_role: addForm.tactical_role, age: addForm.age,
        salary: addForm.salary,
        attributes: addForm.attributes, is_starter: false,
      }
      setBench(b => [...b, newP])
      setShowAdd(false)
      setAddForm({ name: '', age: 22, nationality: '', nationality_code: '', position: 'ST', tactical_role: 'target_man', aerial_threat: 'normal', injury_proneness: 5, salary: defaultSerieBSalary('ST'), attributes: defaultAttrs('ST') })
      setMsg('Jogador adicionado ao banco!')
    } catch { setMsg('Erro ao adicionar jogador.') }
    finally { setSaving(false) }
  }

  async function handleRefreshSquad() {
    setRefreshingSquad(true)
    try {
      const r = await api.post(`/club-import/teams/${teamId}/refresh-squad`, {}, { params: { world_id: worldId } })
      await fetchAll()
      setMsg(r.data.added_count > 0 ? `Elenco atualizado: ${r.data.added_count} jogador(es) adicionado(s).` : 'Elenco já estava em dia, nada novo na base.')
    } catch (err) {
      setMsg(err.response?.data?.detail || 'Erro ao atualizar elenco a partir da base.')
    } finally {
      setRefreshingSquad(false)
    }
  }

  // ── Styles ────────────────────────────────────────────────────────────────

  const btnBase = {
    cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 700,
    textTransform: 'uppercase', letterSpacing: '0.1em', border: 'none',
  }
  const inputStyle = {
    width: '100%', minHeight: 38, padding: '10px 12px', borderRadius: 6, boxSizing: 'border-box',
    background: 'var(--bg-secondary)', border: '1px solid rgba(255,255,255,0.1)',
    color: 'var(--text-primary)', fontFamily: 'var(--font-display)', fontSize: 13,
  }
  const selectStyle = { ...inputStyle, cursor: 'pointer' }
  const editInputStyle = {
    ...inputStyle,
    minHeight: 42,
    fontSize: 14,
    padding: '11px 13px',
    background: '#121b27',
    border: '1px solid rgba(255,255,255,0.14)',
  }
  const editSelectStyle = { ...editInputStyle, cursor: 'pointer' }
  const editGridStyle = { display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)', gap: '12px 12px' }

  function NatSelect({ value, onChange, style }) {
    return (
      <select value={value}
        onChange={e => {
          const nat = nationalities.find(n => n.code === e.target.value)
          onChange(nat?.name ?? '', e.target.value)
        }}
        style={style || selectStyle}>
        <option value="">Selecionar...</option>
        {nationalities.map(n => <option key={n.code} value={n.code}>{n.name} ({n.code})</option>)}
      </select>
    )
  }

  function PlayerCard({ player, isStarter }) {
    return (
      <div style={{
        background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.07)',
        borderRadius: 8, padding: '8px 12px',
        display: 'flex', alignItems: 'center', gap: 10,
      }}>
        <div style={{
          width: 30, height: 30, borderRadius: '50%', flexShrink: 0,
          background: posColor(player.position),
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontSize: 8, fontWeight: 800, color: 'rgba(255,255,255,0.95)',
          fontFamily: 'var(--font-display)',
        }}>{player.position}</div>

        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 700, color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {player.name}
          </div>
          <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>
            {ROLE_LABELS[player.tactical_role] ?? player.tactical_role} · {player.age}a
          </div>
        </div>

        <div style={{ fontFamily: 'var(--font-display)', fontSize: 16, fontWeight: 900, color: ovrColor(player.overall), flexShrink: 0, display: 'flex', alignItems: 'baseline', gap: 4, whiteSpace: 'nowrap' }}>
          {Math.round(Number(player.overall || 0))}
          {Number(player.potential || 0) > Math.round(Number(player.overall || 0)) && (
            <span title="Potencial" style={{ color: '#69f0ae', fontSize: 10, fontWeight: 700 }}>
              {'>'} {Math.round(Number(player.potential))}
            </span>
          )}
        </div>

        <button onClick={() => openEdit(player)} style={{
          ...btnBase, padding: '4px 10px', fontSize: 10, borderRadius: 5,
          background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.12)',
          color: 'var(--text-secondary)',
        }}>Editar</button>

        {isStarter ? (
          <button onClick={() => moveToBench(player)} style={{
            ...btnBase, padding: '4px 10px', fontSize: 10, borderRadius: 5,
            background: 'rgba(52,152,219,0.1)', border: '1px solid rgba(52,152,219,0.3)',
            color: '#5dade2',
          }}>→ Banco</button>
        ) : (
          <button onClick={() => moveToStarters(player)} style={{
            ...btnBase, padding: '4px 10px', fontSize: 10, borderRadius: 5,
            background: 'rgba(59,130,246,0.08)', border: '1px solid rgba(59,130,246,0.25)',
            color: '#3b82f6',
          }}>→ Titular</button>
        )}
      </div>
    )
  }

  // ── Render ────────────────────────────────────────────────────────────────

  if (loading) return (
    <div style={{ height: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', background: 'var(--bg-primary)', color: 'var(--text-muted)', fontFamily: 'var(--font-display)', fontSize: 13 }}>
      Carregando...
    </div>
  )

  const editOverall = editForm ? calcOverall(editForm.position, editForm.attributes) : 0
  const addOverall  = calcOverall(addForm.position, addForm.attributes)

  return (
    <div style={{ height: '100vh', display: 'flex', flexDirection: 'column', background: 'var(--bg-primary)', overflow: 'hidden' }}>

      {/* Header */}
      <div style={{
        height: 44, minHeight: 44, flexShrink: 0,
        borderBottom: '1px solid rgba(255,255,255,0.07)',
        display: 'flex', alignItems: 'center', gap: 12, padding: '0 16px',
        background: 'var(--bg-secondary)',
      }}>
        <button onClick={() => navigate('manage')} style={{
          ...btnBase, fontSize: 11, padding: '5px 12px',
          border: '1px solid var(--border)', borderRadius: 4,
          color: 'var(--text-secondary)', background: 'var(--bg-card)',
        }}>
          ← Voltar
        </button>
        <span style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 800, color: 'var(--text-primary)' }}>
          {team?.name ?? '—'}
        </span>
        <span style={{ fontSize: 10, color: 'var(--text-muted)', fontFamily: 'var(--font-display)' }}>
          {starters.length} titulares · {bench.length} reservas
        </span>

        {/* Tabs */}
        <div style={{ marginLeft: 'auto', display: 'flex', gap: 4 }}>
          {[['info','Informações'],['elenco','Elenco'],['coach','Treinador']].map(([id, lbl]) => (
            <button key={id} onClick={() => { setTab(id); setMsg('') }} style={{
              ...btnBase, padding: '5px 14px', fontSize: 11, borderRadius: 5,
              background: tab === id ? 'rgba(59,130,246,0.12)' : 'transparent',
              border: tab === id ? '1px solid rgba(59,130,246,0.3)' : '1px solid transparent',
              color: tab === id ? '#3b82f6' : 'var(--text-muted)',
            }}>{lbl}</button>
          ))}
        </div>
      </div>

      {/* Message bar */}
      {msg && (
        <div style={{
          padding: '8px 20px', fontSize: 12, fontFamily: 'var(--font-display)',
          background: msg.startsWith('Erro') ? 'rgba(231,76,60,0.1)' : 'rgba(0,230,118,0.08)',
          borderBottom: `1px solid ${msg.startsWith('Erro') ? 'rgba(231,76,60,0.2)' : 'rgba(0,230,118,0.15)'}`,
          color: msg.startsWith('Erro') ? '#ef5350' : '#00e676',
          flexShrink: 0,
        }}>
          {msg}
        </div>
      )}

      {/* Body */}
      <div style={{ flex: 1, overflowY: 'auto', padding: 24 }}>

        {/* ── INFO TAB ── */}
        {tab === 'info' && (
          <div style={{ maxWidth: 480, margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 0 }}>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: 14, fontWeight: 800, color: 'var(--text-primary)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 18 }}>
              Informações do Time
            </div>
            <Field label="Nome do Time">
              <input value={infoForm.name} onChange={e => setInfo(f => ({...f, name: e.target.value}))} style={inputStyle} />
            </Field>
            <Field label="País">
              <select value={infoForm.country} onChange={e => setInfo(f => ({...f, country: e.target.value}))} style={selectStyle}>
                <option value="">—</option>
                {(infoForm.country && !COUNTRIES.includes(infoForm.country) ? [infoForm.country, ...COUNTRIES] : COUNTRIES).map(c => <option key={c} value={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Divisão">
              <select value={infoForm.division} onChange={e => setInfo(f => ({...f, division: Number(e.target.value)}))} style={selectStyle}>
                <option value={1}>1ª Divisão</option>
                <option value={2}>2ª Divisão</option>
                <option value={3}>3ª Divisão</option>
              </select>
            </Field>
            <Field label="Logo do Clube">
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {infoForm.logo_url && (
                  <div style={{
                    width: 64, height: 64, borderRadius: 8, overflow: 'hidden',
                    border: '1px solid rgba(255,255,255,0.12)',
                    background: 'var(--bg-secondary)',
                    display: 'flex', alignItems: 'center', justifyContent: 'center',
                  }}>
                    <img
                      src={infoForm.logo_url}
                      alt="Logo"
                      style={{ width: '100%', height: '100%', objectFit: 'contain' }}
                      onError={e => { e.target.style.display = 'none' }}
                    />
                  </div>
                )}
                <input
                  value={infoForm.logo_url}
                  onChange={e => setInfo(f => ({...f, logo_url: e.target.value}))}
                  placeholder="https://..."
                  style={inputStyle}
                />
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/*"
                  style={{ display: 'none' }}
                  onChange={e => {
                    const file = e.target.files?.[0]
                    if (!file) return
                    const reader = new FileReader()
                    reader.onload = ev => setInfo(f => ({...f, logo_url: ev.target.result}))
                    reader.readAsDataURL(file)
                    e.target.value = ''
                  }}
                />
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  style={{
                    ...btnBase, padding: '9px 16px', fontSize: 12,
                    background: 'var(--bg-secondary)', border: '1px solid rgba(255,255,255,0.12)',
                    color: 'var(--text-secondary)', cursor: 'pointer', borderRadius: 6,
                    alignSelf: 'flex-start',
                  }}
                >
                  Anexar Imagem
                </button>
              </div>
            </Field>
            <button onClick={saveInfo} disabled={saving} style={{
              ...btnBase, padding: '13px 0', fontSize: 13, borderRadius: 8, marginTop: 8,
              background: saving ? 'rgba(255,255,255,0.06)' : 'linear-gradient(90deg, #1e3a8a, #3b82f6)',
              color: saving ? 'var(--text-muted)' : '#ffffff', cursor: saving ? 'not-allowed' : 'pointer',
            }}>
              {saving ? 'Salvando...' : 'Salvar'}
            </button>

            <button onClick={() => setShowDeleteConfirm(true)} disabled={deleting} style={{
              ...btnBase, padding: '13px 0', fontSize: 13, borderRadius: 8, marginTop: 24,
              background: 'transparent', border: '1px solid rgba(231,76,60,0.4)',
              color: deleting ? 'var(--text-muted)' : '#ef5350', cursor: deleting ? 'not-allowed' : 'pointer',
            }}>
              Excluir Clube
            </button>
          </div>
        )}

        {showDeleteConfirm && (
          <div style={{
            position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.6)',
            display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 100,
          }}>
            <div style={{
              background: 'var(--bg-card)', border: '1px solid rgba(231,76,60,0.3)',
              borderRadius: 10, padding: 24, maxWidth: 360, width: '90%',
            }}>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 14, fontWeight: 800, color: 'var(--text-primary)', marginBottom: 10 }}>
                Excluir {team?.name}?
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 20, lineHeight: 1.5 }}>
                Essa ação apaga o time, seu elenco e seu estádio diretamente do banco de dados. Não pode ser desfeita. Deseja continuar?
              </div>
              <div style={{ display: 'flex', gap: 10 }}>
                <button onClick={() => setShowDeleteConfirm(false)} style={{
                  ...btnBase, flex: 1, padding: '10px 0', fontSize: 12, borderRadius: 6,
                  background: 'var(--bg-secondary)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--text-primary)',
                }}>
                  Cancelar
                </button>
                <button onClick={handleDeleteTeam} disabled={deleting} style={{
                  ...btnBase, flex: 1, padding: '10px 0', fontSize: 12, borderRadius: 6,
                  background: '#ef5350', border: 'none', color: '#fff',
                  cursor: deleting ? 'not-allowed' : 'pointer', opacity: deleting ? 0.6 : 1,
                }}>
                  {deleting ? 'Excluindo...' : 'Sim, excluir'}
                </button>
              </div>
            </div>
          </div>
        )}

        {/* ── ELENCO TAB ── */}
        {tab === 'elenco' && (
          <div style={{ maxWidth: 680, margin: '0 auto' }}>

            <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 14 }}>
              <button onClick={handleRefreshSquad} disabled={refreshingSquad} style={{
                ...btnBase, padding: '8px 14px', fontSize: 11, borderRadius: 6,
                background: 'rgba(59,130,246,0.1)', border: '1px solid rgba(59,130,246,0.3)',
                color: '#3b82f6', cursor: refreshingSquad ? 'not-allowed' : 'pointer',
              }}>
                {refreshingSquad ? 'Atualizando...' : 'Atualizar elenco da base'}
              </button>
            </div>

            {/* Starters */}
            <div style={{ marginBottom: 24 }}>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 10, borderBottom: '1px solid rgba(255,255,255,0.07)', paddingBottom: 8 }}>
                Titulares ({starters.length}/11)
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                {starters.map(p => <PlayerCard key={p._id} player={p} isStarter={true} />)}
                {starters.length === 0 && <div style={{ color: 'var(--text-muted)', fontSize: 12 }}>Nenhum titular.</div>}
              </div>
            </div>

            {/* Bench */}
            <div style={{ marginBottom: 24 }}>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 11, fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 10, borderBottom: '1px solid rgba(255,255,255,0.07)', paddingBottom: 8 }}>
                Reservas ({bench.length})
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                {bench.map(p => <PlayerCard key={p._id} player={p} isStarter={false} />)}
                {bench.length === 0 && <div style={{ color: 'var(--text-muted)', fontSize: 12 }}>Nenhum reserva.</div>}
              </div>
            </div>

            {/* Add player toggle */}
            <button onClick={() => setShowAdd(v => !v)} style={{
              ...btnBase, padding: '11px 20px', fontSize: 12, borderRadius: 8,
              background: showAdd ? 'rgba(255,255,255,0.06)' : 'rgba(59,130,246,0.08)',
              border: showAdd ? '1px solid rgba(255,255,255,0.1)' : '1px solid rgba(59,130,246,0.25)',
              color: showAdd ? 'var(--text-muted)' : '#3b82f6',
            }}>
              {showAdd ? '× Cancelar' : '+ Adicionar Jogador'}
            </button>

            {/* Add player form */}
            {showAdd && (
              <div style={{ background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)', borderRadius: 10, padding: 18, marginTop: 12, display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div style={{ fontFamily: 'var(--font-display)', fontSize: 12, fontWeight: 700, color: 'var(--text-primary)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 4 }}>
                  Novo Jogador · OVR: <span style={{ color: ovrColor(addOverall) }}>{addOverall}</span>
                </div>
                <div style={{ display: 'flex', gap: 10 }}>
                  <div style={{ flex: 2 }}>
                    <Field label="Nome"><input value={addForm.name} onChange={e => setAddForm(f => ({...f, name: e.target.value}))} style={inputStyle} /></Field>
                  </div>
                  <div style={{ width: 70 }}>
                    <Field label="Idade"><input type="number" value={addForm.age} min={16} max={45} onChange={e => setAddForm(f => ({...f, age: Number(e.target.value)}))} style={inputStyle} /></Field>
                  </div>
                </div>
                <Field label="Nacionalidade">
                  <NatSelect value={addForm.nationality_code} onChange={(name, code) => setAddForm(f => ({...f, nationality: name, nationality_code: code}))} />
                </Field>
                <Field label="SalÃ¡rio mensal">
                  <input
                    type="number"
                    min={0}
                    step={1000}
                    value={addForm.salary ?? 0}
                    onChange={e => setAddForm(f => ({...f, salary: Number(e.target.value)}))}
                    style={inputStyle}
                  />
                </Field>
                <div style={{ display: 'flex', gap: 10, alignItems: 'flex-end' }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 5 }}>Posição</div>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <select value={addForm.position} onChange={e => handleAddPosition(e.target.value)} style={{ ...selectStyle, flex: 1 }}>
                        {POSITIONS.map(p => <option key={p} value={p}>{p}</option>)}
                      </select>
                      <button
                        onClick={() => autoFillTemplate(addForm.position, setAddForm)}
                        disabled={templateLoading}
                        style={{
                          ...btnBase, padding: '9px 10px', fontSize: 10, borderRadius: 6, whiteSpace: 'nowrap',
                          background: templateLoading ? 'rgba(255,255,255,0.04)' : 'rgba(59,130,246,0.08)',
                          border: '1px solid rgba(59,130,246,0.25)',
                          color: templateLoading ? 'var(--text-muted)' : '#3b82f6',
                          cursor: templateLoading ? 'not-allowed' : 'pointer',
                        }}
                      >{templateLoading ? '...' : 'Preset Série B'}</button>
                    </div>
                  </div>
                  <div style={{ flex: 2 }}>
                    <Field label="Função">
                      <select value={addForm.tactical_role} onChange={e => setAddForm(f => ({...f, tactical_role: e.target.value}))} style={selectStyle}>
                        {(POSITION_ROLES[addForm.position] ?? []).map(r => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
                      </select>
                    </Field>
                  </div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0 16px', marginTop: 4 }}>
                  {BASE_ATTRS.map(k => (
                    <Slider key={k} label={ATTR_LBL[k]} value={addForm.attributes[k] ?? 50} min={1} max={99}
                      onChange={v => setAddForm(f => ({...f, attributes: {...f.attributes, [k]: v}}))} />
                  ))}
                  {addForm.position === 'GK' && GK_EXTRA.map(k => (
                    <Slider key={k} label={ATTR_LBL[k]} value={addForm.attributes[k] ?? 50} min={1} max={99}
                      onChange={v => setAddForm(f => ({...f, attributes: {...f.attributes, [k]: v}}))} />
                  ))}
                </div>
                <button onClick={submitAddPlayer} disabled={saving} style={{
                  ...btnBase, padding: '11px 0', fontSize: 12, borderRadius: 7, marginTop: 6,
                  background: saving ? 'rgba(255,255,255,0.06)' : 'linear-gradient(90deg, #1e3a8a, #3b82f6)',
                  color: saving ? 'var(--text-muted)' : '#ffffff', cursor: saving ? 'not-allowed' : 'pointer',
                }}>
                  {saving ? 'Adicionando...' : 'Adicionar ao Banco'}
                </button>
              </div>
            )}
          </div>
        )}

        {/* ── TREINADOR TAB ── */}
        {tab === 'coach' && (
          <div style={{ maxWidth: 520, margin: '0 auto' }}>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: 14, fontWeight: 800, color: 'var(--text-primary)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 18 }}>
              Treinador
            </div>
            <Field label="Nome">
              <input value={coachForm.name} onChange={e => setCoach(f => ({...f, name: e.target.value}))} style={inputStyle} />
            </Field>
            <Field label="Nacionalidade">
              <NatSelect value={coachForm.nationality_code}
                onChange={(name, code) => setCoach(f => ({...f, nationality: name, nationality_code: code}))} />
            </Field>
            <Field label="Estilo de Jogo">
              <select value={coachForm.play_style} onChange={e => setCoach(f => ({...f, play_style: e.target.value}))} style={selectStyle}>
                {PLAY_STYLES.map(s => <option key={s} value={s}>{PLAY_STYLE_LBL[s]}</option>)}
              </select>
            </Field>
            <Field label="Formação Preferida">
              <select value={coachForm.preferred_formation} onChange={e => setCoach(f => ({...f, preferred_formation: e.target.value}))} style={selectStyle}>
                {FORMATIONS.map(f => <option key={f} value={f}>{f}</option>)}
              </select>
            </Field>
            <Field label="Foco Ofensivo">
              <select value={coachForm.attacking_focus} onChange={e => setCoach(f => ({...f, attacking_focus: e.target.value}))} style={selectStyle}>
                {ATTACKING_FOCUS.map(f => <option key={f} value={f}>{ATTACKING_FOCUS_LBL[f]}</option>)}
              </select>
            </Field>
            <Field label="Marcação">
              <select value={coachForm.marking_style} onChange={e => setCoach(f => ({...f, marking_style: e.target.value}))} style={selectStyle}>
                <option value="normal">Normal</option>
                <option value="aggressive">Aggressive</option>
                <option value="hard">Hard</option>
              </select>
            </Field>
            <Field label="Gestão">
              <select value={coachForm.game_management} onChange={e => setCoach(f => ({...f, game_management: e.target.value}))} style={selectStyle}>
                <option value="conservative">Conservative</option>
                <option value="balanced">Balanced</option>
                <option value="aggressive">Aggressive</option>
              </select>
            </Field>
            <div style={{ height: 1, background: 'rgba(255,255,255,0.07)', margin: '10px 0 14px' }} />
            <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 10 }}>Atributos</div>
            <Slider label="Pressão"         value={coachForm.pressing}       onChange={v => setCoach(f => ({...f, pressing: v}))} />
            <Slider label="Linha de Ataque" value={coachForm.attacking_line} onChange={v => setCoach(f => ({...f, attacking_line: v}))} />
            <Slider label="Tempo"           value={coachForm.tempo}          onChange={v => setCoach(f => ({...f, tempo: v}))} />
            <Slider label="Largura"         value={coachForm.width}          onChange={v => setCoach(f => ({...f, width: v}))} />
            <Slider label="Bolas Paradas"   value={coachForm.set_pieces}     onChange={v => setCoach(f => ({...f, set_pieces: v}))} />
            <Slider label="Man Management" value={coachForm.man_management} onChange={v => setCoach(f => ({...f, man_management: v}))} />
            <button onClick={saveCoach} disabled={saving} style={{
              ...btnBase, padding: '13px 0', fontSize: 13, borderRadius: 8, marginTop: 14, width: '100%',
              background: saving ? 'rgba(255,255,255,0.06)' : 'linear-gradient(90deg, #1e3a8a, #3b82f6)',
              color: saving ? 'var(--text-muted)' : '#ffffff', cursor: saving ? 'not-allowed' : 'pointer',
            }}>
              {saving ? 'Salvando...' : 'Salvar Treinador'}
            </button>
          </div>
        )}
      </div>

      {/* ── PLAYER EDIT MODAL ── */}
      {editingPlayer && editForm && (
        <>
          <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.82)', zIndex: 998 }}
            onClick={() => setEditingPlayer(null)} />
          <div style={{
            position: 'fixed', top: '50%', left: '50%', transform: 'translate(-50%,-50%)',
            zIndex: 999, background: '#0f151e',
            border: '1px solid rgba(59,130,246,0.2)', borderRadius: 12,
            width: 'min(960px, 96vw)', maxHeight: '92vh',
            display: 'flex', flexDirection: 'column',
            boxShadow: '0 24px 72px rgba(0,0,0,0.85)',
          }}>

            {/* Header */}
            <div style={{
              display: 'flex', justifyContent: 'space-between', alignItems: 'center',
              padding: '16px 24px 14px', borderBottom: '1px solid rgba(255,255,255,0.07)', flexShrink: 0,
            }}>
              <div>
                <div style={{ fontFamily: 'var(--font-display)', fontSize: 15, fontWeight: 800, color: 'var(--text-primary)' }}>
                  Editar Jogador
                </div>
                <div style={{ fontSize: 10, color: 'var(--text-muted)', marginTop: 2 }}>
                  OVR: <span style={{ color: ovrColor(editOverall), fontWeight: 700, fontSize: 13 }}>{editOverall}</span>
                </div>
              </div>
              <button onClick={() => setEditingPlayer(null)} style={{
                ...btnBase, fontSize: 20, color: 'var(--text-muted)', background: 'transparent', lineHeight: 1, padding: '0 4px',
              }}>×</button>
            </div>

            {/* Body: left meta + right attributes */}
            <div style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>

              {/* Left column — identity & contract fields */}
              <div style={{ width: 390, flexShrink: 0, padding: '18px 20px', overflowY: 'auto', borderRight: '1px solid rgba(255,255,255,0.07)', display: 'flex', flexDirection: 'column', gap: 0 }}>

                <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) 92px', gap: 12 }}>
                  <div style={{ minWidth: 0 }}>
                    <Field label="Nome">
                      <input value={editForm.name} onChange={e => setEditForm(f => ({...f, name: e.target.value}))} style={editInputStyle} />
                    </Field>
                  </div>
                  <div style={{ minWidth: 0 }}>
                    <Field label="Idade">
                      <input type="number" value={editForm.age} min={16} max={45}
                        onChange={e => setEditForm(f => ({...f, age: Number(e.target.value)}))} style={editInputStyle} />
                    </Field>
                  </div>
                </div>

                <Field label="Nacionalidade">
                  <NatSelect value={editForm.nationality_code}
                    onChange={(name, code) => setEditForm(f => ({...f, nationality: name, nationality_code: code}))}
                    style={editSelectStyle} />
                </Field>

                {/* Posição + Auto-Preencher */}
                <div style={{ marginBottom: 10 }}>
                  <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 5 }}>Posição</div>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <select value={editForm.position} onChange={e => handleEditPosition(e.target.value)} style={{ ...editSelectStyle, flex: 1 }}>
                      {POSITIONS.map(p => <option key={p} value={p}>{p}</option>)}
                    </select>
                    <button
                      onClick={() => autoFillTemplate(editForm.position, setEditForm)}
                      disabled={templateLoading}
                      style={{
                        ...btnBase, padding: '0 12px', fontSize: 10, borderRadius: 6, whiteSpace: 'nowrap',
                        background: templateLoading ? 'rgba(255,255,255,0.04)' : 'rgba(59,130,246,0.08)',
                        border: '1px solid rgba(59,130,246,0.3)',
                        color: templateLoading ? 'var(--text-muted)' : '#3b82f6',
                        cursor: templateLoading ? 'not-allowed' : 'pointer',
                      }}
                    >{templateLoading ? '...' : 'Auto-Preencher'}</button>
                  </div>
                </div>

                <Field label="Função Tática">
                  <select value={editForm.tactical_role} onChange={e => setEditForm(f => ({...f, tactical_role: e.target.value}))} style={editSelectStyle}>
                    {(POSITION_ROLES[editForm.position] ?? []).map(r => <option key={r} value={r}>{ROLE_LABELS[r]}</option>)}
                  </select>
                </Field>

                <div style={editGridStyle}>
                  <div style={{ minWidth: 0 }}>
                    <Field label="Ameaça Aérea">
                      <select value={editForm.aerial_threat} onChange={e => setEditForm(f => ({...f, aerial_threat: e.target.value}))} style={editSelectStyle}>
                        <option value="low">Baixa</option>
                        <option value="normal">Normal</option>
                        <option value="high">Alta</option>
                        <option value="elite">Elite</option>
                      </select>
                    </Field>
                  </div>
                  <div style={{ minWidth: 0 }}>
                    <Field label="Moral (1–10)">
                      <input type="number" value={editForm.moral} min={1} max={10} step={0.1}
                        onChange={e => setEditForm(f => ({...f, moral: Number(e.target.value)}))} style={editInputStyle} />
                    </Field>
                  </div>
                </div>

                <div style={editGridStyle}>
                  <div style={{ minWidth: 0 }}>
                    <Field label="Salário (R$/mês)">
                      <input type="number" value={editForm.salary} min={0} step={1000}
                        onChange={e => setEditForm(f => ({...f, salary: Number(e.target.value)}))} style={editInputStyle} />
                    </Field>
                  </div>
                  <div style={{ minWidth: 0 }}>
                    <Field label="Fim de Contrato">
                      <input type="date" value={editForm.contract_end}
                        onChange={e => setEditForm(f => ({...f, contract_end: e.target.value}))} style={{ ...editInputStyle, fontFamily: 'Arial, sans-serif' }} />
                    </Field>
                  </div>
                </div>

                <Slider label="Prop. Lesão" value={editForm.injury_proneness} min={1} max={20}
                  onChange={v => setEditForm(f => ({...f, injury_proneness: v}))} />

                {/* Action buttons at bottom of left column */}
                <div style={{ display: 'flex', gap: 10, marginTop: 'auto', paddingTop: 20 }}>
                  <button onClick={() => setEditingPlayer(null)} style={{
                    ...btnBase, flex: 1, padding: '12px 0', fontSize: 12, borderRadius: 7,
                    background: 'var(--bg-card)', border: '1px solid rgba(255,255,255,0.08)',
                    color: 'var(--text-muted)',
                  }}>Cancelar</button>
                  <button onClick={saveEditPlayer} disabled={editSaving} style={{
                    ...btnBase, flex: 2, padding: '12px 0', fontSize: 12, borderRadius: 7,
                    background: editSaving ? 'rgba(255,255,255,0.06)' : 'linear-gradient(90deg, #1e3a8a, #3b82f6)',
                    color: editSaving ? 'var(--text-muted)' : '#ffffff',
                    cursor: editSaving ? 'not-allowed' : 'pointer',
                  }}>
                    {editSaving ? 'Salvando...' : 'Salvar Jogador'}
                  </button>
                </div>
              </div>

              {/* Right column — attributes */}
              <div style={{ flex: 1, padding: '18px 24px', overflowY: 'auto' }}>
                <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 14 }}>
                  Atributos
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '4px 28px' }}>
                  {BASE_ATTRS.map(k => (
                    <Slider key={k} label={ATTR_LBL[k]} value={editForm.attributes?.[k] ?? 50} min={1} max={99}
                      onChange={v => handleEditAttr(k, v)} />
                  ))}
                  {editForm.position === 'GK' && (
                    <>
                      <div style={{ gridColumn: '1 / -1', height: 1, background: 'rgba(255,255,255,0.07)', margin: '8px 0' }} />
                      <div style={{ gridColumn: '1 / -1', fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 4 }}>Específicos Goleiro</div>
                      {GK_EXTRA.map(k => (
                        <Slider key={k} label={ATTR_LBL[k]} value={editForm.attributes?.[k] ?? 50} min={1} max={99}
                          onChange={v => handleEditAttr(k, v)} />
                      ))}
                    </>
                  )}
                </div>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
