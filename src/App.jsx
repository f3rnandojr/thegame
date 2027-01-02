import { useEffect, useState } from 'react'
import { saveAPI } from './services/api'
import { useMatchStore } from './store'
import './styles/global.css'
import MenuPage       from './pages/MenuPage'
import MatchPage      from './pages/MatchPage'
import TacticsPage    from './pages/TacticsPage'
import FinancePage    from './pages/FinancePage'
import SavePage       from './pages/SavePage'
import ManagePage     from './pages/ManagePage'
import CreateTeamPage from './pages/CreateTeamPage'
import EditTeamPage   from './pages/EditTeamPage'
import LabPage        from './pages/LabPage'
import NewGamePage    from './pages/NewGamePage'
import SettingsPage   from './pages/SettingsPage'
import TacticsConfigPage from './pages/TacticsConfigPage'

export default function App() {
  const [page, setPage]         = useState('menu')
  const [navParams, setNavParams] = useState({})

  function normalizeLeagueContext(params) {
    const rawLeagueId = params?.leagueId ?? params?.id ?? params?._id ?? params?.league_id
    const leagueId = typeof rawLeagueId === 'object'
      ? rawLeagueId?.$oid ?? rawLeagueId?.oid ?? rawLeagueId?.leagueId ?? rawLeagueId?.id ?? rawLeagueId?._id ?? rawLeagueId?.league_id
      : rawLeagueId

    if (leagueId && typeof leagueId !== 'object') {
      return { ...params, leagueId: String(leagueId) }
    }

    if (params?.saveId || params?.save_id || params?.saveID || params?.leagueId || params?.league_id) {
      return { ...params }
    }

    return null
  }

  function navigate(p, params = {}) {
    setPage(p)
    const leagueContext = normalizeLeagueContext(params)
    setNavParams(leagueContext ?? params)
  }

  const leagueContext = normalizeLeagueContext(navParams)

  useEffect(() => {
    let cancelled = false
    const { activeSaveId, clearActiveSave, setActiveSave } = useMatchStore.getState()
    if (!activeSaveId) return

    saveAPI.getById(activeSaveId)
      .then(res => {
        if (cancelled) return
        const save = res.data
        setActiveSave(save.save_id, save.league_id)
        setNavParams({ saveId: save.save_id, leagueId: save.league_id, roundNumber: save.current_round })
        setPage('save')
      })
      .catch(() => {
        if (cancelled) return
        clearActiveSave()
        setNavParams({})
        setPage('menu')
      })

    return () => { cancelled = true }
  }, [])

  if (page === 'tactics')     return <TacticsPage    navigate={navigate} leagueContext={leagueContext} />
  if (page === 'match')       return <MatchPage       navigate={navigate} leagueContext={leagueContext} />
  if (page === 'save')        return <SavePage        navigate={navigate} saveId={navParams.saveId} />
  if (page === 'finance')     return <FinancePage     navigate={navigate} />
  if (page === 'manage')      return <ManagePage      navigate={navigate} />
  if (page === 'create-team') return <CreateTeamPage  navigate={navigate} worldId={navParams.worldId} />
  if (page === 'edit-team')   return <EditTeamPage    navigate={navigate} teamId={navParams.teamId} worldId={navParams.worldId} />
  if (page === 'lab')         return <LabPage          navigate={navigate} />
  if (page === 'new-game')    return <NewGamePage      navigate={navigate} />
  if (page === 'settings')       return <SettingsPage       navigate={navigate} />
  if (page === 'tactics-config') return <TacticsConfigPage  navigate={navigate} />
  return <MenuPage navigate={navigate} />
}
