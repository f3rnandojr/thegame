import { useEffect, useMemo, useState } from 'react'
import { labAPI } from '../services/api'

const TEAM_METRICS = [
  { key: 'win_percent', label: 'Vitórias %', format: pct },
  { key: 'draw_percent', label: 'Empates %', format: pct },
  { key: 'loss_percent', label: 'Derrotas %', format: pct },
  { key: 'avg_goals_for', label: 'Gols pró', format: decimal },
  { key: 'avg_goals_against', label: 'Gols contra', format: decimal },
  { key: 'avg_shots', label: 'Chutes', format: decimal },
  { key: 'avg_fouls', label: 'Faltas', format: decimal },
  { key: 'avg_cards', label: 'Cartões', format: decimal },
  { key: 'avg_substitutions', label: 'Substituições', format: decimal },
]

const PLAYER_COLUMNS = [
  { key: 'player_name', label: 'Jogador' },
  { key: 'team_name', label: 'Time' },
  { key: 'division', label: 'Série' },
  { key: 'matches', label: 'Jogos' },
  { key: 'minutes', label: 'Minutos' },
  { key: 'goals', label: 'Gols' },
  { key: 'assists', label: 'Assistências' },
  { key: 'average_rating', label: 'Nota média', format: decimal },
  { key: 'yellow_cards', label: 'Amarelos' },
  { key: 'red_cards', label: 'Vermelhos' },
  { key: 'cards', label: 'Cartões' },
]

const TEAM_SORT_OPTIONS = [
  { value: 'team_name', label: 'Nome do time' },
  { value: 'home.win_percent', label: 'Vitórias em casa' },
  { value: 'away.win_percent', label: 'Vitórias fora' },
  { value: 'home.avg_goals_for', label: 'Gols em casa' },
  { value: 'away.avg_goals_for', label: 'Gols fora' },
  { value: 'home.avg_fouls', label: 'Faltas em casa' },
  { value: 'away.avg_fouls', label: 'Faltas fora' },
]

function pct(value) {
  return `${Number(value || 0).toFixed(1)}%`
}

function decimal(value) {
  return Number(value || 0).toFixed(2)
}

function settingLabel(value) {
  return value ? String(value).replaceAll('_', ' ') : '—'
}

function percentOrDash(value) {
  return value == null ? '—' : `${Number(value).toFixed(1)}%`
}

function signed(value, format = decimal) {
  const number = Number(value || 0)
  const prefix = number > 0 ? '+' : ''
  return `${prefix}${format(number)}`
}

function sortRows(rows, sort) {
  return [...(rows || [])].sort((a, b) => {
    const left = a?.[sort.key]
    const right = b?.[sort.key]
    let result
    if (typeof left === 'number' || typeof right === 'number') {
      result = Number(left || 0) - Number(right || 0)
    } else {
      result = String(left ?? '').localeCompare(String(right ?? ''), 'pt-BR', { numeric: true })
    }
    return sort.direction === 'asc' ? result : -result
  })
}

