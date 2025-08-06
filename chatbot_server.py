import os
import json
import requests
import psycopg2
from flask import Flask, request, jsonify, render_template, session
from flask_session import Session
from dotenv import load_dotenv
from openai import OpenAI
from msal import ConfidentialClientApplication
from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.storage.blob import BlobServiceClient
from flask_cors import CORS
import tiktoken
from datetime import datetime
from pytz import timezone
from bs4 import BeautifulSoup

# === Load Environment Variables ===
load_dotenv()

""""
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "default-secret")
app.config["SESSION_TYPE"] = "filesystem"
Session(app)
"""
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "default-secret")

# Add these three lines ↓↓↓ to support chat continuation inside iframe
app.config["SESSION_TYPE"] = "filesystem"
app.config["SESSION_COOKIE_SAMESITE"] = "None"
app.config["SESSION_COOKIE_SECURE"] = True  # HTTPS is required for this to work

Session(app)

# Add this line to enable CORS for all routes
CORS(app, supports_credentials=True)

# === Configuration ===
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=OPENAI_API_KEY)

AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_SEARCH_ENDPOINT")
AZURE_SEARCH_KEY = os.getenv("AZURE_SEARCH_KEY")
AZURE_SEARCH_INDEXES = os.getenv("AZURE_SEARCH_INDEXES").split(",")

TENANT_ID = os.getenv("TENANT_ID")
CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
SHAREPOINT_SITE_ID = os.getenv("SHAREPOINT_SITE_ID")
SHAREPOINT_LIST_ID = "7f73afb5-fed2-49a7-a459-027a5f65765e"
# New SharePoint List IDs for Project Management
PROJECT_LIST_ID = "d1128851-8a41-42c8-a857-0b00531d9620"
TASK_LIST_ID = "db906fc9-53b4-45b1-8eb2-3cc63c44e346"

AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
BLOB_CONTAINER_NAME = "db-references"
SCHEMA_BLOB_NAME = "PartsInvDB_Full_Schema.txt"

cached_pg_schema = None


def add_message(role, content):
    if "chat_history" not in session:
        session["chat_history"] = []
    session["chat_history"].append({"role": role, "content": content})
    session["chat_history"] = session["chat_history"][-10:]
    session.modified = True


def get_chat_history():
    return session.get("chat_history", [])


def reset_chat_history():
    session.pop("chat_history", None)
    session.pop("last_entities", None)
    session.pop("last_data_source", None)


def load_pg_schema_from_blob():
    try:
        blob_service_client = BlobServiceClient.from_connection_string(AZURE_STORAGE_CONNECTION_STRING)
        blob_client = blob_service_client.get_blob_client(container=BLOB_CONTAINER_NAME, blob=SCHEMA_BLOB_NAME)
        return blob_client.download_blob().readall().decode("utf-8")
    except Exception as e:
        print("Blob schema load error:", e)
        return ""


def get_pg_schema():
    global cached_pg_schema
    if not cached_pg_schema:
        cached_pg_schema = load_pg_schema_from_blob()
    return cached_pg_schema


def execute_sql_query(sql_query):
    try:
        conn = psycopg2.connect(
            host=DB_HOST, port=DB_PORT, dbname=DB_NAME, user=DB_USER, password=DB_PASSWORD
        )
        cursor = conn.cursor()
        cursor.execute(sql_query)
        rows = cursor.fetchall()
        colnames = [desc[0] for desc in cursor.description]
        result = [dict(zip(colnames, row)) for row in rows]
        cursor.close()
        conn.close()
        return result
    except Exception as e:
        return str(e)


