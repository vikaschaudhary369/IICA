from flask import Blueprint, render_template

# Create a Blueprint for home page routes
home_bp = Blueprint('home', __name__)

@home_bp.route("/")
def home():
    """
    Serves the main chatbot interface from templates/index.html.
    """
    return render_template("index.html")
