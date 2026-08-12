import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from supabase import create_client, Client
from google import genai
# Carrega as variáveis do arquivo .env
load_dotenv(".env")

app = FastAPI()

# Puxa os valores das variáveis de ambiente
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
# 1. Ajustamos o modelo para bater com as colunas reais da tabela (destino e preco)
class Voo(BaseModel):
    destino: str
    preco: float

# 2. Rota para Listar Voos (aponta para a tabela "Flights")
@app.get("/voos")
def listar_voos():
    try:
        resposta = supabase.table("Flights").select("*").execute()
        return resposta.data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# 3. Rota para Criar Voo (aponta para a tabela "Flights")
@app.post("/voos")
def criar_voo(novo_voo: Voo):
    try:
        resposta = supabase.table("Flights").insert(novo_voo.model_dump()).execute()
        return {"mensagem": "Voo cadastrado!", "dados": resposta.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
# 4. Rota para Atualizar Voo pelo ID
@app.put("/voos/{voo_id}")
def atualizar_voo(voo_id: int, voo_atualizado: Voo):
    try:
        resposta = (
            supabase.table("Flights")
            .update(voo_atualizado.model_dump())
            .eq("id", voo_id)
            # .execute() # <-- REMOVA esta linha se estiver usando supabase-py v2.0+
        )
        
        # Verificando se os dados realmente foram encontrados/atualizados
        if not resposta.data:
            raise HTTPException(status_code=404, detail="Voo não encontrado.")

        return {"mensagem": "Voo atualizado!", "dados": resposta.data}
        
    except Exception as e:
        # Tratamento correto capturando a exceção e retornando um erro 500
        raise HTTPException(status_code=500, detail=f"Erro interno ao atualizar o voo: {str(e)}")
# 5. Rota para Deletar Voo pelo ID
@app.delete("/voos/{voo_id}")
def deletar_voo(voo_id: int):
    try:
        resposta = (
            supabase.table("Flights")
            .delete()
            .eq("id", voo_id)
            .execute()
        )
        # Verifica se algum dado foi realmente deletado
        if not resposta.data:
             raise HTTPException(status_code=404, detail="Voo não encontrado.")
             
        return {"mensagem": "Voo deletado!", "dados": resposta.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro interno: {str(e)}")
#6. Rota para analisar voo

# Inicializa o cliente do Gemini usando a chave do .env
gemini_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# ROTA COM IA: Analisa se uma passagem de voo vale a pena
@app.post("/voos/analisar-preco")
def analisar_preco_voo(voo: Voo):
    prompt = f"""
    Atue como um especialista em turismo e passagens aéreas.
    Analise o seguinte voo:
    Destino: {voo.destino}
    Preço: R$ {voo.preco}

    Responda em poucas linhas se esse preço está em conta, 
    qual a melhor época para visitar esse destino e uma dica rápida de viagem.
    """
    
    # Faz a chamada para o modelo Gemini 2.5 Flash
    response = gemini_client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )
    
    return {
        "destino": voo.destino,
        "preco": voo.preco,
        "analise_ia": response.text
    }