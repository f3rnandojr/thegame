# FM Engine — Backend

## Stack
- Python 3.11+
- FastAPI
- MongoDB (local)
- Beanie ODM + Motor (async)

## Setup

### 1. Criar ambiente virtual
```bash
cd backend
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # Linux/Mac
```

### 2. Instalar dependências
```bash
pip install -r requirements.txt
```

### 3. Garantir MongoDB rodando
```bash
# Windows — MongoDB deve estar instalado e rodando como serviço
# Verificar: abra o MongoDB Compass ou rode:
mongod --version
```

### 4. Popular o banco com os dois times
```bash
python seed.py
```
Isso cria: Real Madrid e Barcelona com 11 jogadores cada + treinadores.

### 5. Rodar o servidor
```bash
uvicorn main:app --reload --port 8000
```

Acesse: http://localhost:8000
Docs:   http://localhost:8000/docs

## Estrutura

```
backend/
  main.py              # Entry point FastAPI
  seed.py              # Popula o banco com dados iniciais
  .env                 # Configurações (MONGO_URI, MONGO_DB)
  requirements.txt
  db/
    connection.py      # Inicialização Beanie + Motor
  models/
    player.py          # Schema do jogador
    coach.py           # Schema do treinador
    team.py            # Schema do time
    match.py           # Schema da partida
  routes/
    teams.py           # GET /teams, GET /teams/:id/players
    coaches.py         # GET /coaches
    match.py           # POST /match/simulate
  engine/
    simulation.py      # Motor de simulação da partida
```

## Rotas principais

| Método | Rota | Descrição |
|--------|------|-----------|
| GET | /teams | Lista times |
| GET | /teams/:id | Detalhe do time |
| GET | /teams/:id/players | Jogadores do time |
| GET | /coaches | Lista treinadores |
| POST | /match/simulate | Simula uma partida |
| GET | /match/:id/events | Eventos de uma partida salva |
