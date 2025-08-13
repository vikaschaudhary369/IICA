from flask import session

def add_message(role, content):
    """
    Adds a message to the chat history stored in the session.
    Maintains the last 10 messages.
    """
    if "chat_history" not in session:
        session["chat_history"] = []
    session["chat_history"].append({"role": role, "content": content})
    session["chat_history"] = session["chat_history"][-10:]
    session.modified = True

def get_chat_history():
    """
    Retrieves the current chat history from the session.
    """
    return session.get("chat_history", [])

def reset_chat_history():
    """
    Clears chat history and related session keys.
    """
    session.pop("chat_history", None)
    session.pop("last_entities", None)
    session.pop("last_data_source", None)
    session.pop("last_answer", None)
    session.pop("last_answer_source", None)
