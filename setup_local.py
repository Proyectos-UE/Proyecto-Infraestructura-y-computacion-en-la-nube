
"""Prepara la configuracion y los datos para ejecutar la API en local."""

from pathlib import Path
import secrets

from dotenv import load_dotenv

import db
from ingest import read_csv, publish, save_manifest


ROOT = Path(__file__).resolve().parent


def main():
    # Crear la configuracion si todavia no existe.
    env = ROOT / ".env"

    if not env.exists():
        api_key = secrets.token_urlsafe(32)

        env.write_text(
            f"ADMIN_API_KEY={api_key}\n",
            encoding="utf-8"
        )

        print("Archivo .env generado correctamente.")

    load_dotenv(env)

    # Importar datos solamente si no existe la base de datos.
    if not db.database_file().exists():
        source = ROOT / "sample" / "demo.csv"

        records, raw_path = read_csv(source)

        target = publish(records)

        save_manifest(
            "sample/demo.csv (synthetic)",
            records,
            target,
            raw_path
        )

        print(f"Importados {len(records)} registros.")
    else:
        print("La base de datos ya existe.")

    print("Preparacion completada.")
    print("Ejecuta: python -m uvicorn app:app")


if __name__ == "__main__":
    main()