function SortableTable({ columns, rows, emptyText, initialSort = 'team_name', rowKey }) {
  const [sort, setSort] = useState({ key: initialSort, direction: 'asc' })
  const sortedRows = useMemo(() => sortRows(rows, sort), [rows, sort])

  function toggleSort(key) {
    setSort(current => ({
      key,
      direction: current.key === key && current.direction === 'asc' ? 'desc' : 'asc',
    }))
  }

  return (
    <div className="lab-table-scroll">
      <table className="lab-table">
        <thead>
          <tr>
            {columns.map(column => (
              <th key={column.key}>
                <button className="lab-sort-button" onClick={() => toggleSort(column.key)}>
                  {column.label}
                  <span className="lab-sort-indicator">
                    {sort.key === column.key ? (sort.direction === 'asc' ? '↑' : '↓') : '↕'}
                  </span>
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sortedRows.length ? sortedRows.map((row, index) => (
            <tr key={rowKey ? rowKey(row) : `${row.team_id || row.player_id || 'row'}-${row.venue || ''}-${index}`}>
              {columns.map(column => (
                <td key={column.key} className={column.numeric ? 'lab-numeric' : ''}>
                  {column.render
                    ? column.render(row[column.key], row)
                    : column.format
                      ? column.format(row[column.key])
                      : (row[column.key] ?? '—')}
                </td>
              ))}
            </tr>
          )) : (
            <tr><td className="lab-empty" colSpan={columns.length}>{emptyText || 'Sem dados para exibir.'}</td></tr>
          )}
        </tbody>
      </table>
    </div>
  )
}

function flattenTeams(summary) {
  return (summary?.teams || []).flatMap(team => ['home', 'away'].map(venue => ({
    ...team[venue],
    key: `${team.team_id}-${venue}`,
    team_id: team.team_id,
    team_name: team.team_name,
    division: team.division,
    play_style_initial: team.play_style_initial ?? team.play_style,
    marking_style: team.marking_style,
    game_management: team.game_management,
    formation: team.formation,
    play_style_change_percent: team.play_style_change_percent,
    venue: venue === 'home' ? 'Casa' : 'Fora',
  })))
}

function TeamMandoCards({ rows }) {
  const [sortKey, setSortKey] = useState('team_name')
  const [sortDirection, setSortDirection] = useState('asc')
  const groupedTeams = useMemo(() => {
    const groups = new Map()
    for (const row of rows) {
      if (!groups.has(row.team_id)) {
        groups.set(row.team_id, { team_id: row.team_id, team_name: row.team_name, division: row.division, home: null, away: null, tactics: row })
      }
      const team = groups.get(row.team_id)
      team[row.venue === 'Casa' ? 'home' : 'away'] = row
      team.tactics = row.play_style_initial || row.marking_style || row.formation ? row : team.tactics
    }
    return [...groups.values()]
  }, [rows])
  const sortedTeams = useMemo(() => groupedTeams.sort((a, b) => {
    const [side, metric] = sortKey.includes('.') ? sortKey.split('.') : [null, sortKey]
    const left = side ? a[side]?.[metric] : a[metric]
    const right = side ? b[side]?.[metric] : b[metric]
    const result = sortKey === 'team_name'
      ? String(left || '').localeCompare(String(right || ''), 'pt-BR', { numeric: true })
      : Number(left || 0) - Number(right || 0)
    return sortDirection === 'asc' ? result : -result
  }), [groupedTeams, sortDirection, sortKey])

  function toggleDirection() {
    setSortDirection(current => current === 'asc' ? 'desc' : 'asc')
  }

  return (
    <div className="lab-team-list">
      <div className="lab-team-sort">
        <label className="lab-field">
          <span>Ordenar por</span>
          <select value={sortKey} onChange={event => setSortKey(event.target.value)}>
            {TEAM_SORT_OPTIONS.map(option => <option value={option.value} key={option.value}>{option.label}</option>)}
          </select>
        </label>
        <button className="lab-sort-direction" onClick={toggleDirection}>
          {sortDirection === 'asc' ? '↑ Crescente' : '↓ Decrescente'}
        </button>
      </div>
      {sortedTeams.length ? sortedTeams.map(team => (
        <article className="lab-team-card" key={team.team_id}>
          <header className="lab-team-card-header">
            <div className="lab-team-name-wrap">
              <span className="lab-team-series">SÉRIE {team.division || '—'}</span>
              <h3>{team.team_name}</h3>
            </div>
            <div className="lab-team-tactics">
              <span><small>Play style inicial</small><b>{settingLabel(team.tactics.play_style_initial ?? team.tactics.play_style)}</b></span>
              <span><small>Marcação</small><b>{settingLabel(team.tactics.marking_style)}</b></span>
              <span><small>Gestão</small><b>{settingLabel(team.tactics.game_management)}</b></span>
              <span><small>Formação</small><b>{settingLabel(team.tactics.formation)}</b></span>
              <span><small>Mudou de estilo</small><b>{percentOrDash(team.tactics.play_style_change_percent)}</b></span>
            </div>
          </header>
          <div className="lab-team-venues">
            {[
              { key: 'home', title: 'Casa' },
              { key: 'away', title: 'Fora' },
            ].map(venue => {
              const stats = team[venue.key]
              return (
                <section className="lab-team-venue" key={venue.key}>
                  <div className="lab-team-venue-title"><strong>{venue.title}</strong><span>{stats?.played || 0} jogos</span></div>
                  <div className="lab-team-record">
                    <span><b>{pct(stats?.win_percent)}</b><small>Vitórias</small></span>
                    <span><b>{pct(stats?.draw_percent)}</b><small>Empates</small></span>
                    <span><b>{pct(stats?.loss_percent)}</b><small>Derrotas</small></span>
                  </div>
                  <div className="lab-team-stat-grid">
                    {TEAM_METRICS.filter(metric => !['win_percent', 'draw_percent', 'loss_percent'].includes(metric.key)).map(metric => (
                      <div key={metric.key}><span>{metric.label}</span><b>{metric.format(stats?.[metric.key])}</b></div>
                    ))}
                  </div>
                </section>
              )
            })}
          </div>
        </article>
      )) : <p className="lab-muted">Nenhum time para este filtro.</p>}
    </div>
  )
}

function compareTeams(left, right) {
  const leftByKey = new Map(flattenTeams(left).map(row => [row.key, row]))
  const rightByKey = new Map(flattenTeams(right).map(row => [row.key, row]))
  const allKeys = new Set([...leftByKey.keys(), ...rightByKey.keys()])
  return [...allKeys].map(key => {
    const a = leftByKey.get(key) || {}
    const b = rightByKey.get(key) || {}
    return {
      key,
      team_name: b.team_name || a.team_name || '—',
      division: b.division || a.division || '—',
      venue: b.venue || a.venue || '—',
      win_percent: Number(b.win_percent || 0) - Number(a.win_percent || 0),
      draw_percent: Number(b.draw_percent || 0) - Number(a.draw_percent || 0),
      loss_percent: Number(b.loss_percent || 0) - Number(a.loss_percent || 0),
      play_style_change_percent: Number(b.play_style_change_percent || 0) - Number(a.play_style_change_percent || 0),
      avg_goals_for: Number(b.avg_goals_for || 0) - Number(a.avg_goals_for || 0),
      avg_shots: Number(b.avg_shots || 0) - Number(a.avg_shots || 0),
      avg_fouls: Number(b.avg_fouls || 0) - Number(a.avg_fouls || 0),
      avg_cards: Number(b.avg_cards || 0) - Number(a.avg_cards || 0),
      avg_substitutions: Number(b.avg_substitutions || 0) - Number(a.avg_substitutions || 0),
    }
  })
}

function comparePlayers(left, right) {
  const leftById = new Map((left?.players || []).map(player => [player.player_id, player]))
  const rightById = new Map((right?.players || []).map(player => [player.player_id, player]))
  const ids = new Set([...leftById.keys(), ...rightById.keys()])
  return [...ids].map(id => {
    const a = leftById.get(id) || {}
    const b = rightById.get(id) || {}
    return {
      player_id: id,
      player_name: b.player_name || a.player_name || '—',
      team_name: b.team_name || a.team_name || '—',
      division: b.division || a.division || '—',
      matches: Number(b.matches || 0) - Number(a.matches || 0),
      minutes: Number(b.minutes || 0) - Number(a.minutes || 0),
      goals: Number(b.goals || 0) - Number(a.goals || 0),
      assists: Number(b.assists || 0) - Number(a.assists || 0),
      average_rating: Number(b.average_rating || 0) - Number(a.average_rating || 0),
      yellow_cards: Number(b.yellow_cards || 0) - Number(a.yellow_cards || 0),
      red_cards: Number(b.red_cards || 0) - Number(a.red_cards || 0),
      cards: Number(b.cards || 0) - Number(a.cards || 0),
    }
  })
}

function deltaColumns(columns) {
  return columns.map(column => ({
    ...column,
    label: `${column.label} Δ`,
    format: value => signed(value, column.format || decimal),
  }))
}

function EuropeSeasonView({ europe }) {
  const [country, setCountry] = useState('')

  if (europe.error) {
    return (
      <div className="lab-career-list">
        <h3 className="lab-subheading">Europa (5 ligas + Champions League)</h3>
        <p>Não foi possível simular a Europa nesta temporada: {europe.error}</p>
      </div>
    )
  }

  const countries = Object.keys(europe.leagues || {})
  const activeCountry = country || countries[0] || ''
  const league = europe.leagues?.[activeCountry]
  const cl = europe.champions_league

  return (
    <div className="lab-career-list">
      <h3 className="lab-subheading">Europa (5 ligas + Champions League)</h3>

      <div className="lab-career-list">
        {countries.map(c => (
          <div className="lab-career-row" key={c}>
            <b>{c}: {europe.leagues[c].league_name}</b>
            <span>Campeão: {europe.leagues[c].champion_team_name}</span>
          </div>
        ))}
        <div className="lab-career-row">
          <b>Champions League</b>
          <span>Campeão: {cl?.champion_team_name} · top {cl?.slots_per_league} de cada liga</span>
        </div>
      </div>

      <h3 className="lab-subheading">Transferências (mercado real do save)</h3>
      <div className="lab-career-list">
        {(europe.transfers || []).length ? europe.transfers.map((move, index) => (
          <p key={`${move.player_id}-${index}`}>
            {move.player_name} · {move.from_team_name} → {move.to_team_name} · {move.type} · {Number(move.value || 0).toLocaleString('pt-BR')}
          </p>
        )) : <p>Nenhuma transferência fechada nesta janela.</p>}
      </div>

      <h3 className="lab-subheading">Grupos da Champions League</h3>
      <div className="lab-career-movements">
        {Object.entries(cl?.groups || {}).map(([groupName, group]) => (
          <div key={groupName}>
            <h3 className="lab-subheading">{groupName}</h3>
            {group.standings.map(row => (
              <p key={row.team_id}>
                {row.position}º {row.team_name} ({row.country}) · {row.points} pts · {row.wins}V {row.draws}E {row.losses}D · SG {row.goal_difference}
              </p>
            ))}
          </div>
        ))}
      </div>

      <h3 className="lab-subheading">Artilheiros da Champions League</h3>
      <div className="lab-career-list">
        {(cl?.top_scorers || []).slice(0, 10).map(row => (
          <div className="lab-career-row" key={row.player_id}>
            <b>{row.player_name}</b><span>{row.team_name} · {row.goals} gols</span>
          </div>
        ))}
        {!cl?.top_scorers?.length && <p>Nenhum gol registrado.</p>}
      </div>

      <div className="lab-career-filters">
        <label className="lab-field">
          <span>Calendário por país</span>
          <select value={activeCountry} onChange={event => setCountry(event.target.value)}>
            {countries.map(c => <option value={c} key={c}>{c}</option>)}
          </select>
        </label>
      </div>
      {league && (
        <div className="lab-career-list">
          <h3 className="lab-subheading">{league.league_name} · artilheiros</h3>
          {(league.top_scorers || []).slice(0, 5).map(row => (
            <div className="lab-career-row" key={row.player_id}>
              <b>{row.player_name}</b><span>{row.team_name} · {row.goals} gols</span>
            </div>
          ))}
          <h3 className="lab-subheading">{league.league_name} · calendário</h3>
          <div className="lab-career-calendar" style={{ maxHeight: 260, overflowY: 'auto' }}>
            {league.calendar.map((match, index) => (
              <p key={index}>Rodada {match.round}: {match.home_team_name} {match.home_score} x {match.away_score} {match.away_team_name}</p>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function CareerReport({ summary }) {
  const years = summary?.years || []
  const [yearFilter, setYearFilter] = useState('all')
  const [clubFilter, setClubFilter] = useState('')
  const clubs = useMemo(() => {
    const unique = new Map()
    years.flatMap(item => item.clubs || []).forEach(club => unique.set(club.team_id, club.team_name))
    return [...unique.entries()].sort((a, b) => String(a[1]).localeCompare(String(b[1]), 'pt-BR'))
  }, [years])
  const visibleYears = yearFilter === 'all' ? years : years.filter(item => String(item.year) === yearFilter)
  const clubYears = years
    .filter(item => yearFilter === 'all' || String(item.year) === yearFilter)
    .map(item => ({ year: item.year, club: (item.clubs || []).find(club => club.team_id === clubFilter) }))
    .filter(item => item.club)

  return (
    <section className="lab-career-report">
      <section className="lab-panel">
        <div className="lab-section-heading compact">
          <div><div className="lab-eyebrow">CARREIRA IA</div><h2>Temporadas e clubes</h2></div>
        </div>
        <div className="lab-career-filters">
          <label className="lab-field">
            <span>Ano</span>
            <select value={yearFilter} onChange={event => setYearFilter(event.target.value)}>
              <option value="all">Todos os anos</option>
              {years.map(item => <option value={String(item.year)} key={item.year}>{item.year}</option>)}
            </select>
          </label>
          <label className="lab-field">
            <span>Clube</span>
            <select value={clubFilter} onChange={event => setClubFilter(event.target.value)}>
              <option value="">Abrir trajetória do clube</option>
              {clubs.map(([id, name]) => <option value={id} key={id}>{name}</option>)}
            </select>
          </label>
        </div>
      </section>

      {visibleYears.map(item => (
        <section className="lab-panel lab-career-year" key={item.year}>
          <div className="lab-section-heading compact"><div><div className="lab-eyebrow">RESUMO DO ANO</div><h2>{item.year}</h2></div></div>
          <h3 className="lab-subheading">Campeões e treinadores</h3>
          <div className="lab-career-list">
            {(item.champions || []).map(champion => (
              <div className="lab-career-row" key={champion.series}>
                <b>Série {champion.series}: {champion.team_name}</b>
                <span>Treinador: {champion.coach_name || 'Sem treinador'}</span>
              </div>
            ))}
          </div>
          <div className="lab-career-movements">
            <div><h3 className="lab-subheading">Acessos</h3>{item.promoted?.length ? item.promoted.map(club => <p key={club.team_id}>{club.team_name} · B → A</p>) : <p>Sem registros.</p>}</div>
            <div><h3 className="lab-subheading">Quedas</h3>{item.relegated?.length ? item.relegated.map(club => <p key={club.team_id}>{club.team_name} · A → B</p>) : <p>Sem registros.</p>}</div>
          </div>
          <div className="lab-career-movements">
            {['renewed', 'released', 'refused'].map((kind) => {
              const labels = { renewed: 'Renovados', released: 'Liberados', refused: 'Recusas' }
              const rows = item.contract_decisions?.[kind] || []
              return <div key={kind}>
                <h3 className="lab-subheading">Contratos {labels[kind]}</h3>
                {rows.length ? rows.map((decision, index) => {
                  const club = item.clubs?.find(entry => entry.team_id === decision.team_id)
                  return <p key={`${decision.player_id}-${index}`}>{decision.player_name} · {club?.team_name || 'Clube'} · {decision.reason}</p>
                }) : <p>Nenhum.</p>}
              </div>
            })}
          </div>
          <div className="lab-career-movements">
            <div><h3 className="lab-subheading">Aposentadorias</h3>{item.retirements?.retired?.length ? item.retirements.retired.map(player => <p key={player.player_id}>{player.player_name} · {player.reason}</p>) : <p>Nenhuma.</p>}</div>
            <div><h3 className="lab-subheading">Busca pela Série B</h3>{item.retirements?.seeking_serie_b?.length ? item.retirements.seeking_serie_b.map(player => <p key={player.player_id}>{player.player_name} · {player.reason}</p>) : <p>Nenhum.</p>}</div>
          </div>
          <div className="lab-career-list">
            <h3 className="lab-subheading">Elencos após a virada</h3>
            {(item.squad_sizes || []).map(squad => <div className="lab-career-row" key={squad.team_id}>
              <b>{squad.team_name}</b><span>{squad.roster_size} jogadores · {squad.goalkeepers} goleiros</span>
            </div>)}
          </div>
          {item.europe && <EuropeSeasonView europe={item.europe} />}
          {clubFilter && <button className="lab-career-open" onClick={() => setYearFilter(String(item.year))}>Ver {clubs.find(([id]) => id === clubFilter)?.[1]} em {item.year}</button>}
        </section>
      ))}

      {clubFilter && (
        <section className="lab-panel">
          <div className="lab-section-heading compact">
            <div><div className="lab-eyebrow">TRAJETÓRIA DO CLUBE</div><h2>{clubs.find(([id]) => id === clubFilter)?.[1]}</h2></div>
          </div>
          {clubYears.map(({ year, club }) => (
            <article className="lab-career-club-year" key={year}>
              <h3>{year}: Série {club.series_start} → Série {club.series_end} · posição {club.position ?? '—'}</h3>
              <p>Treinador: {club.coach_name || 'Sem treinador'}</p>
              <p>Patrocinador: {club.sponsor || 'Sem escolha automática da IA'}</p>
              <p>Elenco na virada: {club.roster_size ?? '—'} jogadores · {club.goalkeepers ?? '—'} goleiros</p>
              <p>Base: {club.youth_promotions?.length ? club.youth_promotions.map(player => player.player_name).join(', ') : 'Sem promoção automática registrada'}</p>
              {[['Renovados', club.contract_renewed], ['Liberados', club.contract_released], ['Recusas', club.contract_refused]].map(([label, rows]) => <p key={label}>{label}: {rows?.length ? rows.map(row => `${row.player_name} (${row.reason})`).join('; ') : 'nenhum'}</p>)}
              <div className="lab-career-movements">
                <div><strong>Entradas</strong>{club.entries?.length ? club.entries.map((move, index) => <p key={`${move.player_id}-${index}`}>{move.player_name} · {move.from_team_name} → {move.to_team_name} · {Number(move.value || 0).toLocaleString('pt-BR')}</p>) : <p>Nenhuma</p>}</div>
                <div><strong>Saídas</strong>{club.exits?.length ? club.exits.map((move, index) => <p key={`${move.player_id}-${index}`}>{move.player_name} · {move.from_team_name} → {move.to_team_name} · {Number(move.value || 0).toLocaleString('pt-BR')}</p>) : <p>Nenhuma</p>}</div>
              </div>
              <div className="lab-career-coach-history">
                <strong>Trocas de treinador</strong>
                {club.coaches?.length ? club.coaches.map((change, index) => <p key={`${change.reason}-${index}`}>{change.previous_coach_name || 'Vaga'} → {change.new_coach_name || 'Vaga'} · {change.reason}</p>) : <p>Sem troca no ano.</p>}
              </div>
            </article>
          ))}
        </section>
      )}

      {!!summary?.capability_gaps?.length && (
        <section className="lab-panel">
          <h3 className="lab-subheading">Ações que a IA ainda não executa</h3>
          {summary.capability_gaps.map(gap => <p className="lab-muted" key={gap}>{gap}</p>)}
        </section>
      )}
    </section>
  )
}

export default function LabPage({ navigate }) {
  const [seasons, setSeasons] = useState('1')
  const [seed, setSeed] = useState('')
  const [label, setLabel] = useState('')
  const [runs, setRuns] = useState([])
  const [selectedRunId, setSelectedRunId] = useState('')
  const [selectedRun, setSelectedRun] = useState(null)
  const [compareLeftId, setCompareLeftId] = useState('')
  const [compareRightId, setCompareRightId] = useState('')
  const [comparison, setComparison] = useState({ left: null, right: null })
  const [teamDivisionFilter, setTeamDivisionFilter] = useState('all')
  const [playerDivisionFilter, setPlayerDivisionFilter] = useState('all')
  const [playerTeamFilter, setPlayerTeamFilter] = useState('all')
  const [starting, setStarting] = useState(false)
  const [europeStarting, setEuropeStarting] = useState(false)
  const [careerStarting, setCareerStarting] = useState(false)
  const [activeTab, setActiveTab] = useState('simulation')
  const [cancelling, setCancelling] = useState(false)
  const [loadingRuns, setLoadingRuns] = useState(true)
  const [error, setError] = useState('')

  async function refreshRuns() {
    const response = await labAPI.listRuns()
    setRuns(response.data || [])
    return response.data || []
  }

  useEffect(() => {
    let cancelled = false
    labAPI.listRuns()
      .then(response => {
        if (cancelled) return
        const nextRuns = response.data || []
        setRuns(nextRuns)
        if (nextRuns.length) setSelectedRunId(nextRuns[0].id)
      })
      .catch(() => { if (!cancelled) setError('Não foi possível carregar as execuções do laboratório.') })
      .finally(() => { if (!cancelled) setLoadingRuns(false) })
    return () => { cancelled = true }
  }, [])

  useEffect(() => {
    if (!selectedRunId) {
      setSelectedRun(null)
      return
    }
    let cancelled = false
    let timer
    const loadRun = async () => {
      try {
        const response = await labAPI.getRun(selectedRunId)
        if (cancelled) return
        const run = response.data
        setSelectedRun(run)
        if (run.status === 'queued' || run.status === 'running') {
          timer = setTimeout(loadRun, 1800)
        } else {
          refreshRuns().catch(() => {})
        }
      } catch {
        if (!cancelled) setError('Não foi possível atualizar o progresso da execução.')
      }
    }
    loadRun()
    return () => { cancelled = true; clearTimeout(timer) }
  }, [selectedRunId])

  useEffect(() => {
    if (!compareLeftId || !compareRightId || compareLeftId === compareRightId) {
      setComparison({ left: null, right: null })
      return
    }
    let cancelled = false
    Promise.all([labAPI.getRun(compareLeftId), labAPI.getRun(compareRightId)])
      .then(([left, right]) => {
        if (!cancelled) setComparison({ left: left.data, right: right.data })
      })
      .catch(() => { if (!cancelled) setComparison({ left: null, right: null }) })
    return () => { cancelled = true }
  }, [compareLeftId, compareRightId])

  async function handleStart() {
    if (starting) return
    const seasonsValue = Number(seasons)
    const seedValue = seed.trim() === '' ? null : Number(seed)
    if (!Number.isInteger(seasonsValue) || seasonsValue < 1 || seasonsValue > 1000) {
      setError('Informe de 1 a 1000 temporadas.')
      return
    }
    if (seedValue !== null && !Number.isSafeInteger(seedValue)) {
      setError('A seed precisa ser um número inteiro válido.')
      return
    }
    setStarting(true)
    setError('')
    try {
      const payload = { seasons: seasonsValue, label: label.trim() || null }
      if (seedValue !== null) payload.seed = seedValue
      const response = await labAPI.simulate(payload)
      const run = response.data
      setSelectedRunId(run.id)
      setRuns(current => [run, ...current.filter(item => item.id !== run.id)])
      setLabel('')
      await refreshRuns().catch(() => {})
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Não foi possível iniciar a simulação.')
    } finally {
      setStarting(false)
    }
  }

  async function handleStartEurope() {
    if (europeStarting) return
    const seasonsValue = Number(seasons)
    const seedValue = seed.trim() === '' ? null : Number(seed)
    if (!Number.isInteger(seasonsValue) || seasonsValue < 1 || seasonsValue > 1000) {
      setError('Informe de 1 a 1000 temporadas.')
      return
    }
    if (seedValue !== null && !Number.isSafeInteger(seedValue)) {
      setError('A seed precisa ser um número inteiro válido.')
      return
    }
    setEuropeStarting(true)
    setError('')
    try {
      const payload = { seasons: seasonsValue, label: label.trim() || null }
      if (seedValue !== null) payload.seed = seedValue
      const response = await labAPI.simulateEurope(payload)
      const run = response.data
      setSelectedRunId(run.id)
      setRuns(current => [run, ...current.filter(item => item.id !== run.id)])
      setLabel('')
      await refreshRuns().catch(() => {})
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Não foi possível iniciar a simulação da Europa.')
    } finally {
      setEuropeStarting(false)
    }
  }

  async function handleStartCareer() {
    if (careerStarting) return
    const seasonsValue = Number(seasons)
    const seedValue = seed.trim() === '' ? null : Number(seed)
    if (!Number.isInteger(seasonsValue) || seasonsValue < 1 || seasonsValue > 1000) {
      setError('Informe de 1 a 1000 temporadas.')
      return
    }
    if (seedValue !== null && !Number.isSafeInteger(seedValue)) {
      setError('A seed precisa ser um número inteiro válido.')
      return
    }
    setCareerStarting(true)
    setError('')
    try {
      const payload = { seasons: seasonsValue, label: label.trim() || null }
      if (seedValue !== null) payload.seed = seedValue
      const response = await labAPI.career(payload)
      const run = response.data
      setActiveTab('career')
      setSelectedRunId(run.id)
      setRuns(current => [run, ...current.filter(item => item.id !== run.id)])
      setLabel('')
      await refreshRuns().catch(() => {})
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Não foi possível iniciar a carreira.')
    } finally {
      setCareerStarting(false)
    }
  }

  async function handleCancel() {
    if (!selectedRunId || cancelling) return
    setCancelling(true)
    setError('')
    try {
      const response = await labAPI.cancelRun(selectedRunId)
      setSelectedRun(response.data)
      await refreshRuns()
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Não foi possível cancelar a execução.')
    } finally {
      setCancelling(false)
    }
  }

  const selectedSummary = selectedRun?.summary
  const selectedTeams = useMemo(() => flattenTeams(selectedSummary), [selectedSummary])
  const filteredTeams = useMemo(() => (
    teamDivisionFilter === 'all'
      ? selectedTeams
      : selectedTeams.filter(row => row.division === teamDivisionFilter)
  ), [selectedTeams, teamDivisionFilter])
  const playerTeamOptions = useMemo(() => {
    const players = selectedSummary?.players || []
    const inDivision = playerDivisionFilter === 'all'
      ? players
      : players.filter(player => player.division === playerDivisionFilter)
    return [...new Map(inDivision.map(player => [player.team_id, player.team_name])).entries()]
      .sort((a, b) => String(a[1]).localeCompare(String(b[1]), 'pt-BR'))
  }, [selectedSummary, playerDivisionFilter])
  const filteredPlayers = useMemo(() => (selectedSummary?.players || []).filter(player => (
    (playerDivisionFilter === 'all' || player.division === playerDivisionFilter)
    && (playerTeamFilter === 'all' || player.team_id === playerTeamFilter)
  )), [selectedSummary, playerDivisionFilter, playerTeamFilter])
  const compareTeamRows = useMemo(() => {
    if (!comparison.left?.summary || !comparison.right?.summary) return []
    return compareTeams(comparison.left.summary, comparison.right.summary)
  }, [comparison])
  const comparePlayerRows = useMemo(() => {
    if (!comparison.left?.summary || !comparison.right?.summary) return []
    return comparePlayers(comparison.left.summary, comparison.right.summary)
  }, [comparison])
  const finishedRuns = runs.filter(run => run.status === 'completed')
  const runningProgress = selectedRun?.progress
  const isRunning = selectedRun?.status === 'queued' || selectedRun?.status === 'running'

  useEffect(() => {
    if (playerTeamFilter !== 'all' && !playerTeamOptions.some(([teamId]) => teamId === playerTeamFilter)) {
      setPlayerTeamFilter('all')
    }
  }, [playerTeamFilter, playerTeamOptions])

  return (
    <main className="lab-shell">
      <header className="lab-header">
        <button className="lab-back" onClick={() => navigate('menu')}>← Menu</button>
        <div>
          <div className="lab-eyebrow">FM ENGINE / FERRAMENTAS</div>
          <h1>Laboratório de simulação</h1>
          <p>Compare temporadas completas da Série A e B com a mesma base de dados.</p>
        </div>
      </header>

      <nav className="lab-mode-tabs" aria-label="Modo do Laboratório">
        <button className={activeTab === 'simulation' ? 'active' : ''} onClick={() => setActiveTab('simulation')}>Simulação</button>
        <button className={activeTab === 'career' ? 'active' : ''} onClick={() => setActiveTab('career')}>Carreira</button>
      </nav>

      <section className="lab-panel lab-launch-panel">
        <div className="lab-section-heading">
          <div>
            <div className="lab-eyebrow">NOVA EXECUÇÃO</div>
            <h2>{activeTab === 'career' ? 'Iniciar carreira' : 'Simular campeonato'}</h2>
          </div>
          <span className="lab-tag">IA vs IA</span>
        </div>
        <div className="lab-form-grid">
          <label className="lab-field">
            <span>Temporadas</span>
            <input type="number" min="1" max="1000" value={seasons} onChange={event => setSeasons(event.target.value)} />
          </label>
          <label className="lab-field">
            <span>Seed <small>opcional</small></span>
            <input type="number" value={seed} placeholder="Aleatória" onChange={event => setSeed(event.target.value)} />
          </label>
          <label className="lab-field lab-label-field">
            <span>Nome da execução <small>opcional</small></span>
            <input value={label} maxLength={80} placeholder="Ex.: Teste pressão alta" onChange={event => setLabel(event.target.value)} />
          </label>
          {activeTab === 'career' ? (
            <button className="lab-primary-button" disabled={careerStarting} onClick={handleStartCareer}>
              {careerStarting ? 'Enfileirando…' : '▶ Iniciar carreira'}
            </button>
          ) : (
            <button className="lab-primary-button" disabled={starting} onClick={handleStart}>
              {starting ? 'Enfileirando…' : '▶ Simular campeonato'}
            </button>
          )}
          {activeTab !== 'career' && (
            <button className="lab-primary-button" disabled={europeStarting} onClick={handleStartEurope} style={{ marginLeft: 8 }}>
              {europeStarting ? 'Enfileirando…' : '▶ Simular Europa (5 ligas + Champions)'}
            </button>
          )}
        </div>
        {error && <div className="lab-error">{error}</div>}
      </section>

      <div className="lab-workspace">
        <aside className="lab-panel lab-runs-panel">
          <div className="lab-section-heading compact">
            <div><div className="lab-eyebrow">HISTÓRICO</div><h2>Execuções</h2></div>
            {loadingRuns && <span className="lab-spinner" aria-label="Carregando" />}
          </div>
          <div className="lab-runs-list">
            {!loadingRuns && runs.length === 0 && <p className="lab-muted">As simulações iniciadas aparecerão aqui.</p>}
            {runs.map(run => (
              <button
                className={`lab-run-card ${selectedRunId === run.id ? 'selected' : ''}`}
                key={run.id}
                onClick={() => setSelectedRunId(run.id)}
              >
                <span className={`lab-status-dot ${run.status}`} />
                <span className="lab-run-copy">
                  <strong>{run.label || `Simulação ${run.seed}`}</strong>
                  <small>{run.mode === 'career' ? 'Carreira' : 'Simulação'} · {run.seasons_completed}/{run.seasons_requested} temporadas · seed {run.seed}</small>
                </span>
                <span className="lab-run-status">{statusLabel(run.status)}</span>
              </button>
            ))}
          </div>
        </aside>

        <section className="lab-results-column">
          {selectedRun && (
            <section className="lab-panel lab-progress-panel">
              <div className="lab-section-heading compact">
                <div>
                  <div className="lab-eyebrow">{statusLabel(selectedRun.status)} · SEED {selectedRun.seed}</div>
                  <h2>{selectedRun.label || 'Simulação sem nome'}</h2>
                </div>
                <div className="lab-progress-actions">
                  {isRunning && (
                    <button className="lab-cancel-button" onClick={handleCancel} disabled={cancelling}>
                      {cancelling ? 'Cancelando…' : 'Cancelar'}
                    </button>
                  )}
                  <strong className="lab-progress-percent">{Number(runningProgress?.percent || 0).toFixed(1)}%</strong>
                </div>
              </div>
              <div className="lab-progress-track"><div style={{ width: `${Math.min(100, Number(runningProgress?.percent || 0))}%` }} /></div>
              <div className="lab-progress-meta">
                <span>{runningProgress?.completed_matches || 0} / {runningProgress?.total_matches || 0} partidas</span>
                <span>{isRunning ? `Temporada ${runningProgress?.current_season || 0} · Série ${runningProgress?.current_division || '—'} · Rodada ${runningProgress?.current_round || 0}` : `${selectedRun.seasons_completed} temporadas concluídas`}</span>
              </div>
              {selectedRun.status === 'failed' && <div className="lab-error">{selectedRun.error || 'A simulação falhou.'}</div>}
            </section>
          )}

          {activeTab === 'career' && selectedRun?.mode === 'career' && selectedSummary && <CareerReport summary={selectedSummary} />}
          {activeTab === 'career' && selectedRun && selectedRun.mode !== 'career' && (
            <section className="lab-panel lab-muted">Selecione uma execução do modo Carreira no histórico.</section>
          )}

          {activeTab === 'simulation' && selectedRun?.mode === 'europe' && selectedSummary && (
            <>
              <section className="lab-division-grid">
                {selectedSummary.leagues?.map(league => (
                  <article className="lab-panel lab-division-card" key={league.country}>
                    <div className="lab-eyebrow">{league.country.toUpperCase()}</div>
                    <h2>{league.league_name}</h2>
                    <div className="lab-champions">
                      <span className="lab-eyebrow">TÍTULOS</span>
                      {league.teams?.filter(team => team.titles > 0).map(team => (
                        <span className="lab-champion-chip" key={team.team_id}>{team.team_name} <b>{team.title_percent.toFixed(1)}%</b></span>
                      ))}
                    </div>
                  </article>
                ))}
                <article className="lab-panel lab-division-card">
                  <div className="lab-eyebrow">TOP {selectedSummary.champions_league?.slots_per_league} DE CADA LIGA</div>
                  <h2>Champions League</h2>
                  <div className="lab-champions">
                    <span className="lab-eyebrow">TÍTULOS</span>
                    {selectedSummary.champions_league?.champions?.map(team => (
                      <span className="lab-champion-chip" key={team.team_id}>{team.team_name} ({team.country}) <b>{team.title_percent.toFixed(1)}%</b></span>
                    ))}
                  </div>
                </article>
              </section>
            </>
          )}

          {activeTab === 'simulation' && selectedRun?.mode !== 'career' && selectedRun?.mode !== 'europe' && selectedSummary && (
            <>
              <section className="lab-division-grid">
                {selectedSummary.divisions?.map(division => (
                  <article className="lab-panel lab-division-card" key={division.division_number}>
                    <div className="lab-eyebrow">MÉDIAS POR PARTIDA</div>
                    <h2>Série {division.division}</h2>
                    <div className="lab-average-grid">
                      {Object.entries(division.average_per_match || {}).map(([key, value]) => (
                        <div key={key}><span>{metricLabel(key)}</span><strong>{decimal(value)}</strong></div>
                      ))}
                    </div>
                    <div className="lab-champions">
                      <span className="lab-eyebrow">TÍTULOS</span>
                      {division.title_percent_by_team?.filter(team => team.titles > 0).map(team => (
                        <span className="lab-champion-chip" key={team.team_id}>{team.team_name} <b>{team.percent.toFixed(1)}%</b></span>
                      ))}
                    </div>
                  </article>
                ))}
              </section>

              <section className="lab-panel">
                <div className="lab-section-heading compact">
                  <div><div className="lab-eyebrow">DESEMPENHO</div><h2>Times por mando</h2></div>
                  <span className="lab-row-count">{filteredTeams.length / 2} times</span>
                </div>
                <div className="lab-table-filters">
                  <label className="lab-field">
                    <span>Série</span>
                    <select value={teamDivisionFilter} onChange={event => setTeamDivisionFilter(event.target.value)}>
                      <option value="all">Todas</option>
                      <option value="A">Série A</option>
                      <option value="B">Série B</option>
                    </select>
                  </label>
                </div>
                <TeamMandoCards rows={filteredTeams} />
              </section>

              <section className="lab-panel">
                <div className="lab-section-heading compact">
                  <div><div className="lab-eyebrow">INDIVIDUAL</div><h2>Jogadores</h2></div>
                  <span className="lab-row-count">{filteredPlayers.length} jogadores</span>
                </div>
                <div className="lab-table-filters">
                  <label className="lab-field">
                    <span>Série</span>
                    <select value={playerDivisionFilter} onChange={event => setPlayerDivisionFilter(event.target.value)}>
                      <option value="all">Todas</option>
                      <option value="A">Série A</option>
                      <option value="B">Série B</option>
                    </select>
                  </label>
                  <label className="lab-field">
                    <span>Time</span>
                    <select value={playerTeamFilter} onChange={event => setPlayerTeamFilter(event.target.value)}>
                      <option value="all">Todos</option>
                      {playerTeamOptions.map(([teamId, teamName]) => (
                        <option value={teamId} key={teamId}>{teamName}</option>
                      ))}
                    </select>
                  </label>
                </div>
                <SortableTable columns={PLAYER_COLUMNS} rows={filteredPlayers} initialSort="goals" rowKey={row => row.player_id} />
              </section>
            </>
          )}

          {!selectedRun && !loadingRuns && (
            <section className="lab-panel lab-empty-state">
              <div className="lab-empty-icon">◌</div>
              <h2>Pronto para testar hipóteses?</h2>
              <p>Configure a execução e acompanhe resultados agregados sem alterar os dados da carreira.</p>
            </section>
          )}
        </section>
      </div>

      {activeTab === 'simulation' && <section className="lab-panel lab-comparison-panel">
        <div className="lab-section-heading">
          <div><div className="lab-eyebrow">ANÁLISE COMPARATIVA</div><h2>Diferença entre simulações</h2></div>
          <span className="lab-tag">B − A</span>
        </div>
        <div className="lab-compare-selects">
          <label className="lab-field">
            <span>Simulação A</span>
            <select value={compareLeftId} onChange={event => setCompareLeftId(event.target.value)}>
              <option value="">Escolher execução concluída</option>
              {finishedRuns.map(run => <option value={run.id} key={run.id}>{run.label || `Seed ${run.seed}`} · {run.seasons_requested} temp.</option>)}
            </select>
          </label>
          <span className="lab-compare-arrow">→</span>
          <label className="lab-field">
            <span>Simulação B</span>
            <select value={compareRightId} onChange={event => setCompareRightId(event.target.value)}>
              <option value="">Escolher execução concluída</option>
              {finishedRuns.map(run => <option value={run.id} key={run.id}>{run.label || `Seed ${run.seed}`} · {run.seasons_requested} temp.</option>)}
            </select>
          </label>
        </div>
        {compareLeftId && compareLeftId === compareRightId && <div className="lab-muted">Escolha duas execuções diferentes para comparar.</div>}
        {comparison.left?.summary && comparison.right?.summary && (
          <>
            <div className="lab-delta-caption">
              <span>{comparison.left.label || `Seed ${comparison.left.seed}`}</span>
              <b>→</b>
              <span>{comparison.right.label || `Seed ${comparison.right.seed}`}</span>
              <small>Os valores Δ representam B − A.</small>
            </div>
            <h3 className="lab-subheading">Diferenças por time e mando</h3>
            <SortableTable
              columns={[
                { key: 'team_name', label: 'Time' }, { key: 'division', label: 'Série' }, { key: 'venue', label: 'Mando' },
                ...deltaColumns(TEAM_METRICS.filter(metric => ['win_percent', 'draw_percent', 'loss_percent', 'avg_goals_for', 'avg_shots', 'avg_fouls', 'avg_cards', 'avg_substitutions'].includes(metric.key))),
              ]}
              rows={compareTeamRows}
              initialSort="win_percent"
              rowKey={row => row.key}
            />
            <h3 className="lab-subheading">Diferenças por jogador</h3>
            <SortableTable
              columns={[
                { key: 'player_name', label: 'Jogador' },
                { key: 'team_name', label: 'Time' },
                { key: 'division', label: 'Série' },
                ...deltaColumns(PLAYER_COLUMNS.filter(column => ['matches', 'minutes', 'goals', 'assists', 'average_rating', 'cards'].includes(column.key))),
              ]}
              rows={comparePlayerRows}
              initialSort="goals"
              rowKey={row => row.player_id}
            />
          </>
        )}
        {(!compareLeftId || !compareRightId) && <p className="lab-muted">Selecione duas simulações concluídas para ver as diferenças.</p>}
      </section>}
    </main>
  )
}

function statusLabel(status) {
  return ({ queued: 'Na fila', running: 'Em execução', completed: 'Concluída', failed: 'Falhou', cancelled: 'Cancelada' })[status] || status || '—'
}

function metricLabel(metric) {
  return ({
    goals: 'Gols', shots: 'Chutes', fouls: 'Faltas', yellow_cards: 'Amarelos',
    red_cards: 'Vermelhos', cards: 'Cartões', substitutions: 'Substituições',
  })[metric] || metric
}
