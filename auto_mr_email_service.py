"""
Aristo India - Automated Material Requisition (MR) & Email Service
Scale: 1,000+ SKUs
Direct Integration: Google Sheets -> Auto MR Generation -> Excel Export -> Email Dispatch to vikas@aristoindia.com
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
    from openpyxl.utils import get_column_letter
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RECIPIENT = "vikas@aristoindia.com"

def extract_google_sheet_csv_url(sheet_url: str) -> str:
    """Converts standard Google Sheet browser URL to live CSV export URL."""
    url = sheet_url.strip()
    if "/gviz/tq" in url or "export?format=csv" in url or "output=csv" in url:
        return url
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", url)
    if not m:
        raise ValueError("Invalid Google Sheet URL. Could not locate spreadsheet ID.")
    sheet_id = m.group(1)
    
    gid_match = re.search(r"[#&?]gid=([0-9]+)", url)
    gid = gid_match.group(1) if gid_match else None
    
    csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv"
    if gid:
        csv_url += f"&gid={gid}"
    return csv_url

def fetch_sheet_rows(csv_url: str):
    """Fetches CSV content from public / Anyone-with-link Google Sheet."""
    req = urllib.request.Request(csv_url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        text = resp.read().decode("utf-8", errors="replace")
    
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if len(rows) < 2:
        raise ValueError("Google Sheet appears to have no data rows.")
    return rows

def process_inventory_and_generate_mrs(rows):
    """
    Evaluates all 1,000+ SKUs using the standard formulas:
    - LTD = Actual MAC * (Lead Time / 30)
    - SS = Actual MAC
    - ROL = LTD + SS = Actual MAC * (1 + Lead Time / 30)
    - ROQ = Actual MAC
    - Condition: Current Stock <= ROL -> Generate Auto MR
    """
    headers = [h.strip().upper() for h in rows[0]]
    def find_col(*keys):
        for idx, h in enumerate(headers):
            if any(k in h for k in keys):
                return idx
        return -1

    code_col   = find_col("ITEM CODE", "ITEMCODE", "CODE", "SKU", "PART NO", "ITEM")
    name_col   = find_col("ITEM NAME", "DESCRIPTION", "NAME", "ITEM DESC")
    stock_col  = find_col("CURRENT STOCK", "PHYSICAL STOCK", "STOCK", "QTY", "QUANTITY", "ON HAND", "CLOSING STOCK")
    mac_col    = find_col("ACTUAL MAC", "STORES INPUT", "MAC", "MONTHLY CONSUMPTION", "ACTUAL")
    lt_col     = find_col("LEAD TIME", "LT DAYS", "DAYS", "LEAD TIME DAYS")
    cat_col    = find_col("CATEGORY", "GROUP")
    uom_col    = find_col("UOM", "UNIT")

    if code_col == -1:
        raise ValueError(f"Could not find 'Item Code' column in Google Sheet. Found: {headers}")
    if stock_col == -1:
        raise ValueError(f"Could not find 'Current Stock' column in Google Sheet. Found: {headers}")

    today = datetime.date.today()
    date_compact = today.strftime("%Y%m%d")
    # ONE SINGLE MR NUMBER FOR ALL ITEMS IN THIS RUN
    single_mr_number = f"MR-{date_compact}-001"
    
    critical_items = []
    total_processed = 0

    for idx, r in enumerate(rows[1:], start=1):
        if len(r) <= code_col:
            continue
        code = r[code_col].strip()
        if not code:
            continue
        
        name = r[name_col].strip() if name_col != -1 and len(r) > name_col else f"Item {code}"
        category = r[cat_col].strip() if cat_col != -1 and len(r) > cat_col and r[cat_col].strip() else "Profile"
        uom = r[uom_col].strip() if uom_col != -1 and len(r) > uom_col and r[uom_col].strip() else "Nos"

        raw_stock = r[stock_col].replace(",", "").strip() if len(r) > stock_col else "0"
        try: stock = float(raw_stock)
        except ValueError: stock = 0.0

        # MAC: if missing or 0, fallback to 100 default so ROL can be evaluated
        raw_mac = r[mac_col].replace(",", "").strip() if mac_col != -1 and len(r) > mac_col and r[mac_col].strip() else ""
        try: mac = float(raw_mac) if raw_mac else 100.0
        except ValueError: mac = 100.0

        # Lead Time: default 30 days
        raw_lt = r[lt_col].replace(",", "").strip() if lt_col != -1 and len(r) > lt_col and r[lt_col].strip() else ""
        try: lt = int(float(raw_lt)) if raw_lt else 30
        except ValueError: lt = 30

        total_processed += 1

        # Formulas
        ltd = round(mac * (lt / 30.0), 2)
        ss = round(mac, 2)
        rol = round(ltd + ss, 2)
        roq = round(mac, 2)
        is_critical = stock <= rol

        if is_critical:
            seq = len(critical_items) + 1
            expected_date = today + datetime.timedelta(days=lt)
            deficit = max(0.0, rol - stock)

            critical_items.append({
                "mr_number": single_mr_number,
                "line_no": seq,
                "mr_date": today.isoformat(),
                "item_code": code,
                "item_description": name,
                "category": category,
                "uom": uom,
                "current_stock": stock,
                "lead_time_days": lt,
                "lead_time_demand": ltd,
                "safety_stock": ss,
                "re_order_level": rol,
                "deficit_qty": deficit,
                "requisition_qty": roq,
                "expected_delivery_date": expected_date.isoformat(),
                "department": "Stores / Material Planning",
                "status": "Pending Approval",
                "justification": f"Auto MR: Stock ({stock}) <= ROL ({rol}). Deficit: {deficit}. Monthly replenishment."
            })

    return total_processed, critical_items

def generate_excel_file(critical_items, output_filepath=None) -> str:
    """Generates a professional, styled Excel file (.xlsx) for the MR register."""
    if not output_filepath:
        today_str = datetime.date.today().strftime("%Y%m%d")
        output_filepath = os.path.join(PROJECT_DIR, f"Aristo_Auto_MR_Register_{today_str}.xlsx")

    if not OPENPYXL_AVAILABLE:
        # Fallback to CSV if openpyxl is not present
        csv_path = output_filepath.replace(".xlsx", ".csv")
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=critical_items[0].keys() if critical_items else ["Note"])
            writer.writeheader()
            if critical_items:
                writer.writerows(critical_items)
            else:
                writer.writerow({"Note": "No critical items requiring MR."})
        return csv_path

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Auto Material Requisitions"

    # Single MR Number for all items
    single_mr = critical_items[0]["mr_number"] if critical_items else "MR-CONSOLIDATED"

    # Title Banner
    ws.merge_cells("A1:O1")
    title_cell = ws["A1"]
    title_cell.value = f"ARISTO INDIA — CONSOLIDATED MATERIAL REQUISITION [{single_mr}] — {datetime.date.today().strftime('%d %B %Y')}"
    title_cell.font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    title_cell.fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 36

    # Subtitle
    ws.merge_cells("A2:O2")
    sub_cell = ws["A2"]
    sub_cell.value = f"Single Requisition Document: {single_mr} | Weekly Batch for vikas@aristoindia.com | Total Line Items: {len(critical_items)}"
    sub_cell.font = Font(name="Calibri", size=10, italic=True, color="1E3A8A")
    sub_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 20

    # Column Headers
    headers = [
        "MR Number", "Line No", "Requisition Date", "Item Code", "Item Description", "Category", "UOM",
        "Current Stock", "Lead Time (Days)", "LTD", "Safety Stock (SS)",
        "Re-Order Level (ROL)", "Deficit Qty", "Requisition Qty (ROQ)", "Status"
    ]

    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    border_thin = Border(
        left=Side(style="thin", color="CCCCCC"),
        right=Side(style="thin", color="CCCCCC"),
        top=Side(style="thin", color="CCCCCC"),
        bottom=Side(style="thin", color="CCCCCC")
    )

    ws.row_dimensions[3].height = 28
    for col_idx, header_text in enumerate(headers, start=1):
        c = ws.cell(row=3, column=col_idx, value=header_text)
        c.font = header_font
        c.fill = header_fill
        c.alignment = header_align
        c.border = border_thin

    # Data Rows
    row_font = Font(name="Calibri", size=10)
    critical_fill = PatternFill(start_color="FFF1F2", end_color="FFF1F2", fill_type="solid")
    bold_qty_font = Font(name="Calibri", size=10, bold=True, color="BE123C")

    for row_idx, item in enumerate(critical_items, start=4):
        ws.row_dimensions[row_idx].height = 22
        vals = [
            item["mr_number"],
            item.get("line_no", row_idx - 3),
            item["mr_date"],
            item["item_code"],
            item["item_description"],
            item["category"],
            item["uom"],
            item["current_stock"],
            item["lead_time_days"],
            item["lead_time_demand"],
            item["safety_stock"],
            item["re_order_level"],
            item["deficit_qty"],
            item["requisition_qty"],
            item["status"]
        ]

        for col_idx, v in enumerate(vals, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=v)
            cell.font = row_font
            cell.border = border_thin
            cell.fill = critical_fill
            if col_idx in [1, 2, 3, 5, 6, 14]:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif col_idx in [7, 8, 9, 10, 11, 12, 13]:
                cell.alignment = Alignment(horizontal="right", vertical="center")
                if col_idx == 13: # Requisition Qty
                    cell.font = bold_qty_font
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # Auto-adjust column widths
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            if cell.row in [1, 2]:
                continue
            val_str = str(cell.value or '')
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    wb.save(output_filepath)
    return output_filepath

def send_email_with_excel(excel_path: str, critical_items, recipient=DEFAULT_RECIPIENT, smtp_config=None):
    """
    Sends email with the generated Excel attachment to vikas@aristoindia.com.
    If SMTP credentials are not yet configured in environment variables,
    creates a ready-to-dispatch .eml message file that can be opened in Outlook / mail client.
    """
    single_mr = critical_items[0]["mr_number"] if critical_items else "MR-CONSOLIDATED"
    subject = f"[WEEKLY MR] Consolidated Material Requisition {single_mr} — Aristo Operations ({len(critical_items)} Critical SKUs)"
    
    # HTML Table of Top Critical Items
    top_items_html = ""
    for it in critical_items[:15]:
        top_items_html += f"""
        <tr style="border-bottom: 1px solid #e2e8f0;">
            <td style="padding: 6px 10px; font-family: monospace; font-weight: bold; color: #4338ca;">{it['mr_number']}</td>
            <td style="padding: 6px 10px; font-weight: 600;">{it['item_code']}</td>
            <td style="padding: 6px 10px;">{it['item_description']}</td>
            <td style="padding: 6px 10px; text-align: center;">{it['current_stock']} {it['uom']}</td>
            <td style="padding: 6px 10px; text-align: center; color: #b91c1c; font-weight: bold;">{it['re_order_level']}</td>
            <td style="padding: 6px 10px; text-align: center; background-color: #fef2f2; font-weight: bold; color: #991b1b;">{it['requisition_qty']} {it['uom']}</td>
            <td style="padding: 6px 10px; text-align: center;">{it['lead_time_days']}d</td>
        </tr>
        """

    html_body = f"""
    <html>
    <body style="font-family: Arial, sans-serif; color: #1e293b; line-height: 1.5; padding: 15px;">
        <div style="background-color: #1e3a8a; color: white; padding: 16px 20px; border-radius: 8px;">
            <h2 style="margin: 0; font-size: 18px;">Aristo India — Automated Material Requisition (MR) Alert</h2>
            <p style="margin: 4px 0 0 0; font-size: 13px; color: #cbd5e1;">Stores & Supply Chain Operations</p>
        </div>
        
        <p style="margin-top: 16px; font-size: 14px;">
            Dear Vikas,<br><br>
            The Automated Inventory Reorder System has scanned your operational inventory of <strong>1,000+ SKUs</strong> from Google Sheets.
        </p>

        <div style="background-color: #fff1f2; border: 1px solid #fecdd3; border-radius: 8px; padding: 12px 16px; margin: 15px 0;">
            <span style="font-size: 15px; font-weight: bold; color: #9f1239;">🚨 {len(critical_items)} SKUs Have Reached Critical Level (Current Stock &le; ROL)</span><br>
            <span style="font-size: 12px; color: #475569;">Automated Material Requisitions have been generated with Re-Order Quantity (ROQ = Actual MAC).</span>
        </div>

        <h3 style="font-size: 14px; color: #0f172a; margin-top: 20px;">Top Critical Requisitions Summary:</h3>
        <table style="width: 100%; border-collapse: collapse; font-size: 12px; border: 1px solid #cbd5e1;">
            <thead>
                <tr style="background-color: #0f766e; color: white;">
                    <th style="padding: 8px 10px;">MR Number</th>
                    <th style="padding: 8px 10px;">Item Code</th>
                    <th style="padding: 8px 10px;">Description</th>
                    <th style="padding: 8px 10px;">Current Stock</th>
                    <th style="padding: 8px 10px;">ROL</th>
                    <th style="padding: 8px 10px;">Requisition Qty</th>
                    <th style="padding: 8px 10px;">Lead Time</th>
                </tr>
            </thead>
            <tbody>
                {top_items_html}
            </tbody>
        </table>
        {"<p style='font-size: 11px; color: #64748b; font-style: italic;'>* Showing first 15 items in email body. Complete list of all items is in the attached Excel file.</p>" if len(critical_items) > 15 else ""}

        <p style="font-size: 13px; margin-top: 20px;">
            📎 <strong>Attached:</strong> Complete official Excel file (<code>{os.path.basename(excel_path)}</code>).
        </p>

        <p style="font-size: 12px; color: #64748b; border-top: 1px solid #e2e8f0; padding-top: 10px; margin-top: 30px;">
            This email was autonomously generated by the Aristo ERP Auto-Reorder & Material Requisition System.
        </p>
    </body>
    </html>
    """

    msg = MIMEMultipart()
    msg["From"] = smtp_config.get("sender", "noreply-procurement@aristoindia.com") if smtp_config else "noreply-procurement@aristoindia.com"
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.attach(MIMEText(html_body, "html"))

    if os.path.exists(excel_path):
        with open(excel_path, "rb") as f:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(f.read())
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f'attachment; filename="{os.path.basename(excel_path)}"')
            msg.attach(part)

    # Save as .eml file so user can open directly in Outlook / Windows Mail anytime
    eml_path = excel_path.replace(".xlsx", ".eml")
    with open(eml_path, "w", encoding="utf-8") as f:
        f.write(msg.as_string())

    # Try SMTP if configured
    if smtp_config and smtp_config.get("host") and smtp_config.get("user") and smtp_config.get("password"):
        try:
            server = smtplib.SMTP(smtp_config["host"], smtp_config.get("port", 587))
            server.starttls()
            server.login(smtp_config["user"], smtp_config["password"])
            server.send_message(msg)
            server.quit()
            return True, f"Email successfully sent to {recipient} via SMTP server {smtp_config['host']}."
        except Exception as e:
            return False, f"SMTP Error: {str(e)}. EML file saved at {eml_path}"
    else:
        return True, f"Dispatch generated! Excel saved at: {excel_path} and Email file created at: {eml_path}"

def main():
    print("=" * 70)
    print("  ARISTO INDIA — AUTO REORDER & MR EMAIL DISPATCH SERVICE")
    print("=" * 70)

    # Test with local CSV template or Google Sheet URL
    csv_file = os.path.join(PROJECT_DIR, "Stores_Update_Template.csv")
    if os.path.exists(csv_file):
        print(f"Reading master operational dataset from: {os.path.basename(csv_file)}")
        with open(csv_file, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        
        total, critical = process_inventory_and_generate_mrs(rows)
        print(f"Scanned {total} items. Found {len(critical)} CRITICAL items requiring Material Requisitions.")
        
        excel_path = generate_excel_file(critical)
        print(f"Generated formatted Excel workbook: {excel_path}")
        
        ok, status_msg = send_email_with_excel(excel_path, critical, DEFAULT_RECIPIENT)
        print(f"Email Status: {status_msg}")
        print("=" * 70)
        return True
    else:
        print(f"Error: {csv_file} not found.")
        return False

if __name__ == "__main__":
    main()
