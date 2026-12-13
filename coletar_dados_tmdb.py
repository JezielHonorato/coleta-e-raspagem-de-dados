import csv
import os
import time
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

load_dotenv()

TMDB_KEY = os.getenv("TMDB_API_KEY")

if not TMDB_KEY or TMDB_KEY.strip() == "sua_chave_aqui":
    print("[ERRO] Chave da API do TMDB nao configurada!")
    print("Abra o arquivo .env e substitua 'sua_chave_aqui' pela sua chave real.")
    raise SystemExit(1)

BASE_URL = "https://api.themoviedb.org/3"
LIMITE_PAGINAS_TMDB = 500
APPEND_DETALHES = "credits,keywords,release_dates,watch/providers"

HEADERS = {"accept": "application/json"}
PARAMETROS_PADRAO: dict[str, str] = {"language": "pt-BR"}

if len(TMDB_KEY) > 50:
    HEADERS["Authorization"] = f"Bearer {TMDB_KEY}"
else:
    PARAMETROS_PADRAO["api_key"] = TMDB_KEY


def _criar_sessao() -> requests.Session:
    sessao = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=0.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    sessao.mount("https://", adapter)
    sessao.mount("http://", adapter)
    return sessao


SESSAO = _criar_sessao()


def validar_token() -> bool:
    """Testa se a chave/token é válida."""
    url = f"{BASE_URL}/authentication"
    try:
        response = SESSAO.get(
            url, headers=HEADERS, params=PARAMETROS_PADRAO, timeout=10
        )
        if response.status_code == 200:
            print("Autenticação no TMDB realizada com sucesso!")
            return True
        if response.status_code == 401:
            print("Erro! Token ou API Key invalida!")
            print("O TMDB rejeitou a credencial informada no arquivo .env.")
            print("Verifique se copiou a chave em 'themoviedb.org/settings/api'.")
            return False

        print(f"Resposta inesperada: {response.status_code} {response.text}")
        return False
    except requests.exceptions.RequestException as e:
        print(f"[ERRO DE CONEXAO] Nao foi possivel conectar ao TMDB: {e}")
        return False


