BEGIN;
ALTER TABLE public.orders
    ADD COLUMN IF NOT EXISTS picking_started_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS picking_finished_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_picking_queue
    ON public.orders (pickup_time, created_at, id)
    WHERE status = 'PENDING';

-- At most one active order per employee, even if another service writes data.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                   WHERE table_schema='public' AND table_name='orders' AND column_name='picking_batch_id') THEN
        CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_pick_per_employee
            ON public.orders (employee_id)
            WHERE status = 'PICKING' AND employee_id IS NOT NULL;
    END IF;
END $$;
COMMIT;