def get_sharepoint_items(list_type="project"):
    """
    Fetches items from the specified SharePoint list.
    :param list_type: 'project' or 'task'
    :return: List of SharePoint fields (dicts)
    """
    list_id = PROJECT_LIST_ID if list_type == "project" else TASK_LIST_ID

    authority = f"https://login.microsoftonline.com/{TENANT_ID}"
    app_msal = ConfidentialClientApplication(CLIENT_ID, authority=authority, client_credential=CLIENT_SECRET)
    token_response = app_msal.acquire_token_for_client(scopes=["https://graph.microsoft.com/.default"])
    access_token = token_response.get("access_token")

    if not access_token:
        return []

    headers = {"Authorization": f"Bearer {access_token}"}
    url = f"https://graph.microsoft.com/v1.0/sites/{SHAREPOINT_SITE_ID}/lists/{list_id}/items?expand=fields"
    response = requests.get(url, headers=headers)

    if response.status_code != 200:
        print("❌ SharePoint fetch failed:", response.text)
        return []

    return [item["fields"] for item in response.json().get("value", [])]


def extract_entities(text):
    prompt = f"Extract any company or person names mentioned in this sentence:\n\n{text}\n\nRespond with JSON like: {{\"company\": \"...\", \"person\": \"...\"}}"
    try:
        entity_resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )
        raw = entity_resp.choices[0].message.content.strip()
        return json.loads(raw)
    except:
        return {}


def resolve_follow_up_question(followup_question, chat_history):
    prompt = f"""
You are a helpful assistant.

Here is the recent chat history between the user and assistant:
{json.dumps(chat_history[-5:], indent=2)}

The user has now asked a follow-up question:
"{followup_question}"

### Your task has two parts:

1. **Determine if this question depends on the previous conversation**. Does it include vague references like::
    - "her", "his", "their", "them"
    - "that person", "that company"
    - "those tasks", "those items", "that list", "it"
    - "that Supplier", "that parts"

    ...with the appropriate specific values from the entity data above.

2. If YES, rewrite the question to be fully self-contained using the appropriate values from the chat history.
If NO, just return the original question unchanged.

Use context from the conversation above.

Only return the final rewritten or unchanged question. Do not explain anything.
    Return clean plain text only. Do NOT include triple backticks, markdown, or formatting.
"""
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print("Follow-up resolution failed:", e)
        return followup_question


def is_follow_up_question(user_question, chat_history):
    prompt = f"""
You are a strict classification assistant.

Determine if the following user question depends on earlier messages to make sense. ONLY respond YES if it contains vague words or pronouns such as:
- "those", "them", "it", "that step", "this task", "their project", etc.

Here is the previous conversation:
{json.dumps(chat_history[-5:], indent=2)}

New User Question:
"{user_question}"

Does this question require context from the previous conversation to be understood?

Reply only with YES or NO. Do not explain anything.
"""
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )
        return response.choices[0].message.content.strip().lower().startswith("yes")
    except Exception as e:
        print("Follow-up classification failed:", e)
        return False

def count_tokens(messages, model="gpt-4o-mini"):
    try:
        enc = tiktoken.encoding_for_model(model)
    except KeyError:
        enc = tiktoken.get_encoding("cl100k_base")

    total_tokens = 0
    for message in messages:
        total_tokens += 4
        for key, value in message.items():
            total_tokens += len(enc.encode(value))
    total_tokens += 2
    return total_tokens

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/reset", methods=["POST"])
def reset():
    reset_chat_history()
    return jsonify({"status": "Chat history reset."})


