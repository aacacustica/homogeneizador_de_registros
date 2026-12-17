import csv
import json

from datetime import datetime
from pathlib import Path
from collections import Counter

CAMPOS_REGIMEN = ("campaign_id","device_id",
                  "ac_utc_offset_minutes",
                  "pred_utc_offset_minutes",
                  "ac_time_consistency",
                  "pred_time_consistency",
                  "comparacion_utc_declarada",
                  "diferencia_utc_declarada_s",
                  "comparacion_utc_epoch",
                  "diferencia_utc_epoch_s",
                  "diferencia_utc_epoch_s",
                  "ac_utc_verificada_presente",
                  "pred_utc_verificada_presente")


def comparar_utc(acustica,prediccion):

    if not acustica and not prediccion: return 'ambas_ausentes',None
    if not acustica: return 'solo_prediccion',None
    if not prediccion: return 'solo_acustica',None

    fecha_acustica = datetime.fromisoformat(acustica)
    fecha_prediccion = datetime.fromisoformat(prediccion)

    if (fecha_acustica.utcoffset is None or fecha_prediccion.utcoffset is None): raise ValueError(f"Fecha sin referencia UTC")

    diferencia = (fecha_prediccion - fecha_acustica).total_seconds()

    estado = ("coinciden" if diferencia == 0 else "discrepan")

    return estado,diferencia

def identificar_regimen(registro):

    estado_utc, diferencia_utc = comparar_utc(registro['ac_timestamp_utc_declared'],registro['pred_timestamp_utc_declared'])
    estado_epoch,diferencia_epoch = comparar_utc(registro['ac_timestamp_utc_from_epoch'],registro['pred_timestamp_utc_from_epoch'])

    return (
        registro["campaign_id"],
        registro["device_id"],

        registro["ac_utc_offset_minutes"] or None,
        registro["pred_utc_offset_minutes"] or None,

        registro["ac_time_consistency"],
        registro["pred_time_consistency"],

        estado_utc,
        diferencia_utc,

        estado_epoch,
        diferencia_epoch,

        bool(registro["ac_timestamp_utc_verified"]),
        bool(registro["pred_timestamp_utc_verified"])
    )

def auditar_referencia_temporal(origen):

    origen = Path(origen)
    
    regimenes = Counter()
    regimenes_diarios = Counter()

    archivos = sorted(ruta for ruta in origen.rglob("*.csv" )if ruta.parent.name == "paired")

    if not archivos: raise ValueError(f"No se han encontrado datos emparejados.")

    filas_leidas = 0

    for ruta in archivos:

        with ruta.open(encoding='utf-8',newline="") as archivo:

            lector = csv.DictReader(archivo,strict=True)

            for registro in lector:

                regimen = identificar_regimen(registro)

                if len(regimen) != len(CAMPOS_REGIMEN):raise RuntimeError(f"Esquema temporal incorrecto: "f"{len(regimen)} valores para "f"{len(CAMPOS_REGIMEN)} campos")

                regimenes[regimen] += 1
                fecha = registro['timestamp_nominal'][:10]
                regimenes_diarios[(fecha,*regimen)] += 1
                filas_leidas += 1

    with (origen / "informe_espectral.json").open(encoding='utf-8') as archivo: informe_original = json.load(archivo)

    if filas_leidas != informe_original['filas_exportadas']: raise RuntimeError(f"El número de registros no coincide")

    resumen = [{**dict(zip(CAMPOS_REGIMEN,regimen)),"registros": cantidad} for regimen, cantidad in regimenes.items()]
    resumen_diario = [{**dict(zip(("fecha",*CAMPOS_REGIMEN),regimen)),"registros":cantidad} for regimen,cantidad in regimenes_diarios.items()]

    informe = {

        "filas_leidas": filas_leidas,
        "archivos_csv": len(archivos),

        "regimenes_detectados": len(regimenes),

        "regimenes": resumen,

        "regimenes_diarios": resumen_diario

    }

    ruta_informe = ( origen / "informe_referencia_temporal.json")

    with ruta_informe.open("x", encoding='utf-8') as archivo: json.dump(informe,archivo,indent=4,ensure_ascii=False)

    return informe


if __name__ == "__main__":

    origen = input("Ruta de los datos homogeneizados: ").strip().strip('"')
        
    

    informe = auditar_referencia_temporal(origen)

    print("\n--- AUDITORÍA DE REFERENCIA TEMPORAL ---")

    print(f"Filas: {informe['filas_leidas']:,}")

    print(f"Regímenes detectados: "f"{informe['regimenes_detectados']}")

    for regimen in informe["regimenes"]:

        print()

        for indicador, valor in regimen.items(): print(f"{indicador:<35} {valor}")

    print("\nInforme generado correctamente")