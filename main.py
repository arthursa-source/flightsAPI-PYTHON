import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from supabase import create_client, Client

# Carrega as variáveis do arquivo .env
load_dotenv(".env")

app = FastAPI()

# Puxa os valores das variáveis de ambiente
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# 1. Ajustamos o modelo para receber a análise da IA que virá do n8n
class Voo(BaseModel):
    destino: str
    preco: float
    analise_ia: str  # <-- Adicionamos o campo para receber o texto do Gemini

# 2. Rota para Listar Voos
@app.get("/voos")
def listar_voos():
    try:
        resposta = supabase.table("Flights").select("*").execute()
        return resposta.data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# 3. Rota para Criar Voo (Essa é a rota que o n8n vai chamar!)
@app.post("/voos")
def criar_voo(novo_voo: Voo):
    try:
        resposta = supabase.table("Flights").insert(novo_voo.model_dump()).execute()
        return {"mensagem": "Voo e análise cadastrados com sucesso!", "dados": resposta.data}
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
            .execute() 
        )
        
        if not resposta.data:
            raise HTTPException(status_code=404, detail="Voo não encontrado.")

        return {"mensagem": "Voo atualizado!", "dados": resposta.data}
        
    except Exception as e:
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
        if not resposta.data:
             raise HTTPException(status_code=404, detail="Voo não encontrado.")
             
        return {"mensagem": "Voo deletado!", "dados": resposta.data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro interno: {str(e)}")