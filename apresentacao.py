import os
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns


def carregar_dados(caminho_csv: str) -> pd.DataFrame:
    """Lê um CSV e retorna o DataFrame."""
    return pd.read_csv(caminho_csv)


def preparar_paises(caminho_paises: str) -> pd.DataFrame:
    """Prepara os dados consolidados de países e cria colunas em escala log10."""
    df = carregar_dados(caminho_paises)

    # Usa a mesma prioridade de PIB do tratar_dados_paises.py
    df["pib_usd"] = (
        df["fmi_pib_usd"]
        .fillna(df["banco_mundial_pib_usd"])
        .fillna(df["nacoes_unidas_pib_usd"])
    )

    for col in ["pib_usd", "populacao", "area_km2"]:
        df[f"log_{col}"] = np.log10(df[col].where(df[col] > 0))

    return df


def preparar_filmes(caminho_filmes: str) -> pd.DataFrame:
    """Filtra filmes com votos e extrai ano, quantidade de gêneros e países."""
    df = carregar_dados(caminho_filmes)

    # Filmes sem votos recebem nota 0.0 no TMDB e distorcem as distribuições
    df = df[df["quantidade_votos"] > 0].copy()

    df["ano"] = pd.to_datetime(df["data_lancamento"], errors="coerce").dt.year
    df["qtd_generos"] = (
        df["generos"]
        .fillna("")
        .apply(lambda texto: len([g for g in texto.split("|") if g]))
    )
    df["qtd_paises"] = (
        df["paises_producao"]
        .fillna("")
        .apply(lambda texto: len([p for p in texto.split("|") if p]))
    )
    df["log_votos"] = np.log10(df["quantidade_votos"])

    return df


def exibir_correlacoes(df: pd.DataFrame, colunas: list, titulo: str) -> None:
    """Imprime as matrizes de correlação de Pearson e Spearman no terminal."""
    print(f"\n=== {titulo} ===")
    print("Pearson:")
    print(df[colunas].corr(method="pearson").round(4))
    print("\nSpearman:")
    print(df[colunas].corr(method="spearman").round(4))


def plotar_boxplots_paises(df_paises: pd.DataFrame, pasta_saida: str) -> None:
    """Gera os boxplots de PIB, população e área dos países."""
    fig, axes = plt.subplots(1, 3, figsize=(15, 5))

    colunas = [
        ("log_pib_usd", "PIB (log10 USD)"),
        ("log_populacao", "População (log10)"),
        ("log_area_km2", "Área (log10 km²)"),
    ]

    for ax, (col, titulo) in zip(axes, colunas):
        sns.boxplot(y=df_paises[col].dropna(), ax=ax, color="#4C72B0")
        ax.set_title(titulo)
        ax.set_ylabel("Escala log10")

    plt.suptitle("Distribuição dos Indicadores dos Países (Boxplots)")
    plt.tight_layout()
    plt.savefig(os.path.join(pasta_saida, "boxplot_paises.png"), dpi=150)
    plt.close()

    # Boxplot do PIB por região
    df_regiao = df_paises.dropna(subset=["regiao", "log_pib_usd"])
    plt.figure(figsize=(10, 5))
    sns.boxplot(data=df_regiao, x="regiao", y="log_pib_usd")
    plt.title("PIB por Região (Boxplot em log10 USD)")
    plt.xlabel("Região")
    plt.ylabel("PIB (log10 USD)")
    plt.xticks(rotation=20)
    plt.tight_layout()
    plt.savefig(os.path.join(pasta_saida, "boxplot_pib_regiao.png"), dpi=150)
    plt.close()


