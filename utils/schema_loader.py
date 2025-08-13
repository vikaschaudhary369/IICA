from azure.storage.blob import BlobServiceClient
from config import AZURE_STORAGE_CONNECTION_STRING, BLOB_CONTAINER_NAME, SCHEMA_BLOB_NAME

# Cache variable (so we load schema only once per runtime)
_cached_pg_schema = None

def load_pg_schema_from_blob():
    """
    Downloads the PostgreSQL schema text file from Azure Blob Storage.
    """
    try:
        blob_service_client = BlobServiceClient.from_connection_string(AZURE_STORAGE_CONNECTION_STRING)
        blob_client = blob_service_client.get_blob_client(
            container=BLOB_CONTAINER_NAME,
            blob=SCHEMA_BLOB_NAME
        )
        blob_data = blob_client.download_blob().readall()
        return blob_data.decode("utf-8")
    except Exception as e:
        print("❌ Blob schema load error:", e)
        return ""

def get_pg_schema():
    """
    Returns the cached schema; loads it from Azure Blob Storage if needed.
    """
    global _cached_pg_schema
    if not _cached_pg_schema:
        _cached_pg_schema = load_pg_schema_from_blob()
    return _cached_pg_schema
