# FM Engine — Frontend

## Stack
- React 18 + Vite
- Zustand (estado global)
- Axios (chamadas HTTP)

## Setup

```bash
cd frontend
npm install
npm run dev
```

Acesse: http://localhost:5173

## Estrutura

```
src/
  components/
    MatchField.jsx      # Campo 2D com canvas
    Scoreboard.jsx      # Placar e tempo
    EventBadge.jsx      # Popup do evento atual
    EventTimeline.jsx   # Lista de eventos importantes
    TeamSelector.jsx    # Seleção de times via API
  pages/
    MatchPage.jsx       # Página principal — orquestra tudo
  engine/
    matchEngine.js      # Tipos de evento, zonas, velocidades
  services/
    api.js              # Conexão com FastAPI backend
  store/
    index.js            # Estado global (Zustand)
  styles/
    global.css          # Variáveis CSS e reset
```

## Dependência

O frontend depende do backend rodando em `http://localhost:8000`.
Configure o backend antes de simular partidas.

## Variáveis de ambiente (opcional)

Crie `.env` na raiz do frontend:

```
VITE_API_URL=http://localhost:8000
```
