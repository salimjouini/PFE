-- Apply after automatic_substitution.sql. Run with employees service stopped.
BEGIN;
ALTER TABLE public.orders ADD COLUMN IF NOT EXISTS picking_batch_id INTEGER REFERENCES public.orders(id);
UPDATE public.orders SET picking_batch_id=id
WHERE picking_batch_id IS NULL AND (status='PICKING' OR picking_started_at IS NOT NULL);
DROP INDEX IF EXISTS public.idx_one_active_pick_per_employee;
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_batch_per_employee
    ON public.orders (employee_id)
    WHERE status='PICKING' AND picking_batch_id=id AND employee_id IS NOT NULL;
-- Old orders already processed by the previous picker are backfilled once.
ALTER TABLE public.order_items
    ADD COLUMN IF NOT EXISTS picked_units INTEGER,
    ADD COLUMN IF NOT EXISTS substituted_units INTEGER,
    ADD COLUMN IF NOT EXISTS pick_allocations JSONB;
UPDATE public.order_items
SET picked_units=CASE WHEN pick_status IN ('PICKED','SUBSTITUTED') THEN quantity ELSE 0 END,
    substituted_units=CASE WHEN pick_status='SUBSTITUTED' THEN quantity ELSE 0 END,
    pick_allocations=CASE
        WHEN pick_status IN ('PICKED','SUBSTITUTED') THEN jsonb_build_array(
            jsonb_build_object('product_id',COALESCE(substitute_product_id,product_id),'quantity',quantity,'substituted',pick_status='SUBSTITUTED'))
        ELSE '[]'::jsonb END
WHERE picked_units IS NULL;
ALTER TABLE public.order_items
    ALTER COLUMN picked_units SET DEFAULT 0, ALTER COLUMN picked_units SET NOT NULL,
    ALTER COLUMN substituted_units SET DEFAULT 0, ALTER COLUMN substituted_units SET NOT NULL,
    ALTER COLUMN pick_allocations SET DEFAULT '[]'::jsonb, ALTER COLUMN pick_allocations SET NOT NULL;
COMMIT;
