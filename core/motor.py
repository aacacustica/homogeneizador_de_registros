import csv

from collections import Counter, defaultdict
from zipfile import ZipFile, BadZipFile
import sqlite3
from time import monotonic

from .selector import identificar_rol
from .clasificador import clasificar_archivo
from .lector_csv import iterar_csv
from .adaptador_acustico import normalizar_fila_acustica
from .adaptador_predicciones import normalizar_fila_prediccion
from .tiempo import enriquecer_tiempo
from .enlace import enriquecer_enlace
from .lector_csv import leer_muestra_csv
from .adaptador_acustico import detectar_formato_acustico
from .tiempo import interpretar_timestamp
from .calidad import crear_indice,registrar_enlace,resumen_enlaces,resumen_duplicados
from .finalizador import finalizar_exportacion
from .continuidad import auditar_continuidad

from .exportador import ExportadorHorario

from pathlib import Path
from uuid import uuid4
from contextlib import closing

def procesar_fila(cabecera,fila,campaign_id,device_id,source_profile,source_file,source_record,rol):

    parametros = {
        "cabecera": cabecera,
        "fila": fila,
        "campaign_id": campaign_id,
        "device_id": device_id,
        "source_file": source_file,
        "source_record": source_record
    }

    if rol == "acustica_fuente": resultado = normalizar_fila_acustica(**parametros)
    elif rol in ("prediccion_1s", "prediccion_resumen"): resultado = normalizar_fila_prediccion(**parametros,source_profile=source_profile,rol=rol)
    else: raise ValueError(f"Rol no procesable: {rol}")

    resultado = enriquecer_tiempo(resultado)
    resultado = enriquecer_enlace(resultado)

    return resultado

def procesar_zip(ruta_zip,campaign_id,source_profile,limite_por_grupo=3,conexion=None,exportador=None,tamano_lote=50000):

    resumen = defaultdict(Counter)
    estados_enlace = Counter()
    errores = []

    inicio_proceso = monotonic()
    
    archivos_procesados = 0
    filas_procesadas = 0
    filas_lote = 0
    filas_confirmadas = 0

    validar_configuracion(ruta_zip,campaign_id,source_profile)

    with ZipFile(ruta_zip,"r") as archivo_zip:

        for archivo in archivo_zip.infolist():

            if archivo.is_dir(): continue

            rol = identificar_rol(archivo.filename)

            if rol not in ("acustica_fuente","prediccion_1s","prediccion_resumen"): continue

            datos = clasificar_archivo(archivo.filename)
            dispositivo = datos['dispositivo']
            grupo = ( dispositivo,rol )

            contador = resumen[grupo]

            if limite_por_grupo is not None:

                if contador['archivos'] >= limite_por_grupo: continue

            contador['archivos'] += 1

            filas_antes = contador['filas_leidas']

            try:



                for numero,cabecera,fila,recuperada in iterar_csv(archivo_zip,archivo):

                    contador['filas_leidas'] += 1


                    try:

                        resultado = procesar_fila(cabecera,fila,campaign_id,dispositivo,source_profile,archivo.filename,numero,rol)

                    except (ValueError,TypeError,SyntaxError,OverflowError) as error:

                        contador['errores_fila'] += 1

                        if exportador is not None:

                            exportador.registrar_incidencia(
                                "error_fila",
                                campaign_id=campaign_id,
                                device_id=dispositivo,
                                rol=rol,
                                source_file=archivo.filename,
                                source_record=numero,
                                error=str(error),
                                cabecera=cabecera,
                                fila_original=fila
                            )
                        if len(errores) < 20: errores.append((archivo.filename,numero,str(error)))
                        continue

                    contador['filas_normalizadas'] += 1

                    if recuperada: contador['filas_recuperadas'] += 1
                    estados_enlace[resultado['join_status']] +=1

                    if conexion is not None: registrar_enlace(conexion,resultado,rol,cabecera,fila)

                    resultado['csv_recovered'] = recuperada

                    if exportador is not None: 
                        
                        exportador.guardar(resultado,rol)
                        exportador.revisar_registro(resultado,rol)

                    if conexion is not None:

                        filas_lote += 1

                        if filas_lote >= tamano_lote:

                            if exportador is not None: exportador.vaciar_buffers()

                            conexion.commit()

                            filas_confirmadas += filas_lote
                            filas_lote = 0

                            print(f"SQLite | Filas confirmadas: {filas_confirmadas:,}",flush=True)

            except (csv.Error,UnicodeDecodeError,OSError,BadZipFile,ValueError) as error:

                contador['errores_archivo'] += 1

                if exportador is not None:

                    exportador.registrar_incidencia(
                        "error_archivo",
                        campaign_id=campaign_id,
                        device_id=dispositivo,
                        rol=rol,
                        source_file=archivo.filename,
                        error=str(error)
                            )

                    if len(errores) < 20: 
                        errores.append((archivo.filename,None,str(error)))
                        continue

            archivos_procesados += 1
            filas_procesadas += (contador['filas_leidas'] - filas_antes)

            if archivos_procesados % 1000 == 0:

                transcurrido = monotonic() - inicio_proceso

                velocidad = filas_procesadas / max(transcurrido,1)

                print(f"Archivos:{archivos_procesados:,} |"
                      f"Filas: {filas_procesadas:,} | "
                      f"Velocidad: {velocidad:,.0f} filas/s",flush=True)

    if conexion is not None and filas_lote > 0:

        if exportador is not None: exportador.vaciar_buffers()

        exportador.vaciar_buffers()

        conexion.commit()

        filas_confirmadas += filas_lote
        print(f"SQLite | Filas confimadas: {filas_confirmadas:,}",flush=True)

    return resumen,estados_enlace,errores

