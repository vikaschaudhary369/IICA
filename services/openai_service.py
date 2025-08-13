import json
from openai import OpenAI
from config import OPENAI_API_KEY
from services.session_utils import add_message
from utils.schema_loader import get_pg_schema

# Initialise OpenAI Client
client = OpenAI(api_key=OPENAI_API_KEY)

# ============ Entity Extraction ============
def extract_entities(text):
    prompt = f"Extract any company or person names mentioned in this sentence:\n\n{text}\n\nRespond with JSON like: {{\"company\": \"...\", \"person\": \"...\"}}"
    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )
        return json.loads(resp.choices[0].message.content.strip())
    except Exception:
        return {}

# ============ Follow-up Detection & Rewrite ============
def is_follow_up_question(user_question, chat_history):
    prompt = f"""
You are a strict classification assistant.

Determine if the question needs previous conversation context.
Previous:
{json.dumps(chat_history[-5:], indent=2)}

Question: "{user_question}"
Reply YES or NO only.
"""
    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )
        return resp.choices[0].message.content.strip().lower().startswith("yes")
    except Exception:
        return False

def resolve_follow_up_question(user_question, chat_history):
    prompt = f"""
Here is the recent chat:
{json.dumps(chat_history[-5:], indent=2)}

User's follow-up: "{user_question}"

Rewrite it to be self-contained if needed, else return unchanged.
"""
    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )
        return resp.choices[0].message.content.strip()
    except Exception:
        return user_question

# ============ Greeting Detection ============
def greeting_check(history, user_question):
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=history + [{"role": "user", "content": f"Is this a greeting? '{user_question}' — Reply YES or NO."}],
        temperature=0
    )
    if "yes" in resp.choices[0].message.content.lower():
        return "<p>Hello! How can I assist you today?</p>"
    return None

# ============ PostgreSQL Path ============
def classify_postgres_question(history, user_question):
    schema = get_pg_schema()
    classify_prompt = f"""
Schema:
{schema}

Does the question need SQL using this schema?
"{user_question}"
Reply YES or NO only.
"""
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=history + [{"role": "user", "content": classify_prompt}],
        temperature=0
    )
    ans = resp.choices[0].message.content.strip().lower()
    return "yes" in ans and "no" not in ans

def generate_sql_query(history, user_question):
    schema = get_pg_schema()
    sql_prompt = f"""
Use the schema:
{schema}

Generate SQL query to answer:
"{user_question}"

Only return SQL query, no explanation.
"""
    sql_gen = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=history + [{"role": "user", "content": sql_prompt}],
        temperature=0.2
    )
    return sql_gen.choices[0].message.content.strip()

# ============ SharePoint Classification ============
def classify_sharepoint_question(history, user_question):
    prompt = f"""
Classify YES/NO: Should this question be answered using SharePoint list data (project/task)?
"{user_question}"
"""
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=history + [{"role": "user", "content": prompt}],
        temperature=0
    )
    return resp.choices[0].message.content.strip().lower().startswith("yes")

# ============ Azure Docs Answer ============
def answer_from_documents(history, user_question, documents_text):
    prompt = f"""
Use only the text below to answer in HTML:
--- DOCUMENT CONTENT ---
{documents_text}
------------------------
Q: {user_question}
"""
    ai_response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=history + [{"role": "user", "content": prompt}],
        temperature=0.3
    )
    return ai_response.choices[0].message.content.strip()
