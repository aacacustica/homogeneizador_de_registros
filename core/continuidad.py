import csv
import json

from pathlib import Path
from datetime import datetime, timedelta
from collections import defaultdict

from .finalizador import identificar_salida


def auditar_continuidad(ruta_salida,source_profile):

    ruta_salida = Path(ruta_salida)
    grupos = defaultdict(lambda: defaultdict(list))

    informes = []

    for ruta in ruta_salida.rglob("*.csv"):

        campana,dispositivo,rol,hora = identificar_salida(ruta,ruta_salida)

        if rol == "prediccion_resumen": continue
        grupo = (campana,dispositivo,rol)

        grupos[grupo][hora].append(ruta)

    with ( ruta_salida / "huecos_nominales.json" ).open("w",encoding='utf-8') as archivo_huecos:

        for grupo,horas in sorted(grupos.items()):

            campana,dispositivo,rol = grupo

            periodica = (source_profile == 'raspberry' and rol == 'prediccion_15s')
            
            primera = None
            ultima = None

            filas_totales = 0
            filas_sin_fecha = 0
            segundos_observados = 0
            segundos_sin_registro = 0
            numero_huecos = 0

            ventanas = {}

            for hora, archivos in sorted(horas.items()):

                segundos_hora = set()

                for ruta in archivos:

                    with ruta.open(encoding='utf-8',newline="") as archivo:

                        lector = csv.DictReader(archivo)

                        for registro in lector:

                            filas_totales += 1

                            if periodica: 
                                clave  = registro['recording_key']
                                relativo = registro['relative_second']

                                if clave:
                                    ventanas.setdefault(clave,0)

                                    if relativo != "":

                                        segundo = int(relativo)

                                        if 0 <= segundo < 60: ventanas[clave] |= ( 1 << segundo)

                            timestamp = registro['timestamp_nominal']

                            if not timestamp:

                                filas_sin_fecha += 1
                                continue

                            fecha = datetime.fromisoformat(timestamp)
                            segundos_hora.add(fecha.replace(microsecond=0))

                for instante in sorted(segundos_hora):

                    segundos_observados += 1

                    if primera is None: primera = instante
                    if ultima is not None: 
                        diferencia = int((instante - ultima).total_seconds())

                        if diferencia > 1:

                            faltantes = diferencia - 1 
                            segundos_sin_registro += faltantes
                            numero_huecos += 1

                            hueco = {
                                "campaign_id": campana,
                                "device_id": dispositivo,
                                "rol": rol,
                                "inicio": str(
                                    ultima + timedelta(seconds=1)
                                ),
                                "fin": str(
                                    instante - timedelta(seconds=1)
                                ),
                                "segundos": faltantes,
                                "serie_periodica": periodica    
                            }

                            archivo_huecos.write(json.dumps(hueco) + "\n")

                    ultima = instante

                informe = {
                    "campaign_id": campana,
                    "device_id": dispositivo,
                    "rol": rol,
                    "serie_periodica": periodica,
                    "primera_fecha": str(primera) if primera else None,
                    "ultima_fecha": str(ultima) if ultima else None,
                    "filas_totales": filas_totales,
                    "filas_sin_fecha": filas_sin_fecha,
                    "segundos_observados": segundos_observados,
                    "segundos_sin_registro": segundos_sin_registro,
                    "numero_huecos": numero_huecos                   
                }

                if periodica: 
                    cobertura = [bin(mascara).count("1") for mascara in ventanas.values()]
                    informe.update({
                    "ventanas_observadas": len(ventanas),
                    "ventanas_incompletas": sum(valor < 60 for valor in cobertura),
                    "segundos_esperados_ventanas": (len(ventanas) * 60),
                    "segundos_observados_ventanas": sum(cobertura),
                    "segundos_ausentes_ventanas": (len(ventanas) * 60 - sum(cobertura))

                    })

                informes.append(informe)

    with (ruta_salida / "huecos_nominales.json").open("w",encoding = 'utf-8') as archivo_huecos:

        for grupo,horas in sorted(grupos.items()):

            campana,dispositivo,rol = grupo

            periodica = (source_profile == 'raspberry' and rol == 'prediccion_1s')

            primera = None
            ultima = None

            filas_totales = 0
            filas_sin_fecha = 0
            segundos_observados = 0
            segundos_sin_registro = 0
            numero_huecos = 0

            ventanas = {}

            for hora,archivos in sorted(horas.items()):

                segundos_hora = set()

                for rua in archivos:

                    with ruta.open(encoding='utf-8',newline="") as archivo:

                        lector = csv.DictReader(archivo)

                        for registro in lector:

                            filas_totales += 1

                            if periodica:
                                clave = registro['recording_key']
                                relativo = registro['relative_second']

                                if clave:

                                    ventanas.setdefault(clave,0)

                                    if relativo != "":

                                        segundo = int(relativo)

                                        if  0 <= segundo <= 60: ventanas[clave] |= (1 << segundo)

                        timestamp = registro['timestamp_nominal']

                        if not timestamp:
                            filas_sin_fecha += 1
                            continue

                        fecha = datetime.fromisoformat(timestamp)
                        segundos_hora.add(fecha.replace(microsecond=0))

                for instante in sorted(segundos_hora):

                    segundos_observados += 1

                    if primera is None: primera = instante
                    if ultima is not None:
                        diferencia = int(instante-ultima).total_seconds()
                        if diferencia > 1:
                            faltantes = diferencia - 1
                            segundos_sin_registro += faltantes
                            numero_huecos += 1

                            hueco = {
                                "campaign_id": campana,
                                "device_id": dispositivo,
                                "rol": rol,
                                "inicio":str(ultima + timedelta(seconds= 1)),
                                "fin": str(instante - timedelta(seconds=1)),
                                "segundos": faltantes,
                                "serie_periodica":periodica
                            }

                            archivo_huecos.write(json.dumps(hueco) + "\n")

                    ultima = instante

      
    informe = {
        "campaign_id": campana,
        "device_id": dispositivo,
        "rol": rol,
        "serie_periodica": periodica,
        "primera_fecha": str(primera) if primera else None,
        "ultima_fecha": str(ultima) if ultima else None,
        "filas_totales": filas_totales,
        "filas_sin_fecha": filas_sin_fecha,
        "segundos_observados": segundos_observados,
        "segundos_sin_registro": segundos_sin_registro,
        "numero_huecos": numero_huecos
    }  

    if periodica:
        cobertura = [bin(mascara).count("1") for mascara in ventanas.values()]

        informe.update({
            "ventanas_observadas": len(ventanas),
            "ventanas_incompletas": sum(valor < 60 for valor in cobertura),
            "segundos_esperados_ventanas": (len(ventanas) * 60),
            "segundos_observados_ventanas": sum(cobertura),
            "segundos_ausentes_ventanas": (len(ventanas)*60 - sum(cobertura))
        })

        informes.append(informe)

    with(ruta_salida / "continuidad.json").open("w",encoding='utf-8') as archivo:

        json.dump(informes,archivo,indent=4,ensure_ascii=False)

    return informes





