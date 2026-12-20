import uuid
from io import BytesIO
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models import Invoice, Merchant
from app.schemas.invoices import (
    InvoiceDeletionInput,
    InvoiceDeletionResult,
    InvoiceExtractionView,
    InvoiceLegalHoldInput,
    InvoiceRead,
    InvoiceRejectInput,
    InvoiceRetentionPolicyRead,
    ReviewInvoiceInput,
    UploadInvoiceResult,
)
from app.services.invoices.providers.base import ProviderError
from app.services.invoices.service import (
    InvoiceConflictError,
    InvoiceConsentRequiredError,
    InvoiceInputError,
    InvoiceNotFoundError,
    display_filename,
    get_owned_invoice,
    get_retention_policy,
    invoice_read,
    latest_extraction,
    read_invoice_file,
    record_blocked_attempt,
    require_invoice_consent,
)
from app.services.invoices.service import confirm_invoice as confirm_invoice_service
from app.services.invoices.service import delete_invoice as delete_invoice_service
from app.services.invoices.service import list_invoices as list_invoices_service
from app.services.invoices.service import process_invoice as process_invoice_service
from app.services.invoices.service import reject_invoice as reject_invoice_service
from app.services.invoices.service import review_invoice as review_invoice_service
from app.services.invoices.service import set_invoice_legal_hold as set_invoice_legal_hold_service
from app.services.invoices.service import upload_invoice as upload_invoice_service
from app.services.invoices.storage import StorageError
from app.services.merchant_service import lock_merchant_for_user

router = APIRouter(prefix="/api/v1/invoices", tags=["invoices"])


def _merchant(db: Session, user: AuthenticatedUser) -> Merchant:
    merchant = lock_merchant_for_user(db, user.id)
    if merchant is None:
        db.rollback()
        raise HTTPException(status_code=404, detail="Merchant profile not found")
    return merchant


def _invoice(db: Session, merchant: Merchant, invoice_id: uuid.UUID) -> Invoice:
    try:
        return get_owned_invoice(db, merchant, invoice_id)
    except InvoiceNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Invoice not found") from exc


def _require_consent(
    db: Session, user: AuthenticatedUser, merchant: Merchant, invoice_id: uuid.UUID, operation: str
) -> None:
    try:
        require_invoice_consent(db, merchant)
    except InvoiceConsentRequiredError as exc:
        record_blocked_attempt(db, user, merchant, invoice_id, operation)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "INVOICE_PROCESSING_CONSENT_REQUIRED",
                "message": "Active invoice_processing consent is required.",
            },
        ) from exc


def _translate_input(exc: InvoiceInputError) -> HTTPException:
    status_code = (
        413
        if "size limit" in str(exc)
        else 415
        if "Unsupported" in str(exc) or "extension" in str(exc)
        else 422
    )
    return HTTPException(status_code=status_code, detail=str(exc))


