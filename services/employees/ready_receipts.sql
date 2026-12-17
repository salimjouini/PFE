-- Apply after batch_performance.sql before restarting the employees service.
BEGIN;
CREATE TABLE IF NOT EXISTS public.ready_order_receipts (
    order_id INTEGER PRIMARY KEY REFERENCES public.orders(id),
    snapshot JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
COMMIT;
