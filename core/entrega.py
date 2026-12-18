import json

from pathlib import Path
from collections import Counter

from .finalizador import identificar_salida


def aux_agregar_ruta(ruta,destino,plan,resumen,rol):

    ruta = Path(ruta)

    if not ruta.is_file(): raise FileNotFoundError(ruta)

    destino = str(destino)

    if destino in plan: raise ValueError(f"Destino duplicado: {destino}")

    plan[destino] = {
        'origen': ruta,
        'rol': rol
    }

    resumen[rol] += 1

    return plan,resumen
def leer_informe(ruta):

    ruta = Path(ruta)

    if not ruta.is_file(): raise FileNotFoundError(ruta)

    with ruta.open(encoding='utf-8') as archivo: return json.load(archivo)

def planificar_entrega(campana,normalizado,depurado,emparejado,espectral,resolucion):


    campana = str(campana)

    normalizado = Path(normalizado)
    depurado = Path(depurado)
    emparejado = Path(emparejado)
    espectral = Path(espectral)
    resolucion = Path(resolucion)

    if not (depurado / 'informe_aplicacion.json').is_file(): raise FileNotFoundError(f"No es una carpeta depurada válida: {depurado.resolve()}")

    plan = {}

    resumen = Counter()

    for ruta in sorted(depurado.rglob('*.csv')):

        identificador,dispositivo,rol,hora = (identificar_salida(ruta,depurado))

        if identificador != campana: raise ValueError(f"Campaña incorrecta: {ruta}")

        carpetas = {
            "acustica_fuente": "acoustics",
            "prediccion_1s": "predictions",
            "prediccion_resumen":"predictions_summary"
        }

        destino = (Path(campana) / dispositivo / carpetas[rol] / ruta.name)

        plan,resumen = aux_agregar_ruta(ruta,destino.as_posix(),plan,resumen,rol)

    for ruta in sorted(espectral.rglob("*.csv")):

        relativa = ruta.relative_to(espectral)
        identificador,dispositivo,carpeta,nombre = (relativa.parts)

        if identificador != campana: raise ValueError(f"Campaña incorrecta: {ruta}")

        if carpeta != 'paired': raise ValueError(f"Carpeta inesperada: {ruta}")

        plan,resumen = aux_agregar_ruta(ruta,relativa.as_posix(),plan,resumen,"paired")
                
    informes = {
        "normalizacion" :  ( normalizado, ["informe_registros.json","continuidad.json","huecos_nominales.json","incidencias.jsonl"]),
        "resolucion": (resolucion, ['catalogo_duplicados.csv',"evidencias_duplicados.jsonl","resoluciones_exactas.jsonl","conflictos_discrepantes.jsonl","resoluciones_discrepantes.jsonl"]),
        'depuracion' : (depurado, ['informe_aplicacion.json']),
        "emparejamiento": (emparejado, ['informe_emparejamiento.json']),
        "espectral": (espectral,['informe_espectral.json']),
        "temporal": (espectral,['informe_referencia_temporal.json'])
    }

    for categoria, (origen,nombres) in informes.items():

        for nombre in nombres:

            destino = ( Path(campana) / "auditoria" / categoria / nombre )
            plan,resumen = aux_agregar_ruta(origen / nombre, destino.as_posix(),plan,resumen,"auditoria")


    return plan,resumen


def validar_plan(resumen,normalizado,depurado,emparejado,espectral):

    informe_original = leer_informe( Path(normalizado) / 'informe_registros.json' )
    informe_depurado = leer_informe( Path(depurado) / 'informe_aplicacion.json' )
    informe_emparejado = leer_informe( Path(emparejado) / 'informe_emparejamiento.json' )
    informe_espectral = leer_informe( Path(espectral) / 'informe_espectral.json' )
    informe_temporal = leer_informe( Path(espectral) / 'informe_referencia_temporal.json' )

    independientes = ( resumen['acustica_fuente'] + resumen['prediccion_1s'] + resumen['prediccion_resumen'])

    if independientes != informe_depurado['archivos_csv']: raise RuntimeError(f"Faltan archivos independientes.")
    if resumen['paired'] != informe_espectral['archivos_csv']: raise RuntimeError(f"Faltan archivos emparejados.")
    if informe_original['filas_exportadas'] != ( informe_depurado['filas_exportadas'] + informe_depurado['filas_excluidas'] ): raise RuntimeError(f"Balance de depuración incorrecto.")
    if not (informe_emparejado['parejas_generadas'] == informe_espectral['filas_exportadas'] == informe_temporal['filas_leidas'] ): raise RuntimeError(f"Balance de registros emparejados incorrecto.")

    return True


if __name__ == '__main__':

    campana = input("Campaña: ").strip()

    normalizado = input("Carpeta normalizada: ").strip().strip('"')
    depurado = input("Carpeta depurada: ").strip().strip('"') or normalizado
    emparejado = input("Carpeta emparejada: ").strip().strip('"')
    espectral = input("Carpeta espectral: ").strip().strip('"')
    resolucion = input("Carpeta de resoluciones: ").strip().strip('"')

    plan,resumen = planificar_entrega(campana,normalizado,depurado,emparejado,espectral,resolucion)
    validar_plan(resumen,normalizado,depurado,emparejado,espectral)

    print("\n--- PLAN DE ENTREGA ---")

    for rol, cantidad in resumen.items():print(f"{rol:<30}{cantidad:>12,}")

    print(f"\nTotal de archivos: {len(plan):,}")

    print("\nValidación superada")
            

