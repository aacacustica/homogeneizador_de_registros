import csv
import sqlite3

from pathlib import Path
from collections import Counter
from contextlib import closing
from uuid import uuid4

import json

from .finalizador import identificar_salida


def clasificar_duplicado(fila,modalidad):

    if fila[f"datos_distintos_{modalidad}"]: return "discrepante"
    if fila[f"fila_distinta_{modalidad}"]: return "equivalente"

    return "exacto"


def catalogar_duplicados(ruta_indice,ruta_csv):

    ruta_indice = Path(ruta_indice)

    if not ruta_indice.is_file(): raise FileNotFoundError(ruta_indice)

    resumen = Counter()

    acciones = {
        "exacto": "conservar_uno",
        "equivalente": "revisar_metadatos",
        "discrepante": "revisar_discrepancia"
    }

    campos = ["campaign_id","device_id","join_key","modalidad","n_filas","filas_adicionales","tipo_duplicado","accion_propuesta"]

    uri = ruta_indice.resolve().as_uri() + "?mode=ro"

    with closing(sqlite3.connect(uri,uri=True)) as conexion:

        conexion.row_factory = sqlite3.Row

        consulta = conexion.execute("""
            SELECT
                join_key,
                campaign_id,
                device_id,
                n_acustica,
                n_prediccion,
                fila_distinta_acustica,
                fila_distinta_prediccion,
                datos_distintos_acustica,
                datos_distintos_prediccion
            FROM enlaces
            WHERE n_acustica > 1 OR n_prediccion > 1
            ORDER BY join_key
        """)

        with Path(ruta_csv).open("x",encoding='utf-8',newline="") as archivo:

            escritor = csv.DictWriter(archivo,fieldnames=campos)
            escritor.writeheader()

            for fila in consulta:

                for modalidad in ("acustica","prediccion"):

                    cantidad = fila[f"n_{modalidad}"]

                    if cantidad <= 1: continue

                    tipo = clasificar_duplicado(fila,modalidad)

                    escritor.writerow({
                        "campaign_id": fila["campaign_id"],
                        "device_id": fila["device_id"],
                        "join_key": fila["join_key"],
                        "modalidad": modalidad,
                        "n_filas": cantidad,
                        "filas_adicionales": cantidad - 1,
                        "tipo_duplicado": tipo,
                        "accion_propuesta": acciones[tipo]
                    })

                    resumen[tipo] += 1

    return resumen


def leer_catalogo(ruta_catalogo):

    catalogo = {}

    with Path(ruta_catalogo).open(encoding='utf-8',newline="") as archivo:

        lector = csv.DictReader(archivo)

        for fila in lector:

            clave = (fila['join_key'],fila['modalidad'])

            if clave in catalogo: raise ValueError(f"Clave repetida en catálogo")

            catalogo[clave] = fila

    return catalogo


def recuperar_evidencias(origen,ruta_catalogo):

    origen = Path(origen)
    ruta_catalogo = Path(ruta_catalogo)

    catalogo = leer_catalogo(ruta_catalogo)

    esperadas = Counter({clave:int(fila["n_filas"]) for clave,fila in catalogo.items()})

    halladas = Counter()
    resumen = Counter()

    grupos = {
        (fila['campaign_id'],
        fila['device_id'],
        fila['modalidad']) for fila in catalogo.values()
    }

    ruta_evidencias = ruta_catalogo.with_name("evidencias_duplicados.jsonl")
    ruta_temporal = ruta_evidencias.with_suffix(".tmp")

    with ruta_temporal.open("x",encoding='utf-8') as salida:

        for ruta in sorted(origen.rglob("*.csv")):

            campana,dispositivo,rol,hora = identificar_salida(ruta,origen)

            if rol == "acustica_fuente": modalidad = "acustica"
            elif rol == "prediccion_1s": modalidad = "prediccion"
            else: continue

            grupo = (campana,dispositivo,modalidad)

            if grupo not in grupos: continue

            with ruta.open(encoding="utf-8",newline="") as archivo:

                lector = csv.DictReader(archivo)

                for numero,registro in enumerate(lector,start=1):

                    clave = (registro['join_key'],modalidad)

                    if clave not in catalogo: continue

                    duplicado = catalogo[clave]
                    evidencia = {
                        "join_key": registro["join_key"],
                        "modalidad": modalidad,
                        "tipo_duplicado": duplicado["tipo_duplicado"],
                        "archivo_normalizado": ruta.relative_to(origen).as_posix(),
                        "fila_normalizada": numero,
                        "registro": registro
                    }

                    salida.write(json.dumps(evidencia,ensure_ascii=False) + "\n")

                    halladas[clave] += 1
                    resumen[duplicado['tipo_duplicado']] += 1

    if halladas != esperadas: raise RuntimeError(f"El número de filas recuperadas no coincide con el catálogo de duplicados")
    ruta_temporal.replace(ruta_evidencias)

    return resumen,ruta_evidencias
if __name__ == "__main__":

    ruta = input("Ruta de la carpeta de resultados: ")
    origen = Path(ruta.strip().strip('"'))
    salida = origen.parent / (f"resolucion_{origen.name}_{uuid4().hex[:8]}")
    salida.mkdir(exist_ok=False)

    ruta_csv = salida / "catalogo_duplicados.csv"

    resumen = catalogar_duplicados(origen / "indice.sqlite",ruta_csv)

    print("\n--- CATÁLOGO DE DUPLICADOS ---")

    for tipo in ("exacto", "equivalente", "discrepante"):

        print(f"{tipo:<20}{resumen[tipo]:>10,}")

    print(f"{'Total':<20}{sum(resumen.values()):>10,}")
    print(f"\nCatálogo generado: {ruta_csv}")

    resumen_evidencias,ruta_evidencias = recuperar_evidencias(origen,ruta_csv)

    print("\n--- EVIDENCIAS RECUPERADAS ---")

    for tipo in ("exacto", "equivalente", "discrepante"):

        print(f"{tipo:<20}{resumen_evidencias[tipo]:>10,}")

    print(f"{'Total':<20}"f"{sum(resumen_evidencias.values()):>10,}")
    print(f"\nEvidencias guardadas en: {ruta_evidencias}")