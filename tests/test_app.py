"""Unit and integration tests for ElectionEdu application."""
import json
import pytest
from app import create_app


@pytest.fixture
def client():
    """Create a test client for the Flask app."""
    app = create_app(testing=True)
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


# ---------------------------------------------------------------------------
# Health & Index
# ---------------------------------------------------------------------------
class TestHealthEndpoint:
    """Tests for the /health endpoint."""

    def test_health_returns_200(self, client):
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_returns_json(self, client):
        response = client.get("/health")
        data = json.loads(response.data)
        assert data["status"] == "healthy"
        assert data["service"] == "ElectionEdu"
        assert "timestamp" in data

    def test_health_indicates_gemini_status(self, client):
        response = client.get("/health")
        data = json.loads(response.data)
        assert "gemini_available" in data


class TestIndexPage:
    """Tests for the main index page."""

    def test_index_returns_200(self, client):
        response = client.get("/")
        assert response.status_code == 200

    def test_index_contains_title(self, client):
        response = client.get("/")
        assert b"ElectionEdu" in response.data

    def test_index_contains_topic_cards(self, client):
        response = client.get("/")
        assert b"Voter Registration" in response.data
        assert b"Polling Stations" in response.data
        assert b"Vote Counting" in response.data

    def test_index_is_accessible(self, client):
        """Check basic accessibility attributes are present."""
        response = client.get("/")
        html = response.data.decode()
        assert 'role="main"' in html
        assert 'role="banner"' in html
        assert 'aria-label' in html
        assert 'skip-link' in html


# ---------------------------------------------------------------------------
# Topic Endpoint
# ---------------------------------------------------------------------------
class TestTopicEndpoint:
    """Tests for the /topic/<id> endpoint."""

    def test_valid_topic_returns_200(self, client):
        response = client.get("/topic/voter_registration")
        assert response.status_code == 200

    def test_valid_topic_returns_correct_data(self, client):
        response = client.get("/topic/polling_stations")
        data = json.loads(response.data)
        assert data["title"] == "Polling Stations"
        assert isinstance(data["details"], list)
        assert len(data["details"]) > 0

    def test_invalid_topic_returns_404(self, client):
        response = client.get("/topic/nonexistent")
        assert response.status_code == 404

    def test_vote_counting_topic(self, client):
        response = client.get("/topic/vote_counting")
        data = json.loads(response.data)
        assert data["title"] == "Vote Counting"
        assert "icon" in data


# ---------------------------------------------------------------------------
# AI Chat Endpoint
# ---------------------------------------------------------------------------
class TestAskAIEndpoint:
    """Tests for the /api/ask endpoint."""

    def test_ask_requires_post(self, client):
        response = client.get("/api/ask")
        assert response.status_code == 405

    def test_ask_requires_question(self, client):
        response = client.post(
            "/api/ask",
            data=json.dumps({"question": ""}),
            content_type="application/json",
        )
        assert response.status_code == 400

    def test_ask_rejects_short_question(self, client):
        response = client.post(
            "/api/ask",
            data=json.dumps({"question": "Hi"}),
            content_type="application/json",
        )
        assert response.status_code == 400

    def test_ask_rejects_too_long_question(self, client):
        response = client.post(
            "/api/ask",
            data=json.dumps({"question": "x" * 1001}),
            content_type="application/json",
        )
        assert response.status_code == 400

    def test_ask_returns_fallback_without_api_key(self, client):
        """Without GEMINI_API_KEY, should return a fallback answer."""
        response = client.post(
            "/api/ask",
            data=json.dumps({"question": "How do I register to vote?"}),
            content_type="application/json",
        )
        assert response.status_code == 200
        data = json.loads(response.data)
        assert "answer" in data
        assert data["source"] == "fallback"


# ---------------------------------------------------------------------------
# Security Headers
# ---------------------------------------------------------------------------
class TestSecurityHeaders:
    """Verify security headers are set on all responses."""

    def test_x_content_type_options(self, client):
        response = client.get("/")
        assert response.headers.get("X-Content-Type-Options") == "nosniff"

    def test_x_frame_options(self, client):
        response = client.get("/")
        assert response.headers.get("X-Frame-Options") == "DENY"

    def test_csp_header_present(self, client):
        response = client.get("/")
        assert "Content-Security-Policy" in response.headers

    def test_referrer_policy(self, client):
        response = client.get("/health")
        assert "strict-origin" in response.headers.get("Referrer-Policy", "")
