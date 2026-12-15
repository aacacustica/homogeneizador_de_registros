import csv

from io import TextIOWrapper
from itertools import islice
from pathlib import PurePosixPath
from zipfile import ZipFile

from .clasificador import clasificar_archivo


def leer_muestra_csv(archivo_zip,archivo,max_files=2):

    with archivo_zip.open(archivo,"r") as contenido:

        with TextIOWrapper(contenido,encoding='utf-8-sig',newline="") as texto:

            lector = csv.reader(texto,strict=True)
            cabecera = next(lector,None)

            filas = list(islice(lector,max_files))


    return {"cabecera":cabecera,"filas":filas}


def inspeccionar_muestras(ruta_zip):

    grupos = set()

    with ZipFile(ruta_zip,"r") as archivo_zip:

        for archivo in archivo_zip.infolist():

            if archivo.is_dir(): continue
            if not archivo.filename.lower().endswith("csv"): continue

            datos = clasificar_archivo(archivo.filename)

            if datos['tipo'] not in ('acoustics','predictions'): continue

            nombre = PurePosixPath(archivo.filename).name.lower()

            variante = "general"

            if datos['tipo'] == 'predictions':
                
                if nombre.endswith('_tflt_w_1.0.csv'): variante = 'tflt_w_1.0'
                elif nombre.endswith('_tflt.csv'): variante  = 'tflt'

            clave = (datos['dispositivo'],datos['tipo'],variante)

            if clave in grupos: continue

            grupos.add(clave)

            print("\n" + "=" * 70)
            print(f"Grupo:  {clave}")
            print(f"Archivo: {archivo.filename}")

            try:
                muestra = leer_muestra_csv(archivo_zip,archivo)

                print("\nCabecera:")
                print(muestra['cabecera'])

                print(f"\nFilas: ")

                for fila in muestra['filas']:
                    print(fila)

                print(f"\nNúmero de columnas: ",len(muestra['cabecera'] or []))

            except (UnicodeDecodeError,csv.Error,OSError) as error:

                print(f"Error de lectura: {error}")


def intentar_desanidar(fila,columnas_esperadas=None):


    if len(fila) != 1: return fila,False

    try:
        candidata = next(csv.reader([fila[0]],strict=True))
    except csv.Error:
        return fila,False

    if len(candidata) <= 1: return fila,False

    if columnas_esperadas is not None:

        if len(candidata) != columnas_esperadas: return fila,False

    return candidata,True


def iterar_csv(archivo_zip,archivo):

    with archivo_zip.open(archivo,"r") as contenido:

        with TextIOWrapper(contenido,encoding='utf-8-sig',newline="") as texto:

            lector = csv.reader(texto,strict=True)
            cabecera = next(lector,None)

            if cabecera is None: raise ValueError(f"CSV Vacío")

            cabecera,cabecera_reparada = intentar_desanidar(cabecera)

            if len(cabecera) <= 1: raise ValueError(f"Cabecera no válida")

            for numero, fila in enumerate(lector, start=1):

                fila,fila_reparada = intentar_desanidar(fila,len(cabecera))

                yield(numero,cabecera,fila,cabecera_reparada or fila_reparada)
if __name__ == "__main__":

    ruta = input("Introduce la ruta del ZIP:")

    inspeccionar_muestras(ruta.strip().strip('"'))