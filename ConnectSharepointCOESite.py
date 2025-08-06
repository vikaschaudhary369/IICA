import os
import requests
from dotenv import load_dotenv
from msal import ConfidentialClientApplication

# === Load credentials ===
load_dotenv()

TENANT_ID = os.getenv("TENANT_ID")
CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")

# === Get Token ===
authority = f"https://login.microsoftonline.com/{TENANT_ID}"
app = ConfidentialClientApplication(
    CLIENT_ID,
    authority=authority,
    client_credential=CLIENT_SECRET
)
scope = ["https://graph.microsoft.com/.default"]
token_response = app.acquire_token_for_client(scopes=scope)

if "access_token" not in token_response:
    print("❌ Token error:", token_response.get("error_description"))
    exit()

access_token = token_response["access_token"]
headers = {"Authorization": f"Bearer {access_token}"}

# === Connect to known site ===
site_id = "interrainformationtech.sharepoint.com,9cbd2014-7ef6-44cf-b075-723baff024e0,3c482330-2256-4c58-bde8-a43d33b56e4f"

# === Fetch SharePoint Lists ===
list_url = f"https://graph.microsoft.com/v1.0/sites/{site_id}/lists"
list_resp = requests.get(list_url, headers=headers)
list_data = list_resp.json()

if list_resp.status_code != 200:
    print("❌ Failed to connect to site.")
    print("🔁 Status:", list_resp.status_code)
    print("📄 Message:", list_data.get("error", {}).get("message"))
    exit()

# === Print List Names ===
print(f"\n📋 Lists available in site '{site_id}':\n")
for lst in list_data.get("value", []):
    print(f"📄 {lst['name']} (ID: {lst['id']})")
