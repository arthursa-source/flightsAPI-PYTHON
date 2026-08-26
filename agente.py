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

# 2. Deixe APENAS a URL base aqui. O Python monta o resto!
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
    link_compra: str

class PedidoMonitoramento(BaseModel):
    origem: str
    destino: str
    preco_alvo: float
    data_ida: Optional[str] = None  
    data_volta: Optional[str] = None
    passageiros: int = 1
    observacoes: Optional[str] = None
    erro: Optional[str] = None  


# ──────────────────────────────────────────────
# FERRAMENTAS (TOOLS)
# ──────────────────────────────────────────────

@tool("Buscar Voos no Banco")
def buscar_voos(origem: str, codigo_destino: str, data_ida: str, data_volta: str, passageiros: int =1, preco_alvo: float = 99999.0):
    """Busca voos no banco. Se não encontrar, aciona o n8n para buscar na internet."""
    try:
        resposta = supabase.table("Flights").select("*").eq("destino", codigo_destino).execute()

        if len(resposta.data) > 0:
            print(f"Voos para {codigo_destino} encontrados no cache do banco!")
            return resposta.data

        print(f"Nenhum voo para {codigo_destino} no banco. Acionando n8n com busca completa...")
        
        # O Python agora empacota TODOS os parâmetros exigidos pela SerpAPI
        parametros = {
            "origem": origem,
            "destino": codigo_destino,
            "data_ida": data_ida,
            "data_volta": data_volta,
            "passageiros": passageiros,
            "preco_alvo": preco_alvo
        }
        requests.get(N8N_WEBHOOK_URL, params=parametros)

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
    description= "O cliente enviou a seguinte mensagem: '{mensagem_cliente}'. "
        "REGRA DE OURO: Para buscar um voo, você precisa OBRIGATORIAMENTE da cidade de origem, "
        "do destino, da data de ida e da data de volta. "
        "Se o cliente NÃO fornecer todos esses dados, NÃO use a ferramenta de busca. Em vez disso, "
        "gere uma resposta amigável avisando quais dados faltam (ex: 'Preciso saber de onde você vai sair e as datas exatas'). "
        "Se o cliente fornecer todos os dados, traduza as cidades para códigos IATA e use a ferramenta para buscar as opções, ao encontrar os voos, inclua o link de compra fornecido pelo banco de dados no campo 'link_compra'. Se não encontrar voos ou se faltarem dados, preencha o 'link_compra' com 'Nenhum link disponível.",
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
        "O cliente enviou a seguinte mensagem: '{mensagem_cliente}'. "
        "REGRA DE OURO: Para buscar um voo, você precisa OBRIGATORIAMENTE da cidade de origem, "
        "do destino, da data de ida e da data de volta. "
        "REGRA DE DATAS: As datas enviadas para a ferramenta de busca DEVEM estar ESTRITAMENTE no formato YYYY-MM-DD (Ano-Mês-Dia). "
        "Se o cliente NÃO fornecer todos esses dados, NÃO use a ferramenta de busca. Em vez disso, "
        "gere uma resposta amigável avisando quais dados faltam (ex: 'Preciso saber de onde você vai sair e as datas exatas'). "
        "Se o cliente fornecer todos os dados, traduza as cidades para códigos IATA e use a ferramenta para buscar as opções. "
        "Ao encontrar os voos, inclua o link de compra fornecido pelo banco de dados no campo 'link_compra'. "
        "Se não encontrar voos ou se faltarem dados, preencha o 'link_compra' com 'Nenhum link disponível'."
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
