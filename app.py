"""
ElectionEdu - AI-Powered Election Process Education Platform
Uses Google Gemini API to help citizens understand voter registration,
polling stations, and vote counting processes.

Built with Flask, secured with best practices, and fully accessible.
"""

import os
import logging
from functools import wraps
from datetime import datetime

from flask import Flask, render_template, request, jsonify, abort
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from markupsafe import escape
import google.generativeai as genai

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def create_app(testing: bool = False) -> Flask:
    """Application factory for ElectionEdu."""
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", os.urandom(32).hex())
    app.config["TESTING"] = testing

    # Security headers middleware
    @app.after_request
    def set_security_headers(response):
        """Apply OWASP-recommended security headers."""
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(self)"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdn.jsdelivr.net; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data: https://maps.googleapis.com;"
        )
        return response

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger("electionedu")

    # Rate limiting for API protection
    limiter = Limiter(
        key_func=get_remote_address,
        app=app,
        default_limits=["60 per minute"],
        storage_uri="memory://",
    )

    # Google Gemini AI setup
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
    gemini_model = None
    if GEMINI_API_KEY:
        genai.configure(api_key=GEMINI_API_KEY)
        gemini_model = genai.GenerativeModel("gemini-2.0-flash")
        logger.info("Gemini API configured successfully")
    else:
        logger.warning("GEMINI_API_KEY not set – AI features disabled")

    # Google Maps API key (for polling station locator)
    MAPS_API_KEY = os.environ.get("GOOGLE_MAPS_API_KEY", "")

    # -------------------------------------------------------------------
    # Election knowledge base (efficient in-memory lookup)
    # -------------------------------------------------------------------
    ELECTION_TOPICS = {
        "voter_registration": {
            "title": "Voter Registration",
            "icon": "📋",
            "summary": "Learn how to register to vote and check your eligibility.",
            "details": [
                "You must be 18 years or older on Election Day.",
                "Register online, by mail, or in person at your local election office.",
                "Bring a valid government-issued photo ID.",
                "Check your registration status at your state's election website.",
                "Registration deadlines vary by state – register early!",
            ],
        },
        "polling_stations": {
            "title": "Polling Stations",
            "icon": "🗳️",
            "summary": "Find your polling station and know what to expect.",
            "details": [
                "Your polling station is assigned based on your residential address.",
                "Use Google Maps or your state election portal to locate it.",
                "Polls typically open from 7 AM to 8 PM on Election Day.",
                "Bring your voter ID and any required documentation.",
                "Accessibility accommodations are available at all stations.",
            ],
        },
        "vote_counting": {
            "title": "Vote Counting",
            "icon": "📊",
            "summary": "Understand how votes are counted and results certified.",
            "details": [
                "Ballots are counted by trained election officials under bipartisan observation.",
                "Electronic voting machines produce a paper audit trail.",
                "Mail-in ballots are verified against voter signatures on file.",
                "Results are certified after canvassing and any recounts.",
                "Election observers from all parties may watch the counting process.",
            ],
        },
    }

    # -------------------------------------------------------------------
    # Input validation helper
    # -------------------------------------------------------------------
    def validate_question(question: str) -> str:
        """Sanitise and validate user questions."""
        if not question or not isinstance(question, str):
            abort(400, description="Question is required.")
        question = question.strip()
        if len(question) < 3:
            abort(400, description="Question too short.")
        if len(question) > 1000:
            abort(400, description="Question exceeds 1000 characters.")
        return escape(question)

    # -------------------------------------------------------------------
    # Routes
    # -------------------------------------------------------------------
    @app.route("/")
    def index():
        """Render the main education page."""
        return render_template(
            "index.html",
            topics=ELECTION_TOPICS,
            maps_api_key=MAPS_API_KEY,
            year=datetime.now().year,
        )

    @app.route("/topic/<topic_id>")
    def topic_detail(topic_id: str):
        """Return details for a specific election topic."""
        topic = ELECTION_TOPICS.get(topic_id)
        if not topic:
            abort(404, description="Topic not found.")
        return jsonify(topic)

    @app.route("/api/ask", methods=["POST"])
    @limiter.limit("10 per minute")
    def ask_ai():
        """AI-powered Q&A endpoint using Google Gemini."""
        data = request.get_json(silent=True) or {}
        question = validate_question(data.get("question", ""))

        if not gemini_model:
            return jsonify({
                "answer": "AI features are currently unavailable. "
                          "Please refer to the topic cards above for election information.",
                "source": "fallback",
            })

        # Build a safe, scoped system prompt
        system_prompt = (
            "You are ElectionEdu, a helpful and neutral AI assistant that educates "
            "citizens about the election process. Only answer questions related to "
            "voter registration, polling stations, vote counting, and election "
            "procedures. If a question is off-topic, politely decline. "
            "Keep answers concise (under 200 words), factual, and non-partisan."
        )

        try:
            response = gemini_model.generate_content(
                f"{system_prompt}\n\nUser question: {question}"
            )
            answer = response.text
            logger.info("Gemini answered question: %s", question[:50])
        except Exception as exc:
            logger.error("Gemini API error: %s", exc)
            answer = (
                "I'm sorry, I couldn't process your question right now. "
                "Please try again or browse the topic cards."
            )

        return jsonify({"answer": answer, "source": "gemini"})

    @app.route("/health")
    def health_check():
        """Health check endpoint for Cloud Run."""
        return jsonify({
            "status": "healthy",
            "service": "ElectionEdu",
            "timestamp": datetime.utcnow().isoformat(),
            "gemini_available": gemini_model is not None,
        })

    # Error handlers
    @app.errorhandler(400)
    def bad_request(error):
        return jsonify({"error": str(error.description)}), 400

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(429)
    def rate_limited(error):
        return jsonify({"error": "Too many requests. Please slow down."}), 429

    @app.errorhandler(500)
    def server_error(error):
        return jsonify({"error": "Internal server error"}), 500

    return app


# Entry point
if __name__ == "__main__":
    app = create_app()
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False)
