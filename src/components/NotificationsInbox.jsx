import { useEffect, useMemo, useState } from 'react'
import { notificationsAPI, transferAPI } from '../services/api'
import { markSeen, countUnseen, getSeenIds } from '../utils/notificationSeen'
import { useMatchStore } from '../store'

const PROPOSAL_STATUS_LABEL = {
  pending: 'Pendente',
  awaiting_user_review: 'Aguardando voce',
  awaiting_user_decision: 'Aguardando voce',
  accepted: 'Aceita',
  refused: 'Recusada',
  expired: 'Expirada',
}

const OFFER_TYPE_LABEL = {
  buy: 'Compra',
  loan: 'Emprestimo',
  free_agent: 'Contrato',
}

const FX_EUR_BRL = 6

function money(value) {
  const { currency, financeCurrency } = useMatchStore.getState()
  const displayCurrency = currency || 'BRL'
  const amount = financeCurrency === 'EUR' && displayCurrency === 'BRL'
    ? Number(value || 0) * FX_EUR_BRL
    : Number(value || 0)
  return new Intl.NumberFormat(displayCurrency === 'EUR' ? 'de-DE' : 'pt-BR', {
    style: 'currency',
    currency: displayCurrency,
    maximumFractionDigits: 0,
  }).format(amount)
}

const STATUS_LABEL = {
  PENDING: 'Pendente',
  ACCEPTED: 'Aceita',
  REJECTED: 'Recusada',
  EXPIRED: 'Expirada',
  INFO: 'Informativo',
}

