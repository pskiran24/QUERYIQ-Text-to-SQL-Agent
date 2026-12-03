
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError


# Load environment variables from project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


def create_db_engine():
    """
    Create a SQL Server connection using Windows Authentication.
    """

    server = os.getenv("DB_SERVER")
    database = os.getenv("DB_NAME")
    driver = os.getenv("DB_DRIVER")
    trust_cert = os.getenv("DB_TRUST_CERT", "yes")

    if not all([server, database, driver]):
        raise ValueError(
            "Missing database configuration. Check your .env file."
        )

    connection_string = (
        f"DRIVER={{{driver}}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        "Trusted_Connection=yes;"
        "Encrypt=yes;"
        f"TrustServerCertificate={trust_cert};"
    )

    connection_url = URL.create(
        "mssql+pyodbc",
        query={"odbc_connect": connection_string}
    )

    engine = create_engine(
        connection_url,
        pool_pre_ping=True,
        echo=False
    )

    return engine


# Create reusable database engine
engine = create_db_engine()


def test_connection():
    """
    Test the database connection and return database information.
    """

    try:
        with engine.connect() as connection:

            result = connection.execute(
                text("""
                    SELECT
                        DB_NAME() AS DatabaseName,
                        GETDATE() AS ServerTime,
                        SYSTEM_USER AS ConnectedUser
                """)
            )

            row = result.fetchone()

            print("Database connection successful!")
            print(f"Database: {row.DatabaseName}")
            print(f"Server Time: {row.ServerTime}")
            print(f"Connected User: {row.ConnectedUser}")

            return True

    except SQLAlchemyError as error:

        print("Database connection failed!")
        print(f"Error: {error}")

        return False


if __name__ == "__main__":
    test_connection()
