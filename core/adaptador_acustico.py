import re
import math
import json

from pathlib import PurePosixPath

from zipfile import ZipFile
from .selector import identificar_rol
from .clasificador import clasificar_archivo
from .lector_csv import leer_muestra_csv
from .tiempo import enriquecer_tiempo
from .enlace import enriquecer_enlace

PARAMETROS_GLOBALES = ("LA","LC","LZ","LAmax","LAmin")

def detectar_formato_acustico(cabecera):

    if len(cabecera) != len(set(cabecera)): raise ValueError(f"Existen columnas duplicadas.")

    columnas = set(cabecera)

    if not set(PARAMETROS_GLOBALES).issubset(columnas): raise ValueError(f"Faltan parámetros acústicos globales.")

    formato_servidor = {'id_micro','Filename','Timestamp','Unixtimestamp'}
    formato_raspberry = {'filename','date'}

    if formato_servidor.issubset(columnas): perfil = 'servidor'
    elif formato_raspberry.issubset(columnas): perfil = 'raspberry'
    else: raise ValueError(f"Formato acústico desconocido")

    bandas = [columna for columna in cabecera if re.fullmatch(r"\d+(?:\.\d+)?Hz",columna)]

    if not bandas: raise ValueError(f"No se han encontrado bandas de frecuencia")

    return perfil,bandas

def convertir_valor_acustico(valor):

    valor = valor.strip()

    if valor == '': return None

    numero = float(valor)

    if not math.isfinite(numero): raise ValueError(f"Valor acústico no finito: {valor}")

    return numero

def normalizar_fila_acustica(cabecera,fila,campaign_id,device_id,source_file,source_record):

    if len(cabecera) != len(fila): raise ValueError(f"El número de valores no coincide con la cabecera")

    perfil,bandas = detectar_formato_acustico(cabecera)
    registro = dict(zip(cabecera,fila))

    if perfil == 'servidor':

        id_micro = registro["id_micro"]
        audio_path = registro["Filename"]
        timestamp = registro["Timestamp"]
        unix_timestamp = registro["Unixtimestamp"]

    else:

        id_micro = None
        audio_path = registro['filename']
        timestamp = registro['date']
        unix_timestamp = None

    audio_file = PurePosixPath(audio_path.replace("\\","/")).name

    normalizado = {
        "campaign_id": campaign_id,
        "device_id": device_id,
        "source_profile": perfil,
        "source_file": source_file,
        "source_record": source_record,
        "id_micro_original": id_micro,
        "audio_path_original": audio_path,
        "audio_file": audio_file,
        "timestamp_original": timestamp,
        "unixtimestamp_original": unix_timestamp
    }

    for parametro in PARAMETROS_GLOBALES:

        normalizado[parametro] = convertir_valor_acustico(registro[parametro])

    for banda in bandas:

        normalizado[banda] = convertir_valor_acustico(registro[banda])

    return normalizado

def probar_adaptador(ruta_zip,campaign_id):

    dispositivos_probados = set()

    with ZipFile(ruta_zip,'r') as archivo_zip:

        for archivo in archivo_zip.infolist():

            if archivo.is_dir(): continue
            if identificar_rol(archivo.filename) != 'acustica_fuente': continue

            datos = clasificar_archivo(archivo.filename)

            dispositivo = datos['dispositivo'] 

            if dispositivo in dispositivos_probados: continue

            dispositivos_probados.add(dispositivo)

            muestra = leer_muestra_csv(archivo_zip,archivo,max_files=1)

            if not muestra['filas']: 
                print(f"Archivo sin datos: {archivo.filename}")
                continue

            resultado = normalizar_fila_acustica(
                cabecera=muestra["cabecera"],
                fila=muestra["filas"][0],
                campaign_id=campaign_id,
                device_id=dispositivo,
                source_file=archivo.filename,
                source_record=1
            )
            resultado = enriquecer_tiempo(resultado)
            resultado = enriquecer_enlace(resultado)
            
            print("\n" + "=" * 70)

            print(json.dumps(resultado,indent=4,ensure_ascii=False))


if __name__ == "__main__":

    ruta = input("Introduce la ruta del ZIP:")
    campana = input("Introduce el identificador de la campaña: ")

    probar_adaptador(ruta.strip().strip('"'),campana.strip())