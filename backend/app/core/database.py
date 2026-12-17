from typing import Any

from pymongo import ASCENDING, DESCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger("iyngaran.database")

_client: AsyncMongoClient | None = None
_db: AsyncDatabase | None = None


async def connect_to_mongo() -> AsyncDatabase:
    """Initialize PyMongo AsyncMongoClient connection pool."""
    global _client, _db
    settings = get_settings()
    if _client is None:
        _client = AsyncMongoClient(
            settings.mongodb_uri,
            serverSelectionTimeoutMS=5000,
            maxPoolSize=50,
            minPoolSize=1,
        )
        _db = _client[settings.mongodb_db_name]
        logger.info("Initialized PyMongo AsyncMongoClient for db=%s", settings.mongodb_db_name)
    return _db


async def close_mongo_connection() -> None:
    """Close PyMongo AsyncMongoClient cleanly on shutdown."""
    global _client, _db
    if _client is not None:
        await _client.close()
        _client = None
        _db = None
        logger.info("Closed PyMongo AsyncMongoClient")


def get_database() -> AsyncDatabase:
    """Return active AsyncDatabase instance."""
    if _db is None:
        raise RuntimeError("Database has not been initialized. Call connect_to_mongo() first.")
    return _db


def set_database_override(db: Any) -> None:
    """Allow test suites to inject an isolated database instance."""
    global _db
    _db = db


