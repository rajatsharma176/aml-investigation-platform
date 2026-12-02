import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from backend.agents import llm


def test_llm_status_lists_local_models(monkeypatch):
    monkeypatch.setenv("AML_LLM_PROVIDER", "ollama")
    monkeypatch.setattr(llm, "_request_json", lambda *args, **kwargs: {"models": [{"name": "llama3.1:8b"}]})
    monkeypatch.setenv("AML_LLM_MODEL", "llama3.1:8b")

    status = llm.get_llm_status()

    assert status["available"] is True
    assert status["model_available"] is True
    assert status["models"] == ["llama3.1:8b"]
    assert status["endpoint"] == "http://127.0.0.1:11434"


def test_openai_compatible_status_lists_chat_models(monkeypatch):
    monkeypatch.setenv("AML_LLM_PROVIDER", "openai-compatible")
    monkeypatch.setenv("AML_LLM_BASE_URL", "http://127.0.0.1:1234")
    monkeypatch.setenv("AML_LLM_MODEL", "phi-3-mini-4k-instruct")
    monkeypatch.setattr(llm, "_request_openai_json", lambda *args, **kwargs: {
        "data": [
            {"id": "phi-3-mini-4k-instruct"},
            {"id": "text-embedding-nomic-embed-text-v1.5"},
        ],
    })

    status = llm.get_llm_status()

    assert status["provider"] == "openai-compatible"
    assert status["available"] is True
    assert status["model_available"] is True
    assert status["models"] == ["phi-3-mini-4k-instruct"]
    assert status["endpoint"] == "http://127.0.0.1:1234"


def test_ollama_report_summarizes_all_agent_findings(monkeypatch):
    results = [
        {
            "result_id": "AR_1",
            "agent_name": "transaction",
            "entity_type": "ACCOUNT",
            "entity_id": "ACC_1",
            "result_type": "pattern",
            "result_data": {"summary": "Transaction cluster observed."},
        },
        {
            "result_id": "AR_2",
            "agent_name": "behavior",
            "entity_type": "ACCOUNT",
            "entity_id": "ACC_1",
            "result_type": "behavior_change",
            "result_data": {"summary": "Activity differs from baseline."},
        },
    ]
    monkeypatch.setattr(llm, "get_llm_status", lambda: {
        "available": True, "models": ["llama3.1:8b"],
    })
    monkeypatch.setattr(llm, "get_agent_results", lambda **kwargs: {
        "total": len(results), "results": results,
    })
    captured = {}

    def fake_ollama_request(path, payload):
        captured["path"] = path
        captured["payload"] = payload
        return {
            "message": {"content": json.dumps({
                "report_title": "Agent findings summary",
                "executive_summary": "Two agents reported findings for ACC_1.",
                "agent_sections": [
                    {"agent_name": "transaction", "summary": "A cluster was observed.", "source_result_ids": ["AR_1"]},
                    {"agent_name": "behavior", "summary": "Activity differs from baseline.", "source_result_ids": ["AR_2"]},
                ],
                "cross_agent_observations": [],
                "limitations": [],
            })},
        }

    monkeypatch.setattr(llm, "_request_json", fake_ollama_request)

    result = llm.generate_agent_report(
        "SIM_1",
        "RUN_1",
        model="llama3.1:8b",
        question="Summarize.",
    )

    assert captured["path"] == "/api/chat"
    assert captured["payload"]["format"] == "json"
    assert "report synthesis only" in captured["payload"]["messages"][0]["content"]
    assert "behavior" in captured["payload"]["messages"][1]["content"]
    assert result["source_finding_count"] == 2
    assert len(result["report"]["agent_sections"]) == 2
    assert result["model"] == "llama3.1:8b"


def test_openai_compatible_report_uses_strict_schema_and_exact_sources(monkeypatch):
    results = [
        {
            "result_id": "AR_1",
            "agent_name": "transaction",
            "entity_type": "ACCOUNT",
            "entity_id": "ACC_1",
            "result_type": "pattern",
            "result_data": {"summary": "Transaction cluster observed."},
        },
        {
            "result_id": "AR_2",
            "agent_name": "behavior",
            "entity_type": "ACCOUNT",
            "entity_id": "ACC_1",
            "result_type": "behavior_change",
            "result_data": {"summary": "Activity differs from baseline."},
        },
    ]
    request = {}
    monkeypatch.setenv("AML_LLM_PROVIDER", "openai-compatible")
    monkeypatch.setattr(llm, "get_llm_status", lambda: {
        "provider": "openai-compatible",
        "available": True,
        "models": ["phi-3-mini-4k-instruct"],
    })
    monkeypatch.setattr(llm, "get_agent_results", lambda **kwargs: {
        "total": len(results), "results": results,
    })

    def fake_openai_request(path, payload):
        request["path"] = path
        request["payload"] = payload
        return {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "report_title": "Agent findings summary",
                        "executive_summary": "Two agents reported findings.",
                        "agent_sections": [{
                            "agent_name": "transaction",
                            "summary": "A cluster was observed.",
                            "source_result_ids": ["AR_1"],
                        }, {
                            "agent_name": "behavior",
                            "summary": "Activity differs from baseline.",
                            "source_result_ids": ["AR_2"],
                        }],
                        "cross_agent_observations": [{
                            "observation": "Both agent findings refer to ACC_1.",
                            "source_result_ids": ["AR_1", "AR_2"],
                        }],
                        "limitations": [],
                    }),
                },
            }],
        }

    monkeypatch.setattr(llm, "_request_openai_json", fake_openai_request)

    result = llm.generate_agent_report(
        "SIM_1",
        "RUN_1",
        model="phi-3-mini-4k-instruct",
        question="Summarize agent agreement.",
    )

    schema_payload = request["payload"]["response_format"]
    report_schema = schema_payload["json_schema"]["schema"]
    assert request["path"] == "/chat/completions"
    assert request["payload"]["model"] == "phi-3-mini-4k-instruct"
    assert schema_payload["type"] == "json_schema"
    assert schema_payload["json_schema"]["strict"] is True
    assert report_schema["properties"]["agent_sections"]["items"]["properties"]["agent_name"]["enum"] == [
        "behavior",
        "transaction",
    ]
    assert report_schema["properties"]["agent_sections"]["items"]["properties"]["source_result_ids"]["items"]["enum"] == [
        "AR_1",
        "AR_2",
    ]
    assert result["provider"] == "openai-compatible"
    assert result["report"]["agent_sections"][0]["source_result_ids"] == ["AR_1"]
    assert result["report"]["cross_agent_observations"][0]["source_result_ids"] == ["AR_1", "AR_2"]


