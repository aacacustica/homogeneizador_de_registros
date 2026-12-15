def crear_indice(conexion):


    conexion.execute("""
        CREATE TABLE enlaces (
            join_key TEXT PRIMARY KEY,
            campaign_id TEXT NOT NULL,
            device_id TEXT NOT NULL,
            n_acustica INTEGER NOT NULL,
            n_prediccion INTEGER NOT NULL
        )
    """)

def registrar_enlace(conexion,registro,rol):

    clave = registro.get("join_key")

    if clave is None: return

    if rol not in ("acustica_fuente","prediccion_1s"): return

    n_acustica = int(rol == "acustica_fuente")
    n_prediccion = int(rol == "prediccion_1s")

    conexion.execute("""
        INSERT INTO enlaces (
            join_key,
            campaign_id,
            device_id,
            n_acustica,
            n_prediccion
        )
        VALUES (?, ?, ?, ?, ?)

        ON CONFLICT(join_key)
        DO UPDATE SET
            n_acustica = n_acustica + excluded.n_acustica,
            n_prediccion = n_prediccion + excluded.n_prediccion
    """, (
        clave,
        registro["campaign_id"],
        registro["device_id"],
        n_acustica,
        n_prediccion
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