@router.post(
    "/upload",
    response_model=UploadInvoiceResult,
    status_code=status.HTTP_201_CREATED,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "properties": {"file": {"type": "string", "format": "binary"}},
                        "required": ["file"],
                    }
                }
            },
        }
    },
)
async def upload_invoice(
    request: Request,
    response: Response,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UploadInvoiceResult:
    merchant = _merchant(db, user)
    blocked_id = uuid.uuid4()
    _require_consent(db, user, merchant, blocked_id, "upload")
    settings = get_settings()
    content_length = request.headers.get("content-length")
    if content_length is None:
        raise HTTPException(
            status_code=411, detail="Content-Length is required for invoice uploads"
        )
    try:
        if int(content_length) > settings.invoice_max_file_size_bytes + 512_000:
            raise HTTPException(
                status_code=413, detail="Invoice upload exceeds the configured size limit"
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid Content-Length") from exc
    if "multipart/form-data" not in request.headers.get("content-type", "").lower():
        raise HTTPException(status_code=415, detail="Invoice upload must use multipart/form-data")
    form = await request.form(
        max_files=1, max_fields=0, max_part_size=settings.invoice_max_file_size_bytes
    )
    try:
        if set(form.keys()) != {"file"}:
            raise HTTPException(status_code=422, detail="Upload one file using the 'file' field")
        file = form.get("file")
        if not isinstance(file, StarletteUploadFile):
            raise HTTPException(status_code=422, detail="Upload one file using the 'file' field")
        content = await file.read(settings.invoice_max_file_size_bytes + 1)
        invoice, duplicate = upload_invoice_service(
            db, user, merchant, file.filename, content, settings=settings
        )
    except InvoiceConsentRequiredError:
        # Consent may have been revoked between the API gate and storage service call.
        record_blocked_attempt(db, user, merchant, blocked_id, "upload")
        raise HTTPException(status_code=403, detail={"code": "INVOICE_PROCESSING_CONSENT_REQUIRED"})
    except InvoiceInputError as exc:
        raise _translate_input(exc) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=503, detail="Private invoice storage is unavailable"
        ) from exc
    finally:
        await form.close()
    if duplicate:
        response.status_code = status.HTTP_200_OK
    return UploadInvoiceResult(
        invoice=invoice_read(db, invoice, include_extraction=False), duplicate=duplicate
    )


@router.get("", response_model=list[InvoiceRead])
def list_invoices(
    limit: int = Query(default=50, ge=1, le=100),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InvoiceRead]:
    merchant = _merchant(db, user)
    return [
        invoice_read(db, invoice, include_extraction=False)
        for invoice in list_invoices_service(db, merchant, limit)
    ]


@router.get("/retention-policy", response_model=InvoiceRetentionPolicyRead)
def invoice_retention_policy(
    user: AuthenticatedUser = Depends(get_current_user),
) -> InvoiceRetentionPolicyRead:
    del user
    return get_retention_policy()


@router.get("/{invoice_id}", response_model=InvoiceRead)
def invoice_detail(
    invoice_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvoiceRead:
    merchant = _merchant(db, user)
    invoice = _invoice(db, merchant, invoice_id)
    _require_consent(db, user, merchant, invoice.id, "read_contents")
    return invoice_read(db, invoice)


@router.post("/{invoice_id}/process", response_model=InvoiceRead)
def process_invoice(
    invoice_id: uuid.UUID,
    reprocess: bool = False,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=8, max_length=128
    ),
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvoiceRead:
    merchant = _merchant(db, user)
    invoice = _invoice(db, merchant, invoice_id)
    _require_consent(db, user, merchant, invoice.id, "process")
    try:
        processed = process_invoice_service(
            db,
            user,
            merchant,
            invoice,
            processing_key=idempotency_key,
            reprocess=reprocess,
        )
    except InvoiceConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except InvoiceConsentRequiredError as exc:
        record_blocked_attempt(db, user, merchant, invoice.id, "process")
        raise HTTPException(
            status_code=403, detail={"code": "INVOICE_PROCESSING_CONSENT_REQUIRED"}
        ) from exc
    except ProviderError as exc:
        raise HTTPException(
            status_code=502, detail={"code": exc.code, "message": str(exc)}
        ) from exc
    return invoice_read(db, processed)


@router.get("/{invoice_id}/extraction", response_model=InvoiceExtractionView)
def get_extraction(
    invoice_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvoiceExtractionView:
    merchant = _merchant(db, user)
    invoice = _invoice(db, merchant, invoice_id)
    _require_consent(db, user, merchant, invoice.id, "read_extraction")
    extraction = latest_extraction(db, invoice.id)
    if extraction is None:
        raise HTTPException(status_code=404, detail="Invoice extraction not found")
    return invoice_read(db, invoice).extraction


@router.patch("/{invoice_id}/review", response_model=InvoiceRead)
def review_invoice(
    invoice_id: uuid.UUID,
    payload: ReviewInvoiceInput,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvoiceRead:
    merchant = _merchant(db, user)
    invoice = _invoice(db, merchant, invoice_id)
    _require_consent(db, user, merchant, invoice.id, "review")
    try:
        reviewed = review_invoice_service(db, user, merchant, invoice, payload)
    except InvoiceConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return invoice_read(db, reviewed)


@router.post("/{invoice_id}/confirm", response_model=InvoiceRead)
def confirm_invoice(
    invoice_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvoiceRead:
    merchant = _merchant(db, user)
    invoice = _invoice(db, merchant, invoice_id)
    _require_consent(db, user, merchant, invoice.id, "confirm")
    try:
        confirmed = confirm_invoice_service(db, user, merchant, invoice)
    except InvoiceConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return invoice_read(db, confirmed)


@router.post("/{invoice_id}/reject", response_model=InvoiceRead)
def reject_invoice(
    invoice_id: uuid.UUID,
    payload: InvoiceRejectInput,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvoiceRead:
    merchant = _merchant(db, user)
    invoice = _invoice(db, merchant, invoice_id)
    _require_consent(db, user, merchant, invoice.id, "reject")
    try:
        rejected = reject_invoice_service(db, user, merchant, invoice, payload.reason)
    except InvoiceConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return invoice_read(db, rejected)


@router.get("/{invoice_id}/file")
def get_invoice_file(
    invoice_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    merchant = _merchant(db, user)
    invoice = _invoice(db, merchant, invoice_id)
    _require_consent(db, user, merchant, invoice.id, "download")
    try:
        content = read_invoice_file(invoice)
    except StorageError as exc:
        raise HTTPException(status_code=503, detail="Private invoice file is unavailable") from exc
    return StreamingResponse(
        BytesIO(content),
        media_type=invoice.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{quote(display_filename(invoice))}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{invoice_id}/legal-hold", response_model=InvoiceRead)
def update_invoice_legal_hold(
    invoice_id: uuid.UUID,
    payload: InvoiceLegalHoldInput,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvoiceRead:
    merchant = _merchant(db, user)
    invoice = _invoice(db, merchant, invoice_id)
    try:
        updated = set_invoice_legal_hold_service(
            db, user, merchant, invoice, legal_hold=payload.legal_hold, reason=payload.reason
        )
    except InvoiceInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except InvoiceConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return invoice_read(db, updated)


@router.delete("/{invoice_id}", response_model=InvoiceDeletionResult)
def delete_invoice(
    invoice_id: uuid.UUID,
    payload: InvoiceDeletionInput | None = None,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InvoiceDeletionResult:
    merchant = _merchant(db, user)
    invoice = _invoice(db, merchant, invoice_id)
    try:
        return delete_invoice_service(
            db, user, merchant, invoice, reason=payload.reason if payload else None
        )
    except InvoiceConflictError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except StorageError as exc:
        db.rollback()
        raise HTTPException(
            status_code=503, detail="Private invoice storage is unavailable"
        ) from exc
