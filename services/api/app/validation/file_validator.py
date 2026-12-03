"""File validation (Sprint 2 Part 2 directive §4A) -- checks the artifact
itself, before any attempt to parse its contents."""
from app.validation.rules import make_finding
from app.validation.types import Finding

# Safety boundary (§18): above this, don't attempt synchronous in-process
# parsing. This does not crash and does not pretend to have validated the
# file -- it reports the file as requiring async processing instead.
MAX_SYNC_VALIDATION_BYTES = 20 * 1024 * 1024  # 20 MB

SUPPORTED_STRUCTURED_EXTENSIONS = {"csv", "xlsx", "xls"}
SUPPORTED_DOCUMENT_EXTENSIONS = {"pdf", "docx", "doc", "txt"}
SUPPORTED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "tif", "tiff"}


def validate_file(*, file_size: int, extension: str, sha256_hash: str | None) -> list[Finding]:
    """Pure metadata checks -- does not require file bytes. `extension`
    should be lowercase, no leading dot."""
    findings: list[Finding] = []

    if file_size == 0:
        findings.append(make_finding("FILE_EMPTY", "The uploaded file has zero bytes."))
        return findings  # nothing further to check on an empty file

    if file_size > MAX_SYNC_VALIDATION_BYTES:
        findings.append(make_finding(
            "FILE_TOO_LARGE_FOR_SYNC_VALIDATION",
            f"File is {file_size} bytes, exceeding the {MAX_SYNC_VALIDATION_BYTES}-byte "
            "synchronous validation threshold. Structural/data-quality validation was not "
            "attempted; this requires async processing (not yet implemented).",
        ))
        return findings

    all_supported = SUPPORTED_STRUCTURED_EXTENSIONS | SUPPORTED_DOCUMENT_EXTENSIONS | SUPPORTED_IMAGE_EXTENSIONS
    if extension not in all_supported:
        findings.append(make_finding(
            "UNSUPPORTED_FILE_TYPE",
            f"Extension '.{extension}' is not yet supported for structural validation.",
        ))

    # sha256_hash presence is enforced by the ingestion layer (Part 1), not
    # re-validated here -- avoids a validator re-litigating what upload
    # already guarantees.
    return findings


def requires_async_processing(file_size: int) -> bool:
    return file_size > MAX_SYNC_VALIDATION_BYTES
