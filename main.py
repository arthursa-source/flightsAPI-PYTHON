import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from supabase import create_client, Client
from agente import executar_concierge, executar_extracao
from typing import Optional

# Carrega as variáveis do arquivo .env
load_dotenv(".env")

app = FastAPI()

# ──────────────────────────────────────────────
# CORS — necessário para o front (Lovable) chamar
# essa API diretamente do navegador
# ──────────────────────────────────────────────
FRONTEND_ORIGINS = os.getenv("FRONTEND_ORIGINS", "").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in FRONTEND_ORIGINS if o.strip()] or ["*"],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)


# ──────────────────────────────────────────────
# MODELOS65
# ──────────────────────────────────────────────

# Ajustamos o modelo para receber a análise da IA que virá do n8n
class Voo(BaseModel):
    destino: str
    preco: float
    analise_ia: Optional[str] = None  # texto do Gemini
    companhia_area: Optional[str] = None
    link_compra: Optional[str] = None


# Validação da entrada do concierge (busca pontual por chat)
class Mensagem(BaseModel):
    texto: str


# NOVO: pedido de monitoramento de preço vindo do formulário
class Monitoramento(BaseModel):
    origem: str
    destino: str
    preco_alvo: float
    data_ida: Optional[str] = None
    data_volta: Optional[str] = None
    passageiros: int = 1
    email: Optional[str] = None
    status: str = "pendente"  # pendente | encontrado | expirado


# ──────────────────────────────────────────────
# ROTAS — VOOS (já existiam)
# ──────────────────────────────────────────────

# 1. Rota para Listar Voos
@app.get("/voos")
def listar_voos():
    try:
        resposta = supabase.table("Flights").select("*").execute()
        return resposta.data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# 2. Rota para Criar Voo (essa é a rota que o n8n chama depois de encontrar um voo)
@app.post("/voos")
def criar_voo(novo_voo: Voo):
    try:
        resposta = supabase.table("Flights").insert(novo_voo.model_dump()).execute()
        return {"mensagem": "Voo e análise cadastrados com sucesso!", "dados": resposta.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# 3. Rota para Atualizar Voo pelo ID
@app.put("/voos/{voo_id}")
def atualizar_voo(voo_id: int, voo_atualizado: Voo):
    try:
        resposta = (
            supabase.table("Flights")
            .update(voo_atualizado.model_dump())
            .eq("id", voo_id)
            .execute()
        )

        if not resposta.data:
            raise HTTPException(status_code=404, detail="Voo não encontrado.")

        return {"mensagem": "Voo atualizado!", "dados": resposta.data}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro interno ao atualizar o voo: {str(e)}")


# 4. Rota para Deletar Voo pelo ID
@app.delete("/voos/{voo_id}")
def deletar_voo(voo_id: int):
    try:
        resposta = (
            supabase.table("Flights")
            .delete()
            .eq("id", voo_id)
            .execute()
        )
        if not resposta.data:
            raise HTTPException(status_code=404, detail="Voo não encontrado.")

        return {"mensagem": "Voo deletado!", "dados": resposta.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro interno: {str(e)}")


# ──────────────────────────────────────────────
# ROTAS — AGENTE CONCIERGE (busca pontual por chat, já existia)
# ──────────────────────────────────────────────

@app.post("/concierge")
def receber_dados(dados: Mensagem):
    try:
        resposta = executar_concierge(dados.texto)
        return resposta
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro interno: {str(e)}")


# ──────────────────────────────────────────────
# ROTAS — MONITORAMENTO DE PREÇO (NOVO)
# ──────────────────────────────────────────────

# 5. Extrai os campos estruturados do texto livre do formulário.
#    O front chama essa rota primeiro e mostra o resultado na tela
#    de confirmação, antes do usuário confirmar o monitoramento.
@app.post("/extrair-pedido")
def extrair_pedido(dados: Mensagem):
    try:
        resultado = executar_extracao(dados.texto)
        
        # Puxamos a chave "erro" do dicionário devolvido pelo model_dump()
        erro_ia = resultado.get("erro")
        # O LLM às vezes escreve "null"/"None" como texto em vez de deixar vazio
        if isinstance(erro_ia, str) and erro_ia.strip().lower() in ("", "null", "none", "nenhum"):
            erro_ia = None

        # Se a IA detectou que a data está vaga, barramos aqui
        if erro_ia:
            return {
                "sucesso": False, 
                "mensagem": erro_ia, 
                "dados": None
            }

        # Se passou, devolvemos os dados com sucesso true
        return {
            "sucesso": True, 
            "dados": resultado
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao extrair pedido: {str(e)}")


# 6. Lista os monitoramentos existentes
@app.get("/monitoramentos")
def listar_monitoramentos():
    try:
        resposta = supabase.table("Monitoramentos").select("*").execute()
        return resposta.data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# 7. Cria um novo monitoramento a partir dos campos já confirmados
#    pelo usuário, e aciona o n8n para iniciar a busca/checagem de preço.
@app.post("/monitoramentos")
def criar_monitoramento(pedido: Monitoramento):
    try:
        resposta = supabase.table("Monitoramentos").insert(pedido.model_dump()).execute()

        # Aciona o n8n passando os parâmetros dinâmicos do pedido.
        # (usa a mesma URL de Webhook GET já existente, com os novos
        # parâmetros — ver ajuste correspondente no workflow do n8n)
        import requests

        n8n_webhook_url = os.getenv("N8N_WEBHOOK_URL")
        try:
            requests.get(
                n8n_webhook_url,
                params={
                    "origem": pedido.origem,
                    "destino": pedido.destino,
                    "preco_alvo": pedido.preco_alvo,
                    "data_ida": pedido.data_ida or "",
                    "data_volta": pedido.data_volta or "",
                    "passageiros": pedido.passageiros,
                    "email": pedido.email or ""
                },
                timeout=5,
            )
        except requests.RequestException as webhook_error:
            # Não falha a criação do monitoramento se o n8n estiver
            # indisponível no momento — o registro fica como "pendente"
            # e pode ser reprocessado depois.
            print(f"Aviso: não foi possível acionar o n8n agora: {webhook_error}")

        return {"mensagem": "Monitoramento criado com sucesso!", "dados": resposta.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao criar monitoramento: {str(e)}")


# 8. Atualiza o status de um monitoramento (ex: quando o n8n encontra
#    um voo dentro do preço-alvo, marca como "encontrado")
@app.put("/monitoramentos/{monitoramento_id}")
def atualizar_monitoramento(monitoramento_id: int, pedido: Monitoramento):
    try:
        resposta = (
            supabase.table("Monitoramentos")
            .update(pedido.model_dump())
            .eq("id", monitoramento_id)
            .execute()
        )

        if not resposta.data:
            raise HTTPException(status_code=404, detail="Monitoramento não encontrado.")

        return {"mensagem": "Monitoramento atualizado!", "dados": resposta.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro interno: {str(e)}")
