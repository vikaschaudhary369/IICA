import os
from datetime import datetime, timedelta
from azure.storage.blob import (
    BlobServiceClient,
    BlobSasPermissions,
    generate_blob_sas,
    ContentSettings,
    BlobClient
)
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configuration
account_name = os.getenv("AZURE_STORAGE_ACCOUNT_NAME")
account_key = os.getenv("AZURE_STORAGE_ACCOUNT_KEY")
container_name = os.getenv("BLOB_CONTAINER_NAME")
input_folder = os.getenv("INPUT_FOLDER_PATH")

# Helper to detect file content type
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

# Upload loop
for filename in os.listdir(input_folder):
    file_path = os.path.join(input_folder, filename)

    if not os.path.isfile(file_path) or filename.lower().endswith('.exe'):
        print(f"⏭️ Skipping: {filename}")
        continue

    try:
        # 1. Set 15-min expiry
        expiry_time = datetime.utcnow() + timedelta(minutes=15)

        # 2. Generate SAS token
        sas_token = generate_blob_sas(
            account_name=account_name,
            container_name=container_name,
            blob_name=filename,
            account_key=account_key,
            permission=BlobSasPermissions(read=True, write=True, create=True),
            expiry=expiry_time
        )

        # 3. Upload using SAS URL
        blob_url = f"https://{account_name}.blob.core.windows.net/{container_name}/{filename}?{sas_token}"
        blob_client = BlobClient.from_blob_url(blob_url)

        with open(file_path, "rb") as data:
            blob_client.upload_blob(
                data,
                overwrite=True,
                content_settings=ContentSettings(content_type=get_content_type(filename))
            )

        print(f"✅ Uploaded: {filename}")
        print(f"🔐 SAS Token: {sas_token}")
        print(f"⏳ Expires At (UTC): {expiry_time}")
        print(f"🔗 SAS URL: {blob_url}")
        print("-" * 80)

    except Exception as e:
        print(f"❌ Failed to upload {filename}: {e}")
