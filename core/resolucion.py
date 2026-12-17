import csv
import sqlite3

from pathlib import Path
from collections import Counter, defaultdict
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


def obtener_contenido_comparable(registro):

    campos_trazabilida = {"source_file","source_record","csv_recovered"}

    return {clave:valor for clave,valor in registro.items() if clave not in campos_trazabilida}

def obtener_referencia(evidencia):

    registro = evidencia['registro']

    return {
        "archivo_normalizado": evidencia['archivo_normalizado'],
        "fila_normalizada": evidencia['fila_normalizada'],
        "source_file": registro['source_file'],
        "source_record": registro['source_record'],
        "csv_recovered": registro['csv_recovered']
    }

def resolver_exactos(ruta_catalogo,ruta_evidencias):

    ruta_evidencias = Path(ruta_evidencias)
    catalogo = leer_catalogo(ruta_catalogo)

    exactos = {clave: fila for clave,fila in catalogo.items() if fila['tipo_duplicado'] == "exacto"}

    grupos = defaultdict(list)
    resumen = Counter()

    with ruta_evidencias.open(encoding='utf-8') as archivo:

        for linea in archivo:

            evidencia = json.loads(linea)
            clave = (evidencia['join_key'],evidencia['modalidad'])

            if clave in exactos:grupos[clave].append(evidencia)

    esperadas = Counter({clave:int(fila['n_filas']) for clave,fila in exactos.items()})
    halladas = Counter({clave:len(filas) for clave,filas in grupos.items()})

    if esperadas != halladas: raise RuntimeError(f"Las evidencias no coinciden con el catálogo")

    ruta_resoluciones = ruta_evidencias.with_name("resoluciones_exactas.jsonl")

    with ruta_resoluciones.open("x",encoding='utf-8') as salida:

        for clave, filas in sorted(grupos.items()): 

            contenido = obtener_contenido_comparable(filas[0]["registro"])
            coinciden = all(obtener_contenido_comparable(fila['registro']) == contenido for fila in filas)
            referencias = [obtener_referencia(fila) for fila in filas]
            referencias.sort(key=lambda ref:(ref['source_file'],int(ref['source_record']),ref['archivo_normalizado'],ref['fila_normalizada']))

            if coinciden:

                estado = "resuelto_exacto"
                conservar = referencias[0]
                excluir = referencias[1:]

                resumen['resueltos'] += 1
                resumen['filas_a_excluir'] += len(excluir)

            else:

                estado = "pendiente_verificación"
                conservar = None
                excluir = []

                resumen['pendientes'] += 1

            resolucion = {
                "join_key":clave[0],
                "modalidad": clave[1],
                "estado": estado,
                "conservar": conservar,
                "excluir_de_entrega": excluir,
                "registros_originales": referencias
            }

            salida.write(json.dumps(resolucion,ensure_ascii=False) + "\n") 
    
    return resumen,ruta_resoluciones     

def clasificar_conflicto(filas,modalidad):

    estados_validos = {'con_resultados',"sin_prediccion_valida"}

    if modalidad == "acustica": return "mediciones_acusticas_distintas"

    registros = [fila['registro'] for fila in filas]
    estados = {registro['prediction_status'] for registro in registros}
    clases = {tuple(json.loads(registro['classes'])) for registro in registros}
    probabilidades = {tuple(json.loads(registro['probabilities'])) for registro in registros}

    if not estados.issubset(estados_validos): return "prediccion_no_comparable"

    if ("con_resultados" in estados and "sin_prediccion_valida" in estados): return "valida_y_sin_prediccion_valida"
    if (len(clases) > 1): return "clases distintas"
    if (len(probabilidades) > 1): return "misma_clase_diferente_probabilidad"

    return "otras_discrepancias"


