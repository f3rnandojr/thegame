import { useEffect, useMemo, useState } from 'react'
import { financeAPI, userTeamAPI } from '../services/api'
import { useMatchStore } from '../store'

const SPONSOR_SLOTS = [
  { key: 'kit_supplier', label: 'Fornecedor de Material' },
  { key: 'master', label: 'Patrocínio Master' },
  { key: 'sleeve', label: 'Manga' },
  { key: 'back', label: 'Costas' },
  { key: 'socks', label: 'Meião' },
]

const SECTION_LABELS = {
  arquibancada: 'Arquibancada',
  cadeira: 'Cadeira',
  camarote: 'Camarote',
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

function shortDate(value) {
  if (!value) return '-'
  return new Date(value).toLocaleDateString('pt-BR', { day: '2-digit', month: 'short', year: 'numeric' })
}

export default function FinancePage({ navigate, embedded = false, leagueId = null, currentRound = null, saveId = null }) {
  useMatchStore(s => s.currency) // re-renderiza quando a moeda de exibicao muda
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [finance, setFinance] = useState(null)
  const [stadium, setStadium] = useState(null)
  const [prices, setPrices] = useState({})

  useEffect(() => {
    async function load() {
      setLoading(true)
      setError('')
      try {
        const userTeam = await userTeamAPI.get(saveId)
        const teamId = userTeam.data?.team_id
        if (!teamId) {
          setError('Nenhum time do usuário selecionado.')
          return
        }

        const summaryContext = {
          league_id: leagueId || undefined,
          current_round: currentRound || undefined,
          world_id: saveId || 'legacy',
        }
        const [financeRes, stadiumRes] = await Promise.all([
          financeAPI.getSummary(teamId, summaryContext),
          financeAPI.getTeamStadium(teamId, { world_id: saveId || 'legacy' }).catch(() => ({ data: null })),
        ])
        setFinance(financeRes.data)
        setStadium(stadiumRes.data)
        if (stadiumRes.data?.sections) {
          setPrices(Object.fromEntries(
            Object.entries(stadiumRes.data.sections).map(([key, section]) => [key, section.current_price])
          ))
        }
      } catch (e) {
        console.error(e)
        setError('Não foi possível carregar as finanças.')
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [leagueId, currentRound, saveId])

  const sponsorshipByCategory = useMemo(() => {
    const map = {}
    finance?.sponsorships?.forEach(s => { map[s.category] = s })
    return map
  }, [finance])

  const totalCapacity = stadium?.capacity ?? Object.values(stadium?.sections ?? {})
    .reduce((sum, section) => sum + Number(section.capacity || 0), 0)
  const summary = finance?.summary ?? {}

  async function savePrices() {
    if (!stadium?._id) return
    setSaving(true)
    setMessage('')
    try {
      const res = await financeAPI.updateStadiumPrices(stadium._id, {
        arquibancada: Number(prices.arquibancada || 0),
        cadeira: Number(prices.cadeira || 0),
        camarote: Number(prices.camarote || 0),
      }, saveId)
      setStadium(res.data)
      setMessage('Preços do estádio atualizados.')
    } catch (e) {
      console.error(e)
      setMessage('Erro ao salvar preços.')
    } finally {
      setSaving(false)
    }
  }

  const btnBase = {
    cursor: 'pointer', fontFamily: 'var(--font-display)', fontWeight: 800,
    textTransform: 'uppercase', letterSpacing: '0.1em', border: 'none',
  }

  return (
    <div style={{ minHeight: '100vh', background: 'var(--bg-primary)', color: 'var(--text-primary)' }}>
      <div style={{
        height: 44, borderBottom: '1px solid rgba(255,255,255,0.07)',
        display: embedded ? 'none' : 'flex', alignItems: 'center', gap: 12, padding: '0 16px',
        background: 'var(--bg-secondary)',
      }}>
        <button onClick={() => navigate('menu')} style={{
          ...btnBase, fontSize: 11, padding: '5px 12px',
          border: '1px solid var(--border)', borderRadius: 4,
          color: 'var(--text-secondary)', background: 'var(--bg-card)',
        }}>
          ← Voltar
        </button>
        <span style={{ fontFamily: 'var(--font-display)', fontSize: 10, color: 'var(--text-muted)', letterSpacing: '0.12em', textTransform: 'uppercase' }}>
          FM Engine › Finanças
        </span>
      </div>

      <main style={{ maxWidth: 1180, margin: '0 auto', padding: '22px 24px 40px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', gap: 16, marginBottom: 20 }}>
          <div>
            <div style={{ fontFamily: 'var(--font-display)', fontSize: 28, fontWeight: 900, textTransform: 'uppercase' }}>
              {finance?.team_name || 'Finanças'}
            </div>
            <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 4 }}>
              Patrocínios ativos, receitas e operação de estádio
            </div>
          </div>
          {message && <div style={{ fontSize: 12, color: message.startsWith('Erro') ? '#ef9a9a' : 'var(--accent)' }}>{message}</div>}
        </div>

        {loading && <div style={{ color: 'var(--text-muted)' }}>Carregando...</div>}
        {error && <div style={{ color: '#ef9a9a' }}>{error}</div>}

        {!loading && !error && (
          <>
            <section style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 10, marginBottom: 18 }}>
              {[
                ['Saldo', summary.saldo ?? finance?.finances?.balance],
                ['Receita mensal', summary.receita_mensal ?? finance?.finances?.monthly_income],
                ['Despesa mensal', summary.despesa_mensal ?? finance?.finances?.monthly_expenses],
                ['Orçamento transf.', finance?.finances?.transfer_budget],
              ].map(([label, value]) => (
                <div key={label} style={{ background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 8, padding: 14 }}>
                  <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em' }}>{label}</div>
                  <div style={{ fontFamily: 'var(--font-display)', fontSize: 22, fontWeight: 900, marginTop: 8 }}>{money(value)}</div>
                </div>
              ))}
            </section>

            <section style={{ marginBottom: 24 }}>
              <div style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.12em', marginBottom: 10 }}>
                Patrocinadores atuais
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, minmax(0, 1fr))', gap: 10 }}>
                {SPONSOR_SLOTS.map(slot => {
                  const sponsor = sponsorshipByCategory[slot.key]
                  return (
                    <div key={slot.key} style={{
                      minHeight: 150, background: 'var(--bg-card)', border: '1px solid var(--border)',
                      borderRadius: 8, padding: 14, display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
                    }}>
                      <div>
                        <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em' }}>{slot.label}</div>
                        <div style={{ fontFamily: 'var(--font-display)', fontSize: 18, fontWeight: 900, marginTop: 12 }}>
                          {sponsor?.sponsor_name || 'Livre'}
                        </div>
                      </div>
                      {sponsor ? (
                        <div style={{ fontSize: 11, color: 'var(--text-secondary)', lineHeight: 1.8 }}>
                          <div>{money(sponsor.value_per_year)} / ano</div>
                          <div>{shortDate(sponsor.start_date)} até {shortDate(sponsor.end_date)}</div>
                          <div>{sponsor.payment_schedule === 'monthly' ? 'Mensal' : 'Anual'}</div>
                        </div>
                      ) : (
                        <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Sem contrato ativo</div>
                      )}
                    </div>
                  )
                })}
              </div>
            </section>

            <section>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
                <div>
                  <div style={{ fontFamily: 'var(--font-display)', fontSize: 13, fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.12em' }}>
                    Estádio
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--text-muted)', marginTop: 4 }}>
                    {stadium ? `${stadium.name}${stadium.nickname ? ` (${stadium.nickname})` : ''} · ${stadium.city}/${stadium.state}` : 'Nenhum estádio cadastrado'}
                  </div>
                </div>
                {stadium && (
                  <button onClick={savePrices} disabled={saving} style={{
                    ...btnBase, padding: '10px 18px', borderRadius: 6,
                    background: saving ? '#555' : 'var(--accent)', color: '#ffffff',
                  }}>
                    {saving ? 'Salvando...' : 'Salvar Preços'}
                  </button>
                )}
              </div>

              {stadium && (
                <div style={{ display: 'grid', gridTemplateColumns: '1.1fr 2fr', gap: 12 }}>
                  <div style={{ background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 8, padding: 16 }}>
                    <div style={{ fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.12em' }}>Capacidade total</div>
                    <div style={{ fontFamily: 'var(--font-display)', fontSize: 34, fontWeight: 900, marginTop: 8 }}>
                      {totalCapacity.toLocaleString('pt-BR')}
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 12 }}>
                      VIP: {stadium.has_vip ? 'sim' : 'não'} · Skybox: {stadium.has_skybox ? 'sim' : 'não'}
                    </div>
                  </div>

                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 10 }}>
                    {Object.entries(stadium.sections).map(([key, section]) => (
                      <div key={key} style={{ background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 8, padding: 14 }}>
                        <div style={{ fontFamily: 'var(--font-display)', fontSize: 14, fontWeight: 800, textTransform: 'uppercase' }}>
                          {SECTION_LABELS[key] || key}
                        </div>
                        <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 8 }}>
                          Capacidade: {Number(section.capacity || 0).toLocaleString('pt-BR')}
                        </div>
                        <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
                          Sugerido: {money(section.suggested_price)}
                        </div>
                        <label style={{ display: 'block', fontSize: 10, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.1em', marginTop: 14 }}>
                          Valor atual
                        </label>
                        <input
                          type="number"
                          min="0"
                          value={prices[key] ?? ''}
                          onChange={e => setPrices(prev => ({ ...prev, [key]: e.target.value }))}
                          style={{
                            width: '100%', boxSizing: 'border-box', marginTop: 6, padding: '10px 12px',
                            borderRadius: 6, border: '1px solid var(--border)',
                            background: 'var(--bg-primary)', color: 'var(--text-primary)',
                            fontFamily: 'var(--font-display)', fontWeight: 800,
                          }}
                        />
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </section>
          </>
        )}
      </main>
    </div>
  )
}