async def ensure_phase1_indexes(db: AsyncDatabase) -> None:
    """Create indexes and validation rules for Phase 1 collections."""
    # users
    await db["users"].create_index([("email", ASCENDING)], unique=True, name="uq_users_email")
    await db["users"].create_index(
        [("mobile_number", ASCENDING)],
        unique=True,
        partialFilterExpression={"mobile_number": {"$type": "string"}},
        name="uq_users_mobile_partial",
    )

    # auth_sessions (refresh token rotation & TTL cleanup)
    await db["auth_sessions"].create_index(
        [("expires_at", ASCENDING)], expireAfterSeconds=0, name="ttl_auth_sessions_expiry"
    )
    await db["auth_sessions"].create_index(
        [("family_id", ASCENDING)], name="idx_auth_sessions_family"
    )
    await db["auth_sessions"].create_index(
        [("refresh_token_hash", ASCENDING)], unique=True, name="uq_auth_sessions_token_hash"
    )

    # businesses
    await db["businesses"].create_index([("slug", ASCENDING)], unique=True, name="uq_businesses_slug")
    await db["businesses"].create_index([("owner_user_id", ASCENDING)], name="idx_businesses_owner")

    # branches
    await db["branches"].create_index(
        [("business_id", ASCENDING), ("code", ASCENDING)],
        unique=True,
        name="uq_branches_business_code",
    )
    await db["branches"].create_index(
        [("business_id", ASCENDING), ("status", ASCENDING)],
        name="idx_branches_business_status",
    )

    # roles
    await db["roles"].create_index(
        [("business_id", ASCENDING), ("key", ASCENDING)],
        unique=True,
        name="uq_roles_business_key",
    )

    # memberships
    await db["memberships"].create_index(
        [("user_id", ASCENDING), ("business_id", ASCENDING)],
        unique=True,
        name="uq_memberships_user_business",
    )
    await db["memberships"].create_index(
        [("business_id", ASCENDING), ("status", ASCENDING), ("role_key", ASCENDING)],
        name="idx_memberships_business_status_role",
    )

    # subscriptions
    await db["subscriptions"].create_index(
        [("business_id", ASCENDING)], unique=True, name="uq_subscriptions_business"
    )

    # audit_logs
    await db["audit_logs"].create_index(
        [("business_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_audit_business_created",
    )
    await db["audit_logs"].create_index(
        [("business_id", ASCENDING), ("entity_type", ASCENDING), ("entity_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_audit_entity",
    )


async def ensure_phase2_and_audit_indexes(db: Any) -> None:
    """Create indexes for Vehicles, Media, Inventory, Inspections, and Audit/Import collections."""
    # idempotency_records
    await db["idempotency_records"].create_index(
        [("business_id", ASCENDING), ("endpoint", ASCENDING), ("key", ASCENDING)],
        unique=True,
        name="uq_idempotency_key",
    )
    await db["idempotency_records"].create_index(
        [("expires_at", ASCENDING)], expireAfterSeconds=0, name="ttl_idempotency_expiry"
    )

    # vehicles (business-scoped duplicate guards with partial indexes)
    await db["vehicles"].create_index(
        [("business_id", ASCENDING), ("vehicle_code", ASCENDING)],
        unique=True,
        name="uq_vehicles_business_code",
    )
    await db["vehicles"].create_index(
        [("business_id", ASCENDING), ("registration_number_norm", ASCENDING)],
        unique=True,
        partialFilterExpression={"registration_number_norm": {"$type": "string"}},
        name="uq_vehicles_business_reg_partial",
    )
    await db["vehicles"].create_index(
        [("business_id", ASCENDING), ("chassis_number_norm", ASCENDING)],
        unique=True,
        partialFilterExpression={"chassis_number_norm": {"$type": "string"}},
        name="uq_vehicles_business_chassis_partial",
    )
    await db["vehicles"].create_index(
        [("business_id", ASCENDING), ("engine_number_norm", ASCENDING)],
        unique=True,
        partialFilterExpression={"engine_number_norm": {"$type": "string"}},
        name="uq_vehicles_business_engine_partial",
    )
    await db["vehicles"].create_index(
        [("business_id", ASCENDING), ("branch_id", ASCENDING), ("availability_status", ASCENDING), ("created_at", DESCENDING)],
        name="idx_vehicles_branch_status",
    )
    await db["vehicles"].create_index(
        [("business_id", ASCENDING), ("availability_status", ASCENDING), ("brand", ASCENDING), ("model", ASCENDING)],
        name="idx_vehicles_brand_model",
    )

    # vehicle_images & vehicle_documents
    await db["vehicle_images"].create_index(
        [("business_id", ASCENDING), ("vehicle_id", ASCENDING), ("created_at", ASCENDING)],
        name="idx_vehicle_images_vehicle",
    )
    await db["vehicle_documents"].create_index(
        [("business_id", ASCENDING), ("vehicle_id", ASCENDING), ("document_type", ASCENDING)],
        name="idx_vehicle_docs_vehicle",
    )

    # inventory_history
    await db["inventory_history"].create_index(
        [("business_id", ASCENDING), ("vehicle_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_inv_history_vehicle",
    )

    # inspection_templates & inspections
    await db["inspection_templates"].create_index(
        [("business_id", ASCENDING), ("condition_type", ASCENDING), ("is_default", ASCENDING)],
        name="idx_inspection_templates_type",
    )
    await db["inspections"].create_index(
        [("business_id", ASCENDING), ("vehicle_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_inspections_vehicle",
    )
    await db["inspections"].create_index(
        [("business_id", ASCENDING), ("branch_id", ASCENDING), ("approval_status", ASCENDING)],
        name="idx_inspections_branch_status",
    )

    # audit_sessions, audit_records, audit_activity_logs
    await db["audit_sessions"].create_index(
        [("business_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_audit_sessions_business",
    )
    await db["audit_records"].create_index(
        [("business_id", ASCENDING), ("audit_session_id", ASCENDING), ("vehicle_id", ASCENDING)],
        name="idx_audit_records_session_vehicle",
    )
    await db["audit_activity_logs"].create_index(
        [("business_id", ASCENDING), ("vehicle_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_audit_activity_vehicle",
    )
    await db["audit_activity_logs"].create_index(
        [("business_id", ASCENDING), ("import_batch_id", ASCENDING)],
        name="idx_audit_activity_batch",
    )

    # import_batches, import_errors, approval_requests
    await db["import_batches"].create_index(
        [("business_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_import_batches_business",
    )
    await db["import_errors"].create_index(
        [("business_id", ASCENDING), ("import_batch_id", ASCENDING), ("row_number", ASCENDING)],
        name="idx_import_errors_batch_row",
    )
    await db["approval_requests"].create_index(
        [("business_id", ASCENDING), ("status", ASCENDING), ("created_at", DESCENDING)],
        name="idx_approval_requests_status",
    )


async def ensure_phase3_indexes(db: Any) -> None:
    """Create indexes for Customers, Leads, Quotations, Sales, and Payments."""
    # customers
    await db["customers"].create_index(
        [("business_id", ASCENDING), ("mobile_number_norm", ASCENDING)],
        unique=True,
        name="uq_customers_business_mobile",
    )
    await db["customers"].create_index(
        [("business_id", ASCENDING), ("name", ASCENDING)],
        name="idx_customers_business_name",
    )

    # leads
    await db["leads"].create_index(
        [("business_id", ASCENDING), ("branch_id", ASCENDING), ("lead_status", ASCENDING), ("follow_up_date", ASCENDING)],
        name="idx_leads_pipeline",
    )
    await db["leads"].create_index(
        [("business_id", ASCENDING), ("assigned_salesperson_id", ASCENDING), ("lead_status", ASCENDING)],
        name="idx_leads_salesperson",
    )
    await db["leads"].create_index(
        [("business_id", ASCENDING), ("customer_id", ASCENDING)],
        name="idx_leads_customer",
    )

    # quotations
    await db["quotations"].create_index(
        [("business_id", ASCENDING), ("quote_number", ASCENDING)],
        unique=True,
        name="uq_quotations_business_number",
    )
    await db["quotations"].create_index(
        [("business_id", ASCENDING), ("customer_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_quotations_customer",
    )

    # sales (partial unique index guarantees a vehicle cannot have two active sales)
    await db["sales"].create_index(
        [("business_id", ASCENDING), ("sale_number", ASCENDING)],
        unique=True,
        name="uq_sales_business_number",
    )
    await db["sales"].create_index(
        [("business_id", ASCENDING), ("vehicle_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"sale_status": {"$in": ["booked", "confirmed", "delivered"]}},
        name="uq_sales_active_vehicle_partial",
    )
    await db["sales"].create_index(
        [("business_id", ASCENDING), ("branch_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_sales_branch_created",
    )

    # payments
    await db["payments"].create_index(
        [("business_id", ASCENDING), ("receipt_number", ASCENDING)],
        unique=True,
        name="uq_payments_business_receipt",
    )
    await db["payments"].create_index(
        [("business_id", ASCENDING), ("sale_id", ASCENDING), ("verification_status", ASCENDING)],
        name="idx_payments_sale_verification",
    )


async def ensure_phase4_indexes(db: Any) -> None:
    """Create indexes for Service Records and Notifications."""
    await db["service_records"].create_index(
        [("business_id", ASCENDING), ("service_number", ASCENDING)],
        unique=True,
        name="uq_service_records_business_number",
    )
    await db["service_records"].create_index(
        [("business_id", ASCENDING), ("next_service_due_date", ASCENDING)],
        name="idx_service_next_due",
    )
    await db["service_records"].create_index(
        [("business_id", ASCENDING), ("insurance_expiry_date", ASCENDING)],
        name="idx_service_insurance_expiry",
    )
    await db["service_records"].create_index(
        [("business_id", ASCENDING), ("vehicle_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_service_vehicle",
    )


async def ensure_phase5_6_indexes(db: Any) -> None:
    """Create indexes for Notifications and Future AI Drafts."""
    await db["notifications"].create_index(
        [("recipient_user_id", ASCENDING), ("is_read", ASCENDING), ("created_at", DESCENDING)],
        name="idx_notifications_recipient",
    )
    await db["ai_drafts"].create_index(
        [("business_id", ASCENDING), ("review_status", ASCENDING), ("created_at", DESCENDING)],
        name="idx_ai_drafts_business_status",
    )
