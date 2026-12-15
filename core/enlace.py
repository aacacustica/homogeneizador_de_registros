import re
from datetime import datetime



def obtener_inicio_grabacion(audio_file):

    if not audio_file: return None

    coincidencia = re.fullmatch(r"(\d{8}_\d{6})\.wav",audio_file,re.IGNORECASE)

    if coincidencia is None: return None

    try:

        return datetime.strptime(coincidencia.group(1),"%Y%m%d_%H%M%S")

    except ValueError:
        return None

def generar_enlace(registro, duracion_esperada=60):

    if duracion_esperada <= 0: raise ValueError("Duración esperada no válida")

    audio_file = registro['audio_file']

    inicio = obtener_inicio_grabacion(audio_file)

    resultado = {
        "audio_start_nominal": None,
        "recording_key": None,
        "relative_seconds_raw": None,
        "relative_second": None,
        "join_key": None,
        "join_status": None
    }    

    if inicio is None: 

        resultado['join_status'] = "audio_no_identificable"
        return resultado

    campana = str(registro['campaign_id']).strip()
    dispositivo = str(registro['device_id']).strip()

    if not campana or not dispositivo or "|" in campana or "|" in dispositivo:

        resultado['join_status'] = 'identificador_invalido'
        return resultado

    recording_key = (f"{campana}|{dispositivo}|{inicio.strftime('%Y%m%d_%H%M%S')}")
    resultado['audio_start_nominal'] = inicio.isoformat(sep=" ")
    resultado['recording_key'] = recording_key

    if registro.get('prediction_type') == 'prediccion_resumen':

        resultado['join_status'] = 'resumen_grabacion'
        return resultado

    timestmap_nominal = registro.get('timestamp_nominal')

    if timestmap_nominal is None:

        resultado['join_status'] = 'timestamp_ausente'
        return resultado

    try:

        fecha = datetime.fromisoformat(timestmap_nominal)

    except ValueError:

        resultado['join_status'] = 'timestamp_invalido'
        return resultado

    segundos = (fecha - inicio).total_seconds()

    resultado['relative_seconds_raw'] = segundos

    if not 0 <= segundos < duracion_esperada:

        resultado['join_status'] = 'fuera_intervalo'
        return resultado

    if not segundos.is_integer():

        resultado['join_status'] = 'fraccion_segundo'
        return resultado

    segundo = int(segundos)
    resultado["relative_second"] = segundo
    resultado["join_key"] = f"{recording_key}|{segundo}"
    resultado["join_status"] = "candidata"

    return resultado


def enriquecer_enlace(registro):

    datos_enlace = generar_enlace(registro)

    return {**registro,**datos_enlace}