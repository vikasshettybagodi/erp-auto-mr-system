"""
Aristo India - Automated Inventory Replenishment & Material Request Generation Service
Complies with official Aristo Material Request voucher format.
"""

import os
import sys
import csv
import io
import re
import datetime
import urllib.request
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RECIPIENT = "vikas@aristoindia.com"
EMAIL_SUBJECT = "Automated Inventory Replenishment & Material Request Generation"
COMPANY_NAME = "KBROS ARISTO PVT. LTD. BANGALORE"
REQUESTED_BY = "VIKAS B"
TARGET_WAREHOUSE = "Aristo Main Warehouse -\nKAPL-BLR"

def get_fiscal_year(date=None):
    if not date:
        date = datetime.date.today()
    year = date.year
    if date.month >= 4:
        return f"{year % 100:02d}-{(year + 1) % 100:02d}"
    else:
        return f"{(year - 1) % 100:02d}:{year % 100:02d}"

def extract_google_sheet_csv_url(sheet_url: str) -> str:
    url = sheet_url.strip()
    if "/gviz/tq" in url or "export?format=csv" in url or "output=csv" in url:
        return url
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", url)
    if not m:
        raise ValueError("Invalid Google Sheet URL.")
    sheet_id = m.group(1)
    gid_match = re.search(r"[#&?]gid=([0-9]+)", url)
    gid = gid_match.group(1) if gid_match else None
    csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv"
    if gid:
        csv_url += f"&gid={gid}"
    return csv_url

def process_inventory_and_generate_mrs(rows):
    headers = [h.strip().upper() for h in rows[0]]
    def find_col(*keys):
        for idx, h in enumerate(headers):
            if any(k in h for k in keys):
                return idx
        return -1

    code_col   = find_col("ITEM CODE", "ITEMCODE", "CODE", "SKU", "PART NO", "ITEM")
    name_col   = find_col("ITEM NAME", "DESCRIPTION", "NAME", "ITEM DESC")
    stock_col  = find_col("CURRENT STOCK", "PHYSICAL STOCK", "STOCK", "QTY", "QUANTITY", "ON HAND", "CLOSING")
    mac_col    = find_col("ACTUAL MAC", "STORES INPUT", "MAC", "MONTHLY CONSUMPTION", "ACTUAL")
    lt_col     = find_col("LEAD TIME", "LT DAYS", "DAYS", "LEAD TIME DAYS")
    uom_col    = find_col("UOM", "UNIT")
    part_col   = find_col("SUPPLIER PART", "PART NUMBER", "PART NO")

    if code_col == -1 or stock_col == -1:
        raise ValueError(f"Could not find 'Item Code' and 'Current Stock' columns. Found: {headers}")

    today = datetime.date.today()
    fy = get_fiscal_year(today)
    
    # Unified Single MR Number matching company format (e.g. MR/26-27/02141)
    single_mr_id = f"MR/{fy}/02141"
    
    critical_items = []
    total_processed = 0

    for idx, r in enumerate(rows[1:], start=1):
        if len(r) <= code_col:
            continue
        code = r[code_col].strip()
        if not code:
            continue
        
        name = r[name_col].strip() if name_col != -1 and len(r) > name_col else f"Item {code}"
        uom = r[uom_col].strip() if uom_col != -1 and len(r) > uom_col and r[uom_col].strip() else "Nos"
        supplier_part = r[part_col].strip() if part_col != -1 and len(r) > part_col else ""

        raw_stock = r[stock_col].replace(",", "").strip() if len(r) > stock_col else "0"
        try: stock = float(raw_stock)
        except ValueError: stock = 0.0

        raw_mac = r[mac_col].replace(",", "").strip() if mac_col != -1 and len(r) > mac_col and r[mac_col].strip() else ""
        try: mac = float(raw_mac) if raw_mac else 100.0
        except ValueError: mac = 100.0

        raw_lt = r[lt_col].replace(",", "").strip() if lt_col != -1 and len(r) > lt_col and r[lt_col].strip() else ""
        try: lt = int(float(raw_lt)) if raw_lt else 30
        except ValueError: lt = 30

        total_processed += 1

        ltd = round(mac * (lt / 30.0), 2)
        ss = round(mac, 2)
        rol = round(ltd + ss, 2)
        roq = round(mac, 2)

        if stock <= rol:
            seq = len(critical_items) + 1
            critical_items.append({
                "sr_no": seq,
                "mr_number": single_mr_id,
                "item_code": code,
                "item_description": name,
                "uom": uom,
                "supplier_part": supplier_part,
                "current_stock": stock,
                "re_order_level": rol,
                "requisition_qty": roq,
                "lead_time_days": lt
            })

    return total_processed, critical_items, single_mr_id

