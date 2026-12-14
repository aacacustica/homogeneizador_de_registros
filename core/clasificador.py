import re
from pathlib import PurePosixPath


def identificar_dispositivo(carpetas):

    for carpeta in reversed(carpetas):

        coindicencia = re.fullmatch( r"(p|raspberry|rpi|rp)[_\s-]*(\d+)",carpeta,re.IGNORECASE)

        if coindicencia:
            prefijo,numero = coindicencia.groups()

            return f"{prefijo.upper()}{numero}"

    return "DESCONOCIDO"

def identificar_tipo(carpetas):

    tipos_acusticos = ("acoustic","acoustics","acoustic_params","acoustics_fixed","acosutic_fixed")
    tipos_predicciones = ("prediction","predictions","predictions_fixed","prediction_fixed","predictions_litle")


    if any("query" in c or "queries" in c for c in carpetas): return "query"

    for carpeta in reversed(carpetas):

        if carpeta in tipos_acusticos: return "acoustics" 
        if carpeta in tipos_predicciones: return "predictions"
        if carpeta in ("peaks","peak"): return "peaks"

    for i, carpeta in enumerate(carpetas[:-1]):

        if carpeta == "datos acusticos": 
            if re.fullmatch(r"(?:fixed_)?\d{8}_\d{2}",carpetas[i+1]): return "acoustics"

    return "otros"

def identificar_version(carpetas):

    if any("fixed" in c for c in carpetas): return "fixed"
    if any("original" in c for c in carpetas): return "original_marcado"

    return "sin_marca"

def clasificar_archivo(ruta):

    partes = PurePosixPath(ruta.replace("\\","/")).parts

    carpetas = [p.lower() for p in partes[:-1]]

    return {
        "dispositivo": identificar_dispositivo(carpetas),
        "tipo": identificar_tipo(carpetas),
        "version": identificar_version(carpetas)
    }

