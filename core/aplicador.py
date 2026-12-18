import csv
import json
import sqlite3

from contextlib import closing
from .resolucion import leer_catalogo
from pathlib import Path
from collections import Counter
from uuid import uuid4

def registrar(referencia,join_key,accion,decisiones):

    clave = (referencia['archivo_normalizado'],int(referencia['fila_normalizada']))

    if clave in decisiones: raise ValueError(f"Decisión duplicada: {clave}")

    decisiones[clave] = {
        "join_key": join_key,
        "source_file": referencia["source_file"],
        "source_record": str(referencia["source_record"]),
        "accion": accion
    }  

    return decisiones

def cargar_decisiones(ruta_resolucion):

    ruta_resolucion = Path(ruta_resolucion)

    decisiones = {}

    with ( ruta_resolucion / "resoluciones_exactas.jsonl").open(encoding='utf-8') as archivo:

        for linea in archivo:

            resolucion = json.loads(linea)
            if resolucion['estado'] != 'resuelto_exacto': raise ValueError(f"Resolución exacta pendiente o desconocida")

            registrar(resolucion['conservar'],resolucion['join_key'],'conservar_exacto',decisiones)

            for referencia in resolucion['excluir_de_entrega']: decisiones = registrar(referencia,resolucion['join_key'],'excluir_exacto',decisiones)


    with( ruta_resolucion / "resoluciones_discrepantes.jsonl").open(encoding='utf-8') as archivo:

        for linea in archivo:

            resolucion = json.loads(linea)

            if resolucion['politica'] != 'excluir_del_enlace_estricto': raise ValueError("Politica desconocida")

            for referencia in resolucion['excluir_de_conjunto_estricto']: decisiones = registrar(referencia,resolucion['join_key'],'excluir_discrepante',decisiones)

    return decisiones


def aplicar_resoluciones(origen,ruta_resolucion,salida):

    origen = Path(origen)
    salida = Path(salida)

    decisiones = cargar_decisiones(ruta_resolucion)

    resumen = Counter()
    aplicadas = set()

    temporal = salida.with_name(salida.name + ".tmp")

    if salida.exists(): raise FileExistsError(salida)

    temporal.mkdir(exist_ok=False)

    for ruta in sorted(origen.rglob("*.csv")):

        relativa = ruta.relative_to(origen)
        destino = temporal / relativa

        destino.parent.mkdir(parents=True,exist_ok=True)

        with ruta.open(encoding='utf-8',newline="") as entrada:

            with destino.open("w",encoding='utf-8',newline="") as archivo_salida:

                lector = csv.reader(entrada)
                escritor = csv.writer(archivo_salida)

                cabecera = next(lector)

                escritor.writerow(cabecera)

                indice_join = cabecera.index("join_key")
                indice_fuente = cabecera.index("source_file")
                indice_registro = cabecera.index("source_record")

                for numero,fila in enumerate(lector,start=1):

                    resumen['filas_leidas'] += 1

                    if len(fila) != len(cabecera): raise ValueError(f"Fila incorrecta: {ruta},{numero}")

                    clave = (relativa.as_posix(),numero)

                    decision = decisiones.get(clave)

                    if decision is not None:

                        if(fila[indice_join] != decision['join_key'] or fila[indice_fuente] != decision['source_file'] or fila[indice_registro] != decision['source_record']): raise RuntimeError(f"Referencia incorrecta: {clave}")

                        aplicadas.add(clave)
                        accion = decision['accion']
                        resumen[accion] +=1

                        if accion.startswith("excluir_"): continue

                    escritor.writerow(fila)
                    resumen['filas_exportadas'] += 1

        resumen['archivos_csv'] += 1

    if aplicadas != set(decisiones): raise RuntimeError(f"No se han aplicado todas las decisiones")

    excluidas = (resumen['excluir_exacto'] + resumen['excluir_discrepante'])

    if resumen['filas_leidas'] != (resumen['filas_exportadas'] + excluidas): raise RuntimeError(f"El balance de registros no coincide")

    resumen['filas_excluidas'] = excluidas

    with (origen / "informe_registros.json").open(encoding='utf-8') as archivo: informe_original = json.load(archivo)

    if resumen['filas_leidas'] != informe_original['filas_exportadas']: raise RuntimeError(f"El recuento no coincide con los datos normalizados. Se han quedado filas sin corregir")

    with (temporal / "informe_aplicacion.json").open("w",encoding='utf-8') as archivo: json.dump(dict(resumen),archivo,indent=4,ensure_ascii=False)

    temporal.rename(salida)

    return resumen
#TODO
def reutilizar_sin_duplicados(origen,ruta_resolucion):

    origen = Path(origen)
    ruta_resolucion = Path(ruta_resolucion)

    catalogo = leer_catalogo(ruta_resolucion / "catalogo_duplicados.csv")
    decisiones = cargar_decisiones(ruta_resolucion)

    if catalogo or decisiones: raise RuntimeError(f"No se pueden reutilizar los datos: existen duplicados o decisiones pendientes.")

    ruta_indice = origen / "indice.sqlite"
    uri = ruta_indice.resolve().as_uri() + "?mode=ro"

    with closing(sqlite3.connect(uri,uri=True)) as conexion:

        duplicados = conexion.execute("""SELECT COUNT(*) FROM enlaces WHERE n_acustica > 1 OR n_prediccion > 1""").fetchone()[0]

        if duplicados != 0: raise RuntimeError(f"El índice contiene {duplicados} claves duplicadas.")

    with (origen / "informe_registros.json").open(encoding='utf-8') as archivo: informe_original = json.load(archivo)

    resumen = {

        "filas_reutilizadas": informe_original['filas_exportadas'],
        "filas_exportadas": informe_original['filas_exportadas'],
        "archivos_csv": informe_original['archivos_csv'],
        "filas_excluidas": 0
    }

    informe = {

        "modo_aplicacion": "reutilizacion_sin_duplicados",
        **resumen
    }

    with (origen / "informe_aplicacion.json").open("x",encoding='utf-8') as archivo: json.dump(informe,archivo,indent=4,ensure_ascii=False)

    return resumen

if __name__ == "__main__":

    origen = Path(input("Ruta de los datos normalizados: ").strip().strip('"'))
    ruta_resolucion = Path(input("Ruta de las resoluciones: ").strip().strip('"'))
    catalogo = leer_catalogo(ruta_resolucion/"catalogo_duplicados.csv")

    if not catalogo:

        print(f"\nNo existen duplicados catalogados.")
        print(f"Reutilizando los datos normalizados...")

        salida = origen
        resumen = reutilizar_sin_duplicados(origen,ruta_resolucion)
    else:

        salida = origen.parent / (f"depurado_{origen.name}_{uuid4().hex[:8]}")
        resumen = aplicar_resoluciones(origen,ruta_resolucion,salida)

    print("\n--- APLICACIÓN DE RESOLUCIONES ---")

    for indicador, cantidad in resumen.items(): print(f"{indicador:<30}{cantidad:>12,}")

    print(f"\nResultados guardados en: {salida}")
                