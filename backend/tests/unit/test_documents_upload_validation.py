import pytest
from fastapi import HTTPException

from app.api.v1.documents import (
    _MAX_UPLOAD_SIZE_BYTES,
    _validate_upload_filename,
    _validate_upload_size,
)


def test_accepts_a_supported_pdf_filename() -> None:
    assert _validate_upload_filename("policy.pdf") == "policy.pdf"


def test_accepts_a_supported_docx_filename() -> None:
    assert _validate_upload_filename("policy.DOCX") == "policy.DOCX"


def test_rejects_a_missing_filename() -> None:
    with pytest.raises(HTTPException) as exc_info:
        _validate_upload_filename(None)

    assert exc_info.value.status_code == 422


def test_rejects_an_empty_filename() -> None:
    with pytest.raises(HTTPException) as exc_info:
        _validate_upload_filename("")

    assert exc_info.value.status_code == 422


@pytest.mark.parametrize("filename", ["../etc/passwd", "..\\windows\\system32", "..", "."])
def test_rejects_path_traversal_style_filenames(filename: str) -> None:
    with pytest.raises(HTTPException) as exc_info:
        _validate_upload_filename(filename)

    assert exc_info.value.status_code == 422


@pytest.mark.parametrize("filename", ["a/b.pdf", "a\\b.pdf"])
def test_rejects_filenames_containing_path_separators(filename: str) -> None:
    with pytest.raises(HTTPException) as exc_info:
        _validate_upload_filename(filename)

    assert exc_info.value.status_code == 422


@pytest.mark.parametrize("filename", ["policy.txt", "policy.exe", "policy", "policy.PDF.exe"])
def test_rejects_unsupported_extensions(filename: str) -> None:
    with pytest.raises(HTTPException) as exc_info:
        _validate_upload_filename(filename)

    assert exc_info.value.status_code == 422
    assert "Unsupported file type" in str(exc_info.value.detail)


def test_accepts_content_within_the_size_limit() -> None:
    _validate_upload_size(b"x" * 1024)  # must not raise


def test_rejects_content_over_the_size_limit() -> None:
    with pytest.raises(HTTPException) as exc_info:
        _validate_upload_size(b"x" * (_MAX_UPLOAD_SIZE_BYTES + 1))

    assert exc_info.value.status_code == 413
