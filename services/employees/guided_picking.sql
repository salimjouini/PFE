BEGIN;
ALTER TABLE public.orders ADD COLUMN IF NOT EXISTS picking_current_node TEXT;
ALTER TABLE public.order_items
    ADD COLUMN IF NOT EXISTS pick_status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (pick_status IN ('PENDING', 'PICKED', 'SUBSTITUTED', 'UNAVAILABLE')),
    ADD COLUMN IF NOT EXISTS substitute_product_id INTEGER
        REFERENCES public.simulated_grocery_products(product_id),
    ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMPTZ;
COMMIT;