def test_llm_rejects_unavailable_model(monkeypatch):
    monkeypatch.setattr(llm, "get_llm_status", lambda: {"available": True, "models": ["other"]})

    with pytest.raises(llm.LLMUnavailableError, match="not available"):
        llm.generate_agent_report("SIM_1", "RUN_1", model="llama3.1:8b")


def test_report_omits_unsupported_agent_and_finding_references(monkeypatch):
    results = [{
        "result_id": "AR_1",
        "agent_name": "transaction",
        "entity_type": "ACCOUNT",
        "entity_id": "ACC_1",
        "result_type": "pattern",
        "result_data": {},
    }]
    monkeypatch.setattr(llm, "get_llm_status", lambda: {
        "available": True, "models": ["llama3.1:8b"],
    })
    monkeypatch.setattr(llm, "get_agent_results", lambda **kwargs: {
        "total": len(results), "results": results,
    })
    monkeypatch.setattr(llm, "_request_json", lambda path, payload: {
        "message": {"content": json.dumps({
            "report_title": "Summary",
            "executive_summary": "Suspicious account activity remains concerning. This account should be escalated.",
            "agent_sections": [{
                "agent_name": "transaction",
                "summary": "Suspicious account activity remains concerning. This account should be escalated.",
                "source_result_ids": ["AR_1", "FAKE"],
            }, {
                "agent_name": "invented",
                "summary": "Unsupported section.",
                "source_result_ids": ["FAKE"],
            }],
            "cross_agent_observations": [{
                "observation": "Both findings indicate risk.",
                "source_result_ids": ["AR_1"],
            }],
            "limitations": ["There is no conclusive evidence of illicit activity."],
        })}
    })

    result = llm.generate_agent_report("SIM_1", "RUN_1", model="llama3.1:8b")

    assert len(result["report"]["agent_sections"]) == 1
    assert result["report"]["agent_sections"][0]["source_result_ids"] == ["AR_1"]
    assert result["report"]["agent_sections"][0]["summary"] == (
        "Model summary omitted because it included unsupported decision language."
    )
    assert result["report"]["cross_agent_observations"] == []
    assert not any("illicit" in item.lower() for item in result["report"]["limitations"])
    assert any("unsupported" in item.lower() for item in result["report"]["limitations"])
    assert any("human review" in item.lower() for item in result["report"]["limitations"])


def test_report_rejects_incomplete_agent_run(monkeypatch):
    monkeypatch.setattr(llm, "get_llm_status", lambda: {
        "available": True, "models": ["llama3.1:8b"],
    })
    monkeypatch.setattr(llm, "get_agent_results", lambda **kwargs: {
        "total": 1001,
        "results": [{
            "result_id": "AR_1",
            "agent_name": "transaction",
            "entity_type": "ACCOUNT",
            "entity_id": "ACC_1",
            "result_type": "pattern",
            "result_data": {},
        }],
    })

    with pytest.raises(ValueError, match="1000 or fewer"):
        llm.generate_agent_report("SIM_1", "RUN_1", model="llama3.1:8b")


def test_ollama_endpoint_must_be_loopback(monkeypatch):
    monkeypatch.setenv("AML_OLLAMA_URL", "https://example.com")

    with pytest.raises(llm.LLMUnavailableError, match="loopback"):
        llm._ollama_url()


def test_openai_endpoint_must_be_loopback(monkeypatch):
    monkeypatch.setenv("AML_LLM_BASE_URL", "https://example.com/v1")

    with pytest.raises(llm.LLMUnavailableError, match="loopback"):
        llm._openai_base_url()


def test_local_model_request_does_not_follow_redirects():
    class RedirectHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/redirected")
            self.end_headers()

        def log_message(self, format, *args):
            return

    server = HTTPServer(("127.0.0.1", 0), RedirectHandler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        with pytest.raises(llm.LLMUnavailableError, match="HTTP 302"):
            llm._request_at(f"http://127.0.0.1:{server.server_port}/models", timeout=1)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
