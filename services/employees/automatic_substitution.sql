-- Apply after guided_picking.sql. Safe to rerun.
BEGIN;
ALTER TABLE public.order_items
    ADD COLUMN IF NOT EXISTS active_substitute_product_id INTEGER
        REFERENCES public.simulated_grocery_products(product_id),
    ADD COLUMN IF NOT EXISTS attempted_product_ids INTEGER[] NOT NULL DEFAULT '{}';
-- A replacement in progress pins that order line until it is resolved.
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_substitute_per_order
    ON public.order_items (order_id)
    WHERE pick_status = 'PENDING' AND active_substitute_product_id IS NOT NULL;
COMMIT;
