import os
import time
import requests
from supabase import create_client, Client
from dotenv import load_dotenv
from crewai import Agent, Task, Crew
from crewai.tools import tool
from pydantic import BaseModel
from typing import Optional

# 1. Carregamos as variáveis e fazemos a conexão AQUI FORA
load_dotenv(".env")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

N8N_WEBHOOK_URL = os.getenv(
    "N8N_WEBHOOK_URL",
    "http://163.176.171.20:5678/webhook/cb1a3359-5271-4dfb-970b-95ccae64b30f",
)

# ──────────────────────────────────────────────
# MODELOS DE SAÍDA DOS AGENTES
# ──────────────────────────────────────────────

class ResultadoVoo(BaseModel):
    mensagem_amigavel: str
    preco: float
    companhia_area: str

class PedidoMonitoramento(BaseModel):
    origem: str
    destino: str
    preco_alvo: float
    data_ida: Optional[str] = None  # Mantido como string para evitar erros de formatação da IA
    data_volta: Optional[str] = None
    passageiros: int = 1
    observacoes: Optional[str] = None
    erro: Optional[str] = None  


# ──────────────────────────────────────────────
# FERRAMENTAS (TOOLS)
# ──────────────────────────────────────────────

@tool("Buscar Voos no Banco")
def buscar_voos(codigo_destino: str):
    """Busca voos no banco. Se não encontrar, aciona o n8n para buscar na internet."""
    try:
        resposta = supabase.table("Flights").select("*").eq("destino", codigo_destino).execute()

        if len(resposta.data) > 0:
            print(f"Voos para {codigo_destino} encontrados no cache do banco!")
            return resposta.data

        print(f"Nenhum voo para {codigo_destino} no banco. Acionando n8n...")
        requests.get(N8N_WEBHOOK_URL, params={"destino": codigo_destino})

        print("Aguardando o n8n finalizar a busca externa...")
        time.sleep(20)

        resposta_atualizada = supabase.table("Flights").select("*").eq("destino", codigo_destino).execute()
        return resposta_atualizada.data

    except Exception as e:
        return f"Erro ao acessar o banco ou acionar o n8n. Detalhes: {e}"


agente_concierge = Agent(
    role="Concierge de viagens",
    goal="Analisar o pedido do cliente, descobrir o destino e buscar opções de voos no banco de dados",
    backstory="Você é um assistente de viagens polido e prestativo. Você traduz nomes de cidades para códigos IATA de aeroportos antes de pesquisar.",
    llm="gemini/gemini-2.5-flash",
    tools=[buscar_voos],
)

tarefa_atendimento = Task(
    description="O cliente enviou a seguinte mensagem: '{mensagem_cliente}'. Descubra para onde ele quer ir, use a ferramenta para buscar os voos e monte uma resposta apresentando as opções e os preços.",
    expected_output="Um parágrafo curto dizendo a melhor opção de voo, amigável e formal.",
    agent=agente_concierge,
    output_pydantic=ResultadoVoo,
)

equipe_concierge = Crew(
    agents=[agente_concierge],
    tasks=[tarefa_atendimento],
    verbose=True,
)


def executar_concierge(texto_do_usuario):
    resultado = equipe_concierge.kickoff(inputs={"mensagem_cliente": texto_do_usuario})
    return resultado.pydantic.model_dump()


# ──────────────────────────────────────────────
# AGENTE 2 — EXTRATOR DE PEDIDO (NOVO)
# ──────────────────────────────────────────────

agente_extrator = Agent(
    role="Assistente de extração de pedidos de viagem",
    goal="Ler o pedido do cliente em linguagem natural e extrair origem, destino, preço-alvo, datas e número de passageiros",
    backstory=(
        "Você é especialista em interpretar pedidos de viagem escritos de forma livre e "
        "informal, convertendo-os em dados estruturados. Você traduz nomes de cidades para "
        "códigos IATA de aeroportos (ex: Salvador -> SSA, Bariloche -> BRC). Quando o cliente "
        "não menciona a origem, assuma Salvador (SSA). Quando não menciona quantidade de "
        "passageiros, assuma 1. Datas devem ser normalizadas para o formato AAAA-MM-DD sempre "
        "que possível."
    ),
    llm="gemini/gemini-2.5-flash",
    tools=[],
)

tarefa_extracao = Task(
    description=(
        "O cliente descreveu o seguinte pedido de viagem: '{mensagem_cliente}'. "
        "Extraia origem (código IATA), destino (código IATA), preço-alvo em reais e número de passageiros. "
        "REGRA DE DATAS ESTRITA: Você NÃO pode aceitar datas vagas (ex: 'mês que vem', 'natal', 'segunda quinzena'). "
        "Se o usuário NÃO fornecer o dia e o mês exatos tanto para a ida quanto para a volta, você deve:\n"
        "1. Deixar data_ida e data_volta como null.\n"
        "2. Preencher o campo 'erro' EXATAMENTE com a frase: 'Data incompleta: Por favor, informe as datas exatas de ida e volta.'\n"
        "Se as datas exatas forem fornecidas, deixe o campo 'erro' como null."
    ),
    expected_output="Um objeto estruturado com origem, destino, preco_alvo, data_ida, data_volta, passageiros e erro.",
    agent=agente_extrator,
    output_pydantic=PedidoMonitoramento,
)

equipe_extracao = Crew(
    agents=[agente_extrator],
    tasks=[tarefa_extracao],
    verbose=True,
)

def executar_extracao(texto_do_usuario: str) -> dict:
    resultado = equipe_extracao.kickoff(inputs={"mensagem_cliente": texto_do_usuario})
    return resultado.pydantic.model_dump()
