import json
import hashlib

def crear_indice(conexion):


    conexion.execute("""
        CREATE TABLE enlaces (

            join_key TEXT PRIMARY KEY,
            campaign_id TEXT NOT NULL,
            device_id TEXT NOT NULL,

            n_acustica INTEGER NOT NULL,
            n_prediccion INTEGER NOT NULL,

            firma_fila_acustica BLOB,
            firma_fila_prediccion BLOB,

            firma_datos_acustica BLOB,
            firma_datos_prediccion BLOB,

            fila_distinta_acustica INTEGER NOT NULL DEFAULT 0,
            fila_distinta_prediccion INTEGER NOT NULL DEFAULT 0,

            datos_distintos_acustica INTEGER NOT NULL DEFAULT 0,
            datos_distintos_prediccion INTEGER NOT NULL DEFAULT 0

        )
    """)


def registrar_enlace(conexion,registro,rol,cabecera,fila):

    clave = registro.get("join_key")

    if clave is None: return

    if rol not in ("acustica_fuente","prediccion_1s"): return

    modalidad = ("acustica" if rol == "acustica_fuente" else "prediccion")
    firma_fila = generar_huella(dict(zip(cabecera,fila)))
    firma_datos = obtener_huella(registro,rol)


    conexion.execute(f"""
        INSERT INTO enlaces (
            join_key,
            campaign_id,
            device_id,
            n_acustica,
            n_prediccion,
            firma_fila_{modalidad},
            firma_datos_{modalidad}
        )

        VALUES (?, ?, ?, ?, ?, ?, ?)

        ON CONFLICT(join_key)

        DO UPDATE SET

            n_{modalidad} = n_{modalidad} + 1,

            fila_distinta_{modalidad} =
                fila_distinta_{modalidad} OR COALESCE(
                    firma_fila_{modalidad} !=
                    excluded.firma_fila_{modalidad}, 0
                ),

            datos_distintos_{modalidad} =
                datos_distintos_{modalidad} OR COALESCE(
                    firma_datos_{modalidad} !=
                    excluded.firma_datos_{modalidad}, 0
                ),

            firma_fila_{modalidad} = COALESCE(
                firma_fila_{modalidad},
                excluded.firma_fila_{modalidad}
            ),

            firma_datos_{modalidad} = COALESCE(
                firma_datos_{modalidad},
                excluded.firma_datos_{modalidad}
            )

    """, (
        clave,
        registro["campaign_id"],
        registro["device_id"],
        int(modalidad == "acustica"),
        int(modalidad == "prediccion"),
        firma_fila,
        firma_datos
    ))

def resumen_enlaces(conexion):
    
    return conexion.execute("""
        SELECT
            campaign_id,
            device_id,

            COUNT(*) AS claves_totales,

            SUM(CASE
                WHEN n_acustica = 1 AND n_prediccion = 1
                THEN 1 ELSE 0 END) AS univocas,

            SUM(CASE
                WHEN n_acustica > 0 AND n_prediccion = 0
                THEN 1 ELSE 0 END) AS solo_acustica,

            SUM(CASE
                WHEN n_acustica = 0 AND n_prediccion > 0
                THEN 1 ELSE 0 END) AS solo_prediccion,

            SUM(CASE
                WHEN n_acustica > 0 AND n_prediccion > 0
                AND (n_acustica > 1 OR n_prediccion > 1)
                THEN 1 ELSE 0 END) AS ambiguas,

            SUM(CASE
                WHEN n_acustica > 1
                THEN 1 ELSE 0 END) AS multiples_acustica,

            SUM(CASE
                WHEN n_prediccion > 1
                THEN 1 ELSE 0 END) AS multiples_prediccion

        FROM enlaces

        GROUP BY campaign_id, device_id

        ORDER BY campaign_id, device_id
    """)

def resumen_duplicados(conexion):

    for modalidad in ("acustica","prediccion"):


        consulta = conexion.execute(f"""
            SELECT
                campaign_id,
                device_id,

                SUM(CASE
                    WHEN n_{modalidad} > 1
                    THEN 1 ELSE 0 END) AS multiples,

                SUM(CASE
                    WHEN n_{modalidad} > 1
                    AND fila_distinta_{modalidad} = 0
                    THEN 1 ELSE 0 END) AS exactos,

                SUM(CASE
                    WHEN n_{modalidad} > 1
                    AND fila_distinta_{modalidad} = 1
                    AND datos_distintos_{modalidad} = 0
                    THEN 1 ELSE 0 END) AS equivalentes,

                SUM(CASE
                    WHEN n_{modalidad} > 1
                    AND datos_distintos_{modalidad} = 1
                    THEN 1 ELSE 0 END) AS discrepantes,

                SUM(CASE
                    WHEN n_{modalidad} > 1
                    THEN n_{modalidad} - 1
                    ELSE 0 END) AS filas_adicionales

            FROM enlaces

            GROUP BY campaign_id, device_id

            ORDER BY campaign_id, device_id
        """)

        columnas = [
            columna[0]
            for columna in consulta.description
        ]

        for fila in consulta:

            resultado = dict(zip(columnas, fila))

            resultado["modalidad"] = modalidad

            yield resultado


def generar_huella(datos):

    contenido = json.dumps(datos,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
    return hashlib.sha256(contenido.encode("utf-8")).digest()

def obtener_huella(registro,rol):

    if rol == "acustica_fuente":

        parametros = ("LA","LC","LZ","LAmax","LAmin")

        datos = {
            clave: valor
            for clave,valor in registro.items() if clave in parametros or clave.endswith("Hz")
        }

    else:

        datos = {
            "classes": registro['classes'],
            "probabilities": registro['probabilities'],
            'prediction_status': registro['prediction_status']
        }

    return generar_huella(datos)