import os
import time
import requests
from supabase import create_client, Client
from dotenv import load_dotenv
from crewai import Agent, Task, Crew
from crewai.tools import tool
from pydantic import BaseModel

# 1. Carregamos as variáveis e fazemos a conexão AQUI FORA
load_dotenv(".env")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

#Estutura do JSON de Resposta
class ResultadoVoo(BaseModel):
    mensagem_amigavel: str
    preco: float
    companhia_area: str

# 2. A ferramenta com parâmetros que a IA entende
@tool("Buscar Voos no Banco")
def buscar_voos(codigo_destino: str):
    """Busca voos no banco. Se não encontrar, aciona o n8n para buscar na internet."""
    try:
        # 1. Tenta buscar no banco primeiro (Caminho A)
        resposta = supabase.table("Flights").select("*").eq("destino", codigo_destino).execute()
        
        # 2. Verifica se a lista veio com dados. Se sim, devolve e encerra!
        if len(resposta.data) > 0:
            print(f"Voos para {codigo_destino} encontrados no cache do banco!")
            return resposta.data
            
        # 3. Se a lista veio vazia, entramos no Caminho B (Acionar n8n)
        print(f"Nenhum voo para {codigo_destino} no banco. Acionando n8n...")
        
        url_webhook = f"http://163.176.171.20:5678/webhook-test/cb1a3359-5271-4dfb-970b-95ccae64b30f?destino={codigo_destino}"
        # Dispara o Webhook do n8n
        requests.get(url_webhook)
        
        # 4. Pausa a IA por 5 segundos para o n8n ter tempo de buscar e salvar
        print("Aguardando 5 segundos para o n8n finalizar...")
        time.sleep(20)
        
        # 5. Bate no banco de novo, agora pegando os dados fresquinhos
        resposta_atualizada = supabase.table("Flights").select("*").eq("destino", codigo_destino).execute()
        return resposta_atualizada.data
        
    except Exception as e:
        return f"Erro ao acessar o banco ou acionar o n8n. Detalhes: {e}"


#3. O Agente

agente_concierge = Agent(
    role= "Concierge de viagens",
    goal="Analisar o pedido do cleinte, descobrir o destino e buscar opceos de voos no banco de dados",
    backstory= "Você é um assistente de viagens polido e prestativo. Você traduz nomes de cidades para códigos IATA de aeroportos antes de pesquisar.",
    llm= "gemini/gemini-2.5-flash",
    tools= [buscar_voos]
)
tarefa_atendimento = Task(
    description = "O cliente enviou a seguinte mensagem: '{mensagem_cliente}'. Descubra para onde ele quer ir, use a ferramenta para buscar os voos e monte uma resposta apresentando as opções e os preços.",
    expected_output ="Um paragrafro curto dizendo a melhor opcao de voo, amigavel e formal.",
    agent= agente_concierge,
    output_pydantic= ResultadoVoo
)

equipe= Crew(
    agents= [agente_concierge],
    tasks= [tarefa_atendimento],
    verbose= True
)
def executar_concierge(texto_do_usuario):
    resultado = equipe.kickoff(inputs={"mensagem_cliente": texto_do_usuario})
    
    # Adicionando o .raw, você extrai apenas a string do texto final!
    return resultado.pydantic.model_dump()

