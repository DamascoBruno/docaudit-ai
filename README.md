# DocAudit AI

**Plataforma fullstack de extração estruturada e auditoria fiscal automatizada para BPOs financeiros e contabilidades — com IA (*Google Gemini*), motor determinístico de regras, consulta na Receita Federal e fluxo *Human-in-the-Loop*.**

[![Live App](https://img.shields.io/badge/Live_Demo-docauditai.vercel.app-166534?style=flat-square)](https://docauditai.vercel.app)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat-square&logo=fastapi&logoColor=white)
![Next.js 15](https://img.shields.io/badge/Next.js-15.5-000000?style=flat-square&logo=nextdotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-Strict-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)

> **Teste ao vivo:** https://docauditai.vercel.app

![DocAudit AI — Workbench Split-Screen](./assets/docaudit-ai-projeto.png)

---

## O Problema que o Projeto Resolve
Usar LLMs diretamente em fluxos financeiros (notas fiscais, faturas, recibos) sem validação gera erros silenciosos: modelos erram aritmética básica, alucinam dígitos verificadores de CNPJ e não fornecem rastreabilidade para auditoria.

O **DocAudit AI** resolve isso separando responsabilidades em **três camadas**:
1. **Extração Probabilística (IA Multimodal):** O Google Gemini (`gemini-3.5-flash-lite`) lê PDFs e imagens e retorna JSON estrito validado por **Pydantic v2** (*Structured Outputs*) com *score* de confiança por campo.
2. **Motor Determinístico de Auditoria (Python puro):** Valida regras fiscais e matemáticas fora do LLM — dígitos verificadores de **CNPJ (módulo 11)**, reconciliação (`soma dos itens + impostos == total`), consistência de datas (`vencimento >= emissão`) e *threshold* mínimo de confiança.
3. **Workbench *Human-in-the-Loop* + Trilha de Auditoria:** Documentos íntegros são aprovados automaticamente (`AUTO_APPROVED`); divergências caem em `NEEDS_REVIEW` numa interface *Split-Screen* (documento com zoom à esquerda, campos com alertas inline e calculadora de reconciliação ao vivo à direita), registrando cada correção em um **Audit Log** (`old → new`).

---

## Arquitetura

![DocAudit AI — Arquitetura e Fluxo de Auditoria](./assets/docaudit-ai-fluxo.jpg)

```mermaid
flowchart LR
UI[Frontend Next.js + TypeScript] -->|Upload PDF / Imagem| API[FastAPI REST API]
API -->|Armazena Arquivo| S3[(MinIO / S3 ou Disco Local)]
API -->|Persiste PENDING| DB[(PostgreSQL / SQLite Async)]
API -->|Enfileira Job| Q[(Redis + ARQ Worker)]
Q -->|Structured Outputs| AI[Google Gemini 3.5 Flash Lite]
AI -->|JSON Pydantic v2| VAL[Motor Determinístico]
VAL -->|0 alertas + Conf >= 85%| OK[AUTO_APPROVED]
VAL -->|Divergência ou Baixa Conf.| REV[NEEDS_REVIEW]
REV -->|Revisão Split-Screen + Audit Log| UI
```

---

## Principais Funcionalidades
* **Upload em Lote com Progresso (até 50 PDFs):** Envio em blocos otimizado para ambientes serverless com etiqueta de **Cliente / Carteira** (ideal para BPOs financeiros).
* **Consulta de CNPJ Ativo na Receita Federal (BrasilAPI):** Bloqueia automaticamente notas de fornecedores com CNPJ baixado, inapto ou suspenso.
* **Detecção de Notas Duplicadas:** Identifica duplicidades por empresa (mesmo CNPJ + número da nota ou emissão + valor) antes do pagamento.
* **Autenticação & Isolamento Multi-Tenant:** Contas por organização (`scrypt` + JWT HS256) com isolamento de documentos, métricas, duplicidades e trilha de auditoria (`Audit Log`) vinculada ao usuário autenticado.
* **KPIs Financeiros & Exportação CSV PT-BR:** Painel com **Valor Auditado (R$)**, **Valor em Risco Bloqueado (R$)**, **Tempo Economizado**, filtro por cliente e exportação em CSV pronto para Excel brasileiro (`;` + decimais com vírgula).
* **Resiliência de IA em Produção:** Retry automático com fallback de modelo (`gemini-3.5-flash-lite` → `gemini-3.8-flash`) + botão **Reprocessar** em 1 clique.
* **Workbench *Split-Screen*:** Visualizador de PDF/imagem com controle de zoom, alertas de validação vinculados diretamente ao campo com erro, reconciliação matemática ao vivo e timeline visual de auditoria.
* **CI/CD & Qualidade:** GitHub Actions rodando `ruff`, `pytest` (**14/14 testes**), suite de *Evals* (**7/7 — 100%**) e build do Next.js 15.5 a cada push.

---

## Resultados da Suite de *Evals* (`backend/evals/run_evals.py`)

O projeto inclui uma suite automatizada de avaliação sobre um dataset de gabarito ([`backend/evals/dataset.json`](backend/evals/dataset.json)) cobrindo notas válidas, CNPJ adulterado, erro de soma, vencimento anterior à emissão e baixa confiança:

| Métrica | Resultado |
| :--- | :---: |
| **Acurácia de Roteamento (`AUTO_APPROVED` vs `NEEDS_REVIEW`)** | **7 / 7 (100.0%)** |
| **Detecção Exata de Regras de Negócio** | **7 / 7 (100.0%)** |
| **Testes Automatizados (`pytest`)** | **14 / 14 passando** |
| **Linter (`ruff`) & Type-Check (`tsc --noEmit`)** | **0 erros** |

---

## Endpoints da API (Swagger em `/docs`)

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Status da API, provedor de IA ativo, fila e storage |
| `POST` | `/api/documents/upload` | Upload de PDF/imagem + disparo do pipeline assíncrono |
| `POST` | `/api/documents/demo` | Gera nota fiscal visual de demonstração (`valid` ou `divergent`) |
| `GET` | `/api/documents` | Lista fila de documentos com filtro por status |
| `GET` | `/api/documents/{id}` | Detalhes da extração, alertas, audit logs e métricas de IA |
| `GET` | `/api/documents/{id}/file` | Retorna o documento original para o visualizador *Split-Screen* |
| `PATCH` | `/api/documents/{id}/review` | Salva correções humanas, revalida regras e grava *diff* no Audit Log |
| `GET` | `/api/metrics` | KPIs agregados (taxa de auto-aprovação, latência média, custo) |

---

## Como Rodar

### Opção 1 — Local (sem Docker, em 2 minutos)
1. Copie `.env.example` para `.env` *(opcional: adicione sua `GEMINI_API_KEY` gratuita do [Google AI Studio](https://aistudio.google.com/apikey); se deixar vazio, roda no Modo Demo)*.
2. **Backend (FastAPI):**
```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```
3. **Frontend (Next.js):**
```bash
cd frontend
npm install
npm run dev
```
4. Acesse **http://localhost:3000** (e a documentação Swagger em **http://localhost:8000/docs**).

### Opção 2 — Stack Completa (Docker Compose)
Sobe **PostgreSQL 16 + Redis 7 + MinIO (S3) + FastAPI + ARQ Worker + Next.js**:
```bash
docker compose up --build
```

### Rodando Testes e *Evals*
```bash
cd backend
uv run ruff check app tests evals
uv run pytest -v
uv run python evals/run_evals.py          # Modo determinístico (CI)
uv run python evals/run_evals.py --live   # Testando contra Google Gemini real
```

---

## Decisões Técnicas (Trade-offs)
* **Por que validação determinística fora do prompt?** LLMs são excelentes para leitura multimodal e extração semântica, mas falham em cálculos e dígitos verificadores. Combinar extração probabilística com regras determinísticas em Python reduz falsos positivos a zero nos campos críticos.
* **Por que abstrair Storage (`local`/`s3`) e Fila (`memory`/`redis`)?** Permite que o mesmo código rode em produção/Docker com PostgreSQL + Redis + MinIO, mas também execute testes de integração no GitHub Actions e demonstrações locais sem infraestrutura externa.
* **Por que incluir *Evals* desde o MVP?** Em sistemas com IA, testes unitários tradicionais não bastam; versionar um dataset de avaliação permite medir objetivamente regressões ao trocar de prompt ou modelo.
