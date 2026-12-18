"""AI provider selection, .env parsing, structured output and the HTTP paths (mock server)."""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from services import ai_service

CONTENT = (
    "Binary search finds an item in a sorted array by repeatedly halving the search range. "
    "Each comparison discards half of the remaining elements, so the complexity is logarithmic. "
    "Sorted data is required because the algorithm relies on ordering to decide which half to keep. "
    "Linear search checks every element and its complexity grows with the size of the array."
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("AI_PROVIDER", "AI_API_KEY", "AI_MODEL", "AI_BASE_URL", "GROQ_API_KEY", "GEMINI_API_KEY",
                 "OPENROUTER_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:9")  # nothing listens here
    ai_service._probe_cache.clear()


def test_auto_without_anything_is_offline():
    status = ai_service.get_provider_status()
    assert status["configured"] is False and status["provider"] == "none"


def test_auto_uses_dedicated_key_only(monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "stray")          # no provider named: never sent anywhere
    assert ai_service.get_provider_status()["configured"] is False
    monkeypatch.setenv("GROQ_API_KEY", "gsk")
    status = ai_service.get_provider_status()
    assert status["configured"] and status["provider"] == "groq" and status["free"] is True


@pytest.mark.parametrize("provider,reason", [("groq", "missing_key"), ("custom", "missing_url")])
def test_explicit_provider_reports_missing_setup(monkeypatch, provider, reason):
    monkeypatch.setenv("AI_PROVIDER", provider)
    status = ai_service.get_provider_status()
    assert status["configured"] is False and status["reason"] == reason


def test_ollama_not_running_is_reported(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    status = ai_service.get_provider_status()
    assert status["configured"] is False and status["reason"] == "not_running"


@pytest.mark.real_env_loader
def test_env_file_handles_comments_and_quotes(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('AI_PROVIDER=groq   # free tier\nGROQ_API_KEY="abc # not a comment"\n', encoding="utf-8")
    monkeypatch.setattr(ai_service, "Path", lambda *_: type("P", (), {"parent": type("Q", (), {"parent": tmp_path})()})())
    ai_service._ENV_MTIME = None
    ai_service._load_env_file()
    try:
        assert os.environ["AI_PROVIDER"] == "groq"
        assert os.environ["GROQ_API_KEY"] == "abc # not a comment"
    finally:
        for key in ("AI_PROVIDER", "GROQ_API_KEY"):
            os.environ.pop(key, None)          # set by the loader, not by monkeypatch
            ai_service._FILE_VALUES.pop(key, None)
        ai_service._ENV_MTIME = None


def test_extract_json_tolerates_fences_and_chatter():
    data = ai_service._extract_json('Sure!\n```json\n{"cards":[{"front":"a","back":"b"}]}\n```')
    assert ai_service._valid_cards(data) == [{"front": "a", "back": "b"}]
    assert ai_service._extract_json("no json here") is None


def test_quiz_validation_accepts_letters_and_rejects_bad_items():
    data = {"questions": [
        {"question": "Q1", "options": ["a", "b", "c", "d"], "answer": "C", "explanation": "why"},
        {"question": "Q2", "options": ["a"], "answer": 0},                 # too few options
        {"question": "Q3", "options": ["a", "b"], "answer": 7},            # index out of range
    ]}
    items = ai_service._valid_quiz(data)
    assert len(items) == 1 and items[0]["answer"] == 2


def test_offline_quiz_and_flashcards_are_deterministic_and_valid():
    quiz1, provider = ai_service.quiz(CONTENT, n=3)
    quiz2, _ = ai_service.quiz(CONTENT, n=3)
    assert provider == "offline" and quiz1 == quiz2 and quiz1
    for item in quiz1:
        assert item["options"][item["answer"]] in item["explanation"].lower()
        assert len(set(item["options"])) == len(item["options"])
    cards, provider = ai_service.flashcards(CONTENT, n=4)
    assert provider == "offline" and cards and all(c["front"] and c["back"] for c in cards)


def test_offline_chat_answers_from_the_text():
    stream, provider = ai_service.chat_stream(CONTENT, [], "Why is sorted data required?")
    text = "".join(stream)
    assert provider == "offline" and "ordering" in text


def test_arabic_text_gets_keywords():
    assert ai_service._keywords("الخوارزمية تقسم المصفوفة المرتبة إلى نصفين عند كل خطوة بحث", 3)


# ---- HTTP paths against a local OpenAI-compatible mock server ------------------------------
class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        if self.headers.get("Authorization") != "Bearer good":
            self.send_response(401)
            self.end_headers()
            return
        system = body["messages"][0]["content"].lower()
        if "multiple-choice" in system:
            reply = '<think>x</think>```json\n{"questions":[{"question":"Q?","options":["a","b","c","d"],"answer":1}]}\n```'
        elif "flashcards" in system:
            reply = json.dumps({"cards": [{"front": "F", "back": "B"}]})
        else:
            reply = "plain answer"
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for piece in ("Hel", "lo <think>hid", "den</think> there", " 👋 مرحبا — “q”"):
                self.wfile.write(f'data: {json.dumps({"choices": [{"delta": {"content": piece}}]}, ensure_ascii=False)}\n\n'.encode("utf-8"))
            self.wfile.write(b"data: [DONE]\n\n")
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"choices": [{"message": {"content": reply}}]}).encode())


