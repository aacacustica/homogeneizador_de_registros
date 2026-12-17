import csv
import json
import sqlite3

from pathlib import Path
from collections import Counter
from contextlib import closing
from tempfile import TemporaryDirectory

from .finalizador import identificar_salida
from .calidad import resumen_enlaces

def crear_indice_depurado(conexion):

    conexion.execute("""
        CREATE TABLE enlaces (

            join_key TEXT PRIMARY KEY,

            campaign_id TEXT NOT NULL,
            device_id TEXT NOT NULL,

            n_acustica INTEGER NOT NULL,
            n_prediccion INTEGER NOT NULL

        )
    """)


def insertar_lote(conexion, lote):

    if not lote:
        return

    with conexion:

        conexion.executemany("""
            INSERT INTO enlaces (
                join_key,
                campaign_id,
                device_id,
                n_acustica,
                n_prediccion
            )

            VALUES (?, ?, ?, ?, ?)

            ON CONFLICT(join_key)

            DO UPDATE SET

                n_acustica =
                    n_acustica + excluded.n_acustica,

                n_prediccion =
                    n_prediccion + excluded.n_prediccion

        """, lote)

    lote.clear()

def reconstruir_indice(origen,tamano_lote=50000):

    origen = Path(origen)

    if tamano_lote <= 0: raise ValueError(f"Tamaño de lote incorrecto")

    ruta_indice = origen / "indice_depurado.sqlite"

    if ruta_indice.exists(): raise FileExistsError(ruta_indice)

    with ( origen / "informe_aplicacion.json").open(encoding='utf-8') as archivo: informe = json.load(archivo)

    resumen = Counter()
    lote = []

    with TemporaryDirectory(dir=origen) as directorio:

        temporal = Path(directorio) / "indice.sqlite"

        with closing(sqlite3.connect(temporal)) as conexion:

            conexion.row_factory = sqlite3.Row

            crear_indice_depurado(conexion)

            for ruta in sorted(origen.rglob("*.csv")):

                campana,dispositivo,rol,hora = identificar_salida(ruta,origen)
                resumen['archivos_csv'] += 1

                with ruta.open(encoding='utf-8',newline="") as archivo:

                    lector = csv.DictReader(archivo,strict=True)

                    for numero,registro in enumerate(lector,start=1):
                        
                        resumen['filas_leidas'] += 1
                        resumen[rol] += 1

                        if (registro['campaign_id'] != campana or registro['device_id'] != dispositivo): raise ValueError(f"Identificador incorrecto: " f"{ruta}, fila {numero}")

                        if rol == "prediccion_resumen": 
                            resumen['filas_resumen'] += 1
                            continue

                        clave = registro['join_key']

                        if not clave:

                            resumen['filas_sin_clave'] += 1
                            continue

                        prefijo = f"{campana}|{dispositivo}|"

                        if not clave.startswith(prefijo): raise ValueError(f"Clave incorrecta: {clave}")

                        lote.append((clave,campana,dispositivo,int(rol=="acustica_fuente"),int(rol=="prediccion_1s")))

                        resumen['filas_indexadas'] += 1

                        if len(lote) >= tamano_lote:

                            insertar_lote(conexion,lote)
                            print("Filas indexadas: "f"{resumen['filas_indexadas']:,}")

            insertar_lote(conexion,lote)

            if(resumen['filas_leidas'] != informe['filas_exportadas']): raise RuntimeError(f"El número de filas no coincide con el informe.")
            if(resumen['archivos_csv'] != informe['archivos_csv']): raise RuntimeError(f"El número de CSV no coincide con el informe.")

            total_indice = conexion.execute("""SELECT COALESCE(SUM(n_acustica+n_prediccion),0) FROM enlaces""").fetchone()[0]

            if total_indice != resumen['filas_indexadas']: raise RuntimeError(f"El recuento del índice no coincide")

            if resumen['filas_leidas'] != (total_indice + resumen['filas_sin_clave'] + resumen['filas_resumen']): raise RuntimeError("Balance de registros incorrecto")

            integridad = conexion.execute("PRAGMA quick_check").fetchall()

            if [fila[0] for fila in integridad] != ['ok']: raise RuntimeError(f"Error de integridad en SQLite")

            resultados = [dict(fila) for fila in resumen_enlaces(conexion)]

        temporal.rename(ruta_indice)

    return resumen,resultados,ruta_indice


if __name__ == "__main__":

    origen = input(
        "Ruta de los datos depurados: "
    ).strip().strip('"')

    resumen, resultados, ruta = reconstruir_indice(origen)

    print("\n--- RECONSTRUCCIÓN DEL ÍNDICE ---")

    for indicador, cantidad in resumen.items(): print(f"{indicador:<30}{cantidad:>12,}")

    print("\n--- AUDITORÍA DE ENLACES DEPURADOS ---")

    for resultado in resultados:

        print()

        for indicador, valor in resultado.items(): print(f"{indicador:<30}{valor}")

            
    print(f"\nÍndice generado: {ruta}")