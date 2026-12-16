"""Add versioned illustrative insurance catalogue and quote snapshots."""

import json
from datetime import UTC, datetime
from uuid import UUID

import sqlalchemy as sa
from alembic import context, op

revision = "0005_demo_insurance_catalogue"
down_revision = "0004_invoice_upload_extraction"
branch_labels = None
depends_on = None

PRODUCTS = sa.table(
    "insurance_products",
    sa.column("id", sa.Uuid()),
    sa.column("product_code", sa.String()),
    sa.column("active", sa.Boolean()),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
)
VERSIONS = sa.table(
    "insurance_product_versions",
    sa.column("id", sa.Uuid()),
    sa.column("product_id", sa.Uuid()),
    sa.column("version", sa.String()),
    sa.column("name", sa.String()),
    sa.column("description", sa.String()),
    sa.column("category", sa.String()),
    sa.column("demo_status", sa.String()),
    sa.column("coverage_description", sa.String()),
    sa.column("covered_risks", sa.JSON()),
    sa.column("exclusions", sa.JSON()),
    sa.column("sum_insured_min", sa.Numeric(14, 2)),
    sa.column("sum_insured_max", sa.Numeric(14, 2)),
    sa.column("deductible", sa.Numeric(14, 2)),
    sa.column("eligibility_configuration", sa.JSON()),
    sa.column("premium_configuration", sa.JSON()),
    sa.column("effective_from", sa.DateTime(timezone=True)),
    sa.column("effective_until", sa.DateTime(timezone=True)),
    sa.column("active", sa.Boolean()),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
)
RULES = sa.table(
    "eligibility_rule_versions",
    sa.column("id", sa.Uuid()),
    sa.column("product_version_id", sa.Uuid()),
    sa.column("rule_version", sa.String()),
    sa.column("configuration", sa.JSON()),
    sa.column("active", sa.Boolean()),
    sa.column("created_at", sa.DateTime(timezone=True)),
)


def _sql_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _pg_literal(value, *, json_value: bool = False) -> str:
    if value is None:
        return "NULL"
    if json_value:
        encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace(":", "\\:")
        return _sql_quote(encoded) + "::json"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (UUID, datetime)):
        return _sql_quote(value.isoformat() if isinstance(value, datetime) else str(value))
    if isinstance(value, (int, float)):
        return str(value)
    return _sql_quote(str(value))


