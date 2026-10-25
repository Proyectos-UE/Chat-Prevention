import gc
import glob
import os
import polars as pl


def procesar_parquets_grandes(
    directorio_entrada: str,
    directorio_salida: str,
    columna_id: str = "id",
    patron_archivo: str = "*chunk_*.parquet",
):
    os.makedirs(directorio_salida, exist_ok=True)

    # Ordenar estrictamente los archivos
    archivos = sorted(
        glob.glob(os.path.join(directorio_entrada, patron_archivo))
    )

    if not archivos:
        print(f"No se encontraron archivos en '{directorio_entrada}'")
        return None

    registro_ids = []
    id_actual = 1

    for ruta_archivo in archivos:
        nombre_archivo = os.path.basename(ruta_archivo)
        print(f"Procesando: {nombre_archivo}...")

        # Leer metadatos diferidos para saber el recuento de filas rápidamente
        df_lazy = pl.scan_parquet(ruta_archivo)
        num_filas = df_lazy.select(pl.len()).collect().item()

        if num_filas == 0:
            print(f"  -> Saltando {nombre_archivo}: sin datos.")
            continue

        id_inicio = id_actual
        id_fin = id_actual + num_filas - 1

        # Cargar y añadir el ID consecutivo
        df = df_lazy.collect()
        df = df.with_columns(
            pl.int_range(id_inicio, id_fin + 1, dtype=pl.Int64).alias(columna_id)
        )

        # Mover la columna de ID al principio
        columnas = [columna_id] + [c for c in df.columns if c != columna_id]
        df = df.select(columnas)

        # Guardar en la carpeta de salida
        ruta_salida = os.path.join(directorio_salida, f"procesado_{nombre_archivo}")
        df.write_parquet(
            ruta_salida, compression="zstd"
        )  # 'zstd' comprime muy bien y rápido

        registro_ids.append(
            {
                "archivo_origen": nombre_archivo,
                "archivo_destino": os.path.basename(ruta_salida),
                "total_filas": num_filas,
                "id_inicio": id_inicio,
                "id_fin": id_fin,
            }
        )

        print(
            f"  -> Finalizado: {num_filas:,} filas | IDs: [{id_inicio:,} a {id_fin:,}]"
        )

        # Avanzar el contador de IDs
        id_actual = id_fin + 1

        # Liberar memoria de forma explícita antes del siguiente archivo
        del df, df_lazy
        gc.collect()

    # Guardar el registro de trazabilidad de los IDs
    df_registro = pl.DataFrame(registro_ids)
    ruta_registro = os.path.join(directorio_salida, "registro_rangos_ids.csv")
    df_registro.write_csv(ruta_registro)

    print(f"\n¡Completado! Registro guardado en: {ruta_registro}")
    return df_registro


# Ejemplo de ejecución para tu estructura de carpetas:
if __name__ == "__main__":
    DIR_ENTRADA = r"C:\Users\rafap\OneDrive\Documentos\Github\Chat-Prevention\data\wildchat_parquet"  # Ruta donde están tus archivos
    DIR_SALIDA = r"C:\Users\rafap\OneDrive\Documentos\Github\Chat-Prevention\data\wildchat_parquet_con_ids"

    procesar_parquets_grandes(DIR_ENTRADA, DIR_SALIDA)