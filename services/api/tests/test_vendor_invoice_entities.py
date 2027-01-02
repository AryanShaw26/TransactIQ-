from app.models.vendor_invoice import Vendor, VendorInvoice, VendorInvoiceItem

from tests.root_helper import find_repo_root

ROOT = find_repo_root(__file__)
MIGRATION = ROOT / "services" / "api" / "migrations" / "versions" / "0006_vendor_invoices.py"


def test_vendor_invoice_models_have_tenant_constraints() -> None:
    assert Vendor.__tablename__ == "vendors"
    assert VendorInvoice.__tablename__ == "vendor_invoices"
    assert VendorInvoiceItem.__tablename__ == "vendor_invoice_items"

    invoice_constraints = {constraint.name for constraint in VendorInvoice.__table_args__ if hasattr(constraint, "name")}
    assert "uq_vendor_invoices_company_invoice" in invoice_constraints

    vendor_primary = {column.name for column in Vendor.__table__.primary_key.columns}
    assert vendor_primary == {"vendor_id", "company_id"}

    invoice_primary = {column.name for column in VendorInvoice.__table__.primary_key.columns}
    assert invoice_primary == {"invoice_id", "company_id"}


def test_vendor_invoice_migration_creates_all_entities() -> None:
    text = MIGRATION.read_text(encoding="utf-8")
    assert 'down_revision: str | Sequence[str] | None = "0005"' in text
    assert 'op.create_table(' in text
    assert '"vendors"' in text
    assert '"vendor_invoices"' in text
    assert '"vendor_invoice_items"' in text
    assert "uq_vendor_invoices_company_vendor_number" in text
    assert "ix_vendor_invoices_company_vendor_occurred" in text
