from pathlib import Path

import pytest

from app.providers.local.local_pdf_parser_service import LocalPdfParserService

SAMPLE_DOCS = Path(__file__).resolve().parents[3] / "sample_docs"


@pytest.fixture
def parser() -> LocalPdfParserService:
    return LocalPdfParserService()


async def test_parses_clean_text_pdf_with_page_numbers(parser: LocalPdfParserService) -> None:
    content = (SAMPLE_DOCS / "it_security_policy.pdf").read_bytes()

    result = await parser.parse(content, "it_security_policy.pdf")

    assert result.has_extractable_text is True
    assert result.blocks
    full_text = " ".join(block.text for block in result.blocks)
    assert "password" in full_text.lower()
    assert all(block.page is not None for block in result.blocks)

    headings = [block.text for block in result.blocks if block.is_heading]
    assert headings == [
        "1. Purpose",
        "2. Scope",
        "3. Password Requirements",
        "4. Data Classification",
        "5. Incident Reporting",
    ]


async def test_parses_docx_with_real_heading_styles(parser: LocalPdfParserService) -> None:
    content = (SAMPLE_DOCS / "remote_work_policy.docx").read_bytes()

    result = await parser.parse(content, "remote_work_policy.docx")

    assert result.has_extractable_text is True
    headings = [block.text for block in result.blocks if block.is_heading]
    assert headings == [
        "1. Eligibility",
        "2. Equipment",
        "3. Working Hours",
        "4. Security Requirements",
        "5. Expense Reimbursement",
    ]
    # DOCX carries no native page numbers.
    assert all(block.page is None for block in result.blocks)

    equipment_body = next(
        block.text for block in result.blocks if block.section == "2. Equipment"
    )
    assert "VPN" in equipment_body


async def test_scanned_pdf_reports_no_extractable_text(parser: LocalPdfParserService) -> None:
    content = (SAMPLE_DOCS / "onboarding_checklist_scanned.pdf").read_bytes()

    result = await parser.parse(content, "onboarding_checklist_scanned.pdf")

    assert result.has_extractable_text is False
    assert result.blocks == []
