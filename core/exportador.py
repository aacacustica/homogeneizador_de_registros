import csv
import json
import re
import hashlib

from pathlib import Path
from datetime import datetime
from collections import OrderedDict, Counter

class ExportadorHorario:

    def __init__(self, ruta_salida, max_abiertos=32):

        self.ruta_salida = Path(ruta_salida)
        self.ruta_salida.mkdir(parents=True,exist_ok=False)
        self.max_abiertos = max_abiertos
        self.archivos_abiertos = OrderedDict()
        self.cabeceras = {}
        self.contadores = Counter()
        self.variantes_esquema = set()
        self.archivo_incidencias = (self.ruta_salida / "incidencias.jsonl").open("w",encoding='utf-8')
        self.contadores_incidencias = Counter()

    def vaciar_buffers(self):

        for archivo,_ in self.archivos_abiertos.values(): archivo.flush()
        self.archivo_incidencias.flush()
    
    def registrar_incidencia(self,tipo,**datos):

        incidencia = {
            "tipo": tipo, 
            **datos
            }

        try:

            self.archivo_incidencias.write(json.dumps(incidencia,ensure_ascii=False,allow_nan=False) + "\n")
            self.contadores_incidencias[tipo] += 1

        except (OSError,ValueError,TypeError) as error:

            raise RuntimeError(f"Error guardando incidencia: {error}") from error
        
    def determinar_ruta(self,registro,rol):

        campana = registro['campaign_id']
        dispositivo = registro['device_id']

        for identificador in (campana,dispositivo):

            if  (not re.fullmatch(r"[A-Za-z0-9_.-]+",identificador)) or identificador in (".",".."): raise ValueError(f"Identificador no válido: {identificador}")

        timestamp = registro.get("timestamp_nominal")

        if timestamp is None: hora = "sin_fecha"
        else:
            fecha = datetime.fromisoformat(timestamp)
            hora = fecha.strftime("%Y%m%d_%H")

        base = (self.ruta_salida / campana / dispositivo)

        if rol == "acustica_fuente": return base / "acoustics" / f"{hora}.csv"
        elif rol == "prediccion_1s": return base / "predictions" / f"{hora}_tflt_w_1.0.csv"
        elif rol == "prediccion_resumen": return base / "predictions" / f"{hora}_tflt.csv"

        raise ValueError(f"Rol no exportable: {rol}")

    def revisar_registro(self,registro,rol):

        motivos = []

        if registro.get("timestamp_parse_status") != "ok": motivos.append("timestamp_no_valido")
        if registro.get("epoch_parse_status") == "invalido": motivos.append("epoch_invalido")
        if registro.get("time_consistency") == "discordancia": motivos.append("discordancia_temporal")

        estado_enlace = registro.get("join_status")

        if estado_enlace not in ("candidata","resumen_grabacion"): motivos.append(f"enlace_{estado_enlace}")

        if registro.get("csv_recorded"): motivos.append("csv_recuperado")
        if registro.get("prediction_status") in ("incompleto","dato_ausente"): motivos.append(registro['prerediction_status'])

        if motivos:

            self.registrar_incidencia(
                "aviso_registro",
                campaign_id=registro["campaign_id"],
                device_id=registro["device_id"],
                rol=rol,
                source_file=registro["source_file"],
                source_record=registro["source_record"],
                timestamp_original=registro["timestamp_original"],
                join_key=registro.get("join_key"),
                relative_seconds_raw=registro.get(
                    "relative_seconds_raw"
                ),
                motivos=motivos
            )
    def obtener_escritor(self,ruta,cabecera):

        if ruta in self.archivos_abiertos: 
            archivo,escritor = self.archivos_abiertos.pop(ruta)
            self.archivos_abiertos[ruta] = (archivo,escritor)
            return escritor

        if len(self.archivos_abiertos) >= self.max_abiertos:
            _,(archivo,_) = (self.archivos_abiertos.popitem(last=False))
            archivo.close()

        ruta.parent.mkdir(parents=True,exist_ok=True)
        nuevo = not ruta.exists()
        archivo = ruta.open("a",encoding="utf-8",newline="")
        escritor = csv.DictWriter(archivo,fieldnames=cabecera)

        if nuevo: escritor.writeheader()

        self.archivos_abiertos[ruta] = (archivo,escritor)

        return escritor

    def guardar(self,registro,rol):

        try:

            ruta = self.determinar_ruta(registro,rol)

            cabecera = tuple(registro.keys())
            anterior = self.cabeceras.get(ruta)

            if anterior is not None:

                if (anterior != cabecera) and (set(anterior) != set(cabecera)):

                    firma = hashlib.sha256(json.dumps(sorted(cabecera).encode("utf-8"))).hexdigest()[:12]
                    ruta = ruta.with_name(f"{ruta.stem}_schema_{firma}.csv")
                    self.variantes_esquema.add(str(ruta))

            if ruta not in self.cabeceras: self.cabeceras[ruta] = cabecera
            escritor = self.obtener_escritor(ruta,self.cabeceras[ruta])

            fila = {}

            for clave,valor in registro.items():
                
                if isinstance(valor,(list,dict)): fila[clave] = json.dumps(valor,ensure_ascii=False)
                elif valor is None: fila[clave] = ""
                else: fila[clave] = valor

            escritor.writerow(fila)
            self.contadores[rol] += 1

        except (OSError,ValueError,TypeError,csv.Error) as error:

            raise RuntimeError(f"Error de exportación: {error}") from error


    def cerrar(self):

        try:
            for archivo,_ in self.archivos_abiertos.values(): archivo.close()

        finally:
            self.archivos_abiertos.clear()
            self.archivo_incidencias.close()

    def __enter__(self):
        return self

    def __exit__(self,exc_type,exc_value,traceback):
        self.cerrar()
