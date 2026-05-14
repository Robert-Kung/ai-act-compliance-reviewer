"""Unit tests for the Legal Retriever Agent query generation."""

from app.services.retriever import _generate_queries


class TestQueryGeneration:
    def test_generates_queries_from_features(self):
        features = [
            {
                "name": "Chat Bot",
                "category": "llm",
                "risk_indicators": ["no human oversight", "automated decision"],
                "description": "Customer chatbot",
            }
        ]
        queries = _generate_queries(features)
        assert len(queries) >= 1
        assert any("llm" in q.lower() for q in queries)
        assert any("human oversight" in q.lower() for q in queries)

    def test_limits_to_10_queries(self):
        # Many features with many risk indicators
        features = [
            {
                "name": f"Feature {i}",
                "category": "llm",
                "risk_indicators": [f"risk_{j}" for j in range(5)],
                "description": "",
            }
            for i in range(10)
        ]
        queries = _generate_queries(features)
        assert len(queries) <= 10

    def test_empty_features(self):
        queries = _generate_queries([])
        assert queries == []