def plotar_boxplots_filmes(
    df_brasil: pd.DataFrame,
    df_geral: pd.DataFrame,
    df_resumo: pd.DataFrame,
    pasta_saida: str,
) -> None:
    """Gera os boxplots de notas, votos e gêneros dos filmes."""
    # Amostra para evitar lentidão na plotagem da base completa
    amostra_geral = df_geral.sample(min(len(df_geral), 25000), random_state=42)

    comparativo = pd.concat(
        [
            df_brasil[["nota_media", "log_votos"]].assign(base="Filmes Brasil"),
            amostra_geral[["nota_media", "log_votos"]].assign(
                base="2015-2026 (amostra)"
            ),
        ],
        ignore_index=True,
    )

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    sns.boxplot(data=comparativo, x="base", y="nota_media", ax=axes[0])
    axes[0].set_title("Nota Média (TMDB)")
    axes[0].set_xlabel("")
    axes[0].set_ylabel("Nota")

    sns.boxplot(data=comparativo, x="base", y="log_votos", ax=axes[1])
    axes[1].set_title("Quantidade de Votos (log10)")
    axes[1].set_xlabel("")
    axes[1].set_ylabel("Votos (log10)")

    plt.suptitle("Comparação de Notas e Votos (Boxplots)")
    plt.tight_layout()
    plt.savefig(os.path.join(pasta_saida, "boxplot_filmes_comparativo.png"), dpi=150)
    plt.close()

    # Boxplot da nota média por gênero usando o resumo do Brasil
    resumo_ordenado = df_resumo.sort_values("nota_media", ascending=False)
    plt.figure(figsize=(12, 5))
    sns.boxplot(data=resumo_ordenado, x="genero", y="nota_media", color="#55A868")
    plt.title("Nota Média por Gênero - Brasil")
    plt.xlabel("Gênero")
    plt.ylabel("Nota Média")
    plt.xticks(rotation=35, ha="right")
    plt.tight_layout()
    plt.savefig(os.path.join(pasta_saida, "boxplot_genero_brasil.png"), dpi=150)
    plt.close()


def plotar_correlacoes(df_paises: pd.DataFrame, pasta_saida: str) -> None:
    """Gera heatmap de correlação e gráfico de dispersão entre população e PIB."""
    cols_corr = [
        "fmi_pib_usd",
        "banco_mundial_pib_usd",
        "nacoes_unidas_pib_usd",
        "populacao",
        "area_km2",
    ]
    matriz_spearman = df_paises[cols_corr].corr(method="spearman")

    plt.figure(figsize=(8, 6))
    sns.heatmap(
        matriz_spearman, annot=True, fmt=".2f", cmap="coolwarm", vmin=-1, vmax=1
    )
    plt.title("Correlação de Spearman - Países")
    plt.tight_layout()
    plt.savefig(os.path.join(pasta_saida, "heatmap_correlacao_paises.png"), dpi=150)
    plt.close()

    # Dispersão entre população e PIB em escala log10
    df_disp = df_paises.dropna(subset=["log_populacao", "log_pib_usd"])
    plt.figure(figsize=(8, 5))
    sns.regplot(
        data=df_disp,
        x="log_populacao",
        y="log_pib_usd",
        scatter_kws={"alpha": 0.6},
        line_kws={"color": "red"},
    )
    plt.title("População vs. PIB (Escala log10)")
    plt.xlabel("População (log10)")
    plt.ylabel("PIB (log10 USD)")
    plt.tight_layout()
    plt.savefig(os.path.join(pasta_saida, "dispersao_populacao_pib.png"), dpi=150)
    plt.close()


def gerar_apresentacao(pasta_saida: str = "graficos") -> None:
    """Executa as análises de correlação e salva todos os gráficos."""
    os.makedirs(pasta_saida, exist_ok=True)
    sns.set_theme(style="whitegrid")

    df_paises = preparar_paises("paises_consolidado.csv")
    df_brasil = preparar_filmes("filmes_brasil.csv")
    df_geral = preparar_filmes("filmes_2015_2026.csv")
    df_resumo = carregar_dados("resumo_filmes_genero.csv")

    exibir_correlacoes(
        df_paises,
        [
            "fmi_pib_usd",
            "banco_mundial_pib_usd",
            "nacoes_unidas_pib_usd",
            "populacao",
            "area_km2",
        ],
        "Países Consolidado",
    )
    exibir_correlacoes(
        df_brasil,
        ["nota_media", "quantidade_votos", "ano", "qtd_generos", "qtd_paises"],
        "Filmes Brasil (votos > 0)",
    )
    exibir_correlacoes(
        df_geral,
        ["nota_media", "quantidade_votos", "ano", "qtd_generos", "qtd_paises"],
        "Filmes 2015-2026 (votos > 0)",
    )
    exibir_correlacoes(
        df_resumo,
        ["nota_media", "nota_mediana", "votos_media", "votos_mediana", "total_filmes"],
        "Resumo por Gênero (Brasil)",
    )

    plotar_boxplots_paises(df_paises, pasta_saida)
    plotar_boxplots_filmes(df_brasil, df_geral, df_resumo, pasta_saida)
    plotar_correlacoes(df_paises, pasta_saida)

    print(f"\nGráficos salvos na pasta '{pasta_saida}'.")


if __name__ == "__main__":
    gerar_apresentacao()
