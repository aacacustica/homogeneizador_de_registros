import csv
import json

from decimal import Decimal
from pathlib import Path
from collections import Counter
from tempfile import TemporaryDirectory
from uuid import uuid4


MAPA_BANDAS = {

    "12.6": None,
    "15.8": None,
    "20.0": None,

    "25.1": "25.12",
    "31.6": "31.62",
    "39.8": "39.81",
    "50.1": "50.12",
    "63.1": "63.10",
    "79.4": "79.43",
    "100.0": "100.00",
    "125.9": "125.89",
    "158.5": "158.49",
    "199.5": "199.53",
    "251.2": "251.19",
    "316.2": "316.23",
    "398.1": "398.11",
    "501.2": "501.19",
    "631.0": "630.96",
    "794.3": "794.33",
    "1000.0": "1000.00",
    "1258.9": "1258.93",
    "1584.9": "1584.89",
    "1995.3": "1995.26",
    "2511.9": "2511.89",
    "3162.3": "3162.28",
    "3981.1": "3981.07",
    "5011.9": "5011.87",
    "6309.6": "6309.57",

    "7943.3": None,
    "10000.0": None,
    "12589.3": None,
    "15848.9": None

}

def preparar_esquema(cabecera,prefijo=""):

    correspondencias = {}
    columnas_reconocidas = set()

    for canonica,alternativa in MAPA_BANDAS.items():

        destino = f"{prefijo}{canonica} Hz"
        candidatas = [destino]

        if alternativa is not None: candidatas.append(f"{prefijo}{alternativa} Hz")

        encontradas = [columna for columna in candidatas if columna in cabecera]
        correspondencias[destino] = encontradas
        columnas_reconocidas.update(encontradas)

    columnas_detectadas = {columna for columna in cabecera if columna.startswith(prefijo) and columna.endswith("Hz")}
    desconocidas = (columnas_detectadas - columnas_reconocidas)

    if desconocidas: raise ValueError(f"Bandas de tercios desconocidas: {desconocidas}")
    if not columnas_reconocidas: raise ValueError(f"No se han encontrado bandas acústicas")

    columnas_base = [columna for columna in cabecera if columna not in columnas_reconocidas]

    return columnas_base,correspondencias

def homogeneizar_registro(registro,columnas_base,correspondencias):

    resultado = {columna: registro[columna] for columna in columnas_base}
    
    for destino, origenes in correspondencias.items():

        valores = [registro[columna] for columna in origenes if registro[columna].strip()]

        if not valores:
            resultado[destino] = ""
            continue

        if len(valores) > 1:

            if len({Decimal(valor) for valor in valores}) > 1: raise ValueError(f"Valors discrepantes para {destino}")

        resultado[destino] = valores[0]

    return resultado

def homogeneizar_bandas(origen,salida,modalidad='paired'):

    origen = Path(origen)
    salida = Path(salida)

    if modalidad not in ("paired","acoustics"): raise ValueError(f"Modalidad desconocida")
    if salida.exists(): raise FileExistsError(salida)

    prefijo = "ac_" if modalidad == "paired" else ""
    archivos = sorted(ruta for ruta in origen.rglob("*.csv") if ruta.parent.name == modalidad)

    if not archivos: raise ValueError(f"No se han encontrado archivos")

    resumen = Counter()
    ausencias = Counter()

    with TemporaryDirectory(dir=salida.parent) as directorio:

        temporal = Path(directorio) / "resultado"
        temporal.mkdir()

        for ruta in archivos:

            destino = temporal / ruta.relative_to(origen)
            destino.parent.mkdir(parents=True,exist_ok=True)

            with ruta.open(encoding='utf-8',newline="") as entrada:

                lector = csv.DictReader(entrada,strict=True)

                if not lector.fieldnames: raise ValueError(f"CSV sin cabecera: {ruta}")
                if len(lector.fieldnames) != len(set(lector.fieldnames)): raise ValueError(f"Columnas duplicadas")

                columnas_base,correspondencias = preparar_esquema(lector.fieldnames,prefijo)
                cabecera = (columnas_base + list(correspondencias))

                with destino.open("w",encoding='utf-8',newline="") as archivo_salida: 
                    
                    escritor = csv.DictWriter(archivo_salida,fieldnames=cabecera)
                    escritor.writeheader()

                    for registro in lector:

                        resumen['filas_leidas'] += 1

                        if None in registro or None in registro.values(): raise ValueError(f"Fila incorrecta: {ruta}")
                        
                        resultado = homogeneizar_registro(registro,columnas_base,correspondencias)

                        for banda in correspondencias:

                            if resultado[banda] == "":

                                ausencias[banda] += 1
                                resumen['celdas_sin_dato'] += 1

                            else:

                                resumen['celdas_con_valor'] += 1

                        escritor.writerow(resultado)
                        resumen['filas_exportadas'] += 1

            resumen['archivos_csv'] += 1

            if resumen['archivos_csv'] % 100 == 0: print(f"Archivos: {resumen['archivos_csv']:,}" f" | Filas: {resumen['filas_exportadas']:,}")

        if resumen['filas_leidas'] != resumen['filas_exportadas']: raise RuntimeError(f"Se han perdido registros")
        if (resumen['celdas_con_valor'] + resumen['celdas_sin_dato'] != resumen['filas_exportadas'] * len(MAPA_BANDAS)): raise RuntimeError(f"Balance espectral incorrecto")

        if modalidad == 'paired':

            with (origen / "informe_emparejamiento.json").open(encoding='utf-8') as archivo:informe_origen = json.load(archivo)
            
            if resumen['filas_exportadas'] != informe_origen['parejas_generadas']: raise RuntimeError(f"El número de parejas no coincide.")
            if resumen['archivos_csv'] != informe_origen['archivos_csv']: raise RuntimeError(f"El número de archivos no coincide")

        informe = {
            "modalidad": modalidad,
            **dict(resumen),
            "bandas_totales": len(MAPA_BANDAS),
            "bandas_comunes": [f"{prefijo}{banda}Hz" for banda,alternativa in MAPA_BANDAS.items() if alternativa is not None],
            "ausencias_por_banda": {f"{prefijo}{banda}Hz": ausencias[f"{prefijo}{banda}Hz"] for banda in MAPA_BANDAS},
            "mapa_bandas": MAPA_BANDAS,
            "politica_ausencias": "sin_imputacion"
        }

        with (temporal / "informe_espectral.json").open("w",encoding='utf-8') as archivo: json.dump(informe,archivo,ensure_ascii=False,indent=4)

        temporal.rename(salida)

    return resumen,ausencias


if __name__ == "__main__":

    origen = Path(input("Ruta de los datos: ").strip().strip('"'))
    modalidad = input("Modalidad (paired/acoustics): ").strip().lower()
    salida = origen.parent / (f"espectral_{origen.name}_{uuid4().hex[:8]}")
    resumen, ausencias = homogeneizar_bandas(origen,salida,modalidad)

    print("\n--- HOMOGENEIZACIÓN ESPECTRAL ---")

    for indicador, cantidad in resumen.items(): print(f"{indicador:<30}{cantidad:>12,}")

    print("\n--- BANDAS CON DATOS AUSENTES ---")

    for banda, cantidad in ausencias.items(): print(f"{banda:<30}{cantidad:>12,}")

    print(f"\nResultados guardados en: {salida}")

            