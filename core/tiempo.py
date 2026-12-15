import re

from datetime import datetime, timezone


def interpretar_timestamp(valor):

    if valor is None or not str(valor).strip(): return None,"ausente"

    texto = str(valor).strip()

    patron = ( r"\d{4}-\d{2}-\d{2}[ T]"r"\d{2}:\d{2}:\d{2}"r"(?:\.\d{1,6})?"r"(?:Z|[+-]\d{2}:\d{2})?")

    if not re.fullmatch(patron,texto): return None,'invalido'

    try:

        if texto.endswith("Z"): texto = texto[:-1] + "+00:00"

        fecha = datetime.fromisoformat(texto)

        return fecha, "ok"

    except ValueError:

        return None,'invalido'



def interpretar_unixtimestamp(valor):

    if valor is None or not str(valor).strip(): return None,'ausente'

    try:

        segundos = int(valor)

        fecha = datetime.fromtimestamp(segundos,tz=timezone.utc)

        return fecha,"ok"

    except (ValueError,TypeError,OverflowError,OSError):

        return None,'invalido'

def analizar_tiempo(timestamp_original, unixtimestamp_original):


    fecha,estado_fecha = interpretar_timestamp(timestamp_original)
    fecha_epoch,estado_epoch = interpretar_unixtimestamp(unixtimestamp_original)

    nominal = None
    utc_declarada = None
    offset_minutos = None
    diferencia = None

    if fecha is not None:

        nominal = fecha.replace(tzinfo=None)

        if fecha.utcoffset() is not None:

            offset_minutos = int(fecha.utcoffset().total_seconds() / 60)

            utc_declarada = fecha.astimezone(timezone.utc)

    if utc_declarada is not None and fecha_epoch is not None:

        diferencia = (fecha_epoch - utc_declarada).total_seconds()

        if diferencia == 0: coherencia = 'coherente_internamente'
        else: coherencia = 'discordancia'

    else: coherencia = 'no_comparable'

    return {
        "timestamp_nominal": (nominal.isoformat(sep=" ") if nominal is not None else None),
        "utc_offset_minutes": offset_minutos,
        "timestamp_utc_declared": (utc_declarada.isoformat(sep=" ") if utc_declarada is not None else None),
        "timestamp_utc_from_epoch": (fecha_epoch.isoformat(sep=" ") if fecha_epoch is not None else None),
        "epoch_diff_seconds": diferencia,
        "timestamp_parse_status": estado_fecha,
        "epoch_parse_status": estado_epoch,
        "time_consistency": coherencia,
        "timestamp_utc_verified": None
    }   


def enriquecer_tiempo(registro):

    datos_temporales = analizar_tiempo(registro['timestamp_original'],registro['unixtimestamp_original'])

    return {**registro,**datos_temporales}

