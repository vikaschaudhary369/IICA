import requests
from msal import ConfidentialClientApplication
from config import (
    TENANT_ID, CLIENT_ID, CLIENT_SECRET,
    SHAREPOINT_SITE_ID, PROJECT_LIST_ID, TASK_LIST_ID
)

def _get_access_token():
    """
    Authenticates with Microsoft Graph using client credentials
    and returns an access token.
    """
    authority = f"https://login.microsoftonline.com/{TENANT_ID}"
    app = ConfidentialClientApplication(
        CLIENT_ID,
        authority=authority,
        client_credential=CLIENT_SECRET
    )
    token_response = app.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])

    if "access_token" not in token_response:
        print("❌ Token error:", token_response.get("error_description"))
        return None
    return token_response["access_token"]

def get_sharepoint_items(list_type="project"):
    """
    Fetches items from the specified SharePoint list.
    list_type: 'project' or 'task'
    """
    list_id = PROJECT_LIST_ID if list_type == "project" else TASK_LIST_ID
    access_token = _get_access_token()
    if not access_token:
        return []

    headers = {"Authorization": f"Bearer {access_token}"}
    url = f"https://graph.microsoft.com/v1.0/sites/{SHAREPOINT_SITE_ID}/lists/{list_id}/items?expand=fields"
    response = requests.get(url, headers=headers)

    if response.status_code != 200:
        print("❌ SharePoint fetch failed:", response.text)
        return []

    return [item["fields"] for item in response.json().get("value", [])]

def join_tasks_with_projects(tasks, projects):
    """
    Merges task items with their related project fields.
    """
    project_dict = {proj.get('Project_ID'): proj for proj in projects if 'Project_ID' in proj}
    enriched_tasks = []
    for task in tasks:
        proj_id = task.get('Project_ID') or task.get('proj_id')
        task_copy = task.copy()
        project_fields = project_dict.get(proj_id, {})
        prefixed_project = {f"Project_{k}": v for k, v in project_fields.items()}
        combined = {**task_copy, **prefixed_project}
        enriched_tasks.append(combined)
    return enriched_tasks

def list_all_sharepoint_lists():
    """
    Lists all SharePoint lists in the configured site — 
    migrated from connectSharepointCOEsite.py for debugging/admin purposes.
    """
    access_token = _get_access_token()
    if not access_token:
        return []

    headers = {"Authorization": f"Bearer {access_token}"}
    url = f"https://graph.microsoft.com/v1.0/sites/{SHAREPOINT_SITE_ID}/lists"
    resp = requests.get(url, headers=headers)
    if resp.status_code != 200:
        print("❌ Failed to connect to site:", resp.text)
        return []

    return resp.json().get("value", [])

def get_list_items_by_id(list_id):
    """
    Fetch list items directly by list ID — 
    migrated from GraphApiConnection.py.
    """
    access_token = _get_access_token()
    if not access_token:
        return []

    headers = {"Authorization": f"Bearer {access_token}"}
    url = f"https://graph.microsoft.com/v1.0/sites/{SHAREPOINT_SITE_ID}/lists/{list_id}/items?expand=fields"
    resp = requests.get(url, headers=headers)
    if resp.status_code != 200:
        print("❌ Failed to fetch items:", resp.text)
        return []

    return [item["fields"] for item in resp.json().get("value", [])]