def upgrade() -> None:
    uuid_type = sa.Uuid(as_uuid=True)
    op.create_table(
        "insurance_products",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("product_code", sa.String(48), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "uq_insurance_products_code", "insurance_products", ["product_code"], unique=True
    )
    op.create_table(
        "insurance_product_versions",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "product_id",
            uuid_type,
            sa.ForeignKey("insurance_products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.String(1000), nullable=False),
        sa.Column("category", sa.String(48), nullable=False),
        sa.Column("demo_status", sa.String(24), nullable=False, server_default="ILLUSTRATIVE"),
        sa.Column("coverage_description", sa.String(1000), nullable=False),
        sa.Column("covered_risks", sa.JSON(), nullable=False),
        sa.Column("exclusions", sa.JSON(), nullable=False),
        sa.Column("sum_insured_min", sa.Numeric(14, 2), nullable=False),
        sa.Column("sum_insured_max", sa.Numeric(14, 2), nullable=False),
        sa.Column("deductible", sa.Numeric(14, 2), nullable=False),
        sa.Column("eligibility_configuration", sa.JSON(), nullable=False),
        sa.Column("premium_configuration", sa.JSON(), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("product_id", "version", name="uq_insurance_product_versions"),
        sa.CheckConstraint("sum_insured_min > 0", name="ck_insurance_sum_min_positive"),
        sa.CheckConstraint("sum_insured_max >= sum_insured_min", name="ck_insurance_sum_limits"),
        sa.CheckConstraint("deductible >= 0", name="ck_insurance_deductible_nonnegative"),
    )
    op.create_index(
        "ix_insurance_product_versions_product_active",
        "insurance_product_versions",
        ["product_id", "active"],
    )
    op.create_table(
        "eligibility_rule_versions",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "product_version_id",
            uuid_type,
            sa.ForeignKey("insurance_product_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("rule_version", sa.String(40), nullable=False),
        sa.Column("configuration", sa.JSON(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint(
            "product_version_id", "rule_version", name="uq_eligibility_rule_version"
        ),
    )
    op.create_index(
        "ix_eligibility_rules_active", "eligibility_rule_versions", ["product_version_id", "active"]
    )
    op.create_index(
        "uq_eligibility_rules_one_active",
        "eligibility_rule_versions",
        ["product_version_id"],
        unique=True,
        postgresql_where=sa.text("active = true"),
        sqlite_where=sa.text("active = 1"),
    )
    op.create_table(
        "quote_decisions",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "merchant_id",
            uuid_type,
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("product_id", uuid_type, sa.ForeignKey("insurance_products.id"), nullable=False),
        sa.Column(
            "product_version_id",
            uuid_type,
            sa.ForeignKey("insurance_product_versions.id"),
            nullable=False,
        ),
        sa.Column("invoice_id", uuid_type, sa.ForeignKey("invoices.id"), nullable=False),
        sa.Column(
            "invoice_extraction_id",
            uuid_type,
            sa.ForeignKey("invoice_extractions.id"),
            nullable=True,
        ),
        sa.Column("risk_event_id", uuid_type, sa.ForeignKey("risk_events.id"), nullable=True),
        sa.Column("eligibility_status", sa.String(24), nullable=False),
        sa.Column("reason_codes", sa.JSON(), nullable=False),
        sa.Column("eligibility_snapshot", sa.JSON(), nullable=False),
        sa.Column("rule_version", sa.String(40), nullable=False),
        sa.Column("calculation_version", sa.String(40), nullable=True),
        sa.Column("requested_sum_insured", sa.Numeric(14, 2), nullable=False),
        sa.Column("premium_snapshot", sa.JSON(), nullable=True),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("merchant_id", "idempotency_key", name="uq_quote_decision_idempotency"),
    )
    op.create_index(
        "ix_quote_decisions_merchant_created", "quote_decisions", ["merchant_id", "created_at"]
    )
    op.create_table(
        "quote_previews",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "merchant_id",
            uuid_type,
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "decision_id",
            uuid_type,
            sa.ForeignKey("quote_decisions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("product_snapshot", sa.JSON(), nullable=False),
        sa.Column("invoice_snapshot", sa.JSON(), nullable=False),
        sa.Column("eligibility_snapshot", sa.JSON(), nullable=False),
        sa.Column("premium_snapshot", sa.JSON(), nullable=True),
        sa.Column("rule_version", sa.String(40), nullable=False),
        sa.Column("calculation_version", sa.String(40), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="PREVIEWED"),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("merchant_id", "idempotency_key", name="uq_quote_preview_idempotency"),
        sa.CheckConstraint(
            "status IN ('PREVIEWED', 'SAVED', 'DISMISSED')", name="ck_quote_preview_status"
        ),
    )
    op.create_index(
        "ix_quote_previews_merchant_created", "quote_previews", ["merchant_id", "created_at"]
    )

    now = datetime(2026, 1, 1, tzinfo=UTC)
    products = [
        {
            "id": UUID("00000000-0000-4000-8000-000000000501"),
            "product_code": "DEMO-STOCK-PROTECT",
            "active": True,
            "created_at": now,
            "updated_at": now,
        },
        {
            "id": UUID("00000000-0000-4000-8000-000000000502"),
            "product_code": "DEMO-GOODS-TRANSIT",
            "active": True,
            "created_at": now,
            "updated_at": now,
        },
    ]
    op.bulk_insert(PRODUCTS, products)
    common_eligibility = {
        "currencies": ["INR"],
        "purchase_categories": ["inventory_restock", "inventory_purchase"],
        "max_invoice_age_days": 120,
        "required_fields": [
            "supplier_name",
            "invoice_number",
            "invoice_date",
            "currency",
            "purchase_category",
            "total_amount",
        ],
    }
    versions = [
        {
            "id": UUID("00000000-0000-4000-8000-000000000511"),
            "product_id": products[0]["id"],
            "version": "1.0.0",
            "name": "Merchant Stock Protection — DEMO",
            "description": "Illustrative demo concept for eligible business inventory documented by a confirmed purchase invoice. This is not an insurance offer.",
            "category": "stock_protection",
            "demo_status": "ILLUSTRATIVE",
            "coverage_description": "Illustrative protection concept for eligible stock against listed demo risks, subject to a hypothetical deductible and limits.",
            "covered_risks": ["Illustrative accidental fire damage", "Illustrative water damage"],
            "exclusions": [
                "Theft or unexplained shortage",
                "Wear, deterioration or infestation",
                "Any event outside the illustrative covered-risk list",
            ],
            "sum_insured_min": 1000,
            "sum_insured_max": 500000,
            "deductible": 1000,
            "eligibility_configuration": {
                **common_eligibility,
                "requires_restocking_signal": False,
            },
            "premium_configuration": {
                "calculation_version": "indicative-v1",
                "currency": "INR",
                "base_rate_bps": 85,
                "category_adjustment_bps": {"inventory_restock": 0, "inventory_purchase": 10},
                "minimum_premium": "50.00",
                "maximum_premium": "15000.00",
                "taxes": [],
            },
            "effective_from": now,
            "effective_until": None,
            "active": True,
            "created_at": now,
            "updated_at": now,
        },
        {
            "id": UUID("00000000-0000-4000-8000-000000000512"),
            "product_id": products[1]["id"],
            "version": "1.0.0",
            "name": "Goods-in-Transit Protection — DEMO",
            "description": "Illustrative demo concept for eligible purchased inventory during a simulated restocking journey. This is not an insurance offer.",
            "category": "goods_in_transit",
            "demo_status": "ILLUSTRATIVE",
            "coverage_description": "Illustrative protection concept for eligible goods while in transit, subject to a hypothetical deductible and limits.",
            "covered_risks": [
                "Illustrative accidental transit damage",
                "Illustrative vehicle collision loss",
            ],
            "exclusions": [
                "Delay or loss of market",
                "Inadequate packaging",
                "Theft without documented forced entry",
                "Any event outside the illustrative covered-risk list",
            ],
            "sum_insured_min": 5000,
            "sum_insured_max": 250000,
            "deductible": 1500,
            "eligibility_configuration": {**common_eligibility, "requires_restocking_signal": True},
            "premium_configuration": {
                "calculation_version": "indicative-v1",
                "currency": "INR",
                "base_rate_bps": 140,
                "category_adjustment_bps": {"inventory_restock": 0, "inventory_purchase": 15},
                "minimum_premium": "75.00",
                "maximum_premium": "10000.00",
                "taxes": [],
            },
            "effective_from": now,
            "effective_until": None,
            "active": True,
            "created_at": now,
            "updated_at": now,
        },
    ]
    rules = [
        {
            "id": UUID("00000000-0000-4000-8000-000000000521"),
            "product_version_id": versions[0]["id"],
            "rule_version": "eligibility-v1",
            "configuration": {**common_eligibility, "requires_restocking_signal": False},
            "active": True,
            "created_at": now,
        },
        {
            "id": UUID("00000000-0000-4000-8000-000000000522"),
            "product_version_id": versions[1]["id"],
            "rule_version": "eligibility-v1",
            "configuration": {**common_eligibility, "requires_restocking_signal": True},
            "active": True,
            "created_at": now,
        },
    ]
    if context.is_offline_mode():
        version_columns = [
            "id",
            "product_id",
            "version",
            "name",
            "description",
            "category",
            "demo_status",
            "coverage_description",
            "covered_risks",
            "exclusions",
            "sum_insured_min",
            "sum_insured_max",
            "deductible",
            "eligibility_configuration",
            "premium_configuration",
            "effective_from",
            "effective_until",
            "active",
            "created_at",
            "updated_at",
        ]
        json_columns = {
            "covered_risks",
            "exclusions",
            "eligibility_configuration",
            "premium_configuration",
        }
        for row in versions:
            values = ", ".join(
                _pg_literal(row[column], json_value=column in json_columns)
                for column in version_columns
            )
            op.execute(
                "INSERT INTO insurance_product_versions ("
                + ", ".join(version_columns)
                + ") VALUES ("
                + values
                + ")"
            )
        for row in rules:
            values = ", ".join(
                [
                    _pg_literal(row["id"]),
                    _pg_literal(row["product_version_id"]),
                    _pg_literal(row["rule_version"]),
                    _pg_literal(row["configuration"], json_value=True),
                    _pg_literal(row["active"]),
                    _pg_literal(row["created_at"]),
                ]
            )
            op.execute(
                "INSERT INTO eligibility_rule_versions "
                "(id, product_version_id, rule_version, configuration, active, created_at) VALUES ("
                + values
                + ")"
            )
    else:
        op.bulk_insert(VERSIONS, versions)
        op.bulk_insert(RULES, rules)


def downgrade() -> None:
    op.drop_index("ix_quote_previews_merchant_created", table_name="quote_previews")
    op.drop_table("quote_previews")
    op.drop_index("ix_quote_decisions_merchant_created", table_name="quote_decisions")
    op.drop_table("quote_decisions")
    op.drop_index("uq_eligibility_rules_one_active", table_name="eligibility_rule_versions")
    op.drop_index("ix_eligibility_rules_active", table_name="eligibility_rule_versions")
    op.drop_table("eligibility_rule_versions")
    op.drop_index(
        "ix_insurance_product_versions_product_active", table_name="insurance_product_versions"
    )
    op.drop_table("insurance_product_versions")
    op.drop_index("uq_insurance_products_code", table_name="insurance_products")
    op.drop_table("insurance_products")
