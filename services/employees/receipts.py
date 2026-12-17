"""Immutable order-ready receipt snapshots, PDF and email previews (no SMTP)."""
import json
from collections import defaultdict
from decimal import Decimal
from datetime import timedelta
from email.message import EmailMessage
from email import policy
from io import BytesIO
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from services.order_numbers import order_number, invoice_number
from services.products.catalogue import parse_price, demo_price

ZERO = Decimal("0.00")
TORONTO = ZoneInfo("America/Toronto")


def amount(value):
    return f"{value:.2f}"


def pickup_label(value):
    if not value:
        return "No scheduled pickup window"
    local = value.astimezone(TORONTO)
    return f"{local:%Y-%m-%d %H:%M}–{local + timedelta(hours=1):%H:%M} (Montréal local time)"


def make_snapshot(order, lines, catalogue):
    rows = []
    subtotal = ZERO
    estimate = ZERO
    for line in lines:
        requested = int(line["quantity"])
        recorded = int(line["picked_units"])
        original_price = parse_price(line["unit_price"])
        if original_price is None:
            raise ValueError("Order line has an invalid original unit price.")
        estimate += original_price * requested
        grouped = defaultdict(int)
        for allocation in line["pick_allocations"]:
            product_id = int(allocation["product_id"])
            quantity = int(allocation["quantity"])
            if quantity <= 0:
                raise ValueError("Invalid picked allocation.")
            is_sub = bool(allocation["substituted"])
            if is_sub == (product_id == line["product_id"]):
                raise ValueError("Invalid substitute allocation.")
            grouped[(product_id, is_sub)] += quantity
        if sum(grouped.values()) != recorded or not 0 <= recorded <= requested:
            raise ValueError("Recorded quantities do not match picked allocations.")
        if sum(q for (_, is_sub), q in grouped.items() if is_sub) != int(line["substituted_units"]):
            raise ValueError("Recorded substitution quantities do not match allocations.")
        for (product_id, is_sub), quantity in grouped.items():
            product = catalogue.get(product_id) if is_sub else None
            if is_sub and not product:
                raise ValueError("Substitute no longer exists in catalogue.")
            price = original_price
            if is_sub:
                price = parse_price(product["price"])
                if price is None:
                    price = demo_price(product_id)
            total = price * quantity
            subtotal += total
            rows.append({
                "kind": "SUBSTITUTED" if is_sub else "PICKED",
                "product_id": product_id,
                "product_name": product["product_name"] if is_sub else line["product_name"],
                "replaces": line["product_name"] if is_sub else None,
                "quantity": quantity, "unit_price": amount(price), "line_total": amount(total)
            })
        missing = requested - recorded
        if missing:
            rows.append({"kind": "UNAVAILABLE", "product_id": line["product_id"],
                         "product_name": line["product_name"], "replaces": None,
                         "quantity": missing, "unit_price": None, "line_total": "0.00"})
    return {
        "order_id": order["id"], "order_number": order_number(order["id"]),
        "invoice_number": invoice_number(order["id"]), "customer_name": order["customer_name"],
        "customer_email": order["customer_email"], "pickup_time": pickup_label(order["pickup_time"]),
        "ready_at": order["picking_finished_at"].isoformat(),
        "currency": "CAD", "rows": rows, "estimated_subtotal": amount(estimate),
        "final_subtotal": amount(subtotal), "price_difference": amount(subtotal-estimate),
        "payment_status": "NOT_COLLECTED", "delivery_status": "PREVIEW_ONLY"
    }


def save_snapshot(cur, order_id):
    cur.execute("""SELECT id, customer_name, customer_email, pickup_time, picking_finished_at
                   FROM public.orders WHERE id=%s AND status='READY'""", (order_id,))
    order = cur.fetchone()
    if not order:
        raise ValueError("Cannot generate receipt for an unfinished order.")
    cur.execute("""
        SELECT i.product_id, p.product_name, i.quantity, i.unit_price,
               i.picked_units, i.substituted_units, i.pick_allocations
        FROM public.order_items i JOIN public.simulated_grocery_products p ON p.product_id=i.product_id
        WHERE i.order_id=%s ORDER BY i.id
    """, (order_id,))
    lines = cur.fetchall()
    ids = sorted({int(a["product_id"]) for line in lines for a in line["pick_allocations"] if a["substituted"]})
    catalogue = {}
    if ids:
        cur.execute("""SELECT p.product_id, p.product_name, to_jsonb(p)->>'price' AS price
                       FROM public.simulated_grocery_products p WHERE p.product_id=ANY(%s)
                       ORDER BY p.product_id FOR SHARE""", (ids,))
        catalogue = {p["product_id"]: p for p in cur.fetchall()}
    snapshot = make_snapshot(order, lines, catalogue)
    cur.execute("""INSERT INTO public.ready_order_receipts (order_id, snapshot)
                   VALUES (%s,%s::jsonb) ON CONFLICT (order_id) DO NOTHING""",
                (order_id, json.dumps(snapshot)))
    return snapshot


