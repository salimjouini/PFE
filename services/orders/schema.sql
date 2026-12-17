-- Existing orders and order_items tables are preserved.
-- Run this only to ensure optional scheduling fields exist.
ALTER TABLE public.orders
    ADD COLUMN IF NOT EXISTS pickup_time TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS picking_started_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS picking_finished_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_orders_status_pickup
    ON public.orders (status, pickup_time);
