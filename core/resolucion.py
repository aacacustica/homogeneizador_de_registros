import csv
import sqlite3

from pathlib import Path
from collections import Counter
from contextlib import closing
from uuid import uuid4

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