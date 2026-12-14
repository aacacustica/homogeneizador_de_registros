from core.lector_zip import inspeccionar_zip


def main():

    ruta = input("Introduce la ruta del archivo ZIP:")
    ruta = ruta.strip().strip("")

    resultado = inspeccionar_zip(ruta)

    print("\n--- INSPECCIÓN DEL ARCHIVO ---")
    print(f"Archivo: {resultado['nombre']}")
    print(f"Total de archivos: {resultado['total_archivos']}")
    print(f"Total de CSV: {resultado['total_csv']}")

    print("\n--- CLASIFICACIÓN DE REGISTROS ---\n")

    print(f"{'Dispositivo':<18}")
    print(f"{'Tipo':<18}")
    print(f"{'Version':<20}")
    print(f"{'Archivos':>10}")

    print("-" * 66)

    for clave,cantidad in sorted(resultado['resumen'].items()):

        dispositivo,tipo,version = clave
        
        print(f"{dispositivo:<18}")
        print(f"{tipo:<18}")
        print(f"{version:<20}")
        print(f"{cantidad:>10}")

    print("\n--- RUTAS DE EJEMPLO ---\n")

    for clave, ruta in sorted( resultado["ejemplos_clasificacion"].items()):

        print(f"{clave}:")
        print(f"  {ruta}\n")


if __name__ == "__main__":
    main()