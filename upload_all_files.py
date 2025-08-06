import os
from azure.storage.blob import BlobServiceClient, ContentSettings
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configuration
CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
CONTAINER_NAME = os.getenv("BLOB_CONTAINER_NAME")
INPUT_FOLDER = os.getenv("INPUT_FOLDER_PATH")

# Initialize Blob Service Client
blob_service_client = BlobServiceClient.from_connection_string(CONNECTION_STRING)
container_client = blob_service_client.get_container_client(CONTAINER_NAME)

# Function to detect content type from file extension
def get_content_type(filename):
    ext = filename.split('.')[-1].lower()
    return {
        "txt": "text/plain",
        "csv": "text/csv",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pdf": "application/pdf",
        "json": "application/json",
        "jpg": "image/jpeg",
        "png": "image/png"
    }.get(ext, "application/octet-stream")

# Upload all files in the folder
for filename in os.listdir(INPUT_FOLDER):
    file_path = os.path.join(INPUT_FOLDER, filename)
    if os.path.isfile(file_path):
        try:
            blob_client = container_client.get_blob_client(filename)
            content_type = get_content_type(filename)

            with open(file_path, "rb") as data:
                blob_client.upload_blob(
                    data,
                    overwrite=True,
                    content_settings=ContentSettings(content_type=content_type)
                )
            print(f"✅ Uploaded: {filename}")
        except Exception as e:
            print(f"❌ Failed to upload {filename}: {e}")