def validar_configuracion(ruta_zip,campaign_id,source_profile):

    if source_profile not in ("servidor","raspberry"): raise ValueError(f"Perfil desconocido: {source_profile}")

    with ZipFile(ruta_zip,"r") as archivo_zip:
        for archivo in archivo_zip.infolist():

            if archivo.is_dir(): continue
            if identificar_rol(archivo.filename) != "acustica_fuente": continue

            muestra = leer_muestra_csv(archivo_zip,archivo,max_files=1)

            if not muestra['filas']: continue

            cabecera = muestra['cabecera']

            perfil_detectado,_ = detectar_formato_acustico(cabecera)

            if perfil_detectado != source_profile: raise ValueError(f"Perfil indicado: {source_profile}. Perfil detectado: {perfil_detectado}")

            fila = muestra["filas"][0]

            if len(fila) != len(cabecera): continue

            registro = dict(zip(cabecera,fila))

            columna_fecha = ("Timestamp" if perfil_detectado == "servidor" else "date")

            fecha,estado = interpretar_timestamp(registro[columna_fecha])

            if estado != "ok": continue

            if len(campaign_id) == 4 and campaign_id.isdigit():

                if fecha.year != int(campaign_id): raise ValueError(f"Campaña indicada: {campaign_id}. Año encontrado: {fecha.year}")

            print(f"Perfil validado: {perfil_detectado}")
            print(f"Fecha de ejemplo: {fecha}")

            return

    raise ValueError(f"No se ha podido validar la configuración meidante una muestra acústica.")



if __name__ == '__main__':

    ruta = input("Introduce la ruta del ZIP: ")
    campana = input("Identificador de campaña: ")
    perfil = input("Perfil de adquisición: ")
    modo = input("Modo de ejecución (piloto/completo): ").strip().lower()

    if modo not in ("piloto","completo"): raise ValueError(f"Modo desconocido: {modo}")

    limite = 3 if modo == "piloto" else None

    tamano_lote = 1000 if modo == "piloto" else 50000

    Path("output").mkdir(exist_ok=True)

    ruta_salida = Path("output") / ( f"{modo}_{uuid4().hex[:8]}")
    with ExportadorHorario(ruta_salida) as exportador:

        ruta_indice = ruta_salida / "indice.sqlite"

        with closing(sqlite3.connect(ruta_indice)) as conexion:
            
            with conexion:
                crear_indice(conexion)
                resumen,estados,errores = procesar_zip(ruta.strip().strip('"'),campana.strip(),perfil.strip().lower(),limite_por_grupo=limite,conexion=conexion,exportador=exportador,tamano_lote=tamano_lote)

            print(f"\n--- AUDITORÍA DE ENLACES ---")

            consulta = resumen_enlaces(conexion)

            columnas = [columna[0] for columna in consulta.description]

            for fila in consulta:

                print()
                for nombre,valor in zip(columnas,fila):
                    print(f"{nombre:<25} {valor}")

            print("\n--- AUDITORÍA DE DUPLICADOS ---")

            for resultado in resumen_duplicados(conexion):

                print()

                for variable, valor in resultado.items():

                    print(f"{variable:<25} {valor}")

        print("\n--- REGISTROS EXPORTADOS ---")

        for rol, cantidad in exportador.contadores.items():

            print(f"{rol:<25}{cantidad:>10}")

        print("\n--- INCIDENCIAS REGISTRADAS ---")

        for tipo, cantidad in exportador.contadores_incidencias.items():

            print(f"{tipo:<25}{cantidad:>10}")

    print("Total de incidencias:",sum(exportador.contadores_incidencias.values()))

    print("\nVariantes de esquema:",len(exportador.variantes_esquema))

    informe = finalizar_exportacion(ruta_salida,resumen,limite_por_grupo=limite)
    print(f"\n--- VALIDACIÓN FINAL ---")
    for variable,valor in informe.items():
        print(f"{variable:<25} {valor}")

    print(f"\nResultados guardados en: {ruta_salida}")
    print(f"Índice generado: {ruta_indice}")

    informes_continuidad = auditar_continuidad(ruta_salida,perfil.strip().lower())

    print("\n--- CONTINUIDAD TEMPORAL ---")

    for informe in informes_continuidad:

        print()

        for variable, valor in informe.items():

            print(f"{variable:<30} {valor}")

    print("\n--- RESUMEN DEL PROCESAMIENTO ---")

    for grupo,contador in sorted(resumen.items()):

        print(f"\n{grupo}")

        for indicador,cantidad in contador.items():

            print(f"  {indicador:<25}{cantidad:>10}")

    print("\n--- ESTADOS DE ENLACE ---")

    for estado,cantidad in estados.items():

        print(f"{estado:<30}{cantidad:>10}")

    print("\n--- EJEMPLOS DE ERRORES ---")

    for archivo,fila,error in errores:

        print(f"{archivo} | Fila: {fila} | {error}")