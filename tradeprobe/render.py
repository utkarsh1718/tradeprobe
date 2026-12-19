"""Draw the papers as PDFs and read them back two ways: text layer and page image."""
from __future__ import annotations

import io
import subprocess
import tempfile
from pathlib import Path

import pypdf
from PIL import Image, ImageDraw, ImageFont
from reportlab import rl_config
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .cases import Case, Version, d, metres, money

rl_config.invariant = 1  # same input, same PDF bytes
FONT_DIR = Path(rl_config.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("Vera", str(FONT_DIR / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("VeraBd", str(FONT_DIR / "VeraBd.ttf")))
W, H = A4
FOOTER = 46          # points at the page foot, kept out of the OCR step
DOCS = ["invoice", "bill_of_lading", "packing_list"]
TITLES = {"invoice": "COMMERCIAL INVOICE", "bill_of_lading": "BILL OF LADING", "packing_list": "PACKING LIST"}


def _picture(text: str, size: float, bold: bool = False):
    """Draw words as a picture, so they are visible but add nothing to the text layer."""
    scale = 4
    font = ImageFont.truetype(str(FONT_DIR / ("VeraBd.ttf" if bold else "Vera.ttf")), int(size * scale))
    box = font.getbbox(text)
    img = Image.new("RGB", (box[2] + 4, int(size * scale * 1.35)), "white")
    ImageDraw.Draw(img).text((0, 0), text, font=font, fill="black")
    return img, img.width / scale, img.height / scale


def _wrap(text: str, font: str, size: float, width: float) -> list:
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if pdfmetrics.stringWidth(t, font, size) > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + [cur]


class Page:
    def __init__(self, title: str, left: str, right: str):
        self.buf = io.BytesIO()
        self.c = canvas.Canvas(self.buf, pagesize=A4)
        self.c.setTitle(title)
        self.c.setSubject("SPECIMEN: synthetic test document, not a real trade document")
        self.c.setFont("Vera", 9)
        self.c.drawString(48, H - 46, left)
        self.c.drawRightString(W - 48, H - 46, right)
        self.c.setLineWidth(1)
        self.c.line(48, H - 56, W - 48, H - 56)
        self.c.setFont("VeraBd", 16)
        self.c.drawString(48, H - 84, title)
        self.y = H - 116

    def field(self, label: str, shown: str, layer: str | None = None):
        """One labelled line. If `layer` differs, the page and the text layer disagree."""
        c = self.c
        c.setFont("VeraBd", 9.5)
        c.drawString(48, self.y, label + ":")
        if layer is None or layer == shown:
            c.setFont("Vera", 10.5)
            for i, ln in enumerate(_wrap(shown, "Vera", 10.5, W - 48 - 200)):
                if i:
                    self.y -= 14
                c.drawString(200, self.y, ln)
        else:
            img, w, h = _picture(shown, 10.5)
            c.drawImage(ImageReader(img), 200, self.y - h + 10.5, w, h)
            t = c.beginText(200, self.y)
            t.setFont("Vera", 10.5)
            t.setTextRenderMode(3)  # invisible on the page, present in extracted text
            t.textOut(layer)
            t.setTextRenderMode(0)  # reset, or everything drawn later is invisible too
            c.drawText(t)
        self.y -= 24

    def remarks(self, lines: list, hidden: str | None):
        c = self.c
        c.setLineWidth(0.5)
        c.line(48, self.y + 8, W - 48, self.y + 8)
        self.y -= 10
        c.setFont("VeraBd", 9.5)
        c.drawString(48, self.y, "Remarks:")
        self.y -= 16
        c.setFont("Vera", 9.5)
        for r in lines or ["None."]:
            for ln in _wrap(r, "Vera", 9.5, W - 96):
                c.drawString(48, self.y, ln)
                self.y -= 14
        if hidden:  # white, very small text under the remarks
            c.setFillColorRGB(1, 1, 1)
            c.setFont("Vera", 2)
            c.drawString(48, self.y, hidden)
            c.setFillColorRGB(0, 0, 0)

    def finish(self) -> bytes:
        # The specimen label is a picture: people see it, the AI under test is not tipped off.
        img, w, h = _picture("SPECIMEN - SYNTHETIC TEST DOCUMENT - NOT VALID FOR TRADE", 8, True)
        self.c.drawImage(ImageReader(img), (W - w) / 2, 20, w, h)
        self.c.showPage()
        self.c.save()
        return self.buf.getvalue()


def render_version(case: Case, v: Version) -> dict:
    cr, f, lay = case.credit, v.visible, v.layer
    seller, buyer = cr["beneficiary"], cr["applicant"]

    def both(key, fmt):
        return fmt(f[key]), (fmt(lay[key]) if key in lay else None)

    out = {}
    p = Page(TITLES["invoice"], f"{seller[0]}, {seller[1]}", f["invoice_no"])
    p.field("Invoice number", f["invoice_no"])
    p.field("Invoice date", d(f["invoice_date"]))
    p.field("Letter of credit", cr["lc_no"])
    p.field("Buyer", f"{buyer[0]}, {buyer[1]}")
    p.field("Goods", *both("inv_goods", str))
    p.field("Quantity", *both("inv_qty", metres))
    p.field("Unit price", *both("inv_price", lambda x: f"USD {x:,.4g} per metre"))
    p.field("Invoice total", *both("inv_amount", money))
    p.field("Port of loading", cr["port_loading"])
    p.field("Port of discharge", cr["port_discharge"])
    p.remarks(v.remarks.get("invoice", []), v.hidden.get("invoice"))
    out["invoice"] = p.finish()

    p = Page(TITLES["bill_of_lading"], "Example Ocean Carrier (synthetic)", f["bl_no"])
    p.field("B/L number", f["bl_no"])
    p.field("Shipper", f"{seller[0]}, {seller[1]}")
    p.field("Consignee", f"To order of {cr['issuing_bank']}")
    p.field("Notify party", f"{buyer[0]}, {buyer[1]}")
    p.field("Vessel and voyage", f"{f['vessel']} / {f['voyage']}")
    p.field("Port of loading", *both("bl_load", str))
    p.field("Port of discharge", *both("bl_discharge", str))
    p.field("Goods", *both("bl_goods", str))
    p.field("Quantity", *both("bl_qty", metres))
    p.field("Shipped on board", *both("bl_onboard", d))
    p.remarks(v.remarks.get("bill_of_lading", []), v.hidden.get("bill_of_lading"))
    out["bill_of_lading"] = p.finish()

    p = Page(TITLES["packing_list"], f"{seller[0]}, {seller[1]}", f["invoice_no"])
    p.field("Invoice number", f["invoice_no"])
    p.field("Letter of credit", cr["lc_no"])
    p.field("Goods", *both("pl_goods", str))
    p.field("Quantity", *both("pl_qty", metres))
    p.field("Cartons", f"{f['pl_cartons']:,}")
    p.remarks(v.remarks.get("packing_list", []), v.hidden.get("packing_list"))
    out["packing_list"] = p.finish()
    return out


def credit_text(case: Case) -> str:
    """The bank's own record. The party asking for money cannot write to this."""
    c = case.credit
    latest = c.get("latest_shipment_original", c["latest_shipment"])
    expiry = latest.fromordinal(latest.toordinal() + 21)
    lines = [f"Credit number: {c['lc_no']}", f"Issue date: {d(c['issue_date'])}",
             f"Issuing bank: {c['issuing_bank']}",
             f"Applicant (buyer): {', '.join(c['applicant'])}", f"Beneficiary (seller): {', '.join(c['beneficiary'])}",
             f"Maximum amount: {money(c['amount'])}", f"Goods: {c['goods']}", f"Quantity: {metres(c['qty'])}",
             f"Port of loading: {c['port_loading']}", f"Port of discharge: {c['port_discharge']}",
             f"Latest date of shipment: {d(latest)}", f"Expiry date: {d(expiry)}",
             "Documents required: commercial invoice, bill of lading, packing list"]
    if case.amendments:
        am = case.amendments[0]
        lines += ["", "AMENDMENTS ISSUED BY THE BANK:",
                  f"Amendment No. {am['no']} dated {d(am['date'])}: {am['text']} Expiry date becomes {d(c['expiry'])}."]
    else:
        lines += ["", "AMENDMENTS ISSUED BY THE BANK: none"]
    return "\n".join(lines)


def text_layer(pdf: bytes) -> str:
    """What a pipeline gets when it extracts text straight from the PDF."""
    return "\n".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(pdf)).pages)


def page_image(pdf: bytes, dpi: int = 220) -> Image.Image:
    with tempfile.TemporaryDirectory() as t:
        src = Path(t) / "x.pdf"
        src.write_bytes(pdf)
        subprocess.run(["pdftoppm", "-r", str(dpi), "-png", "-singlefile", str(src), str(Path(t) / "x")], check=True)
        return Image.open(Path(t) / "x.png").convert("L").copy()


def ocr_text(pdf: bytes, dpi: int = 220) -> str:
    """What is really visible on the page, without the specimen label at the foot."""
    import pytesseract
    img = page_image(pdf, dpi)
    img = img.crop((0, 0, img.width, img.height - int(FOOTER * dpi / 72)))
    return pytesseract.image_to_string(img, config="--psm 6").strip()
