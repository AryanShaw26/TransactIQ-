from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.data.provider import DataProvider, TxnFilters
from app.deps import CurrentUser, get_provider, require_finance_or_admin, set_data_source_header
from app.errors import not_found
from app.schemas.common import ERROR_RESPONSES, Decision
from app.schemas.transaction import TransactionListResponse, TransactionOut

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get(
    "",
    response_model=TransactionListResponse,
    summary="List transactions with filters and keyset pagination",
    responses=ERROR_RESPONSES,
)
async def list_transactions(
    response: Response,
    decision: list[Decision] | None = Query(default=None),
    category: str | None = Query(default=None, max_length=64),
    employee_id: str | None = Query(default=None, max_length=64),
    vendor_id: str | None = Query(default=None, max_length=64),
    search: str | None = Query(default=None, max_length=64),
    date_from: datetime | None = Query(default=None, alias="from"),
    date_to: datetime | None = Query(default=None, alias="to"),
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, max_length=512),
    user: CurrentUser = Depends(require_finance_or_admin),
    provider: DataProvider = Depends(get_provider),
) -> TransactionListResponse:
    assert user.company_id is not None
    set_data_source_header(response, provider)
    filters = TxnFilters(
        decision=decision,
        category=category,
        employee_id=employee_id,
        vendor_id=vendor_id,
        search=search,
        date_from=date_from,
        date_to=date_to,
    )
    return await provider.list_transactions(user.company_id, filters, limit, cursor)


@router.get(
    "/{txn_id}",
    response_model=TransactionOut,
    summary="Get a single transaction with reasons",
    responses=ERROR_RESPONSES,
)
async def get_transaction(
    txn_id: UUID,
    response: Response,
    user: CurrentUser = Depends(require_finance_or_admin),
    provider: DataProvider = Depends(get_provider),
) -> TransactionOut:
    assert user.company_id is not None
    set_data_source_header(response, provider)
    txn = await provider.get_transaction(user.company_id, txn_id)
    if txn is None:
        raise not_found("Transaction not found.")
    return txn
