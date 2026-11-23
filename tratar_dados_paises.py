import re
import numpy as np
import pandas as pd


def limpar_nota_rodape(valor):
    if pd.isna(valor):
        return ""
    return re.sub(r"\[[^\]]*\]", "", str(valor)).strip()


def converter_pib_milhoes(valor):
    texto = limpar_nota_rodape(valor)
    if not texto or texto in {"—", "-", "nan", "None"}:
        return np.nan
    try:
        valor_em_milhao = float(texto.replace(",", ""))
        return valor_em_milhao * 1000000
    except ValueError:
        return np.nan


def converter_ano(valor):
    texto = limpar_nota_rodape(valor)
    match = re.search(r"\b(19\d{2}|20\d{2})\b", texto)
    return float(match.group(1)) if match else np.nan


def realinhar_linha_pib(row: pd.Series):
    valores = [
        row["fmi_estimativa_dolar"],
        row["fmi_ano"],
        row["banco_mundial_estimativa_dolar"],
        row["banco_mundial_ano"],
        row["nacoes_unidas_estimativa_dolar"],
        row["nacoes_unidas_ano"],
    ]

    if str(valores[0]).strip() == "—" and "," in str(valores[1]):
        fmi_estimativa, fmi_ano = np.nan, np.nan
        bm_estimativa, bm_ano = valores[1], valores[2]
        onu_estimativa, onu_ano = valores[3], valores[4]
    elif (
        str(valores[0]).strip() == "—"
        and str(valores[1]).strip() == "—"
        and pd.isna(valores[4])
        and pd.isna(valores[5])
    ):
        fmi_estimativa, fmi_ano = np.nan, np.nan
        bm_estimativa, bm_ano = np.nan, np.nan
        onu_estimativa, onu_ano = valores[2], valores[3]
    elif str(valores[2]).strip() == "—" and "," in str(valores[3]):
        fmi_estimativa, fmi_ano = valores[0], valores[1]
        bm_estimativa, bm_ano = np.nan, np.nan
        onu_estimativa, onu_ano = valores[3], valores[4]
    else:
        fmi_estimativa, fmi_ano, bm_estimativa, bm_ano, onu_estimativa, onu_ano = valores

    return pd.Series(
        [fmi_estimativa, fmi_ano, bm_estimativa, bm_ano, onu_estimativa, onu_ano],
        index=[
            "fmi_pib_usd",
            "fmi_ano",
            "banco_mundial_pib_usd",
            "banco_mundial_ano",
            "nacoes_unidas_pib_usd",
            "nacoes_unidas_ano",
        ],
    )


def tratar_pib(caminho_pib: str):
    df = pd.read_csv(caminho_pib)
    df["pais"] = df["pais"].str.strip()
    df["regiao"] = df["regiao"].str.strip().replace({"Africa": "África"})

    colunas_corrigidas = df.apply(realinhar_linha_pib, axis=1)
    df_tratado = pd.concat([df[["pais", "regiao"]], colunas_corrigidas], axis=1)

    for col in ["fmi_pib_usd", "banco_mundial_pib_usd", "nacoes_unidas_pib_usd"]:
        df_tratado[col] = df_tratado[col].apply(converter_pib_milhoes).astype("float64")

    for col in ["fmi_ano", "banco_mundial_ano", "nacoes_unidas_ano"]:
        df_tratado[col] = df_tratado[col].apply(converter_ano).astype("Int64")

    return df_tratado


def tratar_populacao(caminho_pop: str):
    df = pd.read_csv(caminho_pop)
    df["pais"] = df["pais"].str.strip()
    df["populacao"] = pd.to_numeric(df["populacao"], errors="coerce")
    df["area_km2"] = pd.to_numeric(df["area_km2"], errors="coerce")

    df = df.groupby("pais", as_index=False).agg({"populacao": "sum", "area_km2": "sum"})
    df["populacao"] = df["populacao"].astype("Int64")
    df["area_km2"] = df["area_km2"].astype("float64")

    return df


def consolidar_dados(caminho_pib: str, caminho_pop: str, how: str = "outer"):
    df_pib = tratar_pib(caminho_pib)
    df_populacao = tratar_populacao(caminho_pop)

    df_final = pd.merge(df_pib, df_populacao, on="pais", how=how)

    pop_float = df_final["populacao"].astype("float64")
    area_float = df_final["area_km2"].astype("float64")

    pib_ref_milhoes = (
        df_final["fmi_pib_usd"]
        .fillna(df_final["banco_mundial_pib_usd"])
        .fillna(df_final["nacoes_unidas_pib_usd"])
    )

    return df_final


if __name__ == "__main__":
    df_consolidado = consolidar_dados("pib_paises.csv", "paises_populacao_area.csv", how="outer")
    df_consolidado.to_csv("paises_consolidado.csv", index=False, encoding="utf-8")

    print(f"Linhas consolidadas: {len(df_consolidado)}")
    print(df_consolidado.dtypes)
    
