import csv
import os
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import requests
from dotenv import load_dotenv

load_dotenv()

TMDB_KEY = os.getenv("TMDB_API_KEY")

# Verifica se a variavel de ambiente existe e nao e o texto de exemplo
if not TMDB_KEY or TMDB_KEY.strip() == "seu_token_ou_api_key_aqui":
    print("\n[ERRO] Chave da API do TMDB nao configurada!")
    print(
        "Abra o arquivo .env e substitua 'seu_token_ou_api_key_aqui' pela sua chave real.\n"
    )
    exit(1)

BASE_URL = "https://api.themoviedb.org/3"
LIMITE_PAGINAS_TMDB = 500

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
        response = requests.get(
            url, headers=HEADERS, params=PARAMETROS_PADRAO, timeout=10
        )

        if response.status_code == 200:
            print("Autenticação no TMDB realizada com sucesso!")
            return True
        elif response.status_code == 401:
            print("\nErro!Token ou API Key invalida!")
            print("O TMDB rejeitou a credencial informada no arquivo .env.")
            print(
                "Verifique se copiou a chave corretamente em https://www.themoviedb.org/settings/api\n"
            )
            return False
        else:
            print(
                f"\n[AVISO] Resposta inesperada do TMDB (Status {response.status_code}): {response.text}\n"
            )
            return False

    except requests.exceptions.RequestException as e:
        print(f"\n[ERRO DE CONEXAO] Nao foi possivel conectar ao TMDB: {e}\n")
        return False


def _consultar_tmdb(caminho: str, alvo: str, parametros: dict | None = None) -> dict:
    try:
        resposta = requests.get(
            f"{BASE_URL}{caminho}",
            headers=HEADERS,
            params={**PARAMETROS_PADRAO, **(parametros or {})},
            timeout=10,
        )
        resposta.raise_for_status()
        return resposta.json()
    except requests.HTTPError as erro:
        status = erro.response.status_code
        raise RuntimeError(
            f"Erro do TMDB ao consultar {alvo} (HTTP {status})."
        ) from None
    except requests.RequestException:
        raise RuntimeError(f"Falha ao consultar {alvo} no TMDB.") from None


def _consultar_pagina_filmes(parametros: dict, pagina: int) -> dict:
    return _consultar_tmdb(
        "/discover/movie", f"a página {pagina}", {**parametros, "page": pagina}
    )


def buscar_detalhes_filme(id_filme: int) -> dict:
    """Retorna os detalhes brutos do filme, incluindo production_countries e genres."""
    if type(id_filme) is not int or id_filme <= 0:
        raise ValueError("O ID do filme deve ser um inteiro positivo.")

    return _consultar_tmdb(f"/movie/{id_filme}", f"os detalhes do filme {id_filme}")


def buscar_filmes_por_pais(id_pais: str, quantidade: int) -> list[dict]:
    """Retorna a quantidade pedida de filmes por país de origem."""
    codigo_pais = id_pais.strip() if isinstance(id_pais, str) else ""
    if len(codigo_pais) != 2 or not codigo_pais.isascii() or not codigo_pais.isalpha():
        raise ValueError("Informe o código de duas letras do país, como BR.")
    if type(quantidade) is not int or quantidade < 0:
        raise ValueError("A quantidade deve ser um inteiro maior ou igual a zero.")
    if quantidade == 0:
        return []

    parametros = {
        "with_origin_country": codigo_pais.upper(),
        "sort_by": "popularity.desc",
    }
    filmes = []
    ids_filmes = set()

    for pagina in range(1, LIMITE_PAGINAS_TMDB + 1):
        dados = _consultar_pagina_filmes(parametros, pagina)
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


def buscar_filmes_por_periodo(data_inicio: str, data_fim: str) -> list[dict]:
    """Coleta filmes pela data de lançamento principal, incluindo as duas datas."""
    try:
        inicio = date.fromisoformat(data_inicio)
        fim = date.fromisoformat(data_fim)
    except (TypeError, ValueError):
        raise ValueError("Informe datas válidas no formato AAAA-MM-DD.") from None
    if inicio.isoformat() != data_inicio or fim.isoformat() != data_fim:
        raise ValueError("Informe datas válidas no formato AAAA-MM-DD.")
    if inicio > fim:
        raise ValueError("A data inicial deve ser igual ou anterior à data final.")

    filmes_por_id = {}

    def coletar_intervalo(inicio: date, fim: date) -> None:
        parametros = {
            "primary_release_date.gte": inicio.isoformat(),
            "primary_release_date.lte": fim.isoformat(),
            "sort_by": "primary_release_date.asc",
        }
        primeira_pagina = _consultar_pagina_filmes(parametros, 1)
        total_paginas = primeira_pagina["total_pages"]
        resultados = primeira_pagina["results"]

        # Quando o TMDB limita total_pages a 500, total_results ainda indica o excesso.
        total_resultados = primeira_pagina.get("total_results", 0)
        excede_limite = total_paginas > LIMITE_PAGINAS_TMDB or (
            total_paginas == LIMITE_PAGINAS_TMDB
            and total_resultados > len(resultados) * LIMITE_PAGINAS_TMDB
        )
        if excede_limite:
            if inicio == fim:
                raise RuntimeError(
                    f"O dia {inicio} ultrapassa o limite de páginas do TMDB."
                )

            meio = inicio + (fim - inicio) // 2
            coletar_intervalo(inicio, meio)
            coletar_intervalo(meio + timedelta(days=1), fim)
            return

        for filme in resultados:
            filmes_por_id.setdefault(filme["id"], filme)

        for pagina in range(2, total_paginas + 1):
            dados = _consultar_pagina_filmes(parametros, pagina)
            for filme in dados["results"]:
                filmes_por_id.setdefault(filme["id"], filme)

    coletar_intervalo(inicio, fim)
    return list(filmes_por_id.values())


def exportar_filmes_csv(filmes: Iterable[dict], caminho: str | Path) -> int:
    """Busca os detalhes dos filmes listados e retorna o número de linhas exportadas."""
    destino = Path(caminho)
    quantidade = 0

    with TemporaryDirectory(dir=destino.parent) as pasta_temporaria:
        arquivo_temporario = Path(pasta_temporaria) / destino.name
        with arquivo_temporario.open("w", encoding="utf-8", newline="") as arquivo:
            escritor = csv.writer(arquivo)
            escritor.writerow(
                [
                    "id_tmdb",
                    "data_lancamento",
                    "paises_producao",
                    "generos",
                    "nota_media",
                    "quantidade_votos",
                ]
            )

            for quantidade, filme in enumerate(filmes, start=1):
                id_filme = filme["id"]
                try:
                    detalhes = buscar_detalhes_filme(id_filme)
                except RuntimeError as e:
                    print(f"Erro ao buscar detalhes do filme {id_filme}: {e}")
                    continue
                paises = "|".join(
                    pais["iso_3166_1"]
                    for pais in detalhes.get("production_countries", [])
                )
                generos = "|".join(
                    genero["name"] for genero in detalhes.get("genres", [])
                )
                escritor.writerow(
                    [
                        id_filme,
                        filme.get("release_date") or detalhes.get("release_date"),
                        paises,
                        generos,
                        detalhes.get("vote_average"),
                        detalhes.get("vote_count"),
                    ]
                )

        arquivo_temporario.replace(destino)

    return quantidade


if __name__ == "__main__":
    if validar_token():
        filmes = buscar_filmes_por_pais("BR", 100)
        exportar_filmes_csv(filmes, "filmes_brasil.csv")
