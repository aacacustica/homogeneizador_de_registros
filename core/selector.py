import re

from pathlib import PurePosixPath
from .clasificador import clasificar_archivo
from collections import Counter
from zipfile import ZipFile

def identificar_rol(ruta):

    datos = clasificar_archivo(ruta)

    nombre = PurePosixPath(ruta.replace("\\","/")).name.lower()

    tipo = datos['tipo']

    if tipo not in ("acoustics","predictions"): return "fuera_alcance"

    if datos['version'] == 'fixed': return 'fixed'
    if datos['dispositivo'] == 'DESCONOCIDO' : return 'revisar'
    
    if tipo == 'acoustics':

        if re.fullmatch(r"\d{8}_\d{6}\.csv", nombre): return 'acustica_fuente'
        if re.fullmatch(r"leq_oct_.+_\d{8}_\d{6}\.csv",nombre): return 'acustica_fuente'
        if re.fullmatch(r"p\d+_contenedores_acoustic_params\.csv",nombre): return 'derivado'

    elif tipo == 'predictions':
        
        if re.fullmatch(r"\d{8}_\d{6}_tflt_w_1\.0\.csv",nombre): return 'prediccion_1s'
        if re.fullmatch(r"\d{8}_\d{6}_tflt\.csv",nombre): return 'prediccion_resumen'
        if nombre.endswith('_predictions_litle.csv'): return 'derivado'
        if nombre.endswith('_acoustic_pred_peak_test.csv'): return 'derivado'

    return 'revisar'


def inventariar_registros(ruta_zip):

    resumen = Counter()
    pendientes = []

    with ZipFile(ruta_zip,'r') as archivo_zip:

        for archivo in archivo_zip.infolist():

            if archivo.is_dir(): continue
            if not archivo.filename.lower().endswith('csv'): continue

            rol = identificar_rol(archivo.filename)

            resumen[rol] +=1

            if rol in ('revisar','derivado'):

                if len(pendientes) < 30: pendientes.append((rol,archivo.filename))


    print("\n--- INVENTARIO DE REGISTROS -- \n")

    for rol,cantidad in sorted(resumen.items()):

        print(f"{rol:<25}{cantidad:>10}")

    print("\n--- ARCHIVOS DERIVADOS O PENDIENTES")

    for rol,ruta in pendientes:

        print(f"{rol}: {ruta}")


if __name__ == "__main__":

    ruta = input("Introduce la ruta del ZIP: ")

    inventariar_registros(ruta.strip().strip('"'))
                    

            

