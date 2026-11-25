import os
import csv
import requests
from dotenv import load_dotenv
from IPython.display import display
import pandas as pd

load_dotenv()

TMDB_KEY = os.getenv("TMDB_API_KEY")

# Verifica se a variavel de ambiente existe e nao e o texto de exemplo
if not TMDB_KEY or TMDB_KEY.strip() == "seu_token_ou_api_key_aqui":
    print("\n[ERRO] Chave da API do TMDB nao configurada!")
    print("Abra o arquivo .env e substitua 'seu_token_ou_api_key_aqui' pela sua chave real.\n")
    exit(1)

BASE_URL = "https://api.themoviedb.org/3"

# Suporte tanto para Token Bearer v4 quanto API Key v3
HEADERS = {"accept": "application/json"}
PARAMETROS_PADRAO = {}

if len(TMDB_KEY) > 50:
    HEADERS["Authorization"] = f"Bearer {TMDB_KEY}"
else:
    PARAMETROS_PADRAO["api_key"] = TMDB_KEY


def validar_token() -> bool:
    """
    Testa se a chave/token é válida.
    """
    url = f"{BASE_URL}/authentication"
    try:
        response = requests.get(url, headers=HEADERS, params=PARAMETROS_PADRAO, timeout=10)
        
        if response.status_code == 200:
            print("Autenticação no TMDB realizada com sucesso!")
            return True
        elif response.status_code == 401:
            print("\nErro!Token ou API Key invalida!")
            print("O TMDB rejeitou a credencial informada no arquivo .env.")
            print("Verifique se copiou a chave corretamente em https://www.themoviedb.org/settings/api\n")
            return False
        else:
            print(f"\n[AVISO] Resposta inesperada do TMDB (Status {response.status_code}): {response.text}\n")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"\n[ERRO DE CONEXAO] Nao foi possivel conectar ao TMDB: {e}\n")
        return False

def buscar_filmes_por_pais(id_pais: str, quantidade: int) -> list[dict]:
    """Retorna a quantidade pedida de filmes por país de origem.
    """
    codigo_pais = id_pais.strip() if isinstance(id_pais, str) else ""
    if len(codigo_pais) != 2 or not codigo_pais.isascii() or not codigo_pais.isalpha():
        raise ValueError("Informe o código de duas letras do país, como BR.")
    if type(quantidade) is not int or quantidade < 0:
        raise ValueError("A quantidade deve ser um inteiro maior ou igual a zero.")
    if quantidade == 0:
        return []

    url = f"{BASE_URL}/discover/movie"
    parametros = {
        **PARAMETROS_PADRAO,
        "with_origin_country": codigo_pais.upper(),
        "sort_by": "popularity.desc",
    }
    filmes = []
    ids_filmes = set()

    # A API do TMDB aceita páginas de 1 a 500.
    for pagina in range(1, 501):
        try:
            resposta = requests.get(
                url,
                headers=HEADERS,
                params={**parametros, "page": pagina},
                timeout=10,
            )
            resposta.raise_for_status()
            dados = resposta.json()
        except requests.HTTPError as erro:
            status = erro.response.status_code
            raise RuntimeError(f"Erro do TMDB na página {pagina} (HTTP {status}).") from None
        except requests.RequestException:
            raise RuntimeError(f"Falha ao consultar a página {pagina} do TMDB.") from None

        resultados = dados["results"]
        for filme in resultados:
            id_filme = filme["id"]
            if id_filme in ids_filmes:
                continue
            filmes.append(filme)
            ids_filmes.add(id_filme)
            if len(filmes) == quantidade:
                return filmes

        if not resultados or pagina >= dados["total_pages"]:
            break

    return filmes


if __name__ == "__main__":
    validar_token()