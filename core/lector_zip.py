from pathlib import Path
from zipfile import ZipFile
from collections import Counter

from .clasificador import clasificar_archivo

def inspeccionar_zip(ruta_zip):

    ruta_zip = Path(ruta_zip)

    if not ruta_zip.is_file(): raise FileNotFoundError(f"No se encuentra el archivo {ruta_zip}")

    resumen = Counter()
    ejemplos = {}

    with ZipFile(ruta_zip, "r") as archivo_zip:

        archivos = [elemento for elemento in archivo_zip.infolist() if not elemento.is_dir()]
        archivos_csv = [elemento for elemento in archivos if elemento.filename.lower().endswith(".csv")]

        for archivo in archivos_csv:

            datos = clasificar_archivo(archivo.filename)

            clave = (datos["dispositivo"],datos['tipo'],datos['version'])

            resumen[clave] +=1

            if clave not in ejemplos: ejemplos[clave] = archivo.filename


        return {
            "nombre": ruta_zip.name,
            "total_archivos": len(archivos),
            "total_csv": len(archivos_csv),
            "ejemplos_csv": [elemento.filename for elemento in archivos_csv[:10]],
            "resumen": resumen,
            "ejemplos_clasificacion": ejemplos
        }



    