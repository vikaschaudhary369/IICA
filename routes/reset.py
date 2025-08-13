from flask import Blueprint, jsonify
from services.session_utils import reset_chat_history

# Create a Blueprint for reset route
reset_bp = Blueprint('reset', __name__)

@reset_bp.route("/reset", methods=["POST"])
def reset():
    """
    Resets the chat session history.
    """
    reset_chat_history()
    return jsonify({"status": "Chat history reset."})
