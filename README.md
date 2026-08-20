# Flights API (Python)

API REST em FastAPI para armazenar e consultar o histórico de preços de voos, criada para substituir uma planilha Google Sheets usada como storage num workflow de automação em n8n.

## Contexto

O workflow original em n8n buscava preços de voos periodicamente e salvava os resultados numa planilha Google Sheets, junto com uma análise gerada por IA (Gemini) sobre cada oferta. Essa abordagem tinha limitações de estrutura, consulta e escala.

Esta API substitui a planilha: o n8n agora chama estes endpoints para persistir e consultar os dados no Supabase (Postgres), mantendo o campo de análise da IA como parte do registro de cada voo.

## Stack

- **FastAPI** — framework web
- **Supabase** (Postgres) — banco de dados
- **Pydantic** — validação de dados
- **python-dotenv** — variáveis de ambiente
- **Docker** — containerização para deploy

## Rotas

| Método | Rota            | Descrição                          |
|--------|-----------------|-------------------------------------|
| GET    | `/voos`         | Lista todos os voos cadastrados     |
| POST   | `/voos`         | Cria um novo registro de voo        |
| PUT    | `/voos/{voo_id}`| Atualiza um voo existente pelo ID   |
| DELETE | `/voos/{voo_id}`| Remove um voo pelo ID               |

### Modelo `Voo`

```json
{
  "destino": "string",
  "preco": 0.0,
  "analise_ia": "string"
}
```

## Como rodar localmente

1. Clone o repositório e entre na pasta:
   ```bash
   git clone https://github.com/arthursa-source/flightsAPI-PYTHON.git
   cd flightsAPI-PYTHON
   ```

2. Copie o arquivo de exemplo de variáveis de ambiente e preencha com suas credenciais do Supabase:
   ```bash
   cp .env.example .env
   ```

3. Instale as dependências:
   ```bash
   pip install -r requirements.txt
   ```

4. Rode a API:
   ```bash
   uvicorn main:app --reload
   ```

A API sobe em `http://localhost:8000`. Documentação interativa (Swagger) disponível em `http://localhost:8000/docs`.

## Como rodar com Docker

```bash
docker build -t flights-api .
docker run -p 8000:8000 --env-file .env flights-api
```

## Próximos passos

- Testes automatizados (pytest)
- Autenticação nas rotas
- Paginação na listagem de voos