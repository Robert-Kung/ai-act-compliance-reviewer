"""Unit tests for the on-demand report translator (i18n)."""

import json

import pytest

from app.models.report import ComplianceGap, GapReport, LegalReference, ReportSummary
from app.services import translator as translator_mod


class _FakeMessage:
    def __init__(self, content: str):
        self.content = content


class _FakeChoice:
    def __init__(self, content: str):
        self.message = _FakeMessage(content)


class _FakeResponse:
    def __init__(self, content: str):
        self.choices = [_FakeChoice(content)]


class _FakeChatCompletions:
    def __init__(self, content):
        self._content = content
        self.last_kwargs = None

    async def create(self, **kwargs):
        self.last_kwargs = kwargs
        if isinstance(self._content, Exception):
            raise self._content
        return _FakeResponse(self._content)


class _FakeClient:
    def __init__(self, content):
        self.chat = type("C", (), {"completions": _FakeChatCompletions(content)})()


@pytest.fixture
def fake_translator_llm(monkeypatch):
    def _install(content) -> _FakeClient:
        client = _FakeClient(content)
        monkeypatch.setattr(translator_mod, "get_llm_client", lambda: client)
        monkeypatch.setattr(translator_mod, "get_default_model", lambda: "fake-model")
        return client
    return _install


def _sample_report() -> GapReport:
    return GapReport(
        job_id="job-1",
        language="en",
        summary=ReportSummary(high_risk=1, total_gaps=1),
        gaps=[
            ComplianceGap(
                id="gap-01",
                severity="high",
                title="Missing transparency notice",
                description="No Article 50 disclosure to users.",
                suggestion="Add a clear AI-interaction notice.",
                tags=["transparency", "biometrics"],
                confidence=0.91,
                references=[
                    LegalReference(node_id="art-50-1", text="Providers shall ensure ..."),
                ],
            )
        ],
        emergent_risks=[
            ComplianceGap(
                id="emergent-01",
                severity="medium",
                title="Cross-feature profiling risk",
                description="Combined features enable profiling.",
                suggestion="Add a DPIA.",
                emergent_risk=True,
            )
        ],
        executive_summary="The system has one high-risk transparency gap.",
    )


@pytest.mark.asyncio
async def test_translate_preserves_structural_fields_and_sets_flags(fake_translator_llm):
    fake_translator_llm(json.dumps({
        "executive_summary": "本系統有一項高風險的透明度缺口。",
        "items": [
            {"i": 0, "title": "缺少透明度告知", "description": "未依第 50 條向使用者揭露。",
             "suggestion": "新增清楚的 AI 互動告知。"},
            {"i": 1, "title": "跨功能剖析風險", "description": "功能組合可進行剖析。",
             "suggestion": "新增資料保護影響評估。"},
        ],
    }, ensure_ascii=False))

    original = _sample_report()
    out = await translator_mod.translate_report(original, "zh-Hant")

    # MT flags
    assert out.machine_translated is True
    assert out.source_language == "en"
    assert out.language == "zh-Hant"

    # Human-readable fields translated
    assert out.gaps[0].title == "缺少透明度告知"
    assert out.executive_summary == "本系統有一項高風險的透明度缺口。"
    assert out.emergent_risks[0].suggestion == "新增資料保護影響評估。"

    # Structural fields preserved
    g = out.gaps[0]
    assert g.id == "gap-01"
    assert g.severity == "high"
    assert g.tags == ["transparency", "biometrics"]
    assert g.confidence == 0.91
    # references.text is byte-for-byte unchanged
    assert g.references[0].node_id == "art-50-1"
    assert g.references[0].text == "Providers shall ensure ..."

    # Original report is not mutated
    assert original.gaps[0].title == "Missing transparency notice"
    assert original.machine_translated is False


@pytest.mark.asyncio
async def test_duplicate_gap_ids_translate_independently(fake_translator_llm):
    """Gap ids are NOT unique across a report (auditor assigns per-feature-local
    ids). Each gap must still get its OWN translation — mapping is positional,
    not by id. Regression for the all-gaps-collapsed-to-one bug."""
    report = GapReport(
        job_id="dup",
        language="en",
        summary=ReportSummary(total_gaps=3),
        gaps=[
            ComplianceGap(id="gap-01", severity="high", title="First gap", description="d1", suggestion="s1"),
            ComplianceGap(id="gap-01", severity="medium", title="Second gap", description="d2", suggestion="s2"),
            ComplianceGap(id="gap-01", severity="low", title="Third gap", description="d3", suggestion="s3"),
        ],
        executive_summary="summary",
    )
    fake_translator_llm(json.dumps({
        "executive_summary": "摘要",
        "items": [
            {"i": 0, "title": "第一個缺口", "description": "d1", "suggestion": "s1"},
            {"i": 1, "title": "第二個缺口", "description": "d2", "suggestion": "s2"},
            {"i": 2, "title": "第三個缺口", "description": "d3", "suggestion": "s3"},
        ],
    }, ensure_ascii=False))

    out = await translator_mod.translate_report(report, "zh-Hant")
    assert [g.title for g in out.gaps] == ["第一個缺口", "第二個缺口", "第三個缺口"]
    # severities (structural) preserved per position
    assert [g.severity for g in out.gaps] == ["high", "medium", "low"]


@pytest.mark.asyncio
async def test_translate_failure_returns_original(fake_translator_llm):
    # Malformed (non-JSON) output → fall back to original, no partial.
    fake_translator_llm("this is not json")

    original = _sample_report()
    out = await translator_mod.translate_report(original, "zh-Hant")

    assert out is original
    assert out.machine_translated is False
    assert out.language == "en"


@pytest.mark.asyncio
async def test_translate_llm_error_returns_original(fake_translator_llm):
    fake_translator_llm(RuntimeError("boom"))

    original = _sample_report()
    out = await translator_mod.translate_report(original, "zh-Hant")

    assert out is original
    assert out.machine_translated is False


@pytest.mark.asyncio
async def test_glossary_included_in_prompt(fake_translator_llm):
    client = fake_translator_llm(json.dumps({"executive_summary": "x", "items": []}, ensure_ascii=False))
    await translator_mod.translate_report(_sample_report(), "zh-Hant")
    system_prompt = client.chat.completions.last_kwargs["messages"][0]["content"]
    assert "高風險" in system_prompt  # high-risk glossary entry present
    assert "符合性評估" in system_prompt  # conformity assessment
