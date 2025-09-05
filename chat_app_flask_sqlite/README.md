\
# Chat em Grupo (Flask + Socket.IO + SQLite)

Projeto simples de chat em grupo com:
- **Python/Flask**
- **WebSockets (Flask-SocketIO)**
- **Autenticação (Flask-Login)**
- **SQLite (SQLAlchemy ORM)**

## Como rodar

```bash
# 1) Crie e ative o ambiente virtual (Windows PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1

# Ou no macOS/Linux:
python3 -m venv .venv
source .venv/bin/activate

# 2) Instale dependências
pip install -r requirements.txt

# 3) Rode a aplicação
python app.py
```

Acesse: http://127.0.0.1:5000

Crie um usuário, navegue até **Salas**, entre na sala **Geral** (já criada) ou crie novas. 
Abra mais abas/janelas para simular usuários diferentes (ou use outros navegadores) e converse em tempo real.