@app.route("/ask", methods=["POST"])
def ask():
    user_question = request.json.get("question", "").strip()
    if not user_question:
        return jsonify({"error": "Question is required."}), 400

    history = get_chat_history()
    current_entities = extract_entities(user_question)

    # Rewrite follow-up questions based on last 5 messages if no new entity
    # if not current_entities and len(history) >= 2:
    # user_question = resolve_follow_up_question(user_question, history)

    if is_follow_up_question(user_question, history):
        print("🔁 Follow-up detected. Resolving...")
        user_question = resolve_follow_up_question(user_question, history)
    else:
        print("✅ Standalone question. No rewrite.")

    print("Final User Question:", user_question)
    add_message("user", user_question)

    if current_entities:
        session["last_entities"] = current_entities

    force_sp = session.get("last_data_source") == "sharepoint"

    # Check for greeting
    greeting_check = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=history + [{"role": "user", "content": f"Is this a greeting? '{user_question}' — Reply YES or NO."}],
        temperature=0
    )
    greeting_tokens = greeting_check.usage.total_tokens
    print(f"🔢 Tokens (Greeting Classification): {greeting_tokens}")
    if "yes" in greeting_check.choices[0].message.content.lower():
        answer = "<p>Hello! How can I assist you today?</p>"
        add_message("assistant", answer)
        return jsonify({"answer": answer})

    # PostgreSQL classification
    schema = get_pg_schema()
    classify_pg = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=history + [{
            "role": "user",
            "content": f"""
    You are a strict classification assistant that determines whether a user's question should be answered using SQL queries from a PostgreSQL database named PartsInvDB.

    Schema:
    {schema}

    Database Description:
    PartsInvDB manages part inventory, stocking history, dealer information, sales and purchase data, and regional mappings. It contains data on:
    - Available stock at dealer level
    - Dealer master data (name, location, status)
    - Predictive stocking suggestions
    - Sales and purchase transactions
    - Return eligibility and idle stock
    - Monthly demand trends
    - Part metadata (hazardous, returnable, oversized)
    - Dealer-region mappings

    User Question:
    "{user_question}"

    Instructions:
    - Reply only "YES" if the question can be answered using one or more tables or fields from the schema.
    - Reply "NO" if the question refers to anything unrelated to database tables, such as:
    • Login steps or credentials
    • UI screens, buttons, or interfaces
    • Connection issues, application behavior
    • Authentication or external APIs

    Examples:
    - "What is the current stock of part ABC123 at dealer H0001?" → YES
    - "List dealers with returnable parts in idle stock" → YES
    - "How many parts were sold last month by dealer H2345?" → YES
    - "Why does the app show a wrong quantity?" → NO
    - "What happens after login?" → NO
    - "Can I fix the purchase screen error?" → NO

    Your task:
    Should this user question be answered by querying the PostgreSQL schema above?

    Reply strictly with either:
    YES
    or
    NO
    """
        }],
        temperature=0
    )
    pg_response_text = classify_pg.choices[0].message.content.strip().lower()
    print("PG Classification Response:", pg_response_text)
    if "yes" in pg_response_text and "no" not in pg_response_text:
        session["last_data_source"] = "pg"
        sql_prompt = f"""
You are an expert SQL assistant. Based on the following PostgreSQL database schema for a system named PartsInvDB:

{schema}

User Question:
"{user_question}"

Instructions:
Your job is to generate a clean, accurate SQL query based on the question and the schema. Follow these rules strictly:

Classification First:
- Classify the question as one of the following:
  1. **Dealer-only**: The user asks only about dealer-level attributes such as:
     - dealer code
     - dealer name/description
     - city
     - state
     - country
     - zip code
     No mention of part numbers, part names, stock, quantities, availability, returnable, or hazardous info.

  2. **Parts-related**: The question includes any mention of:
     - part numbers, part names
     - stock, availability, quantity
     - returnable status, hazardous flag
     - sales, purchases, inventory trends

SQL Generation Rules:

If classified as **Dealer-only**:
- ONLY use the `dealer_master` table.
- DO NOT join with `dealer_daily_stock`, `parts_master`, or any other table.
- Select fields like:
  • dealer_code AS "Dealer Code"
  • dealer_description AS "Dealer Description"
  • city_nm AS "City"
  • st_cd AS "State"
  • zip_cd AS "Zip Code"
  • cntry_cd AS "Country Code"

If classified as **Parts-related**:
- Use `dealer_daily_stock` (alias d) and join with `parts_master` (alias p) ON part_no.
- If dealer info like city or name is also required, join `dealer_master` (alias dm) on dealer_code.
- Always filter using d.dealer_code = 'value' when dealer is specified.
- Use ILIKE '%value%' for all part number, name filtering, dealer description , even if the question provides a full value.
- Use ILIKE for partial string matches when:
  • The user's question includes phrases like "contains", "includes", "starts with".
  • The question refers to part numbers or codes that may be partially specified.
- Always include in SELECT:
  • p.part_no AS "Part Number"
  • p.part_name AS "Part Name"
  • d.available_qty AS "Available Quantity"
  • dm.dealer_code AS "Dealer Code"
  • dm.dealer_description AS "Dealer Description"
- Use '=' for exact matches only for non-part string fields like dealer_code, city, state, etc.
- If question compares time ranges (e.g., this month vs previous), use `month_to_dt_dmd`, `pre_month_dmd`.
- If returnable or hazardous parts are asked, filter on `part_returnable_fl`, `hazmat_item_flag`.

Output Field Naming and Cleanliness:
- Use readable aliases via `AS`, e.g.:
  • st_cd AS "State"
  • cntry_cd AS "Country Code"
- Do NOT include system fields like `last_userid_cd`, `last_updt_tm` unless explicitly requested.
- Do NOT include part-related fields in a dealer-only query.
- Do NOT fabricate or guess field/table names. Use ONLY what’s in the schema.
- When selecting columns involving dealers and parts, follow this logical column order:
  1. Dealer-related fields (e.g., dealer_code, dealer_description, city)
  2. Part-related fields (e.g., part_no, part_name, returnable flag, hazmat flag)
  3. Stock or quantity fields (e.g., available_qty)

De-duplication Rule:
- If a part (e.g., GASKET) is duplicated due to multiple rows, either:
  • Use `SELECT DISTINCT`, or
  • Use aggregation: `SUM(d.available_qty)` with GROUP BY dealer and part fields.

Join Smartly:
- Do NOT join more than necessary.
- Avoid joining tables unless the question clearly needs fields across them.

Responses:
- If the query returns 0 rows, then provide proper meaningful response not like 'No Data Found'.

- Do NOT return markdown or explanation.
- Only return the raw SQL query as plain text.
"""

        sql_gen = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=history + [{"role": "user", "content": sql_prompt}],
            temperature=0.2
        )
        sql_query = sql_gen.choices[0].message.content.strip().strip("```sql").strip("```")
        print("Generated SQL:", sql_query)

        result = execute_sql_query(sql_query)
        if isinstance(result, str):
            answer = f"<pre>{result}</pre>"
            preview_for_history = answer
        elif result:
            # Build full table for user
            table = "<table class='table table-striped table-bordered' style='width: auto; font-size: 14px;'>"
            table += "<thead class='thead-dark'><tr>" + "".join(
                f"<th>{k.upper()}</th>" for k in result[0].keys()) + "</tr></thead><tbody>"
            for row in result:
                table += "<tr>" + "".join(f"<td>{v if v is not None else ''}</td>" for v in row.values()) + "</tr>"
            table += "</tbody></table>"
            answer = table

            # Preview only top 5 for chat history
            preview_table = "<table><thead><tr>" + "".join(
                f"<th>{k.upper()}</th>" for k in result[0].keys()) + "</tr></thead><tbody>"
            for row in result[:5]:
                preview_table += "<tr>" + "".join(
                    f"<td>{v if v is not None else ''}</td>" for v in row.values()) + "</tr>"
            preview_table += "</tbody></table>"
            preview_for_history = preview_table
        else:
            answer = "No data found."
            preview_for_history = answer

        add_message("assistant", preview_for_history)
        session["last_answer"] = answer
        source = "PostgreSQL"
        print(f"📦 Answer Source: {source}")
        return jsonify({"answer": answer})

    # === SharePoint Fallback (Cleaned & Corrected) ===
    classify_sp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=history + [{
            "role": "user",
            "content": f"""
    You are a strict classifier that determines whether a user's question should be answered using a SharePoint list that contains either project or task-related data.

    Classify the following question:
    "{user_question}"

    Only respond with YES or NO. Do not explain anything. Do not say "I'm sorry".
    """
        }],
        temperature=0
    )

    sp_response_text = classify_sp.choices[0].message.content.strip().lower()
    print("🧪 SP Classifier GPT Response:", sp_response_text)

    # Keyword check for SP
    sharepoint_keywords = [
        "project", "task", "assignee", "assigned to", "end date",
        "project status", "task status", "progress", "completion", "milestone",
        "project name", "task title"
    ]
    is_sp_question = any(k in user_question.lower() for k in sharepoint_keywords)
    force_sp = request.json.get("force_sharepoint", False)
    is_sp_classified = sp_response_text.startswith("yes")

    # Final trigger condition
    trigger_sp = force_sp or is_sp_classified or is_sp_question

    print("🔁 force_sp from request:", force_sp)
    print("🔁 Keyword match for SP:", is_sp_question)
    print("🧠 Should trigger SP fallback:", trigger_sp)

    # Join helper with prefixing to avoid field overwrite
    def join_tasks_with_projects(tasks, projects):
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

    if trigger_sp:
        filtered_data = []

        if any(k in user_question.lower() for k in ["task", "assigned", "assignee", "to do", "end date"]):
            task_data = get_sharepoint_items("task")
            project_data = get_sharepoint_items("project")
            sp_data = join_tasks_with_projects(task_data, project_data)
        else:
            sp_data = get_sharepoint_items("project")

        keywords = [word.lower().strip('"?') for word in user_question.split() if word.isalpha()]
        field_names_to_check = [
            "Title", "AssignedTo", "Status", "StartDate", "EndDate", "Owner",
            "Project_Title", "Project_Status", "Project_Owner", "Project_StartDate"
        ]

        filtered_data = [
            item for item in sp_data
            if any(
                k in str(item.get(field, "")).lower()
                for field in field_names_to_check
                for k in keywords
            )
        ]

        context = "\n".join([str(d) for d in filtered_data]) or "\n".join([str(d) for d in sp_data])
        full_chat = "\n".join([f"{m['role'].capitalize()}: {m['content']}" for m in history[-6:]])

        ist_today = datetime.now(timezone("Asia/Kolkata")).strftime("%Y-%m-%d")

        sp_prompt = f"""
You are a helpful assistant. Use only the data below from a SharePoint list to answer the user's question.

The schema includes two related lists:
- Project list with fields: Project_ID, Project_Name, Start_Date, End_Date, Status
- Task list with fields: Task_ID, Task_Name, Project_ID, Start_Date, End_Date, Assigned_To, Dependent_on_Task, Status

---

Dynamic Response Rules:

1. If the user is asking about a **specific task or project by ID**, always include the ID in the response:
<b>Task ID:</b> 1002<br><b>Task:</b> Implement UI components<br><b>Assigned To:</b> Biyas Ghosh<br><b>Dependent on Task:</b> Design wireframes (Id)<br><b>Status:</b> Ongoing

2. If the user asks for multiple tasks or projects, respond with an HTML table:
<table class='table table-striped table-bordered' style='width:auto; font-size:14px;'>
  <thead class='thead-dark'>
    <tr>
     <!-- Auto-generate only the relevant <th> headers based on user's question -->
    </tr>
  </thead>
  <tbody>
    <!-- Fill each row dynamically -->
  </tbody>
</table>

Formatting Rules:
- Use "Task Name" instead of Title if it's task data, and "Project Name" for project data
- Do not mention "Due Date", only "End Date"
- Use the exact value from the "Status" field — do not infer based on other fields
- Do NOT apply any inline styling (no background-color, no <td style=...>)
- Do not include columns unrelated to the question
- Format the Date Columns into YYYY-MM-DD
- Only include "Task ID" or "Project ID" if the user explicitly mentions it or refers to specific identifiers (e.g., "task 1002", "project 101", "dependent", or "ID")
- Show Task ID for Task related information
- Show Project ID for Project related information
- Show Assigned to while showing Task Details
- Always show Task ID or Project ID if:
  - User mentions "task [ID]" or "project [ID]"
  - User asks about dependencies
  - It's necessary for clarity (like dependent_on_task queries)

--- SharePoint List Data ---
{context}
----------------------------

Conversation:
{full_chat}

----------------------------
Question: {user_question}
"""


        sp_response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=history + [{"role": "user", "content": sp_prompt}],
            temperature=0.3
        )

        def apply_status_colors(html):
            soup = BeautifulSoup(html, "html.parser")
            ist_now = datetime.now(timezone("Asia/Kolkata")).date()

            # Find index of Status and End Date columns from header
            status_idx = -1
            end_idx = -1

            thead = soup.find("thead")
            if thead:
                headers = thead.find_all("th")
                for idx, th in enumerate(headers):
                    text = th.get_text(strip=True).lower()
                    if "status" in text:
                        status_idx = idx
                    if "end date" in text:
                        end_idx = idx

            if status_idx == -1 or end_idx == -1:
                return str(soup)

            for row in soup.select("table tbody tr"):
                cells = row.find_all("td")
                if len(cells) <= max(status_idx, end_idx):
                    continue

                status_cell = cells[status_idx]
                status = status_cell.get_text(strip=True).lower()
                end_text = cells[end_idx].get_text(strip=True)

                # Clear any existing GPT style
                if "style" in status_cell.attrs:
                    del status_cell["style"]

                if status == "completed":
                    status_cell["style"] = "background-color: grey; color: white;"
                elif status == "ongoing":
                    try:
                        end_date = datetime.strptime(end_text, "%Y-%m-%d").date()
                        days_remaining = (end_date - ist_now).days

                        if days_remaining < 0:
                            status_cell["style"] = "background-color: red; color: white;"
                        elif days_remaining <= 5:
                            status_cell["style"] = "background-color: yellow; color: black;"
                        else:
                            status_cell["style"] = "background-color: green; color: white;"
                    except Exception as e:
                        print("[DEBUG] Date parse failed:", e)

            return str(soup)

        answer = sp_response.choices[0].message.content.strip()
        answer = apply_status_colors(answer)
        add_message("assistant", answer)
        session["last_answer"] = answer
        session["last_answer_source"] = "SharePoint"
        print("📦 Answer Source: SharePoint")
        return jsonify({"answer": answer})


    # Azure fallback
    session["last_data_source"] = "doc"
    merged_docs = []
    for index in AZURE_SEARCH_INDEXES:
        search_client = SearchClient(
            endpoint=AZURE_SEARCH_ENDPOINT,
            index_name=index.strip(),
            credential=AzureKeyCredential(AZURE_SEARCH_KEY)
        )
        results = search_client.search(search_text=user_question, top=6)
        merged_docs.extend(list(results))

    sources = "\n\n".join([doc.get("merged_content") or doc.get("content") or "" for doc in merged_docs])
    if not sources.strip():
        answer = "Sorry, I couldn't find relevant information."
        add_message("assistant", answer)
        return jsonify({"answer": answer})

    final_prompt = f"""You are a helpful assistant. Use only the document content below to answer the question.
Respond in HTML only.
Do NOT use triple backticks (```), markdown, or code blocks.
Only return clean HTML.

--- DOCUMENT CONTENT ---
{sources}
------------------------

Q: {user_question}
"""
    ai_response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=history + [{"role": "user", "content": final_prompt}],
        temperature=0.3
    )
    answer = ai_response.choices[0].message.content.strip()
    add_message("assistant", answer)
    session["last_answer"] = answer
    source = "AzureDocument"
    print(f"📦 Answer Source: {source}")
    return jsonify({"answer": answer})


# === Run ===
if __name__ == "__main__":
    app.run(debug=True)