def email_preview(snapshot):
    text = [
        f"Hello {snapshot['customer_name']},", "",
        f"Your SmartPick order {snapshot['order_number']} is ready for pickup.",
        f"Pickup: {snapshot['pickup_time']}",
        f"Please bring your order number: {snapshot['order_number']}.", "",
        "Your prepared order:"
    ]
    for row in snapshot["rows"]:
        if row["kind"] == "UNAVAILABLE":
            text.append(f"- {row['quantity']} × {row['product_name']} — unavailable, not charged.")
        elif row["kind"] == "SUBSTITUTED":
            text.append(f"- {row['quantity']} × {row['product_name']} — replaces {row['replaces']}; CAD {row['line_total']}.")
        else:
            text.append(f"- {row['quantity']} × {row['product_name']} — CAD {row['line_total']}.")
    text.extend(["", f"Original estimated subtotal: CAD {snapshot['estimated_subtotal']}",
                 f"Final merchandise subtotal: CAD {snapshot['final_subtotal']}",
                 "Substitutes use the catalogue price when the order becomes ready. Missing items are not charged.",
                 f"Invoice reference: {snapshot['invoice_number']}. See attached PDF.",
                 "Prototype: no payment has been collected and taxes are not calculated.", "", "Thank you, SmartPick Market"])
    return {"to": snapshot["customer_email"], "subject": f"Your order {snapshot['order_number']} is ready for pickup",
            "body": "\n".join(text), "status": "PREVIEW_ONLY"}


def invoice_pdf(snapshot):
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=letter, rightMargin=42, leftMargin=42,
                            topMargin=42, bottomMargin=42, title=snapshot["invoice_number"])
    styles = getSampleStyleSheet()
    normal = styles["BodyText"]
    normal.fontSize = 10
    normal.leading = 14
    def para(value):
        return Paragraph(escape(str(value)), normal)
    story = [
        Paragraph("SmartPick Market", styles["Title"]),
        Paragraph("Pickup invoice — prototype", styles["Heading2"]),
        para(f"Invoice: {snapshot['invoice_number']} | Order: {snapshot['order_number']}"),
        para(f"Customer: {snapshot['customer_name']}"),
        para(f"Pickup: {snapshot['pickup_time']}"), Spacer(1, 12)
    ]
    data = [[para("Product / status"), para("Qty"), para("Unit CAD"), para("Total CAD")]]
    for row in snapshot["rows"]:
        label = row["product_name"]
        if row["kind"] == "SUBSTITUTED":
            label += f" (substitute for {row['replaces']})"
        elif row["kind"] == "UNAVAILABLE":
            label += " (unavailable — not charged)"
        data.append([para(label), str(row["quantity"]), row["unit_price"] or "—", row["line_total"]])
    table = Table(data, colWidths=[290, 40, 90, 96], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#e2efda")),
        ("VALIGN", (0,0), (-1,-1), "TOP"), ("ALIGN", (1,1), (-1,-1), "RIGHT"),
        ("BOTTOMPADDING", (0,0), (-1,-1), 8), ("TOPPADDING", (0,0), (-1,-1), 8),
        ("LINEBELOW", (0,0), (-1,-1), 0.3, colors.HexColor("#dce6d9"))
    ]))
    story.extend([table, Spacer(1,16), para(f"Original estimated subtotal: CAD {snapshot['estimated_subtotal']}"),
                  Paragraph(f"Final merchandise subtotal: CAD {snapshot['final_subtotal']}", styles["Heading2"]),
                  para("Prototype invoice — no payment collected. Taxes are not calculated."),
                  para("Substitute prices are taken from the catalogue when the order becomes ready. Missing units are excluded.")])
    doc.build(story)
    return stream.getvalue()


def email_file(snapshot):
    preview = email_preview(snapshot)
    msg = EmailMessage(policy=policy.SMTP)
    if preview["to"]:
        msg["To"] = preview["to"]
    msg["Subject"] = preview["subject"]
    msg["X-SmartPick-Mode"] = "Preview only"
    msg.set_content(preview["body"])
    msg.add_attachment(invoice_pdf(snapshot), maintype="application", subtype="pdf",
                       filename=snapshot["invoice_number"]+".pdf")
    return msg.as_bytes()