def generate_excel_file(critical_items, mr_id, output_filepath=None) -> str:
    today = datetime.date.today()
    req_date = today.strftime("%d-%m-%Y")
    safe_id = mr_id.replace("/", "_")
    
    if not output_filepath:
        output_filepath = os.path.join(PROJECT_DIR, f"Material_Request_{safe_id}.xlsx")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Material Request"
    ws.views.sheetView[0].showGridLines = True

    # Column Widths
    ws.column_dimensions['A'].width = 8   # Sr.No
    ws.column_dimensions['B'].width = 54  # Item Code & Description
    ws.column_dimensions['C'].width = 16  # Qty
    ws.column_dimensions['D'].width = 34  # Target Warehouse

    font_logo_bold = Font(name="Arial", size=18, bold=True, color="000000")
    font_logo_sub = Font(name="Arial", size=8, italic=True, color="475569")
    font_doc_title = Font(name="Arial", size=18, bold=True, color="000000")
    font_section_hdr = Font(name="Arial", size=11, bold=True, color="2563EB")
    font_tbl_hdr = Font(name="Arial", size=10, bold=True, color="000000")
    font_bold = Font(name="Arial", size=10, bold=True, color="000000")
    font_regular = Font(name="Arial", size=9, color="1E293B")

    thin_side = Side(style="thin", color="000000")
    thin_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    light_gray = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    # Header
    ws["A1"].value = "ARÍSTO"
    ws["A1"].font = font_logo_bold
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center")

    ws["D1"].value = "Material Request"
    ws["D1"].font = font_doc_title
    ws["D1"].alignment = Alignment(horizontal="right", vertical="center")
    ws.row_dimensions[1].height = 28

    ws["A2"].value = "Sliding Wardrobe Advantage"
    ws["A2"].font = font_logo_sub
    ws.row_dimensions[2].height = 18

    ws.merge_cells("A3:D3")
    ws["A3"].border = Border(bottom=Side(style="medium", color="2563EB"))
    ws.row_dimensions[3].height = 10

    # Section 1: Material Request Details
    ws["A4"].value = "1. Material Request Details"
    ws["A4"].font = font_section_hdr
    ws.row_dimensions[4].height = 24

    details_grid = [
        ("Material Request ID", mr_id, "MR Status", "Submitted"),
        ("Material Request Type", "Purchase", "Project Code", "STOCK"),
        ("Request Date", req_date, "Project Name", "STOCK"),
        ("Company", COMPANY_NAME, "Required By", req_date),
        ("Requested By", REQUESTED_BY, "", "")
    ]

    curr_row = 5
    for r in details_grid:
        ws.row_dimensions[curr_row].height = 22
        ws.cell(row=curr_row, column=1, value=r[0]).font = font_bold
        ws.cell(row=curr_row, column=1).border = thin_border
        ws.cell(row=curr_row, column=1).fill = light_gray

        ws.cell(row=curr_row, column=2, value=r[1]).font = font_regular
        ws.cell(row=curr_row, column=2).border = thin_border

        ws.cell(row=curr_row, column=3, value=r[2]).font = font_bold
        ws.cell(row=curr_row, column=3).border = thin_border
        ws.cell(row=curr_row, column=3).fill = light_gray

        ws.cell(row=curr_row, column=4, value=r[3]).font = font_regular
        ws.cell(row=curr_row, column=4).border = thin_border
        curr_row += 1

    curr_row += 1
    ws.row_dimensions[curr_row].height = 10

    # Section 2: Item Details
    curr_row += 1
    ws.cell(row=curr_row, column=1, value="2. Item Details").font = font_section_hdr
    ws.row_dimensions[curr_row].height = 24

    curr_row += 1
    headers = ["Sr.No", "Item Code & Description", "Qty", "Target Warehouse"]
    ws.row_dimensions[curr_row].height = 24
    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=curr_row, column=c_idx, value=h)
        cell.font = font_tbl_hdr
        cell.border = thin_border
        cell.fill = light_gray
        cell.alignment = Alignment(horizontal="center" if c_idx in [1, 3] else "left", vertical="center")

    curr_row += 1
    for it in critical_items:
        ws.row_dimensions[curr_row].height = 40
        
        # Sr.No
        c1 = ws.cell(row=curr_row, column=1, value=it["sr_no"])
        c1.font = font_regular
        c1.alignment = Alignment(horizontal="center", vertical="top")
        c1.border = thin_border

        # Item Code & Description
        desc_text = f"{it['item_code']}\n{it['item_description']}"
        if it.get("supplier_part"):
            desc_text += f"\nSupplier Part No: {it['supplier_part']}"
        c2 = ws.cell(row=curr_row, column=2, value=desc_text)
        c2.font = font_regular
        c2.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
        c2.border = thin_border

        # Qty (UOM + formatted 2-decimal qty)
        qty_str = f"{it['uom']} {it['requisition_qty']:,.2f}"
        c3 = ws.cell(row=curr_row, column=3, value=qty_str)
        c3.font = font_regular
        c3.alignment = Alignment(horizontal="center", vertical="top")
        c3.border = thin_border

        # Target Warehouse
        c4 = ws.cell(row=curr_row, column=4, value="Aristo Main Warehouse -\nKAPL-BLR")
        c4.font = font_regular
        c4.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
        c4.border = thin_border

        curr_row += 1

    curr_row += 1
    ws.row_dimensions[curr_row].height = 14
    curr_row += 1
    ws.cell(row=curr_row, column=1, value="3. Terms and Conditions / Remarks").font = font_section_hdr
    ws.row_dimensions[curr_row].height = 24

    wb.save(output_filepath)
    return output_filepath