def _consultar_tmdb(caminho: str, alvo: str, parametros: dict | None = None) -> dict:
    try:
        resposta = SESSAO.get(
            f"{BASE_URL}{caminho}",
            headers=HEADERS,
            params={**PARAMETROS_PADRAO, **(parametros or {})},
            timeout=15,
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
    """Retorna detalhes completos do filme via append_to_response."""
    if type(id_filme) is not int or id_filme <= 0:
        raise ValueError("O ID do filme deve ser um inteiro positivo.")

    return _consultar_tmdb(
        f"/movie/{id_filme}",
        f"os detalhes do filme {id_filme}",
        {"append_to_response": APPEND_DETALHES},
    )


def _extrair_certificacao(detalhes: dict, pais: str = "BR") -> str:
    """Extrai a classificação etária para o país informado (com fallback para US)."""
    resultados = detalhes.get("release_dates", {}).get("results", [])
    mapa_paises = {item.get("iso_3166_1"): item for item in resultados}

    for codigo in (pais, "US"):
        bloco = mapa_paises.get(codigo)
        if not bloco:
            continue
        for entry in bloco.get("release_dates", []):
            cert = (entry.get("certification") or "").strip()
            if cert:
                return cert
    return ""


def _extrair_streaming(detalhes: dict, pais: str = "BR") -> str:
    """Extrai provedores de assinatura (flatrate) para o país informado."""
    providers = (
        detalhes.get("watch/providers", {})
        .get("results", {})
        .get(pais, {})
        .get("flatrate", [])
    )
    nomes = [
        p.get("provider_name", "").strip() for p in providers if p.get("provider_name")
    ]
    return "|".join(dict.fromkeys(nomes))


def estruturar_filme(detalhes: dict, dados_lista: dict | None = None) -> dict:
    """Transforma o JSON bruto do TMDB em um dicionário plano e útil para CSV/análise."""
    dados_lista = dados_lista or {}
    credits = detalhes.get("credits", {})
    crew = credits.get("crew", [])
    cast = credits.get("cast", [])
    keywords = detalhes.get("keywords", {}).get("keywords", [])

    diretores = [
        pessoa.get("name", "").strip()
        for pessoa in crew
        if pessoa.get("job") == "Director" and pessoa.get("name")
    ]
    elenco_principal = [
        pessoa.get("name", "").strip() for pessoa in cast[:8] if pessoa.get("name")
    ]
    palavras_chave = [kw.get("name", "").strip() for kw in keywords if kw.get("name")]
    paises = [
        p.get("iso_3166_1", "").strip()
        for p in detalhes.get("production_countries", [])
        if p.get("iso_3166_1")
    ]
    produtoras = [
        c.get("name", "").strip()
        for c in detalhes.get("production_companies", [])
        if c.get("name")
    ]
    generos = [
        g.get("name", "").strip() for g in detalhes.get("genres", []) if g.get("name")
    ]

    return {
        "id_tmdb": detalhes.get("id") or dados_lista.get("id"),
        "imdb_id": detalhes.get("imdb_id") or "",
        "titulo": detalhes.get("title") or dados_lista.get("title") or "",
        "titulo_original": detalhes.get("original_title")
        or dados_lista.get("original_title")
        or "",
        "idioma_original": detalhes.get("original_language")
        or dados_lista.get("original_language")
        or "",
        "data_lancamento": detalhes.get("release_date")
        or dados_lista.get("release_date")
        or "",
        "status": detalhes.get("status") or "",
        "duracao_min": detalhes.get("runtime"),
        "classificacao_br": _extrair_certificacao(detalhes, "BR"),
        "orcamento_usd": detalhes.get("budget"),
        "receita_usd": detalhes.get("revenue"),
        "popularidade": detalhes.get("popularity") or dados_lista.get("popularity"),
        "nota_media": (
            detalhes.get("vote_average")
            if detalhes.get("vote_average") is not None
            else dados_lista.get("vote_average")
        ),
        "quantidade_votos": (
            detalhes.get("vote_count")
            if detalhes.get("vote_count") is not None
            else dados_lista.get("vote_count")
        ),
        "generos": "|".join(dict.fromkeys(generos)),
        "paises_producao": "|".join(dict.fromkeys(paises)),
        "produtoras": "|".join(dict.fromkeys(produtoras)),
        "diretores": "|".join(dict.fromkeys(diretores)),
        "elenco_principal": "|".join(dict.fromkeys(elenco_principal)),
        "palavras_chave": "|".join(dict.fromkeys(palavras_chave)),
        "streaming_br": _extrair_streaming(detalhes, "BR"),
        "sinopse": (detalhes.get("overview") or dados_lista.get("overview") or "")
        .replace("\r\n", " ")
        .replace("\n", " ")
        .strip(),
        "tagline": (detalhes.get("tagline") or "").strip(),
    }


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
        resultados = dados.get("results", [])
        for filme in resultados:
            id_filme = filme["id"]
            if id_filme in ids_filmes:
                continue
            filmes.append(filme)
            ids_filmes.add(id_filme)
            if len(filmes) == quantidade:
                return filmes

        if not resultados or pagina >= dados.get("total_pages", 1):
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

    filmes_por_id: dict[int, dict] = {}

    def coletar_intervalo(inicio: date, fim: date) -> None:
        parametros = {
            "primary_release_date.gte": inicio.isoformat(),
            "primary_release_date.lte": fim.isoformat(),
            "sort_by": "primary_release_date.asc",
        }
        primeira_pagina = _consultar_pagina_filmes(parametros, 1)
        total_paginas = primeira_pagina.get("total_pages", 1)
        resultados = primeira_pagina.get("results", [])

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

        for pagina in range(2, min(total_paginas, LIMITE_PAGINAS_TMDB) + 1):
            dados = _consultar_pagina_filmes(parametros, pagina)
            for filme in dados.get("results", []):
                filmes_por_id.setdefault(filme["id"], filme)

    coletar_intervalo(inicio, fim)
    return list(filmes_por_id.values())


def exportar_filmes_csv(
    filmes: Iterable[dict], caminho: str | Path, pausa_seg: float = 0.05
) -> int:
    """Busca detalhes completos dos filmes e exporta para CSV de forma atômica."""
    destino = Path(caminho).resolve()
    destino.parent.mkdir(parents=True, exist_ok=True)
    exportados = 0

    colunas = [
        "id_tmdb",
        "imdb_id",
        "titulo",
        "titulo_original",
        "idioma_original",
        "data_lancamento",
        "status",
        "duracao_min",
        "classificacao_br",
        "orcamento_usd",
        "receita_usd",
        "popularidade",
        "nota_media",
        "quantidade_votos",
        "generos",
        "paises_producao",
        "produtoras",
        "diretores",
        "elenco_principal",
        "palavras_chave",
        "streaming_br",
        "sinopse",
        "tagline",
    ]

    with TemporaryDirectory(dir=destino.parent) as pasta_temporaria:
        arquivo_temporario = Path(pasta_temporaria) / destino.name
        with arquivo_temporario.open("w", encoding="utf-8-sig", newline="") as arquivo:
            escritor = csv.DictWriter(arquivo, fieldnames=colunas)
            escritor.writeheader()

            for filme in filmes:
                id_filme = filme["id"]
                try:
                    detalhes = buscar_detalhes_filme(id_filme)
                except RuntimeError as e:
                    print(f"Erro ao buscar detalhes do filme {id_filme}: {e}")
                    continue

                linha = estruturar_filme(detalhes, dados_lista=filme)
                escritor.writerow(linha)
                exportados += 1

                if pausa_seg > 0:
                    time.sleep(pausa_seg)

        arquivo_temporario.replace(destino)

    return exportados


if __name__ == "__main__":
    if validar_token():
        filmes = buscar_filmes_por_pais("BR", 10000)
        total = exportar_filmes_csv(filmes, "filmes_brasil.csv")
        print(f"Exportação concluída: {total} filmes salvos em filmes_brasil.csv.")
