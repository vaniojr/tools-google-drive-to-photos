# Google Drive to Google Photos

Aplicação local para migrar pastas do Google Drive para álbuns do Google Photos, com Dry Run obrigatório, upload seguro, retry, cancelamento, histórico, exportações CSV e auditoria completa.

## Tecnologias

- Backend: FastAPI + SQLAlchemy 2 + Alembic + SQLite
- Worker assíncrono (fila de jobs própria, sem broker externo)
- Frontend: React + TypeScript + Vite + TailwindCSS + React Router + TanStack Query
- Docker Compose (backend, worker, frontend, com healthchecks e restart automático)

## Como rodar

Pré-requisitos: Docker Desktop, Docker Compose e Git — nada mais.

```bash
cp .env.example .env
docker compose up --build
```

- Frontend: http://localhost:3000
- Backend: http://localhost:8000
- Documentação da API (Swagger): http://localhost:8000/docs

## Configurando o Google Cloud

A aplicação precisa de um projeto no [Google Cloud Console](https://console.cloud.google.com) com:

1. Google Drive API habilitada.
2. Google Photos Library API habilitada (precisa ser habilitada separadamente do consentimento OAuth — um erro comum é esquecer este passo).
3. Uma tela de consentimento OAuth configurada (modo "Testing" é suficiente para uso local).
4. Credenciais OAuth 2.0 do tipo "Web application", com `http://localhost:8000/api/auth/google/callback` como redirect URI autorizado.
5. `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET` preenchidos no `.env`.

Gere uma chave para `TOKEN_ENCRYPTION_KEY` (usada para criptografar os tokens OAuth em repouso):

```bash
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Veja `.env.example` para a lista completa de variáveis e `docs/09-google-api.md` para detalhes de configuração e limitações conhecidas da API do Google.

## Funcionalidades

- Login com Google OAuth 2.0, com isolamento completo de dados por usuário.
- Explorador do Google Drive (navegação, busca, seleção múltipla de pastas, drag & drop).
- Inventário automático de arquivos (apenas arquivos diretos da pasta selecionada; subpastas são ignoradas por design).
- Dry Run obrigatório antes de qualquer alteração externa — mostra álbuns planejados, contagens e avisos.
- Criação automática de álbuns no Google Photos, com resolução de nomes duplicados (`Japan`, `Japan (2)`, ...).
- Upload de fotos e vídeos com progresso em tempo real, concorrência configurável e resumable upload para arquivos grandes.
- Mover arquivos originais para a Lixeira do Google Drive somente após a confirmação persistida do upload — nunca antes.
- Retry em três níveis (arquivo, pasta, migração inteira) e cancelamento seguro de uma migração em andamento.
- Histórico de migrações, painéis de erros e arquivos não suportados, timeline de auditoria imutável.
- Exportação de relatórios em CSV (arquivos não suportados, itens com falha, ações manuais, resumo da migração, resumo de auditoria), protegidos contra CSV injection.
- Dashboard com métricas agregadas e indicador de saúde do worker.

## Estado do projeto

Fases 0 a 9 do roadmap (`docs/07-roadmap.md`) estão implementadas, testadas e aprovadas. Fase atual: **Fase 10 — Hardening e Release do MVP**.

## Documentação

Toda a documentação técnica e de produto está em `/docs`. `DECISIONS.md` registra as decisões técnicas tomadas e por quê; `TASKS.md` acompanha o progresso fase a fase.

O desenvolvimento segue obrigatoriamente o Roadmap (`docs/07-roadmap.md`) e as regras de `CLAUDE.md`.

## Comandos úteis

```bash
make test        # roda os testes de backend e frontend dentro do Docker
make lint         # ruff + eslint + prettier --check
make typecheck    # mypy + tsc
make check        # lint + typecheck + test
```

Veja o `Makefile` para a lista completa.