def analizar_discrepantes(ruta_catalogo,ruta_evidencias):

    ruta_evidencias = Path(ruta_evidencias)
    catalogo = leer_catalogo(ruta_catalogo)

    discrepantes = {clave: fila for clave,fila in catalogo.items() if fila['tipo_duplicado'] == 'discrepante'}
    grupos = defaultdict(list)
    resumen = Counter()

    with ruta_evidencias.open(encoding='utf-8') as archivo:

        for linea in archivo:

            evidencia = json.loads(linea)
            clave = (evidencia['join_key'],evidencia['modalidad'])

            if clave in discrepantes: grupos[clave].append(evidencia)

    esperadas = Counter({clave: int(fila['n_filas']) for clave,fila in discrepantes.items()})
    halladas = Counter({clave:len(filas) for clave,filas in grupos.items()})

    if esperadas != halladas: raise RuntimeError(f"Las evidencias discrepantes no coinciden con el catálogo.")

    ruta_conflictos = ruta_evidencias.with_name("conflictos_discrepantes.jsonl")

    with ruta_conflictos.open("x",encoding='utf-8') as salida:

        for clave, filas in sorted(grupos.items()):

            tipo = clasificar_conflicto(filas,clave[1])
            
            conflicto = {
                "join_key": clave[0],
                "modalidad": clave[1],
                "tipo_conflicto": tipo,
                "estado": "pendiente_resolucion",
                "alternativas": filas
            }

            salida.write(json.dumps(conflicto,ensure_ascii=False) + "\n")
            resumen[tipo] += 1

    return resumen,ruta_conflictos


def establecer_politica_discrepantes(ruta_conflictos):

    ruta_conflictos = Path(ruta_conflictos)
    ruta_resoluciones = ruta_conflictos.with_name("resoluciones_discrepantes.jsonl")

    resumen = Counter()

    with ruta_conflictos.open(encoding='utf-8') as archivo:

        with ruta_resoluciones.open('x',encoding='utf-8') as salida:

            for linea in archivo: 

                conflicto = json.loads(linea)
                alternativas = conflicto['alternativas']
                referencias = [obtener_referencia(fila) for fila in alternativas]
                clases_consenso = None

                if conflicto['modalidad'] == 'prediccion':

                    registros = [fila['registro'] for fila in alternativas]
                    clases = [json.loads(registro['classes'])for registro in registros]

                    todas_validas = all(registro['prediction_status'] == 'con_resultados' for registro in registros)
                    mismas_clases = all(clase == clases[0] for clase in clases)

                    if todas_validas and mismas_clases and clases[0]:
                        clases_consenso = clases[0]
                        resumen['consenso_clase'] += 1

                resolucion = {
                    "join_key": conflicto["join_key"],
                    "modalidad": conflicto["modalidad"],
                    "tipo_conflicto": conflicto["tipo_conflicto"],
                    "estado": "pendiente_revision",
                    "politica": "excluir_del_enlace_estricto",
                    "clases_consenso": clases_consenso,
                    "conservar": None,
                    "excluir_de_conjunto_estricto": referencias
                }

                salida.write(json.dumps(resolucion,ensure_ascii=False) + "\n")
                resumen['claves_en_cuarentena'] += 1
                resumen['filas_en_cuarentena'] += len(referencias)
    
    return resumen,ruta_resoluciones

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

    resumen_resolucion,ruta_resoluciones = resolver_exactos(ruta_csv,ruta_evidencias)

    print("\n--- RESOLUCIÓN DE DUPLICADOS EXACTOS ---")

    for indicador in ("resueltos","pendientes","filas_a_excluir"): print(f"{indicador:<25}"f"{resumen_resolucion[indicador]:>10,}")
        
    print(f"\nResoluciones guardadas en: {ruta_resoluciones}")

    resumen_conflictos,ruta_conflictos = analizar_discrepantes(ruta_csv,ruta_evidencias)

    print("\n--- ANÁLISIS DE CONFLICTOS ---")

    for tipo, cantidad in sorted(resumen_conflictos.items()): print(f"{tipo:<45}{cantidad:>10,}")

    print(f"{'Total':<45}"f"{sum(resumen_conflictos.values()):>10,}")
    print(f"\nConflictos guardados en: {ruta_conflictos}")

    resumen_politica,ruta_politica = establecer_politica_discrepantes(ruta_conflictos)

    print("\n--- POLÍTICA DE RESOLUCIÓN ---")


    for indicador, cantidad in resumen_politica.items():

        print(f"{indicador:<30}{cantidad:>10,}")

        print(f"\n Política guardado en: {ruta_politica}")

    