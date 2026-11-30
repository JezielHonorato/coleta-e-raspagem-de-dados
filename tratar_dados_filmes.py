import pandas as pd


def carregar_filmes(caminho_csv: str) -> pd.DataFrame:
    """Lê o CSV gerado por exportar_filmes_csv e separa países e gêneros."""
    df = pd.read_csv(caminho_csv)

    # Filmes sem nenhum voto recebem nota 0.0 no TMDB, o que puxaria as
    # médias e medianas para baixo. Por isso, mantemos só os que têm votos.
    df = df[df["quantidade_votos"] > 0]

    # Um filme pode ter vários países e gêneros, separados por "|".
    # Transformamos o texto em lista e usamos explode para criar uma linha
    # para cada combinação de país e gênero do filme.
    df["pais"] = df["paises_producao"].str.split("|")
    df["genero"] = df["generos"].str.split("|")
    df = df.explode("pais").explode("genero")

    # Remove as linhas de filmes sem país ou sem gênero.
    df = df.dropna(subset=["pais", "genero"])

    return df


def resumir_por_genero(df: pd.DataFrame) -> pd.DataFrame:
    """Calcula as estatísticas de cada gênero em cada país (uma linha por par)."""
    resumo = df.groupby(["pais", "genero"], as_index=False).agg(
        primeiro_lancamento=("data_lancamento", "min"),
        ultimo_lancamento=("data_lancamento", "max"),
        nota_media=("nota_media", "mean"),
        nota_mediana=("nota_media", "median"),
        votos_media=("quantidade_votos", "mean"),
        votos_mediana=("quantidade_votos", "median"),
        total_filmes=("id_tmdb", "count"),
    )

    # Arredonda as médias e medianas para duas casas decimais.
    return resumo.round(2)


def gerar_resumo_filmes(
    caminho_entrada: str, caminho_saida: str, pais: str
) -> pd.DataFrame:
    """Lê o CSV de filmes, calcula o resumo de um país e salva em um novo CSV."""
    filmes = carregar_filmes(caminho_entrada)

    # Depois do explode, cada linha tem um único país. Assim, um filme feito
    # por BR|US entra no resumo do Brasil, mas os Estados Unidos ficam de fora.
    filmes = filmes[filmes["pais"] == pais]

    resumo = resumir_por_genero(filmes)
    resumo.to_csv(caminho_saida, index=False, encoding="utf-8")
    return resumo


if __name__ == "__main__":
    resumo = gerar_resumo_filmes(
        "filmes_brasil.csv", "resumo_filmes_genero.csv", pais="BR"
    )
    print(f"Linhas no resumo: {len(resumo)}")
    print(resumo.head())
