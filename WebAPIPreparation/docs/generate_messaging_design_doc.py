"""
Generates the RabbitMQ messaging design document for WebAPIPreparation.

    python docs/generate_messaging_design_doc.py

Output: docs/RabbitMQ-Messaging-Design.docx  (+ docs/diagrams/*.png)

Everything here is derived from the code under Messaging/, Services/OrderService.cs,
Program.cs and appsettings.json. If the messaging design changes, update this script
and re-run it rather than editing the .docx by hand.
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from PIL import Image

from docx import Document
from docx.shared import Pt, Inches, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
DIAGRAMS = os.path.join(HERE, "diagrams")
os.makedirs(DIAGRAMS, exist_ok=True)

# ----------------------------------------------------------------------------------
# palette
# ----------------------------------------------------------------------------------
C_API      = "#D7E6F5"   # in-process application code
C_BROKER   = "#FCE8C8"   # exchanges
C_QUEUE    = "#E8E8E8"   # queues
C_CONSUMER = "#D9EBD0"   # handlers
C_ERROR    = "#F8D5D8"   # failure lane
C_DB       = "#E6DCF0"   # database
C_NOTE     = "#FFFFFF"
EDGE       = "#4A4A4A"
INK        = "#222222"
GREY       = "#777777"

plt.rcParams["font.family"] = "DejaVu Sans"

# Figures are authored ~13 in wide and placed on a landscape page at 9.4 in, so everything
# drawn is reduced by about a quarter. Type and line weights are scaled up to compensate;
# much above 1.2 and the longer labels stop fitting inside their boxes.
FS = 1.2

_axes_text = plt.Axes.text


def _scaled_text(self, *args, **kwargs):
    kwargs["fontsize"] = kwargs.get("fontsize", 10) * FS
    return _axes_text(self, *args, **kwargs)


plt.Axes.text = _scaled_text


def canvas(w_in, h_in, xmax=120, ymax=75):
    fig, ax = plt.subplots(figsize=(w_in, h_in))
    ax.set_xlim(0, xmax)
    ax.set_ylim(0, ymax)
    ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, text, fc=C_NOTE, ec=EDGE, fs=10.5, bold=False,
        pad=0.0, lw=1.3, dashed=False, tc=INK, va="center", round_=True):
    style = f"round,pad={pad},rounding_size=1.2" if round_ else f"square,pad={pad}"
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h, boxstyle=style, facecolor=fc, edgecolor=ec,
        linewidth=lw * FS, linestyle="--" if dashed else "-", zorder=2))
    ty = y + h / 2 if va == "center" else y + h - 2
    ax.text(x + w / 2, ty, text, ha="center", va=va, fontsize=fs, color=tc,
            fontweight="bold" if bold else "normal", zorder=4, linespacing=1.45)


def arrow(ax, p1, p2, label=None, dashed=False, color=EDGE, fs=9,
          rad=0.0, dx=0.0, dy=1.6, lw=1.4, ha="center", tc=None, two_way=False):
    ax.add_patch(FancyArrowPatch(
        p1, p2, arrowstyle="<|-|>" if two_way else "-|>", mutation_scale=14 * FS,
        linewidth=lw * FS, color=color, linestyle="--" if dashed else "-",
        connectionstyle=f"arc3,rad={rad}", shrinkA=3, shrinkB=3, zorder=3))
    if label:
        ax.text((p1[0] + p2[0]) / 2 + dx, (p1[1] + p2[1]) / 2 + dy, label,
                ha=ha, va="center", fontsize=fs, color=tc or color, zorder=5,
                linespacing=1.35,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.85))


def save(fig, name):
    path = os.path.join(DIAGRAMS, name)
    fig.savefig(path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


# ==================================================================================
# Figure 1 - components and topology
# ==================================================================================
def fig_architecture():
    fig, ax = canvas(13, 8.4, 126, 84)

    box(ax, 1, 4, 32, 74, "", fc="#FAFBFD", ec="#9AB4CC", dashed=True, lw=1.2)
    ax.text(17, 80.5, "ASP.NET Core process", ha="center", fontsize=11,
            fontweight="bold", color="#2F5B84")
    ax.text(17, 74.5, "ServiceName = \"WebAPIPreparation\"", ha="center",
            fontsize=8.8, color=GREY, style="italic")

    box(ax, 3, 63, 28, 8, "OrderController\nPOST /api/order", C_API, fs=10)
    box(ax, 3, 52, 28, 8, "OrderService\nsave order, then publish", C_API, fs=10)
    box(ax, 3, 41, 28, 8, "EventPublisher\nsingleton\nchannel per publish", C_API, fs=9.5)
    box(ax, 3, 29, 28, 9, "RabbitMqConnection\none TCP connection\nautomatic recovery", C_API, fs=9.5)
    box(ax, 3, 16, 28, 10,
        "5 BackgroundServices\nInventory  Payment  Billing\nPacking  OrderStatus",
        C_CONSUMER, fs=9.5)
    box(ax, 3, 6, 28, 7, "AppDbContext\nSQL Server (PreparationDB)", C_DB, fs=9.5)

    arrow(ax, (17, 63), (17, 60), dy=0)
    arrow(ax, (17, 52), (17, 49), dy=0)
    arrow(ax, (17, 41), (17, 38), dy=0)
    arrow(ax, (11, 16), (11, 13), dy=0, dashed=True)
    arrow(ax, (23, 26), (23, 29), dy=0, dashed=True, color=GREY)

    box(ax, 38, 4, 34, 74, "", fc="#FFFDF8", ec="#D6A95F", dashed=True, lw=1.2)
    ax.text(57, 80.5, "RabbitMQ broker (localhost:5672)", ha="center", fontsize=11,
            fontweight="bold", color="#9A6B13")

    box(ax, 40, 55, 30, 11,
        "order-events\ntopic exchange, durable", C_BROKER, fs=10.5, bold=True)
    box(ax, 40, 16, 30, 10,
        "order-events.dlx\ndirect exchange, durable", C_ERROR, fs=10)
    ax.text(55, 10, "retry and parking lanes\n(see Figure 5)", ha="center", va="center",
            fontsize=9, color=GREY, style="italic")
    arrow(ax, (55, 55), (55, 26), dashed=True, color="#B5555F",
          label="rejected\nmessages", fs=8.5, dx=-6.5, dy=0)

    arrow(ax, (31, 45), (40, 58), label="publish\nconfirms on", fs=9, dx=3.5, dy=-1.5)

    queues = [
        (62, "inventory-q",    "order.placed  ·  payment.failed", "InventoryConsumer"),
        (48, "payment-q",      "stock.reserved",                  "PaymentConsumer"),
        (34, "billing-q",      "payment.completed",               "BillingConsumer"),
        (20, "packing-q",      "payment.completed",               "PackingConsumer"),
        (6,  "order-status-q", "stock.*  ·  payment.*",           "OrderStatusConsumer"),
    ]
    for y, q, keys, consumer in queues:
        box(ax, 84, y, 40, 12, "", C_QUEUE)
        ax.text(104, y + 9.0, q, ha="center", fontsize=11, fontweight="bold", zorder=5)
        ax.text(104, y + 5.6, f"binds   {keys}", ha="center", fontsize=8.8,
                color="#555555", zorder=5)
        ax.text(104, y + 2.2, f"{consumer}   (prefetch 1)", ha="center", fontsize=9.3,
                color="#2E5C27", zorder=5)
        arrow(ax, (70, 60.5), (84, y + 6), rad=-0.08, color="#8A6A2A")

    ax.text(104, 80.5, "durable queues and their handlers", ha="center", fontsize=11,
            fontweight="bold", color="#3F6B33")
    ax.text(104, 3.0,
            "Each main queue also owns  <queue>.retry  and  <queue>.parked  -  15 queues in total.\n"
            "Every declaration is idempotent, so start order never matters.",
            ha="center", va="top", fontsize=8.8, color=GREY, style="italic")

    return save(fig, "fig1-architecture.png")


# ==================================================================================
# Figure 2 - the event bus: who publishes what, who listens for what
# ==================================================================================
def fig_event_bus():
    fig, ax = canvas(13, 7.2, 124, 72)

    box(ax, 4, 42, 116, 9, "order-events   (topic exchange)", C_BROKER, fs=13, bold=True)

    parts = [
        (2.5,   "Order\nService",        "1  order.placed", "",
         "inserts the order\nas Pending"),
        (22.5,  "Inventory\nConsumer",   "3  stock.reserved\n    stock.unavailable",
         "2  order.placed\n    payment.failed", "Products.Stock\nStockStatus"),
        (42.5,  "Payment\nConsumer",     "5  payment.completed\n    payment.failed",
         "4  stock.reserved", "no database write"),
        (62.5,  "Billing\nConsumer",     "", "6  payment.completed",
         "InvoiceNumber"),
        (82.5,  "Packing\nConsumer",     "", "6  payment.completed",
         "PackedAtUtc"),
        (102.5, "OrderStatus\nConsumer", "", "7  stock.*\n    payment.*",
         "Status, StatusReason\nPaymentId"),
    ]
    w = 18.5
    for x, name, pub, sub, writes in parts:
        fc = C_API if name.startswith("Order\n") else C_CONSUMER
        box(ax, x, 12, w, 9, name, fc, fs=9.5, bold=True)
        ax.text(x + w / 2, 9.0, writes, ha="center", va="top", fontsize=8.0,
                color=GREY, style="italic", linespacing=1.4)
        if pub:
            arrow(ax, (x + 4.5, 21), (x + 4.5, 42), color="#2F5B84")
            ax.text(x + 4.5, 26.5, pub, ha="center", va="center", fontsize=8.5,
                    color="#2F5B84", linespacing=1.4, zorder=6,
                    bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.9))
        if sub:
            arrow(ax, (x + 13.5, 42), (x + 13.5, 21), dashed=True, color="#3F6B33")
            ax.text(x + 13.5, 36.0, sub, ha="center", va="center", fontsize=8.5,
                    color="#3F6B33", linespacing=1.4, zorder=6,
                    bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.9))

    ax.text(6, 66.5, "solid, upward   =  publish      (routing key)", fontsize=9.5,
            color="#2F5B84", va="center")
    ax.text(6, 62.5, "dashed, downward =  consume   (binding key on the service's queue)",
            fontsize=9.5, color="#3F6B33", va="center")
    ax.text(6, 58.0,
            "A handler is both a subscriber and a publisher: Inventory and Payment each finish by "
            "announcing what they decided,\nwhich is what moves the order to the next step. "
            "Nobody calls anybody.",
            fontsize=9.2, color=INK, va="top", linespacing=1.5)

    return save(fig, "fig2-event-bus.png")


# ==================================================================================
# Figure 3 - happy path sequence
# ==================================================================================
def _lifelines(ax, lanes, top, bottom, lane_w=19, fs=9.8):
    for x, name, fc in lanes:
        box(ax, x - lane_w / 2, top, lane_w, 7, name, fc, fs=fs, bold=True)
        ax.plot([x, x], [bottom, top], color="#AAAAAA", linewidth=1.1 * FS,
                linestyle=(0, (4, 4)), zorder=1)


def _step(ax, n, x1, x2, y, text, dashed=False, color=EDGE, fs=9.2, mid=62):
    if abs(x2 - x1) < 0.1:                       # self-call
        side = -1 if x1 > mid else 1             # keep the note inside the canvas
        ax.add_patch(FancyBboxPatch((min(x1, x1 + side * 9), y - 1.6), 9, 3.4,
                                    boxstyle="round,pad=0,rounding_size=0.8",
                                    fc="white", ec=color, linewidth=1.1 * FS, zorder=3))
        ax.add_patch(FancyArrowPatch((x1 + side * 9, y + 1.8), (x1, y + 1.8),
                                     arrowstyle="-|>", mutation_scale=12 * FS,
                                     color=color, linewidth=1.2 * FS, zorder=4))
        ax.text(x1 + side * 11.5, y, f"{n}.  {text}", ha="left" if side > 0 else "right",
                va="center", fontsize=fs, color=color, linespacing=1.4, zorder=5,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.9))
        return
    ax.add_patch(FancyArrowPatch((x1, y), (x2, y), arrowstyle="-|>", mutation_scale=14 * FS,
                                linewidth=1.4 * FS, color=color,
                                linestyle="--" if dashed else "-", zorder=3))
    ax.text((x1 + x2) / 2, y + 2.2, f"{n}.  {text}", ha="center", va="bottom",
            fontsize=fs, color=color, linespacing=1.4, zorder=5,
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.9))


def fig_happy_path():
    fig, ax = canvas(13.2, 9.6, 134, 96)
    CL, API, EX, INV, PAY, DOWN = 11, 33, 58, 82, 103, 123
    lanes = [
        (CL,   "Client",                C_NOTE),
        (API,  "Order\nService",        C_API),
        (EX,   "order-events",          C_BROKER),
        (INV,  "Inventory\nConsumer",   C_CONSUMER),
        (PAY,  "Payment\nConsumer",     C_CONSUMER),
        (DOWN, "Billing · Packing\nOrderStatus", C_CONSUMER),
    ]
    _lifelines(ax, lanes, 86, 1.5, lane_w=19, fs=9.3)
    mid = 70

    _step(ax, 1, CL, API, 82, "POST /api/order", mid=mid)
    _step(ax, 2, API, API, 75,
          "INSERT OrderHeader (Pending) + OrderDetails\nin one EF transaction", mid=mid)
    _step(ax, 3, API, EX, 62,
          "publish order.placed\nid = order-placed:{OrderId}, persistent, mandatory", mid=mid)
    _step(ax, 4, API, CL, 55.5,
          "202 Accepted  -  returned\nbefore any consumer has run", color="#2F5B84", mid=mid)
    _step(ax, 5, EX, INV, 48, "deliver to inventory-q", dashed=True, mid=mid)
    _step(ax, 6, INV, INV, 39,
          "claim StockStatus null -> Reserved, then\nStock -= qty  (WHERE Stock >= qty), commit", mid=mid)
    _step(ax, 7, INV, EX, 30.5, "publish stock.reserved   (after the commit)", mid=mid)
    _step(ax, 8, EX, PAY, 23.5, "deliver to payment-q", dashed=True, mid=mid)
    _step(ax, 9, EX, DOWN, 16.5,
          "deliver to order-status-q  ->  Status = StockReserved", dashed=True, mid=mid)
    _step(ax, 10, PAY, EX, 9.5, "publish payment.completed", mid=mid)
    _step(ax, 11, EX, DOWN, 2.5,
          "deliver to billing-q, packing-q and order-status-q  ->  "
          "InvoiceNumber, PackedAtUtc, Status = Paid", dashed=True, mid=mid)

    return save(fig, "fig3-happy-path.png")


# ==================================================================================
# Figure 4 - payment failure and the compensating action
# ==================================================================================
def fig_compensation():
    fig, ax = canvas(13, 7.0, 124, 70)
    EX, PAY, INV, STAT = 16, 46, 80, 112
    lanes = [
        (EX,   "order-events",          C_BROKER),
        (PAY,  "Payment\nConsumer",     C_CONSUMER),
        (INV,  "Inventory\nConsumer",   C_CONSUMER),
        (STAT, "OrderStatus\nConsumer", C_CONSUMER),
    ]
    _lifelines(ax, lanes, 59, 3, lane_w=22)
    mid = 64

    _step(ax, 1, EX, PAY, 53, "stock.reserved  (SimulatePaymentFailure = true)", dashed=True, mid=mid)
    _step(ax, 2, PAY, PAY, 45, "gateway declines", mid=mid)
    _step(ax, 3, PAY, EX, 37, "publish payment.failed\nid = payment-failed:{OrderId}",
          color="#B5555F", mid=mid)
    _step(ax, 4, EX, INV, 29, "deliver to inventory-q", dashed=True, mid=mid)
    _step(ax, 5, INV, INV, 21,
          "COMPENSATE: StockStatus Reserved -> Released,\nStock += qty for every line, commit",
          color="#B5555F", mid=mid)
    _step(ax, 6, EX, STAT, 12, "deliver to order-status-q", dashed=True, mid=mid)
    _step(ax, 7, STAT, STAT, 5,
          "Status = PaymentFailed\nStatusReason = \"Card declined\"", mid=mid)

    return save(fig, "fig4-compensation.png")


# ==================================================================================
# Figure 5 - retry, dead-lettering and parking (per queue)
# ==================================================================================
def fig_retry():
    fig, ax = canvas(13.2, 8.0, 140, 88)

    # row 1 - the normal path
    box(ax, 2, 66, 26, 11, "order-events\n(topic)", C_BROKER, fs=10)
    box(ax, 42, 62, 44, 17,
        "\nx-dead-letter-exchange = order-events.dlx\n"
        "x-dead-letter-routing-key = retry.inventory-q",
        C_QUEUE, fs=8.8)
    ax.text(64, 75.6, "inventory-q", ha="center", fontsize=11, fontweight="bold", zorder=6)
    box(ax, 96, 66, 32, 11, "InventoryConsumer\nHandleAsync()", C_CONSUMER, fs=10)

    # row 2 - the failure path
    box(ax, 42, 32, 44, 21,
        "\nx-message-ttl = 5000\nx-dead-letter-exchange = \"\"\n"
        "x-dead-letter-routing-key = inventory-q\n\nNO CONSUMER - the queue is the timer",
        C_QUEUE, fs=8.8)
    ax.text(64, 49.5, "inventory-q.retry", ha="center", fontsize=11, fontweight="bold", zorder=6)
    box(ax, 96, 38, 32, 11, "order-events.dlx\n(direct)", C_ERROR, fs=10)

    # row 3 - poison
    box(ax, 96, 6, 32, 15,
        "\nno TTL, no dead-letter\ntarget - kept until a\nhuman looks at it",
        C_ERROR, fs=9)
    ax.text(112, 18, "inventory-q.parked", ha="center", fontsize=10.5, fontweight="bold", zorder=6)

    arrow(ax, (28, 71.5), (42, 71.5), label="binding keys", fs=8.8, dy=2.4)
    arrow(ax, (86, 71.5), (96, 71.5), label="deliver", fs=8.8, dy=2.4)

    # ack
    ax.add_patch(FancyArrowPatch((108, 77), (108, 82), arrowstyle="-|>", mutation_scale=14 * FS,
                                 linewidth=1.4 * FS, color="#3F6B33", zorder=3))
    ax.text(108, 84.5, "handler returns true  ->  BasicAck  ->  done",
            ha="center", fontsize=9.2, color="#3F6B33")

    # reject -> dlx -> retry -> back to the main queue
    arrow(ax, (106, 66), (106, 49), color="#B5555F")
    ax.text(103, 57.5, "handler returned false\nor threw an exception:\nBasicNack(requeue: false)",
            ha="right", va="center", fontsize=8.8, color="#B5555F", linespacing=1.45, zorder=6)
    arrow(ax, (96, 43.5), (86, 43.5), label="routing key\nretry.inventory-q", fs=8.8,
          color="#B5555F", dy=-6.5)
    arrow(ax, (55, 53), (55, 62), color="#2F5B84")
    ax.text(53, 57.5, "after 5 s the TTL expires:\ndead-lettered to the default exchange\n"
                      "with key inventory-q  ->  another attempt",
            ha="right", va="center", fontsize=8.8, color="#2F5B84", linespacing=1.45, zorder=6)

    # park - routed around the right-hand side so it crosses nothing
    arrow(ax, (124, 66), (124, 21), color="#8A2A33", rad=-0.32)
    ax.text(92, 28, "attempt > 3, counted from x-death:\n"
                    "BasicPublish to .parked, then ACK the original",
            ha="right", va="center", fontsize=8.8, color="#8A2A33", linespacing=1.45, zorder=6)

    return save(fig, "fig5-retry-dlx.png")


# ==================================================================================
# Figure 6 - order status state machine
# ==================================================================================
def fig_states():
    fig, ax = canvas(12.5, 5.4, 120, 62)

    box(ax, 2, 36, 22, 9, "Pending", C_API, fs=11.5, bold=True)
    box(ax, 2, 12, 22, 9, "NotPublished", C_ERROR, fs=11, bold=True)
    box(ax, 40, 46, 24, 9, "StockReserved", C_QUEUE, fs=11, bold=True)
    box(ax, 40, 20, 24, 9, "Cancelled", C_ERROR, fs=11, bold=True)
    box(ax, 82, 46, 24, 9, "Paid", C_CONSUMER, fs=11.5, bold=True)
    box(ax, 82, 20, 24, 9, "PaymentFailed", C_ERROR, fs=11, bold=True)

    ax.text(13, 50, "order saved", ha="center", fontsize=9, color=GREY, style="italic")
    arrow(ax, (13, 55), (13, 45), dy=0)

    arrow(ax, (24, 42), (40, 50), label="stock.reserved", fs=9, dx=0, dy=2.4)
    arrow(ax, (24, 39), (40, 25), label="stock.unavailable", fs=9, dx=0, dy=-2.4)
    arrow(ax, (13, 36), (13, 21), label="publish failed\n(broker down)", fs=9, dx=-0.5, dy=0,
          color="#B5555F", ha="center")
    arrow(ax, (64, 50.5), (82, 50.5), label="payment.completed", fs=9, dy=2.4)
    arrow(ax, (64, 47), (82, 27), label="payment.failed", fs=9, dx=2, dy=-2.4, color="#B5555F")

    return save(fig, "fig6-states.png")


# ==================================================================================
# Word document
# ==================================================================================
def shade(cell, hexcolor):
    el = OxmlElement("w:shd")
    el.set(qn("w:val"), "clear")
    el.set(qn("w:fill"), hexcolor)
    cell._tc.get_or_add_tcPr().append(el)


def setup(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.12

    for name, size, color in (("Title", 26, "1F3864"), ("Heading 1", 16, "1F4E79"),
                              ("Heading 2", 13, "2E74B5"), ("Heading 3", 11.5, "44546A")):
        st = doc.styles[name]
        st.font.name = "Calibri Light" if name == "Title" else "Calibri"
        st.font.size = Pt(size)
        st.font.bold = name != "Title"
        st.font.color.rgb = RGBColor.from_string(color)
    doc.styles["Heading 1"].paragraph_format.space_before = Pt(16)
    doc.styles["Heading 2"].paragraph_format.space_before = Pt(11)

    for s in doc.sections:
        s.top_margin = s.bottom_margin = Cm(1.9)
        s.left_margin = s.right_margin = Cm(1.7)


def para(doc, text, size=10.5, bold=False, italic=False, align=None,
         space_after=6, color=None, font=None):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.bold = bold
    r.italic = italic
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    if font:
        r.font.name = font
    p.paragraph_format.space_after = Pt(space_after)
    if align:
        p.alignment = align
    return p


def rich(doc, parts, size=10.5, space_after=6, style=None):
    """parts = [(text, 'b'|'i'|'c'|''), ...]  c = code font."""
    p = doc.add_paragraph(style=style)
    for text, kind in parts:
        r = p.add_run(text)
        r.font.size = Pt(size if "c" not in kind else size - 1)
        r.bold = "b" in kind
        r.italic = "i" in kind
        if "c" in kind:
            r.font.name = "Consolas"
            r.font.color.rgb = RGBColor.from_string("7F2F2F")
    p.paragraph_format.space_after = Pt(space_after)
    return p


def bullets(doc, items, style="List Bullet", size=10.5):
    for item in items:
        if isinstance(item, list):
            rich(doc, item, size=size, space_after=3, style=style)
        else:
            p = doc.add_paragraph(item, style=style)
            p.paragraph_format.space_after = Pt(3)
            for r in p.runs:
                r.font.size = Pt(size)


def code(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.18)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run(text)
    r.font.name = "Consolas"
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor.from_string("1F3864")
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), "F2F5F9")
    pPr.append(shd)
    return p


def _cell(cell, value, size, bold=False):
    """Fills a cell, rendering `backticked` spans in the code font."""
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(2)
    for i, part in enumerate(value.split("`")):
        if not part:
            continue
        r = p.add_run(part)
        r.bold = bold
        if i % 2:                                   # odd segments sat between backticks
            r.font.name = "Consolas"
            r.font.size = Pt(size - 0.5)
            r.font.color.rgb = RGBColor.from_string("7F2F2F")
        else:
            r.font.size = Pt(size)
    return p


def table(doc, headers, rows, widths=None, size=9.5):
    t = doc.add_table(rows=1, cols=len(headers))
    try:
        t.style = doc.styles["Light Grid Accent 1"]
    except KeyError:
        t.style = doc.styles["Table Grid"]
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        _cell(t.rows[0].cells[i], h, size, bold=True)
    for row in rows:
        cells = t.add_row().cells
        for i, value in enumerate(row):
            _cell(cells[i], value, size)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Inches(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


PAGE_W, PAGE_H = Inches(8.5), Inches(11)


def _orient(section, landscape):
    section.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    section.page_width = PAGE_H if landscape else PAGE_W
    section.page_height = PAGE_W if landscape else PAGE_H
    section.top_margin = section.bottom_margin = Cm(1.9)
    section.left_margin = section.right_margin = Cm(1.7)


def figure(doc, path, caption_text, max_w=9.4, max_h=6.35):
    """Diagrams carry more detail than a portrait column can show at a readable size, so
    each one gets its own landscape page and the document returns to portrait after. The
    width is capped by height too, or a tall figure pushes its caption onto the next page."""
    with Image.open(path) as image:
        px_w, px_h = image.size
    width = min(max_w, max_h * px_w / px_h)

    _orient(doc.add_section(WD_SECTION.NEW_PAGE), landscape=True)
    doc.add_picture(path, width=Inches(width))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = para(doc, caption_text, size=9.5, italic=True, color="595959",
             align=WD_ALIGN_PARAGRAPH.CENTER, space_after=0)
    _orient(doc.add_section(WD_SECTION.NEW_PAGE), landscape=False)
    return p


def build(figs):
    doc = Document()
    setup(doc)

    # ---------------- title ----------------
    doc.add_paragraph().paragraph_format.space_after = Pt(60)
    t = doc.add_paragraph("Event-Driven Order Processing with RabbitMQ", style="Title")
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    para(doc, "Design and Developer Guide", size=15, color="2E74B5",
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=30)
    para(doc, "WebAPIPreparation  -  ASP.NET Core 8  -  RabbitMQ.Client v7",
         size=11.5, align=WD_ALIGN_PARAGRAPH.CENTER, color="595959", space_after=4)
    para(doc, "30 November 2026", size=10.5, align=WD_ALIGN_PARAGRAPH.CENTER,
         color="767171", space_after=40)

    table(doc, ["Area", "Summary"], [
        ["Scope", "The messaging layer under Messaging/, the publish site in OrderService, "
                  "and the five consumers registered in Program.cs"],
        ["Broker", "RabbitMQ, one topic exchange (order-events) and one direct dead-letter "
                   "exchange (order-events.dlx)"],
        ["Pattern", "Publish/subscribe choreography - no orchestrator, no service-to-service calls"],
        ["Guarantee", "At-least-once delivery, made safe by idempotent handlers"],
        ["Audience", "Developers joining the project, and anyone reviewing the design"],
    ], widths=[1.25, 5.3], size=10)

    doc.add_page_break()

    # ---------------- contents ----------------
    doc.add_heading("Contents", level=1)
    for n, title in enumerate([
        "What this system does",
        "Architecture at a glance",
        "The event contract",
        "Topology: exchanges, queues and bindings",
        "The happy path, step by step",
        "Failure paths",
        "Delivery guarantees: what each setting buys",
        "Retry, dead-lettering and parking",
        "Idempotency: surviving duplicate delivery",
        "Configuration reference",
        "Running and exercising the system",
        "Known gaps and next steps",
        "Appendix: file map",
    ], start=1):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(f"{n}.   {title}")
        r.font.size = Pt(10.5)

    doc.add_page_break()

    # ---------------- 1 ----------------
    doc.add_heading("1.  What this system does", level=1)
    para(doc,
         "Placing an order used to be one long method: save the order, take the stock, charge the card, "
         "write the invoice, mark it packed. Every one of those steps had to succeed inside the HTTP "
         "request, and any one of them failing took the whole request down with it.")
    para(doc,
         "This implementation breaks that chain apart. The API does one thing - it saves the order and "
         "announces that fact - then returns 202 Accepted. Five independent handlers pick the work up "
         "from there, each listening for the events it cares about and announcing what it decided. "
         "No handler knows that the others exist.")
    rich(doc, [
        ("The entire flow is driven by five routing keys on one topic exchange: ", ""),
        ("order.placed", "c"), (", ", ""), ("stock.reserved", "c"), (", ", ""),
        ("stock.unavailable", "c"), (", ", ""), ("payment.completed", "c"), (" and ", ""),
        ("payment.failed", "c"), (".", ""),
    ])

    doc.add_heading("Why it is worth reading the code", level=2)
    bullets(doc, [
        [("Choreography, not orchestration. ", "b"),
         ("There is no saga coordinator. The order advances because each handler publishes the "
          "consequence of its own work, and the next handler happens to be listening for it.", "")],
        [("Every failure mode is visible. ", "b"),
         ("Payment decline, stock shortage, broker outage, duplicate delivery, poison message - each "
          "has a concrete, traceable path through the code rather than a comment saying \"handle this "
          "in production\".", "")],
        [("Compensation instead of rollback. ", "b"),
         ("Once InventoryConsumer commits a stock decrement, no distributed transaction can undo it. "
          "A later payment.failed triggers a second, forward write that gives the stock back.", "")],
        [("The guarantees are explicit. ", "b"),
         ("Publisher confirms, persistent messages, durable queues, mandatory publishing, manual "
          "acknowledgement and prefetch are each switched on deliberately, with the reason recorded "
          "next to the switch.", "")],
    ])

    # ---------------- 2 ----------------
    doc.add_heading("2.  Architecture at a glance", level=1)
    para(doc,
         "Everything runs in one ASP.NET Core process. The five consumers are registered as hosted "
         "background services, so they start with the web host and share its dependency injection "
         "container. That is a lab convenience: each consumer owns its own queue and its own "
         "connection-level identity, so moving one into its own deployable later is a project-file "
         "change, not a redesign.")
    figure(doc, figs["arch"],
           "Figure 1 - Components, exchanges, queues and bindings. The publisher side is on the left, "
           "the broker in the middle, the five queues and their handlers on the right.")

    table(doc, ["Type", "Responsibility", "Lifetime"], [
        ["`RabbitMqConnection`",
         "Opens and hands out one TCP connection for the whole process, guarded by a semaphore so "
         "concurrent callers cannot race to create two. Automatic and topology recovery are on, with a "
         "5-second reconnect interval.", "Singleton"],
        ["`EventPublisher`",
         "Serialises an event to JSON and publishes it to order-events with a routing key. Creates a "
         "channel per publish with confirm tracking enabled, sets Persistent and MessageId, and logs "
         "unroutable returns.", "Singleton"],
        ["`EventConsumerBase`",
         "The whole consumer lifecycle: declares the exchange and this service's three queues, binds "
         "them, sets prefetch, consumes with manual ack, recovers the original routing key, counts "
         "attempts, acks, rejects or parks.", "abstract"],
        ["`ProcessedMessages`",
         "An in-memory set of message ids already handled, keyed per queue. The deduplication check "
         "in front of every handler.", "Singleton"],
        ["`RabbitMqOptions`",
         "Every tunable bound from the RabbitMq section of appsettings.json.", "Options"],
        ["`InventoryConsumer`",
         "Reserves stock on order.placed; releases it again on payment.failed. The only writer of "
         "Products.Stock and OrderHeader.StockStatus.", "HostedService"],
        ["`PaymentConsumer`",
         "Simulates a payment gateway on stock.reserved and publishes the outcome. Writes nothing to "
         "the database.", "HostedService"],
        ["`BillingConsumer`",
         "Stamps OrderHeader.InvoiceNumber on payment.completed, once.", "HostedService"],
        ["`PackingConsumer`",
         "Stamps OrderHeader.PackedAtUtc on payment.completed, once.", "HostedService"],
        ["`OrderStatusConsumer`",
         "The only writer of OrderHeader.Status. Listens to stock.* and payment.* and applies each "
         "transition under a guard on the current status.", "HostedService"],
    ], widths=[1.35, 4.2, 1.0])

    doc.add_heading("Who publishes, who listens", level=2)
    para(doc,
         "The next view drops the broker internals and shows only the conversation: six participants "
         "around one exchange, each arrow labelled with the routing key and numbered in the order it "
         "occurs for a successful order.")
    figure(doc, figs["bus"],
           "Figure 2 - Event bus view, numbered in the order the events occur. Solid arrows upward are "
           "publications; dashed arrows downward are the binding keys each queue subscribes with. The "
           "italics under each box name the columns it writes - all on OrderHeader unless stated.")

    rich(doc, [
        ("Note what Figure 2 makes obvious: ", ""), ("payment.completed", "c"),
        (" is consumed by three queues. Adding a fourth listener - notifications, say - means "
         "declaring one more queue with the same binding key and changing nothing that already "
         "works. That is the payoff of binding to an exchange instead of naming a queue.", ""),
    ])

    doc.add_page_break()

    # ---------------- 3 ----------------
    doc.add_heading("3.  The event contract", level=1)
    rich(doc, [
        ("Routing keys follow ", ""), ("<what>.<happened>", "c"),
        (" and are declared as constants in ", ""), ("Messaging/OrderEvents.cs", "c"),
        (", alongside the record types that travel under them. Events are facts in the past tense: "
         "nothing in this system publishes a command.", ""),
    ])
    table(doc, ["Routing key", "Payload", "Published by", "Message id"], [
        ["`order.placed`", "`OrderPlaced(OrderId, CustomerId, Total, Items[], "
                           "SimulatePaymentFailure, PlacedAtUtc)`",
         "OrderService", "`order-placed:{id}`"],
        ["`stock.reserved`", "`StockReserved(OrderId, Total, SimulatePaymentFailure)`",
         "InventoryConsumer", "`stock-reserved:{id}`"],
        ["`stock.unavailable`", "`StockUnavailable(OrderId, Reason)`",
         "InventoryConsumer", "`stock-unavailable:{id}`"],
        ["`payment.completed`", "`PaymentCompleted(OrderId, PaymentId, Amount)`",
         "PaymentConsumer", "`payment-completed:{id}`"],
        ["`payment.failed`", "`PaymentFailed(OrderId, Reason)`",
         "PaymentConsumer", "`payment-failed:{id}`"],
    ], widths=[1.2, 2.5, 1.35, 1.5])

    doc.add_heading("Message ids are derived from the business fact", level=2)
    rich(doc, [
        ("Every publish passes an explicit ", ""), ("messageId", "c"),
        (" built from what happened and which order it happened to - ", ""),
        ("stock-reserved:42", "c"),
        (", not a fresh Guid. This matters because deduplication is keyed on it. If the id were "
         "random, a republish after a crash would look like a brand-new event and the work would be "
         "done twice. A derived id makes the republish recognisable as the same fact.", ""),
    ])

    rich(doc, [
        ("Each event also carries what the next handler needs, even when that duplicates the "
         "database. ", ""), ("StockReserved", "c"), (" repeats ", ""), ("Total", "c"), (" and ", ""),
        ("SimulatePaymentFailure", "c"),
        (" so PaymentConsumer never has to read the orders table. The handler stays independent of "
         "another service's schema, and the message stays replayable.", ""),
    ])

    # ---------------- 4 ----------------
    doc.add_heading("4.  Topology: exchanges, queues and bindings", level=1)
    table(doc, ["Exchange", "Type", "Durable", "Purpose"], [
        ["`order-events`", "topic", "yes",
         "Every business event. Topic, so a consumer can bind to a pattern such as payment.* "
         "instead of listing keys."],
        ["`order-events.dlx`", "direct", "yes",
         "Where rejected messages land. Direct, because dead-lettered messages are routed by an exact "
         "per-queue key and nothing may depend on the original routing key surviving the trip."],
    ], widths=[1.5, 0.8, 0.8, 3.45])

    para(doc, "Each consumer declares three queues and one binding set:", space_after=4)
    table(doc, ["Queue", "Binding keys on order-events", "Arguments"], [
        ["`inventory-q`", "`order.placed`, `payment.failed`",
         "`x-dead-letter-exchange = order-events.dlx`, `x-dead-letter-routing-key = retry.inventory-q`"],
        ["`payment-q`", "`stock.reserved`", "as above, key `retry.payment-q`"],
        ["`billing-q`", "`payment.completed`", "as above, key `retry.billing-q`"],
        ["`packing-q`", "`payment.completed`", "as above, key `retry.packing-q`"],
        ["`order-status-q`", "`stock.*`, `payment.*`", "as above, key `retry.order-status-q`"],
        ["`<queue>.retry`", "bound to order-events.dlx with `retry.<queue>`",
         "`x-message-ttl = 5000`, dead-letters to the default exchange with the main queue as the key. "
         "No consumer."],
        ["`<queue>.parked`", "none - published to directly",
         "No TTL, no dead-letter target. Poison messages stay here."],
    ], widths=[1.3, 2.2, 3.05])

    rich(doc, [
        ("All fifteen queues, both exchanges and every binding are declared by the consumer itself "
         "in ", ""), ("DeclareTopologyAsync", "c"),
        (", on every start and after every reconnect. AMQP declarations are idempotent, so services "
         "can start in any order and the broker needs no manual setup - delete a queue in the "
         "management UI and it reappears on the next restart.", ""),
    ])

    rich(doc, [
        ("One binding deserves a second look: ", ""), ("order-status-q", "c"), (" binds ", ""),
        ("stock.*", "c"), (" and ", ""), ("payment.*", "c"),
        (", so it sees all four outcome events and is the single place where "
         "OrderHeader.Status is written. Every other consumer writes its own column and nothing else. "
         "That is deliberate: concurrent handlers that each update the same column would overwrite "
         "one another depending on delivery order.", ""),
    ])

    doc.add_page_break()

    # ---------------- 5 ----------------
    doc.add_heading("5.  The happy path, step by step", level=1)
    para(doc,
         "Figure 3 traces a single order that succeeds: eleven steps, of which only the first four "
         "happen while the caller is still waiting.")
    figure(doc, figs["happy"],
           "Figure 3 - Happy path: one order from HTTP request to Paid. The response is step 4; everything "
           "below it happens after the client has already been answered. Every delivery shown is manually "
           "acknowledged - the handler returns true, then BasicAck runs.")

    table(doc, ["#", "Where", "What happens"], [
        ["1-2", "OrderService.PlaceAsync",
         "Validates the customer, merges duplicate lines, loads prices from the database (never from "
         "the client), then saves OrderHeader (Pending) and its OrderDetails in one EF transaction."],
        ["3", "EventPublisher",
         "Publishes order.placed with id order-placed:{OrderId}, persistent and mandatory, on a channel "
         "with confirm tracking - so the call does not return until the broker has accepted the message."],
        ["4", "OrderController",
         "Returns 202 Accepted, not 201 Created: the order exists, but stock and payment have not been "
         "decided yet. The client polls GET /api/order/{id} to watch it progress."],
        ["5-6", "InventoryConsumer",
         "Claims the order by moving StockStatus from NULL to Reserved - a conditional update, so only "
         "one delivery can win. Then decrements each product with WHERE Stock >= qty, which makes two "
         "orders racing for the last unit impossible to both satisfy."],
        ["7", "InventoryConsumer",
         "Commits first, publishes stock.reserved second. Publishing inside the transaction would let "
         "payment start against a reservation that later rolled back."],
        ["8-9", "payment-q, order-status-q",
         "The same message is delivered to both. Payment begins work; OrderStatusConsumer moves the "
         "order to StockReserved."],
        ["10-11", "PaymentConsumer, then three queues",
         "Payment publishes payment.completed, which fans out to billing-q, packing-q and "
         "order-status-q. The order ends up Paid, with an invoice number and a packed timestamp."],
    ], widths=[0.45, 1.55, 4.55])

    rich(doc, [
        ("Reading the logs, a successful order is six publishes and eight deliveries. "
         "Every ", ""), ("-->", "c"), (" line is a publish; every handler logs what it decided.", ""),
    ])

    # ---------------- 6 ----------------
    doc.add_heading("6.  Failure paths", level=1)

    doc.add_heading("6.1  Payment declined - compensation", level=2)
    para(doc,
         "The gateway declines, and the stock that was already taken has to go back. Nothing is rolled "
         "back; a second event drives a second write.")
    figure(doc, figs["comp"],
           "Figure 4 - Payment failure. There is no rollback across services: the stock write already "
           "committed, so it is undone by a second, forward action triggered by payment.failed - "
           "a compensating transaction.")
    rich(doc, [
        ("InventoryConsumer binds ", ""), ("payment.failed", "c"),
        (" for exactly this reason. ", ""), ("ReleaseAsync", "c"),
        (" moves StockStatus from Reserved to Released - again a conditional update, so a duplicate "
         "payment.failed cannot credit the stock twice - then adds each line's quantity back. "
         "OrderStatusConsumer independently sets Status to PaymentFailed with the decline reason.", ""),
    ])

    doc.add_heading("6.2  Not enough stock", level=2)
    rich(doc, [
        ("If any line fails its ", ""), ("WHERE Stock >= qty", "c"),
        (" guard, the transaction rolls back - which also undoes the claim and every line already "
         "taken - StockStatus is set to Unavailable, and ", ""), ("stock.unavailable", "c"),
        (" is published. OrderStatusConsumer cancels the order and records the reason. Payment is "
         "never involved, because nothing is bound to stock.unavailable on payment-q.", ""),
    ])

    doc.add_heading("6.3  The broker is down when the order is saved", level=2)
    rich(doc, [
        ("The order is already committed when the publish is attempted, so a broker outage leaves the "
         "two halves of the write out of step. ", ""), ("PlaceAsync", "c"),
        (" catches it, logs it, and marks the order ", ""), ("NotPublished", "c"),
        (" with the reason \"Message broker unavailable\". The order is not lost and - importantly - "
         "it is findable: one query returns every order that needs its event re-sent. This is the "
         "dual-write problem, made visible rather than solved; see section 12.", ""),
    ])

    doc.add_heading("6.4  The broker is down when a consumer starts", level=2)
    rich(doc, [
        ("Each consumer's ", ""), ("ExecuteAsync", "c"),
        (" sits in a loop: connect, declare, consume, and on any exception log one line and retry in "
         "three seconds. Five consumers retrying would bury the message flow in stack traces, so the "
         "warning is a single line and the full exception goes to Debug. Once the broker returns, "
         "topology recovery replays the declarations and consuming resumes with no restart.", ""),
    ])

    doc.add_heading("6.5  A routing key nothing is bound to", level=2)
    rich(doc, [
        ("Publishing with ", ""), ("mandatory: true", "c"),
        (" asks the broker to hand the message back if it routes to zero queues. "
         "EventPublisher subscribes to ", ""), ("BasicReturnAsync", "c"),
        (" and logs ", ""), ("UNROUTABLE <key>", "c"),
        (". Without it a typo in a routing key is silent: the publish succeeds, the message is "
         "dropped, and the only evidence is a message that never arrives.", ""),
    ])

    doc.add_page_break()

    # ---------------- 7 ----------------
    doc.add_heading("7.  Delivery guarantees: what each setting buys", level=1)
    para(doc,
         "These settings are easy to turn on and easy to misread. Each row below states what is lost "
         "without it - which is the only way to tell a guarantee from a comforting default.")
    table(doc, ["Setting", "Where", "What it buys", "Without it"], [
        ["Durable exchange and queue", "`ExchangeDeclareAsync`, `QueueDeclareAsync`",
         "The topology itself survives a broker restart.",
         "The queue is gone after a restart, and so is every message in it - however persistent "
         "those messages were."],
        ["`Persistent = true`", "`BasicProperties` (DeliveryMode 2)",
         "The message is written to disk before the broker accepts it.",
         "The message lives only in memory. Durable queue plus persistent message, or neither counts."],
        ["Publisher confirms", "`CreateChannelOptions(publisherConfirmationsEnabled, ...Tracking...)`",
         "BasicPublishAsync does not return until the broker acknowledges; a rejected publish throws.",
         "The call returns when the bytes reach the socket. \"Sent\" is mistaken for \"accepted\"."],
        ["`mandatory: true`", "`BasicPublishAsync`",
         "An unroutable message comes back on BasicReturnAsync and is logged.",
         "A message with no matching binding is silently discarded."],
        ["`autoAck: false`", "`BasicConsumeAsync`",
         "The broker keeps the message until the handler succeeds and BasicAck runs.",
         "The message is acknowledged on delivery. A handler that crashes mid-work loses it."],
        ["`BasicQos(prefetch 1)`", "`BasicQosAsync`",
         "At most one unacknowledged message per consumer, so work spreads across consumers instead "
         "of queueing behind a slow one.",
         "The broker pushes everything it has at the first consumer to connect."],
        ["`requeue: false`", "`BasicNackAsync`",
         "A rejected message goes to the dead-letter exchange and the delayed retry lane.",
         "It returns to the head of the same queue and is redelivered immediately - a hot loop "
         "against a dependency that is still down."],
    ], widths=[1.3, 1.55, 2.0, 1.7])

    rich(doc, [
        ("Taken together these give ", ""), ("at-least-once", "bi"),
        (" delivery. They do not give exactly-once, and no combination of broker settings can: a "
         "consumer can finish its work, send the ack, and lose the connection before the broker "
         "records it. The broker then correctly redelivers. Closing that gap is the handler's job - "
         "section 9.", ""),
    ])

    # ---------------- 8 ----------------
    doc.add_heading("8.  Retry, dead-lettering and parking", level=1)
    para(doc,
         "RabbitMQ has no \"retry in five seconds\" feature. The delay is built out of a queue with a "
         "TTL and no consumer: a message that lands there can only do one thing, which is expire, and "
         "on expiry the broker dead-letters it back to where it came from. The queue is the timer.")
    figure(doc, figs["retry"],
           "Figure 5 - The three-queue pattern, shown for inventory-q; every consumer gets the same "
           "arrangement. requeue: false is what sends the message to the dead-letter exchange - "
           "requeue: true would put it straight back at the head of the same queue and redeliver it "
           "immediately.")

    doc.add_heading("Why the retry queue returns to the queue, not the exchange", level=2)
    rich(doc, [
        ("The retry queue dead-letters to the ", ""), ("default exchange", "bi"),
        (" with the main queue's name as the routing key, which delivers straight back to that one "
         "queue. Republishing to order-events instead would be a bug: ", ""),
        ("payment.completed", "c"),
        (" is bound to three queues, so one consumer's retry would become a duplicate delivery for "
         "the other two. A retry must be private to the consumer that failed.", ""),
    ])

    doc.add_heading("Counting attempts with x-death", level=2)
    rich(doc, [
        ("The broker maintains an ", ""), ("x-death", "c"),
        (" header listing every queue the message has been dead-lettered from, each with a count. "
         "The handler takes the highest count and adds one. Because the broker owns the header, the "
         "count survives consumer restarts and is shared by every competing consumer on the queue - "
         "unlike an in-process dictionary, which forgets on restart and is invisible to the other "
         "replicas.", ""),
    ])
    rich(doc, [
        ("With ", ""), ("MaxAttempts = 3", "c"),
        (" the sequence is: deliver (attempt 1), fail, wait 5 s, attempt 2, fail, wait 5 s, "
         "attempt 3, fail - and on the fourth delivery the attempt count exceeds the maximum, so the "
         "message is published to ", ""), ("<queue>.parked", "c"),
        (" with ", ""), ("x-original-routing-key", "c"), (", ", ""), ("x-parked-reason", "c"),
        (" and ", ""), ("x-parked-at", "c"),
        (" headers, and the original delivery is acknowledged. Three handler runs, then a human.", ""),
    ])

    doc.add_heading("The trap: dead-lettering rewrites the routing key", level=2)
    rich(doc, [
        ("A message coming back from the retry lane does not arrive with the key it was published "
         "under. It arrives as ", ""), ("retry.inventory-q", "c"), (", because that is how the retry "
         "queue addressed it. Any consumer that switches on the routing key - OrderStatusConsumer "
         "does exactly that - would fall through to its default branch on every retry and silently "
         "do nothing.", ""),
    ])
    rich(doc, [
        ("", ""), ("OriginalRoutingKey", "c"),
        (" recovers it: each x-death entry records the queue the message died in together with the "
         "routing keys it held at the time, so the entry for this queue still carries ", ""),
        ("order.placed", "c"),
        (" long after the retry loop has renamed it. Handlers are handed the original key and never "
         "see the retry one. Worth knowing when writing a new consumer: trust the key the base class "
         "passes you, not ", ""), ("args.RoutingKey", "c"), (".", ""),
    ])

    doc.add_heading("Returning false versus throwing", level=2)
    rich(doc, [
        ("", ""), ("HandleAsync", "c"), (" returning ", ""), ("true", "c"),
        (" acknowledges. Returning ", ""), ("false", "c"),
        (" rejects for a delayed retry and logs a warning; throwing does the same and logs the "
         "exception with its stack trace. Use ", ""), ("false", "c"),
        (" for an expected, transient refusal and let real bugs throw.", ""),
    ])

    doc.add_page_break()

    # ---------------- 9 ----------------
    doc.add_heading("9.  Idempotency: surviving duplicate delivery", level=1)
    para(doc,
         "Duplicate delivery is normal operation here, not a fault. It happens on every retry whose "
         "earlier attempt partly succeeded, on every reconnect that loses an in-flight ack, and every "
         "time a publisher re-sends after a crash. The handler has to be safe to run twice. There are "
         "two layers of defence, and only the second one is dependable.")

    doc.add_heading("Layer 1 - the deduplication check", level=2)
    rich(doc, [
        ("Before any handler runs, the base class asks ", ""), ("ProcessedMessages", "c"),
        (" whether it has seen ", ""), ("{QueueName}:{MessageId}", "c"),
        (" before, and acknowledges without re-doing the work if so. Two details are load-bearing:", ""),
    ])
    bullets(doc, [
        [("The key includes the queue name. ", "b"),
         ("payment.completed is delivered to billing-q, packing-q and order-status-q with the same "
          "message id. A single shared set would let whichever handler ran first mark the id as done "
          "and silently starve the other two.", "")],
        [("Ids are recorded after success, never before. ", "b"),
         ("A message that failed and is circling the retry lane must not be recorded, or its retry "
          "would be skipped as a duplicate and the work would never happen.", "")],
    ])
    rich(doc, [
        ("This layer is a ", ""), ("ConcurrentDictionary", "c"),
        (", which means it is lost on restart and not shared between processes. It is a fast path, "
         "not a guarantee.", ""),
    ])

    doc.add_heading("Layer 2 - conditional database writes", level=2)
    para(doc,
         "The real protection is that every write is guarded by the state it expects, so a second "
         "delivery updates zero rows. These guards survive restarts, work across replicas, and are "
         "enforced by the database rather than by the consumer's memory.")
    table(doc, ["Handler", "Guard", "Effect of a duplicate"], [
        ["InventoryConsumer (reserve)", "`WHERE StockStatus IS NULL` claims the order",
         "Claim matches no rows; the earlier decision is re-published instead, in case that publish "
         "was lost, and no stock moves."],
        ["InventoryConsumer (per line)", "`WHERE Stock >= qty`",
         "Also the concurrency guard: two orders racing for the last unit cannot both succeed."],
        ["InventoryConsumer (release)", "`WHERE StockStatus = 'Reserved'`",
         "Stock can only be credited back once."],
        ["BillingConsumer", "`WHERE InvoiceNumber IS NULL`", "No second invoice number."],
        ["PackingConsumer", "`WHERE PackedAtUtc IS NULL`", "The packed timestamp is never moved."],
        ["OrderStatusConsumer", "`WHERE Status IN (expected states)`",
         "A late or duplicate event cannot move a finished order backwards."],
    ], widths=[1.6, 2.1, 2.85])

    figure(doc, figs["states"],
           "Figure 6 - OrderHeader.Status, written only by OrderStatusConsumer. Paid, Cancelled, "
           "PaymentFailed and NotPublished are terminal. Each transition is applied only from the states "
           "shown, so a duplicate or out-of-order delivery updates zero rows rather than moving a "
           "finished order backwards.")

    table(doc, ["`OrderHeader.StockStatus`", "Meaning"], [
        ["`NULL`", "Not yet decided. The value InventoryConsumer claims against."],
        ["`Reserved`", "Stock was taken and committed."],
        ["`Unavailable`", "A line could not be satisfied; nothing was taken."],
        ["`Released`", "Payment failed and the stock was credited back."],
    ], widths=[1.8, 4.75])

    # ---------------- 10 ----------------
    doc.add_heading("10.  Configuration reference", level=1)
    rich(doc, [
        ("Bound from the ", ""), ("RabbitMq", "c"), (" section of ", ""),
        ("appsettings.json", "c"), (" into ", ""), ("RabbitMqOptions", "c"),
        (". Three of the delivery-guarantee flags are not in the file at all and run on their "
         "code defaults - add them explicitly before relying on them in a deployed environment.", ""),
    ])
    table(doc, ["Key", "Value in use", "Notes"], [
        ["`Host` / `Port`", "`localhost` / `5672`", "AMQP endpoint."],
        ["`User` / `Password`", "`lab` / `lab`",
         "Lab credentials in plain text. Move to a secret store for anything shared."],
        ["`Exchange`", "`order-events`", "The topic exchange for all business events."],
        ["`DeadLetterExchange`", "`order-events.dlx`", "Direct exchange feeding the retry lanes."],
        ["`ServiceName`", "`WebAPIPreparation`",
         "Shown in the management UI's Connections tab, so connections are identifiable."],
        ["`Prefetch`", "`1`",
         "Unacknowledged messages allowed per consumer. Raise for throughput, keep at 1 while "
         "watching the flow."],
        ["`RetryDelayMs`", "`5000`", "TTL on every `<queue>.retry`."],
        ["`MaxAttempts`", "`3`",
         "Handler runs before a message is parked, counted from x-death."],
        ["`PersistentMessages`", "`true` (code default, absent from the file)",
         "DeliveryMode 2 on every publish."],
        ["`PublisherConfirms`", "`true` (code default, absent from the file)",
         "Confirm mode and tracking on the publishing channel."],
        ["`MandatoryPublish`", "`true` (code default, absent from the file)",
         "Unroutable messages are returned rather than dropped."],
    ], widths=[1.5, 1.95, 3.1])

    doc.add_page_break()

    # ---------------- 11 ----------------
    doc.add_heading("11.  Running and exercising the system", level=1)
    doc.add_heading("Start the broker", level=2)
    code(doc,
         "docker run -d --name rabbit -p 5672:5672 -p 15672:15672 \\\n"
         "  -e RABBITMQ_DEFAULT_USER=lab -e RABBITMQ_DEFAULT_PASS=lab \\\n"
         "  rabbitmq:3-management")
    rich(doc, [
        ("Management UI: ", ""), ("http://localhost:15672", "c"), (" (lab / lab). "
         "Then ", ""), ("dotnet run", "c"),
        (" - the five consumers declare everything they need on startup, so there is no manual "
         "broker setup. The log lines to look for are five of ", ""),
        ("Consuming <queue> <- [keys]", "c"), (".", ""),
    ])

    doc.add_heading("Endpoints", level=2)
    table(doc, ["Endpoint", "Policy", "What it does"], [
        ["`GET /api/order`", "`OrdersView`", "All orders with status and line count."],
        ["`GET /api/order/{id}`", "`OrdersView`",
         "One order with status, reason, stock status, invoice number and packed timestamp - the view "
         "to poll while the flow runs."],
        ["`GET /api/order/products`", "`OrdersCreate`", "Products with price and current stock."],
        ["`POST /api/order`", "`OrdersCreate`",
         "Places one order. Returns 202 Accepted. Set SimulatePaymentFailure to drive the "
         "compensation path."],
        ["`POST /api/order/simulate`", "`OrdersCreate`",
         "Places ten orders in one call, including the failure cases below."],
    ], widths=[1.9, 1.1, 3.55])

    doc.add_heading("Scenarios worth running", level=2)
    table(doc, ["Scenario", "How", "Expected outcome"], [
        ["Happy path", "POST one order within stock",
         "Pending -> StockReserved -> Paid, with an invoice number and a packed timestamp."],
        ["Payment declined",
         "POST with `SimulatePaymentFailure: true`, or run simulate and watch orders 4 and 9",
         "PaymentFailed, StockStatus Released, and Products.Stock back where it started."],
        ["Not enough stock",
         "Order more than exists - simulate order 7 asks for 150 Turmeric",
         "Cancelled with a reason; payment never runs; no stock is taken."],
        ["Broker down at publish", "Stop the container, then POST an order",
         "The order saves as NotPublished with reason \"Message broker unavailable\"; the publisher "
         "logs the rejection."],
        ["Broker down at startup", "Start the API with no broker",
         "One warning line per consumer every three seconds, then clean recovery when the broker "
         "comes back."],
        ["Unroutable key", "Publish `order.nonsense` from the management UI",
         "An `UNROUTABLE order.nonsense` error in the log, because nothing is bound to that key."],
        ["Retry and parking",
         "Make a handler throw or return false (`return false;` at the top of a HandleAsync)",
         "Three attempts five seconds apart, then a POISON log line and one message sitting in "
         "`<queue>.parked`."],
        ["Duplicate delivery",
         "Re-publish `payment.completed` with the same message id from the management UI",
         "A DUPLICATE log line and an immediate ack; no second invoice, no second packed timestamp."],
    ], widths=[1.2, 2.25, 3.1])

    doc.add_heading("What to watch in the management UI", level=2)
    bullets(doc, [
        "Exchanges -> order-events -> Bindings: the whole routing table on one screen, which is the "
        "fastest way to confirm a new consumer's binding keys are what you intended.",
        "Queues: Ready and Unacked columns. With prefetch 1, Unacked should sit at 0 or 1 per "
        "consumer. A growing Ready count means a handler is slower than the publish rate.",
        "A non-zero depth on any <queue>.retry means something is failing right now; a non-zero "
        "depth on any <queue>.parked means something failed three times and is waiting for a person.",
        "Connections: one connection named WebAPIPreparation, with a channel per consumer plus one "
        "short-lived channel per publish.",
    ])

    doc.add_page_break()

    # ---------------- 12 ----------------
    doc.add_heading("12.  Known gaps and next steps", level=1)
    para(doc,
         "Listed in rough order of how much they would matter in a deployed system. Each is a "
         "deliberate stopping point, not an oversight.")
    table(doc, ["Gap", "Why it matters", "The usual fix"], [
        ["Dual write in `PlaceAsync`",
         "The order commits and the publish is a separate operation. A crash between the two leaves "
         "an order nobody was told about - caught and marked NotPublished, but the event is still not "
         "sent.",
         "Transactional outbox: write the event to an Outbox table in the same transaction as the "
         "order, and have a background dispatcher publish from it and mark rows sent."],
        ["NotPublished orders are never re-sent",
         "The marker makes them findable, and nothing yet looks.",
         "A background sweeper that re-publishes order.placed for NotPublished orders - the message "
         "id is already derived, so a duplicate is harmless."],
        ["Deduplication is in memory",
         "`ProcessedMessages` is lost on restart and not shared across replicas. The database guards "
         "are what actually hold; the cache only avoids repeat work.",
         "Persist the message id in the same transaction as the business write, so dedup and work "
         "commit or fail together."],
        ["No replay path out of `.parked`",
         "A parked message can be inspected but only moved by hand through the management UI.",
         "An admin endpoint that republishes a parked message using the x-original-routing-key header "
         "it was stored with."],
        ["Fixed 5-second retry delay",
         "Every attempt waits the same time, so a dependency that is down for a minute burns all "
         "three attempts in fifteen seconds.",
         "A retry queue per tier (5 s / 30 s / 5 min) and route by attempt count, since a queue's TTL "
         "cannot vary per message."],
        ["A channel per publish",
         "Correct and simple, but channel creation is a broker round trip. Fine at lab rates, "
         "measurable under load.",
         "A pooled or long-lived confirm channel per publisher, with the BasicReturnAsync handler "
         "attached once rather than per publish."],
        ["All five consumers share one process",
         "They cannot be scaled or deployed independently, and one bad handler can take the API down "
         "with it.",
         "Move each to its own host. The queues, bindings and ServiceName option are already "
         "per-consumer, so this is a hosting change."],
        ["Default exchange names differ from configuration",
         "`RabbitMqOptions` defaults to orders.events / orders.dlx while appsettings.json uses "
         "order-events / order-events.dlx. Configuration wins, but a missing section would silently "
         "build a second, parallel topology.",
         "Align the defaults with the configured names, or drop the defaults and fail fast when the "
         "section is absent."],
        ["No tracing across hops",
         "Each handler logs on its own. Following one order through six publishes means grepping by "
         "order id.",
         "Propagate a correlation id in the message headers and enrich the log scope with it."],
    ], widths=[1.35, 2.3, 2.9])

    # ---------------- 13 ----------------
    doc.add_heading("13.  Appendix: file map", level=1)
    table(doc, ["File", "Contents"], [
        ["`Messaging/RabbitMqOptions.cs`", "Every tunable, each documented with what is lost without it."],
        ["`Messaging/RabbitMqConnection.cs`", "The shared connection and its recovery settings."],
        ["`Messaging/EventPublisher.cs`", "Publish with confirms, persistence and mandatory routing."],
        ["`Messaging/EventConsumerBase.cs`",
         "Topology declaration, consume loop, dedup check, attempt counting, routing-key recovery, "
         "ack / reject / park. The file to read first."],
        ["`Messaging/OrderEvents.cs`", "Routing key constants and the five event records - the contract."],
        ["`Messaging/ProcessedMessages.cs`", "The in-memory deduplication set."],
        ["`Messaging/Consumers/InventoryConsumer.cs`", "Reserve, repeat-decision and release (compensation)."],
        ["`Messaging/Consumers/PaymentConsumer.cs`", "Simulated gateway; publishes the outcome."],
        ["`Messaging/Consumers/BillingConsumer.cs`", "Invoice number, written once."],
        ["`Messaging/Consumers/PackingConsumer.cs`", "Packed timestamp, written once."],
        ["`Messaging/Consumers/OrderStatusConsumer.cs`", "The only writer of OrderHeader.Status."],
        ["`Services/OrderService.cs`", "The publish site, and the NotPublished fallback."],
        ["`Models/OrderStatuses.cs`", "Status and stock-status constants."],
        ["`Program.cs`", "Options binding, singletons, and the five AddHostedService registrations."],
        ["`docs/generate_messaging_design_doc.py`",
         "Generates this document and its diagrams. Update it rather than editing the .docx."],
    ], widths=[2.3, 4.25])

    out = os.path.join(HERE, "RabbitMQ-Messaging-Design.docx")
    doc.save(out)
    return out


if __name__ == "__main__":
    figs = {
        "arch":   fig_architecture(),
        "bus":    fig_event_bus(),
        "happy":  fig_happy_path(),
        "comp":   fig_compensation(),
        "retry":  fig_retry(),
        "states": fig_states(),
    }
    print("diagrams:", *("  " + os.path.basename(p) for p in figs.values()), sep="\n")
    print("document:", build(figs))
