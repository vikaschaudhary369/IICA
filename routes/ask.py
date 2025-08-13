from flask import Blueprint, request, jsonify, session
from services.session_utils import add_message, get_chat_history
from services.openai_service import (
    extract_entities,
    is_follow_up_question,
    resolve_follow_up_question,
    greeting_check,
    classify_postgres_question,
    generate_sql_query,
    classify_sharepoint_question,
    answer_from_documents
)
from services.postgres_service import execute_sql_query
from services.sharepoint_service import get_sharepoint_items, join_tasks_with_projects
from services.azure_search_service import azure_doc_search
from utils.html_utils import apply_status_colors

ask_bp = Blueprint('ask', __name__)

@ask_bp.route("/ask", methods=["POST"])
def ask():
    user_question = request.json.get("question", "").strip()
    if not user_question:
        return jsonify({"error": "Question is required."}), 400

    history = get_chat_history()
    current_entities = extract_entities(user_question)

    # Check if it's a follow-up
    if is_follow_up_question(user_question, history):
        user_question = resolve_follow_up_question(user_question, history)

    add_message("user", user_question)
    if current_entities:
        session["last_entities"] = current_entities

    # 1️⃣ Greeting check
    greeting_result = greeting_check(history, user_question)
    if greeting_result:
        add_message("assistant", greeting_result)
        return jsonify({"answer": greeting_result})

    # 2️⃣ PostgreSQL Path
    if classify_postgres_question(history, user_question):
        sql_query = generate_sql_query(history, user_question)
        result = execute_sql_query(sql_query)

        if isinstance(result, str):  # Error case
            answer = f"<pre>{result}</pre>"
        elif result:
            # Build HTML table
            table = "<table class='table table-striped table-bordered'><thead><tr>"
            table += "".join(f"<th>{k.upper()}</th>" for k in result[0].keys()) + "</tr></thead><tbody>"
            for row in result:
                table += "<tr>" + "".join(f"<td>{v if v is not None else ''}</td>" for v in row.values()) + "</tr>"
            table += "</tbody></table>"
            answer = table
        else:
            answer = "No data found."

        add_message("assistant", answer)
        return jsonify({"answer": answer})

    # 3️⃣ SharePoint Path
    if classify_sharepoint_question(history, user_question):
        if any(k in user_question.lower() for k in ["task", "assigned", "assignee"]):
            task_data = get_sharepoint_items("task")
            project_data = get_sharepoint_items("project")
            sp_data = join_tasks_with_projects(task_data, project_data)
        else:
            sp_data = get_sharepoint_items("project")

        # Just dump results as HTML for now (You can replace this with OpenAI formatting)
        if sp_data:
            table = "<table class='table table-striped table-bordered'><thead><tr>"
            table += "".join(f"<th>{k}</th>" for k in sp_data[0].keys()) + "</tr></thead><tbody>"
            for row in sp_data:
                table += "<tr>" + "".join(f"<td>{str(v) if v is not None else ''}</td>" for v in row.values()) + "</tr>"
            table += "</tbody></table>"
            answer = apply_status_colors(table)
        else:
            answer = "No matching SharePoint data found."

        add_message("assistant", answer)
        return jsonify({"answer": answer})

    # 4️⃣ Azure Search Fallback
    sources = azure_doc_search(user_question)
    if not sources:
        answer = "Sorry, I couldn't find relevant information."
        add_message("assistant", answer)
        return jsonify({"answer": answer})

    answer = answer_from_documents(history, user_question, sources)
    add_message("assistant", answer)
    return jsonify({"answer": answer})