@pytest.fixture
def mock_provider(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("AI_PROVIDER", "custom")
    monkeypatch.setenv("AI_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setenv("AI_MODEL", "mock")
    monkeypatch.setenv("AI_API_KEY", "good")
    yield server
    server.shutdown()


def test_provider_text_json_and_streaming(mock_provider):
    assert ai_service.summarize(CONTENT) == ("plain answer", "custom")
    items, provider = ai_service.quiz(CONTENT, n=1)
    assert provider == "custom" and items[0]["answer"] == 1
    cards, provider = ai_service.flashcards(CONTENT, n=1)
    assert provider == "custom" and cards == [{"front": "F", "back": "B"}]
    stream, provider = ai_service.chat_stream(CONTENT, [], "hi")
    assert provider == "custom" and "".join(stream) == "Hello  there 👋 مرحبا — “q”"
    assert ai_service.check_connection()[0] is True


def test_bad_key_falls_back_and_reports_reason(mock_provider, monkeypatch):
    monkeypatch.setenv("AI_API_KEY", "wrong")
    text, provider = ai_service.summarize(CONTENT)
    assert provider == "offline" and text
    assert ai_service.get_last_error()["code"] == "invalid_key"
    assert ai_service.check_connection() == (False, "invalid_key")


# ---- model auto-discovery when the default model is no longer served -----------------------
class _CatalogHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):                      # /v1/models
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"data": [{"id": "some-other"}, {"id": "openai/gpt-oss-20b"}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        if body["model"] != "openai/gpt-oss-20b":
            self.send_response(404)
            self.end_headers()
            return
        assert body.get("reasoning_effort") == "low"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"choices": [{"message": {"content": "found it"}}]}).encode())


def test_groq_switches_to_a_served_model(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), _CatalogHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    ai_service._model_override.clear()
    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "good")
    monkeypatch.setenv("AI_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    try:
        assert ai_service.get_provider_status()["model"] == "openai/gpt-oss-120b"
        assert ai_service.summarize(CONTENT) == ("found it", "groq")
        assert ai_service.get_provider_status()["model"] == "openai/gpt-oss-20b"
    finally:
        server.shutdown()
        ai_service._model_override.clear()


def test_explicit_ai_model_is_never_replaced(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), _CatalogHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    ai_service._model_override.clear()
    monkeypatch.setenv("AI_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "good")
    monkeypatch.setenv("AI_MODEL", "my-typo")
    monkeypatch.setenv("AI_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    try:
        text, provider = ai_service.summarize(CONTENT)
        assert provider == "offline" and ai_service.get_last_error()["code"] == "model_not_found"
    finally:
        server.shutdown()
