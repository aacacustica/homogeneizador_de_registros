import ast
import math
import json

from pathlib import PurePosixPath
from zipfile import ZipFile
from .selector import identificar_rol
from .clasificador import clasificar_archivo
from .lector_csv import leer_muestra_csv
from .tiempo import enriquecer_tiempo
from .enlace import enriquecer_enlace


def interpretar_lista(valor):

    valor = valor.strip()

    if valor == "": return None

    if valor.startswith("["):

        resultado = ast.literal_eval(valor)

        if not isinstance(resultado,list): raise ValueError("Se esperaba una lista")

        return resultado

    return [valor]

def normalizar_resultados(clases_raw,probabilidades_raw):

    clases = interpretar_lista(clases_raw)
    valores = interpretar_lista(probabilidades_raw)

    probabilidades = None

    if clases is not None:

        for clase in clases:

            if not isinstance(clase,str) or not clase.strip(): raise ValueError(f"Clase acústica no válida")

        clases = [clase.strip() for clase in clases]

    if valores is not None:

        probabilidades = []

        for valor in valores:

            if isinstance(valor,bool): raise ValueError(f"Probabilidad no válida")

            probabilidad = float(valor)

            if not math.isfinite(probabilidad): raise ValueError(f"Probabilidad no finita")

            if not 0 <= probabilidad <= 1: raise ValueError(f"Probabilidad fuera de rango: {probabilidad}")

            probabilidades.append(probabilidad)

    if clases is not None and probabilidades is not None:

        if len(clases) != len(probabilidades): raise ValueError(f"El número de clases y probabilidades no coincide")

    if clases == []: estado = "sin_prediccion_valida"
    elif clases is None and probabilidades is None: estado = 'dato_ausente'
    elif clases is None or probabilidades is None: estado = 'incompleto'
    else: estado = 'con_resultados'

    return clases,probabilidades,estado

def normalizar_fila_prediccion(cabecera,fila,campaign_id,device_id,source_profile,source_file,source_record,rol):

    columnas_requeridas = {
        "id_micro",
        "Filename",
        "Timestamp",
        "Unixtimestamp",
        "class",
        "probability" 
    }

    if len(cabecera) != len(set(cabecera)): raise ValueError(f"Existen columnas duplicadas")
    if not columnas_requeridas.issubset(cabecera): raise ValueError(f"Formato de predicciones desconocido")

    if len(cabecera) != len(fila): raise ValueError(f"El número de valores no coincide con la cabecera")

    if rol not in ("prediccion_1s","prediccion_resumen"): raise ValueError(f"Tipo de predicción no válido")

    registro = dict(zip(cabecera,fila))

    clases,probabilidades,estado = normalizar_resultados(registro['class'],registro['probability'])

    audio_path = registro['Filename']
    audio_file = PurePosixPath(audio_path.replace("\\","/")).name


    normalizado = {
        "campaign_id": campaign_id,
        "device_id": device_id,
        "source_profile": source_profile,
        "source_file": source_file,
        "source_record": source_record,
        "id_micro_original": registro["id_micro"],
        "audio_path_original": audio_path,
        "audio_file": audio_file,
        "timestamp_original": registro["Timestamp"],
        "unixtimestamp_original": registro["Unixtimestamp"],
        "prediction_type": rol,
        "class_original": registro["class"],
        "probability_original": registro["probability"],
        "classes": clases,
        "probabilities": probabilidades,
        "prediction_status": estado,
        "prediction_count": (
            len(clases) if clases is not None else None
        )
    }

    return normalizado


def probar_adaptador(ruta_zip, campaign_id, source_profile):

    grupos_probados = set()

    with ZipFile(ruta_zip, "r") as archivo_zip:

        for archivo in archivo_zip.infolist():

            if archivo.is_dir(): continue
                
            rol = identificar_rol(archivo.filename)

            if rol not in ("prediccion_1s", "prediccion_resumen"): continue
                
            datos = clasificar_archivo(archivo.filename)
            dispositivo = datos["dispositivo"]
            grupo = (dispositivo, rol)

            if grupo in grupos_probados: continue
                

            grupos_probados.add(grupo)
            muestra = leer_muestra_csv(archivo_zip, archivo, max_files=2)


            for numero, fila in enumerate(muestra["filas"], start=1):
        
                resultado = normalizar_fila_prediccion(cabecera=muestra["cabecera"],fila=fila,campaign_id=campaign_id,device_id=dispositivo,source_profile=source_profile,source_file=archivo.filename,source_record=numero,rol=rol)
                resultado = enriquecer_tiempo(resultado)
                resultado = enriquecer_enlace(resultado)
                print("\n" + "=" * 70)
                print(json.dumps(resultado,indent=4,ensure_ascii=False))
                    


if __name__ == "__main__":

    ruta = input("Introduce la ruta del ZIP: ")

    campana = input("Identificador de campaña: ")

    perfil = input("Perfil (servidor/raspberry): ")

    probar_adaptador(ruta.strip().strip('"'),campana.strip(),perfil.strip().lower())
        