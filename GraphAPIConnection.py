import os
import requests
from dotenv import load_dotenv
from msal import ConfidentialClientApplication

# === Load credentials ===
load_dotenv()

TENANT_ID = os.getenv("TENANT_ID")
CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
SHAREPOINT_SITE_ID = os.getenv("SHAREPOINT_SITE_ID")  # full format: domain,guid,guid
SHAREPOINT_LIST_ID = os.getenv("SHAREPOINT_LIST_ID")  # use the confirmed ID here

# === Step 1: Authenticate ===
authority = f"https://login.microsoftonline.com/{TENANT_ID}"
app = ConfidentialClientApplication(
    CLIENT_ID,
    authority=authority,
    client_credential=CLIENT_SECRET
)

token_response = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])

if "access_token" not in token_response:
    print("❌ Failed to get token.")
    print("🔁 Error:", token_response.get("error"))
    print("📄 Description:", token_response.get("error_description"))
    exit()

access_token = token_response["access_token"]
headers = {"Authorization": f"Bearer {access_token}"}
print("✅ Access token acquired.")

# === Step 2: Fetch list items using direct list ID ===
item_url = f"https://graph.microsoft.com/v1.0/sites/{SHAREPOINT_SITE_ID}/lists/{SHAREPOINT_LIST_ID}/items?expand=fields"
response = requests.get(item_url, headers=headers)
data = response.json()

if response.status_code != 200 or "value" not in data:
    print("❌ Failed to fetch items.")
    print("📄 Status Code:", response.status_code)
    print("📄 Error Code:", data.get("error", {}).get("code"))
    print("📄 Message:", data.get("error", {}).get("message"))
    exit()

# === Step 3: Print items ===
print(f"\n📋 Items in list {SHAREPOINT_LIST_ID}:\n")
for item in data["value"]:
    print(item["fields"])