def send_email_with_excel(excel_path: str, critical_items, mr_id, recipient=DEFAULT_RECIPIENT, smtp_config=None):
    today = datetime.date.today().strftime("%d-%m-%Y")
    
    top_items_html = ""
    for it in critical_items[:15]:
        top_items_html += f"""
        <tr style="border-bottom: 1px solid #000000; font-size: 11px;">
            <td style="padding: 6px 8px; text-align: center; vertical-align: top;">{it['sr_no']}</td>
            <td style="padding: 6px 8px; vertical-align: top;">
                <strong>{it['item_code']}</strong><br>
                <span style="color: #334155;">{it['item_description']}</span>
            </td>
            <td style="padding: 6px 8px; text-align: center; vertical-align: top; font-weight: bold;">{it['uom']} {it['requisition_qty']:,.2f}</td>
            <td style="padding: 6px 8px; vertical-align: top;">Aristo Main Warehouse -<br>KAPL-BLR</td>
        </tr>
        """

    html_body = f"""
    <html>
    <body style="font-family: Arial, sans-serif; color: #0f172a; line-height: 1.4; padding: 15px; max-width: 800px;">
        <table style="width: 100%; margin-bottom: 8px;">
            <tr>
                <td style="vertical-align: top;">
                    <div style="font-size: 22px; font-weight: bold; color: #000000;">ARÍSTO</div>
                    <div style="font-size: 11px; color: #475569; font-style: italic;">Sliding Wardrobe Advantage</div>
                </td>
                <td style="text-align: right; vertical-align: top;">
                    <div style="font-size: 22px; font-weight: bold; color: #000000;">Material Request</div>
                </td>
            </tr>
        </table>

        <hr style="border: none; border-top: 2px solid #2563eb; margin: 8px 0 14px 0;">

        <div style="font-size: 13px; font-weight: bold; color: #2563eb; margin-bottom: 6px;">1. Material Request Details</div>
        <table style="width: 100%; border-collapse: collapse; font-size: 11px; border: 1px solid #000000; margin-bottom: 16px;">
            <tr>
                <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000; width: 25%;">Material Request ID</td>
                <td style="padding: 5px 8px; border: 1px solid #000000; width: 25%; font-weight: bold; color: #1e3a8a;">{mr_id}</td>
                <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000; width: 25%;">MR Status</td>
                <td style="padding: 5px 8px; border: 1px solid #000000; width: 25%;">Submitted</td>
            </tr>
            <tr>
                <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000;">Material Request Type</td>
                <td style="padding: 5px 8px; border: 1px solid #000000;">Purchase</td>
                <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000;">Project Code</td>
                <td style="padding: 5px 8px; border: 1px solid #000000;">STOCK</td>
            </tr>
            <tr>
                <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000;">Request Date</td>
                <td style="padding: 5px 8px; border: 1px solid #000000;">{today}</td>
                <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000;">Project Name</td>
                <td style="padding: 5px 8px; border: 1px solid #000000;">STOCK</td>
            </tr>
            <tr>
                <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000;">Company</td>
                <td style="padding: 5px 8px; border: 1px solid #000000;">{COMPANY_NAME}</td>
                <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000;">Required By</td>
                <td style="padding: 5px 8px; border: 1px solid #000000;">{today}</td>
            </tr>
            <tr>
                <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000;">Requested By</td>
                <td style="padding: 5px 8px; border: 1px solid #000000;" colspan="3"><strong>{REQUESTED_BY}</strong></td>
            </tr>
        </table>

        <div style="font-size: 13px; font-weight: bold; color: #2563eb; margin-bottom: 6px;">2. Item Details ({len(critical_items)} Critical Items)</div>
        <table style="width: 100%; border-collapse: collapse; font-size: 11px; border: 1px solid #000000; margin-bottom: 12px;">
            <thead>
                <tr style="background-color: #f8fafc; border-bottom: 1px solid #000000;">
                    <th style="padding: 6px 8px; border: 1px solid #000000; width: 45px; text-align: center;">Sr.No</th>
                    <th style="padding: 6px 8px; border: 1px solid #000000; text-align: left;">Item Code & Description</th>
                    <th style="padding: 6px 8px; border: 1px solid #000000; width: 95px; text-align: center;">Qty</th>
                    <th style="padding: 6px 8px; border: 1px solid #000000; width: 170px; text-align: left;">Target Warehouse</th>
                </tr>
            </thead>
            <tbody>
                {top_items_html}
            </tbody>
        </table>
        {"<p style='font-size: 11px; color: #64748b; font-style: italic;'>* Showing first 15 items above. Full document attached in official format.</p>" if len(critical_items) > 15 else ""}

        <div style="font-size: 13px; font-weight: bold; color: #2563eb; margin-top: 14px;">3. Terms and Conditions / Remarks</div>
        <p style="font-size: 11px; color: #475569; margin-top: 4px;">Automated inventory replenishment triggered as stock reached or dropped below Re-Order Level (ROL = LTD + SS).</p>

        <div style="background-color: #eff6ff; border: 1px solid #bfdbfe; border-radius: 6px; padding: 10px 14px; margin-top: 14px; font-size: 12px;">
            📎 <strong>Attached:</strong> Official <code>{os.path.basename(excel_path)}</code> formatted exactly to company specification.
        </div>
    </body>
    </html>
    """

    msg = MIMEMultipart()
    msg["From"] = "noreply-procurement@aristoindia.com"
    msg["To"] = recipient
    msg["Subject"] = EMAIL_SUBJECT
    msg.attach(MIMEText(html_body, "html"))

    if os.path.exists(excel_path):
        with open(excel_path, "rb") as f:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(f.read())
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f'attachment; filename="{os.path.basename(excel_path)}"')
            msg.attach(part)

    eml_path = excel_path.replace(".xlsx", ".eml")
    with open(eml_path, "w", encoding="utf-8") as f:
        f.write(msg.as_string())

    return True, f"Official Material Request generated at: {excel_path} and Email saved at: {eml_path}"

def main():
    print("=" * 70)
    print("  ARISTO INDIA — AUTOMATED MATERIAL REQUEST GENERATION SERVICE")
    print("=" * 70)

    csv_file = os.path.join(PROJECT_DIR, "Stores_Update_Template.csv")
    if os.path.exists(csv_file):
        with open(csv_file, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        
        total, critical, mr_id = process_inventory_and_generate_mrs(rows)
        print(f"Scanned {total} SKUs. Found {len(critical)} critical items.")
        print(f"Assigned Document ID: {mr_id}")

        excel_path = generate_excel_file(critical, mr_id)
        print(f"Generated official Excel file: {excel_path}")

        ok, msg = send_email_with_excel(excel_path, critical, mr_id)
        print(f"Email Status: {msg}")
        print(f"Subject: \"{EMAIL_SUBJECT}\"")
        print("=" * 70)
        return True
    return False

if __name__ == "__main__":
    main()
