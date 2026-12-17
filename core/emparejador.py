import csv
import json
import sqlite3

from pathlib import Path
from collections import Counter, defaultdict
from contextlib import closing
from tempfile import TemporaryDirectory
from uuid import uuid4

from .finalizador import identificar_salida
from .enlace import generar_enlace


COLUMNAS_COMUNES = ("campaign_id","device_id","join_key","recording_key","relative_second","timestamp_nominal")

def agrupar_archivos(origen):

    grupos = defaultdict(lambda: defaultdict(list))

    columnas = {"acustica_fuente": set(),"prediccion_1s":set()}

    for ruta in sorted(origen.rglob("*.csv")):

        campana,dispositivo,rol,hora = identificar_salida(ruta,origen)

        if rol not in columnas: continue

        grupo = ( campana, dispositivo, hora )

        grupos[grupo][rol].append(ruta)

        with ruta.open(encoding='utf-8',newline="") as archivo:

            cabecera = next(csv.reader(archivo),None)

            if not cabecera: raise ValueError(f"CSV sin cabecera: {ruta}")

            if len(cabecera) != len(set(cabecera)): raise ValueError(f"CSV sin cabecera: {ruta}")
            if len(cabecera) != len(set(cabecera)): raise ValueError(f"Columnas duplicadas: {ruta}")
            if not set(COLUMNAS_COMUNES).issubset(cabecera): raise ValueError(f"Columnas ausentes: {ruta}")

            columnas[rol].update(cabecera)
            columnas[rol].update(("archivo_normalizado","fila_normalizada"))

    return grupos,columnas

def leer_registros(rutas,origen):

    claves_vistas = set()

    for ruta in rutas:

        with ruta.open(encoding='utf-8',newline='') as archivo:

            lector = csv.DictReader(archivo,strict=True)

            for numero,registro in enumerate(lector,start=1):

                if None in registro or None in registro.values(): raise ValueError(f"Fila incorrecta: {ruta},{numero}")

                clave = registro['join_key']

                if not clave: continue

                if clave in claves_vistas: raise RuntimeError(f"Clave duplicada encontrada: {clave}")

                claves_vistas.add(clave)

                registro['archivo_normalizado'] = ruta.relative_to(origen).as_posix()

                registro['fila_normalizada'] = numero

                yield registro


def unir_registros(acustica,prediccion):

    resultado = {}

    for columna in COLUMNAS_COMUNES:

        if acustica[columna] != prediccion[columna]: raise ValueError(f"Discordancia en {columna}:"f"{acustica['join_key']}")

        resultado[columna] = acustica[columna]

    clave = resultado['join_key']

    for registro in (acustica,prediccion):

        if generar_enlace(registro)['join_key'] != clave: raise RuntimeError(f"Clave de enlace no reproducible: {clave}")

    for columna,valor in acustica.items():

        if columna not in COLUMNAS_COMUNES: resultado[f"ac_{columna}"] = valor

    for columna,valor in prediccion.items():

        if columna not in COLUMNAS_COMUNES: resultado[f"pred_{columna}"] = valor

    return resultado

def generar_dataset_conjunto(origen,salida):

    origen = Path(origen).resolve()
    salida = Path(salida).resolve()

    if salida.exists(): raise FileExistsError(salida)

    ruta_indice = origen / "indice_depurado.sqlite"
    grupos,columnas = agrupar_archivos(origen)
    cabecera = list(COLUMNAS_COMUNES)

    for rol,prefijo in (("acustica_fuente","ac_"),("prediccion_1s","pred_")): cabecera.extend(prefijo+columna for columna in sorted(columnas[rol]) if columna not in COLUMNAS_COMUNES)

    resumen = Counter()
    obtenidos = Counter()

    uri = ruta_indice.as_uri() + "?mode=ro"

    with closing(sqlite3.connect(uri,uri=True)) as conexion:

        esperados = Counter({(campana,dispositivo):cantidad for campana,dispositivo,cantidad in conexion.execute("""SELECT campaign_id,device_id,COUNT(*) FROM enlaces WHERE n_acustica = 1 AND n_prediccion = 1 GROUP BY campaign_id,device_id""")})

        with TemporaryDirectory(dir=salida.parent) as directorio:
            
            temporal = Path(directorio) / "resultado"
            temporal.mkdir()

            for grupo,archivos in sorted(grupos.items()):

                campana,dispositivo,hora = grupo

                if not (archivos['acustica_fuente'] and archivos['prediccion_1s']): continue

                predicciones = {registro['join_key']: registro for registro in leer_registros(archivos['prediccion_1s'],origen)}

                filas_unidas = []

                for acustica in leer_registros(archivos['acustica_fuente'],origen):

                    clave = acustica['join_key']
                    prediccion = predicciones.pop(clave,None)

                    if prediccion is None: continue

                    cardinalidad = conexion.execute(""" SELECT n_acustica, n_prediccion FROM enlaces WHERE join_key = ?""",(clave,)).fetchone()

                    if cardinalidad != (1,1): raise RuntimeError(f"Enlace no unívoco: {clave}")

                    resultado = unir_registros(acustica,prediccion)
                    filas_unidas.append(resultado)
                    resumen['parejas_generadas'] += 1
                    resumen[prediccion['prediction_status']] += 1
                    obtenidos[(campana,dispositivo)] += 1

                if not filas_unidas: continue

                filas_unidas.sort(key=lambda fila: fila['timestamp_nominal'])

                destino = (temporal / campana / dispositivo / "paired" / f"{hora}_paired.csv")
                destino.parent.mkdir(parents=True,exist_ok=True)

                with destino.open("w",encoding='utf-8',newline="") as archivo:

                    escritor = csv.DictWriter(archivo,fieldnames=cabecera)
                    escritor.writeheader()
                    escritor.writerows(filas_unidas)

                resumen['archivos_csv'] += 1

                print(f"{campana} | {dispositivo} | {hora}" f" | Total:" f"{resumen['parejas_generadas']:,}")

            if esperados != obtenidos: raise RuntimeError(f"El emparejamiento no coincide con el índice. \n" f"Esperados: {esperados}\n" f"Obtenidos: {obtenidos}")

            informe = {
                "criterio_enlace": "join_key_1_a_1",
                **dict(resumen),
                "parejas_por_dispositivo": [{"campaign_id": campana, "device_id": dispositivo, "parejas": cantidad} for (campana,dispositivo),cantidad in sorted(obtenidos.items())]
            }

            with ( temporal / "informe_emparejamiento.json").open("w",encoding='utf-8') as archivo: json.dump(informe,archivo,indent=4,ensure_ascii=False)

            temporal.rename(salida)

    return resumen


if __name__ == "__main__":

    origen = Path(input("Ruta de los datos depurados: ").strip().strip('"'))
    salida = origen.parent / (f"conjunto_{origen.name}_{uuid4().hex[:8]}")
    resumen = generar_dataset_conjunto(origen,salida)

    print("\n--- DATASET CONJUNTO ---")

    for indicador, cantidad in resumen.items(): print(f"{indicador:<35}{cantidad:>12,}")

    print(f"\nResultados guardados en: {salida}")
                

            
        