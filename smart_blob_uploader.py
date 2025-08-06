import os
from azure.storage.blob import BlobServiceClient, ContentSettings
from dotenv import load_dotenv
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from shutil import copyfile

# Load environment variables
load_dotenv()
CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
INPUT_FOLDER = os.getenv("INPUT_FOLDER_PATH")
TARGET_CONTAINER = "cost-improvement"

# Azure Blob Setup
blob_service_client = BlobServiceClient.from_connection_string(CONNECTION_STRING)
container_client = blob_service_client.get_container_client(TARGET_CONTAINER)

# Ensure container exists
try:
    container_client.create_container()
except Exception:
    pass  # Container may already exist

# MIME type detection
def get_content_type(filename):
    ext = filename.split('.')[-1].lower()
    return {
        "txt": "text/plain",
        "csv": "text/csv",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pdf": "application/pdf",
        "json": "application/json",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png"
    }.get(ext, "application/octet-stream")

# Upload logic for non-docx files
def upload_file(file_path, blob_path):
    content_type = get_content_type(blob_path)
    with open(file_path, "rb") as data:
        container_client.upload_blob(
            blob_path,
            data,
            overwrite=True,
            content_settings=ContentSettings(content_type=content_type)
        )
    print(f"✅ Uploaded: {blob_path}")

# Process files in input folder
for filename in os.listdir(INPUT_FOLDER):
    file_path = os.path.join(INPUT_FOLDER, filename)
    if not os.path.isfile(file_path):
        continue

    ext = filename.lower().split('.')[-1]
    base_name = os.path.splitext(filename)[0]

    if ext == "docx":
        output_dir = os.path.join(INPUT_FOLDER, base_name)
        os.makedirs(output_dir, exist_ok=True)

        # Save the original docx
        local_docx_path = os.path.join(output_dir, filename)
        copyfile(file_path, local_docx_path)

        # Extract images
        doc = Document(file_path)
        rels = doc.part._rels
        img_count = 0

        for rel in rels:
            rel_obj = rels[rel]
            if rel_obj.reltype == RT.IMAGE:
                img_count += 1
                img_data = rel_obj.target_part.blob
                img_ext = rel_obj.target_part.content_type.split('/')[-1]
                img_filename = f"image{img_count}.{img_ext}"
                img_path = os.path.join(output_dir, img_filename)
                with open(img_path, 'wb') as f:
                    f.write(img_data)

        print(f"🖼️ Extracted {img_count} image(s) from {filename}")

        # Upload all files in this folder
        for subfile in os.listdir(output_dir):
            sub_path = os.path.join(output_dir, subfile)
            blob_path = f"{base_name}/{subfile}"
            try:
                upload_file(sub_path, blob_path)
            except Exception as e:
                print(f"❌ Failed to upload {blob_path}: {e}")

    elif ext == "pdf":
        print(f"📄 Detected PDF ({filename}) — skipping image extraction for now.")
        try:
            upload_file(file_path, filename)
        except Exception as e:
            print(f"❌ Failed to upload {filename}: {e}")

    else:
        # Direct upload for all other files
        try:
            upload_file(file_path, filename)
        except Exception as e:
            print(f"❌ Failed to upload {filename}: {e}")