export default function NotificationsInbox({ teamId, currentRound = 1, worldId = 'legacy', onManageContract, onChange }) {
  useMatchStore(s => s.currency) // re-renderiza quando a moeda de exibicao muda
  const [tab, setTab] = useState('you')
  const [notifications, setNotifications] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [loading, setLoading] = useState(true)
  const [message, setMessage] = useState('')
  const [seenTick, setSeenTick] = useState(0)
  const [proposals, setProposals] = useState([])
  const [proposalsLoading, setProposalsLoading] = useState(false)
  const [proposalFilter, setProposalFilter] = useState('accepted')

  async function load() {
    if (!teamId) return
    setLoading(true)
    try {
      const res = await notificationsAPI.list({ team_id: teamId, current_round: currentRound || 1, world_id: worldId })
      setNotifications(res.data)
      setSelectedId(current => {
        const next = current || res.data[0]?.id || null
        if (next) markSeen(teamId, next)
        return next
      })
      setSeenTick(t => t + 1)
      onChange?.(countUnseen(teamId, res.data))
    } finally {
      setLoading(false)
    }
  }

  function selectNotification(id) {
    setSelectedId(id)
    markSeen(teamId, id)
    setSeenTick(t => t + 1)
    onChange?.(countUnseen(teamId, notifications))
  }

  const seenIds = useMemo(() => getSeenIds(teamId), [teamId, seenTick])

  useEffect(() => {
    load()
  }, [teamId, currentRound, worldId])

  async function loadProposals() {
    setProposalsLoading(true)
    try {
      const res = await transferAPI.listProposals(worldId, 50)
      setProposals(res.data || [])
    } finally {
      setProposalsLoading(false)
    }
  }

  useEffect(() => {
    if (tab === 'market') loadProposals()
  }, [tab, worldId])

  const sortedNotifications = useMemo(() => {
    const actionNeeded = n => n.type === 'transfer_offer' && n.status === 'PENDING'
    return [...notifications].sort((a, b) => {
      const aAction = actionNeeded(a) ? 1 : 0
      const bAction = actionNeeded(b) ? 1 : 0
      if (aAction !== bAction) return bAction - aAction
      return 0
    })
  }, [notifications])

  const filteredProposals = useMemo(() => {
    if (proposalFilter === 'all') return proposals
    return proposals.filter(p => p.status === proposalFilter)
  }, [proposals, proposalFilter])

  const proposalsByDay = useMemo(() => {
    const groups = new Map()
    for (const proposal of filteredProposals) {
      const day = proposal.created_at_day
      if (!groups.has(day)) groups.set(day, [])
      groups.get(day).push(proposal)
    }
    return [...groups.entries()].sort((a, b) => b[0] - a[0])
  }, [filteredProposals])

  const selected = useMemo(
    () => notifications.find(notification => notification.id === selectedId) ?? notifications[0],
    [notifications, selectedId],
  )
  const pendingCount = notifications.filter(notification => notification.status === 'PENDING').length
  const unseenCount = countUnseen(teamId, notifications)
  const isSponsorship = selected?.type === 'sponsorship_proposal'
  const isTransferOffer = selected?.type === 'transfer_offer'
  const isContractExpiry = selected?.type === 'contract_expiry'
  const isManagerNews = ['manager_news', 'manager_fired', 'manager_ultimatum', 'manager_warning', 'loss_streak_warning'].includes(selected?.type)

  async function respond(action) {
    if (!selected?.id) return
    setMessage('')
    try {
      const res = await notificationsAPI.respond(selected.id, action, worldId)
      setMessage(res.data?.message || 'Resposta registrada.')
      await load()
    } catch (error) {
      console.error(error)
      setMessage(error.response?.data?.detail || 'Nao foi possivel responder a proposta.')
    }
  }

  const btnBase = {
    cursor: 'pointer',
    fontFamily: 'var(--font-display)',
    fontWeight: 800,
    textTransform: 'uppercase',
    letterSpacing: '0.1em',
    borderRadius: 6,
    border: '1px solid rgba(255,255,255,0.1)',
  }

  if (!teamId) {
    return <div style={{ color: 'var(--text-muted)' }}>Selecione um save para ver notificacoes.</div>
  }

  return (
    <div style={{ maxWidth: 1180, margin: '0 auto', padding: 24 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'end', marginBottom: 16 }}>
        <div>
          <h2 style={{ fontFamily: 'var(--font-display)', fontSize: 20, textTransform: 'uppercase', margin: 0 }}>
            Noticias
          </h2>
          <div style={{ color: 'var(--text-muted)', fontSize: 12, marginTop: 5 }}>
            {tab === 'you' ? `${unseenCount} nao visualizada(s) · ${pendingCount} pendente(s)` : `${filteredProposals.length} movimentacao(oes)`}
          </div>
        </div>
        {message && (
          <div style={{ color: message.startsWith('Nao') ? '#ef9a9a' : '#00e676', fontSize: 12 }}>
            {message}
          </div>
        )}
      </div>

      <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
        {[
          ['you', 'Para voce'],
          ['market', 'Mercado'],
        ].map(([key, label]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            style={{
              cursor: 'pointer',
              fontFamily: 'var(--font-display)',
              fontWeight: 800,
              textTransform: 'uppercase',
              letterSpacing: '0.1em',
              fontSize: 12,
              padding: '10px 18px',
              borderRadius: 6,
              border: '1px solid rgba(255,255,255,0.1)',
              background: tab === key ? 'rgba(0,230,118,0.12)' : 'transparent',
              color: tab === key ? '#00e676' : 'var(--text-muted)',
            }}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'market' ? (
        proposalsLoading ? (
          <div style={{ color: 'var(--text-muted)' }}>Carregando mercado...</div>
        ) : (
          <div>
            <div style={{ display: 'flex', gap: 8, marginBottom: 14 }}>
              {[
                ['accepted', 'Aceitas'],
                ['all', 'Todas'],
              ].map(([key, label]) => (
                <button
                  key={key}
                  onClick={() => setProposalFilter(key)}
                  style={{
                    cursor: 'pointer',
                    fontFamily: 'var(--font-display)',
                    fontWeight: 700,
                    fontSize: 11,
                    textTransform: 'uppercase',
                    letterSpacing: '0.08em',
                    padding: '7px 12px',
                    borderRadius: 6,
                    border: '1px solid rgba(255,255,255,0.1)',
                    background: proposalFilter === key ? 'rgba(59,130,246,0.15)' : 'transparent',
                    color: proposalFilter === key ? '#3b82f6' : 'var(--text-muted)',
                  }}
                >
                  {label}
                </button>
              ))}
            </div>

            {proposalsByDay.length === 0 && (
              <div style={{ color: 'var(--text-muted)', padding: 18 }}>Nenhuma movimentacao de mercado ainda.</div>
            )}

            {proposalsByDay.map(([day, items]) => (
              <div key={day} style={{ marginBottom: 18 }}>
                <div style={{ fontFamily: 'var(--font-display)', fontSize: 11, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.1em', marginBottom: 8 }}>
                  Dia {day}
                </div>
                <div style={{ background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
                  {items.map(proposal => (
                    <div
                      key={proposal._id}
                      style={{
                        display: 'grid',
                        gridTemplateColumns: '1.4fr 1fr 1fr 1fr 0.8fr',
                        gap: 10,
                        padding: '12px 16px',
                        borderBottom: '1px solid rgba(255,255,255,0.06)',
                        alignItems: 'center',
                        fontSize: 12,
                      }}
                    >
                      <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800 }}>{proposal.player_name}</div>
                      <div style={{ color: 'var(--text-muted)' }}>{proposal.from_team_name}</div>
                      <div style={{ color: 'var(--text-muted)' }}>{proposal.to_team_name}</div>
                      <div>{proposal.offered_value ? money(proposal.offered_value) : '-'}</div>
                      <div style={{ color: proposal.status === 'accepted' ? '#00e676' : proposal.status === 'refused' ? '#ef9a9a' : 'var(--text-muted)' }}>
                        {PROPOSAL_STATUS_LABEL[proposal.status] || proposal.status}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )
      ) : loading ? (
        <div style={{ color: 'var(--text-muted)' }}>Carregando notificacoes...</div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(300px, 0.9fr) minmax(420px, 1.3fr)', gap: 14 }}>
          <section style={{ background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden' }}>
            {sortedNotifications.length === 0 && (
              <div style={{ padding: 18, color: 'var(--text-muted)' }}>Nenhuma notificacao.</div>
            )}
            {sortedNotifications.map(notification => {
              const active = selected?.id === notification.id
              const unseen = !seenIds.has(notification.id)
              const actionNeeded = notification.type === 'transfer_offer' && notification.status === 'PENDING'
              return (
                <button
                  key={notification.id}
                  onClick={() => selectNotification(notification.id)}
                  style={{
                    width: '100%',
                    display: 'block',
                    textAlign: 'left',
                    padding: '14px 16px',
                    background: active ? 'rgba(0,230,118,0.08)' : 'transparent',
                    border: 'none',
                    borderBottom: '1px solid rgba(255,255,255,0.06)',
                    color: 'var(--text-primary)',
                    cursor: 'pointer',
                    position: 'relative',
                  }}
                >
                  {unseen && (
                    <span style={{
                      position: 'absolute', top: 14, left: 5,
                      width: 7, height: 7, borderRadius: '50%', background: '#ef5350',
                    }} />
                  )}
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center', paddingLeft: unseen ? 10 : 0 }}>
                    <span style={{ color: notification.status === 'PENDING' ? '#00e676' : 'var(--text-muted)', fontFamily: 'var(--font-display)', fontSize: 11 }}>
                      [{
                        notification.type === 'transfer_response'
                          ? 'TRANSF.'
                          : notification.type === 'transfer_offer'
                            ? 'OFERTA'
                            : notification.payload?.slot_label || 'CLUBE'
                      }]
                    </span>
                    <span style={{ fontFamily: 'var(--font-display)', fontWeight: unseen ? 900 : 800, fontSize: 13 }}>
                      {notification.title}
                    </span>
                    {actionNeeded && (
                      <span style={{
                        fontFamily: 'var(--font-display)', fontSize: 9, fontWeight: 900,
                        textTransform: 'uppercase', letterSpacing: '0.08em',
                        color: '#001a0d', background: '#00e676', borderRadius: 4, padding: '3px 6px',
                      }}>
                        Acao necessaria
                      </span>
                    )}
                  </div>
                  <div style={{ marginTop: 6, color: 'var(--text-muted)', fontSize: 11, paddingLeft: unseen ? 10 : 0 }}>
                    {STATUS_LABEL[notification.status] || notification.status}
                  </div>
                </button>
              )
            })}
          </section>

          <section style={{ background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 8, minHeight: 320 }}>
            {!selected ? (
              <div style={{ padding: 18, color: 'var(--text-muted)' }}>Selecione uma notificacao.</div>
            ) : (
              <>
                <div style={{ padding: 18, borderBottom: '1px solid rgba(255,255,255,0.07)' }}>
                  <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em' }}>
                    {selected.type === 'transfer_response'
                      ? 'Mensagem de Transferencia'
                      : selected.type === 'transfer_offer'
                        ? 'Canal de Transferencias'
                        : isManagerNews
                          ? 'Noticias'
                          : 'Detalhes da Proposta'}
                  </div>
                  <div style={{ fontFamily: 'var(--font-display)', fontSize: 20, fontWeight: 900, marginTop: 8 }}>
                    {selected.title}
                  </div>
                </div>

                <div style={{ padding: 18, display: 'grid', gap: 12 }}>
                  <div style={{ color: 'var(--text-secondary)', lineHeight: 1.6 }}>{selected.content}</div>
                  {!isManagerNews && <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                    {(selected.type === 'transfer_offer'
                      ? [
                          ['Jogador', selected.payload?.player_name],
                          ['Tipo', selected.payload?.offer_type === 'loan' ? 'Emprestimo' : selected.payload?.offer_type === 'buy' ? 'Compra' : 'Contrato'],
                          ['Clube de origem', selected.payload?.from_team_name],
                          ['Destino', selected.payload?.to_team_name],
                          ['Valor oferecido', selected.payload?.offered_value ? money(selected.payload.offered_value) : '—'],
                          ['Salario', selected.payload?.offered_salary ? money(selected.payload.offered_salary) : '—'],
                          ['Prazo para responder', `${Math.max(0, Number(selected.payload?.resolves_at_day || 0) - Number(selected.payload?.created_at_day || 0))} dias`],
                        ]
                      : selected.type === 'transfer_response'
                        ? [
                            ['Jogador', selected.payload?.player_name],
                            ['Tipo', selected.payload?.offer_type === 'loan' ? 'Emprestimo' : selected.payload?.offer_type === 'buy' ? 'Compra' : 'Contrato'],
                            ['Clube de origem', selected.payload?.from_team_name],
                            ['Destino', selected.payload?.to_team_name],
                          ]
                        : isContractExpiry
                          ? [
                              ['Jogador', selected.payload?.player_name],
                              ['Moral', selected.payload?.moral != null ? Number(selected.payload.moral).toFixed(1) : '—'],
                              ['Vencimento', selected.payload?.contract_end ? selected.payload.contract_end.slice(0, 10) : '—'],
                            ]
                          : selected.type === 'season_sponsorship_summary'
                            ? [
                                ['Temporada', selected.payload?.season],
                                ['Patrocinador Principal', selected.payload?.main_sponsor ? `${selected.payload.main_sponsor} - ${money(selected.payload.main_value_per_year)}/ano` : '—'],
                                ['Outros Patrocinios', selected.payload?.general_sponsor ? `${selected.payload.general_sponsor} - ${money(selected.payload.general_value_per_year)}/ano` : '—'],
                              ]
                            : [
                                ['Empresa', selected.payload?.sponsor_name],
                                ['Espaco', selected.payload?.slot_label],
                                ['Valor ofertado', `${money(selected.payload?.monthly_value)} / mes`],
                                ['Validade', `${Math.max(0, Number(selected.expires_at_round || 0) - Number(currentRound || 1))} rodadas`],
                              ]).map(([label, value]) => (
                      <div key={label} style={{ background: 'rgba(0,0,0,0.18)', borderRadius: 6, padding: 12 }}>
                        <div style={{ color: 'var(--text-muted)', fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.1em' }}>{label}</div>
                        <div style={{ fontFamily: 'var(--font-display)', fontSize: 15, fontWeight: 800, marginTop: 6 }}>{value || '-'}</div>
                      </div>
                    ))}
                  </div>}
                </div>

                {selected.status === 'PENDING' && isSponsorship && (
                  <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, padding: 18, borderTop: '1px solid rgba(255,255,255,0.07)' }}>
                    <button onClick={() => respond('REJECT')} style={{ ...btnBase, padding: '11px 16px', background: 'transparent', color: '#ef9a9a', borderColor: 'rgba(239,154,154,0.35)' }}>
                      Recusar Proposta
                    </button>
                    <button onClick={() => respond('ACCEPT')} style={{ ...btnBase, padding: '11px 16px', background: '#00e676', color: '#001a0d', border: 'none' }}>
                      Aceitar Contrato
                    </button>
                  </div>
                )}

                {selected.status === 'PENDING'
                  && isTransferOffer
                  && selected.payload?.offer_type === 'loan'
                  && selected.payload?.viewer_side === 'seller'
                  && (
                  <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, padding: 18, borderTop: '1px solid rgba(255,255,255,0.07)' }}>
                    <button onClick={() => respond('REJECT')} style={{ ...btnBase, padding: '11px 16px', background: 'transparent', color: '#ef9a9a', borderColor: 'rgba(239,154,154,0.35)' }}>
                      Recusar Empréstimo
                    </button>
                    <button onClick={() => respond('ACCEPT')} style={{ ...btnBase, padding: '11px 16px', background: '#00e676', color: '#001a0d', border: 'none' }}>
                      Aceitar Empréstimo
                    </button>
                  </div>
                )}

                {isContractExpiry && selected.payload?.player_id && (
                  <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, padding: 18, borderTop: '1px solid rgba(255,255,255,0.07)' }}>
                    <button
                      onClick={() => onManageContract?.(selected.payload.player_id)}
                      style={{ ...btnBase, padding: '11px 16px', background: '#00e676', color: '#001a0d', border: 'none' }}
                    >
                      Gerenciar Contrato
                    </button>
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      )}
    </div>
  )
}
