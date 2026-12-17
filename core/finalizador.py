import csv
import json
import re
import tempfile

from pathlib import Path
from datetime import datetime
from collections import Counter


def identificar_salida(ruta,ruta_base):

    partes = ruta.relative_to(ruta_base).parts

    if len(partes) != 4: raise ValueError(f"Ruta de salida inesperada: {ruta}")

    campana,dispositivo,carpeta,nombre = partes

    patron = (r"(\d{8}_\d{2}|sin_fecha)"r"(_tflt(?:_w_1\.0)?)?"r"(?:_schema_[0-9a-f]{12})?"r"\.csv")

    coincidencia = re.fullmatch(patron,nombre)

    if coincidencia is None: raise ValueError(f"Nombre de salida no válido: {nombre}")

    hora,sufijo = coincidencia.groups()

    if carpeta == "acoustics" and sufijo is None: rol = "acustica_fuente"
    elif carpeta == "predictions":
        if sufijo == "_tflt_w_1.0": rol = "prediccion_1s"
        elif sufijo == "_tflt": rol = "prediccion_resumen"
        else: raise ValueError(f"Predicción desconocida: {nombre}")
    else: raise ValueError(f"Carpeta no válida: {carpeta}")

    return campana,dispositivo,rol,hora

def validar_y_ordenar_csvs(ruta,campana,dispositivo,hora):

    filas = []
    cantidad = 0

    desordenado = False
    anterior = None

    with ruta.open("r",encoding = "utf-8",newline="") as archivo:

        lector = csv.reader(archivo,strict=True)
        cabecera = next(lector,None)

        if not cabecera: raise ValueError(f"CSV sin cabecera: {ruta}")
        if len(cabecera) != len(set(cabecera)): raise ValueError(f"Columnas duplicadas: {ruta}")

        indice_fecha = cabecera.index("timestamp_nominal")
        indice_campana = cabecera.index("campaign_id")
        indice_dispositivo = cabecera.index("device_id")

        for fila in lector:

            cantidad += 1

            if len(fila) != len(cabecera): raise ValueError(f"Fila incorrecta en {ruta}:  {cantidad}")
            if fila[indice_campana] != campana: raise ValueError(f"Campaña incorrecta: {ruta}")
            if fila[indice_dispositivo] != dispositivo: raise ValueError(f"Dispositivo incorrecto: {ruta}")

            if hora == "sin_fecha":

                if fila[indice_fecha]: raise ValueError(f"Fecha inesperada: {ruta}")
                continue

            fecha = datetime.fromisoformat(fila[indice_fecha])

            if fecha.tzinfo is not None: raise ValueError(f"Fecha no nominal: {ruta}")
            if fecha.strftime("%Y%m%d_%H") != hora: raise ValueError(f"Registro fuera de su archivo horario: {ruta}")
            
            if anterior is not None and fecha < anterior: desordenado = True

            filas.append((fecha,fila))
            anterior = fecha

    if desordenado:

        filas.sort(key = lambda elemento:elemento[0])

        with tempfile.NamedTemporaryFile(mode="w",encoding='utf-8',newline="",dir=ruta.parent,suffix=".tmp",delete=False) as temporal:

            escritor = csv.writer(temporal)
            escritor.writerow(cabecera)

            for _, fila in filas: escritor.writerow(fila)

            ruta_temportal = Path(temporal.name)

        ruta_temportal.replace(ruta)

    return cantidad,desordenado



def finalizar_exportacion(ruta_salida,resumen,limite_por_grupo):

    ruta_salida = Path(ruta_salida)

    esperados = Counter()
    encontrados = Counter()

    archivos_totales = 0
    archivos_ordenados = 0

    errores_fila = 0
    errores_archivo = 0

    for grupo,contador in resumen.items(): 

        normalizadas = contador['filas_normalizadas']

        if normalizadas > 0: esperados[grupo] = normalizadas

        errores_fila += contador['errores_fila']
        errores_archivo += contador['errores_archivo']

        if contador['filas_leidas'] != (normalizadas + contador['errores_fila']): raise RuntimeError(f"Recuento de procesamiento incorrecto: {grupo}")

    for ruta in sorted(ruta_salida.rglob("*.csv")):

        campana,dispositivo,rol,hora = identificar_salida(ruta,ruta_salida)
        cantidad,ordenado = validar_y_ordenar_csvs(ruta,campana,dispositivo,hora)

        encontrados[(dispositivo,rol)] += cantidad

        archivos_totales += 1

        if ordenado: archivos_ordenados +=1

    if encontrados != esperados: raise RuntimeError(f"Discordancia en la exportación. \n" f"Esperados: {esperados}\n", f"Encontrados: {encontrados}")

    modo = ("completo" if limite_por_grupo is None else 'piloto')
    estado = ('validado' if errores_fila == 0 and errores_archivo == 0 else 'incompleto')

    informe = {
        "modo": modo,
        "estado_integridad": estado,
        "archivos_csv": archivos_totales,
        "archivos_reordenados": archivos_ordenados,
        "filas_esperadas": sum(esperados.values()),
        "filas_exportadas": sum(encontrados.values()),
        "errores_fila": errores_fila,
        "errores_archivo": errores_archivo
    }

    with (ruta_salida / "informe_registros.json").open("w",encoding='utf-8') as archivo:

        json.dump(informe,archivo,indent=4,ensure_ascii=False)

    return informe
    