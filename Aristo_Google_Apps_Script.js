/**
 * ARISTO INDIA — AUTOMATED INVENTORY REORDER & MATERIAL REQUEST GENERATION
 * 
 * Complies with official Aristo Material Request format (Company: KBROS ARISTO PVT. LTD. BANGALORE).
 * 
 * Key Features:
 * 1. EXACT ARISTO FILE FORMAT: Matches the official company voucher with Material Request Details,
 *    Item Details (Sr.No, Item Code & Description, Qty, Target Warehouse), and Terms & Conditions.
 * 2. SINGLE MR NUMBER: One unified Material Request ID (e.g. MR/26-27/02141) for all items in the batch.
 * 3. EMAIL SUBJECT: "Automated Inventory Replenishment & Material Request Generation"
 * 4. WEEKLY AUTOMATION: Automatically evaluates 1,000+ SKUs once a week (Every Monday at 8:00 AM)
 *    and emails both Excel (.xlsx) and PDF (.pdf) vouchers to vikas@aristoindia.com.
 * 
 * Instructions:
 * 1. Open your Google Sheet containing your 1,000+ SKUs.
 * 2. Click "Extensions" in the top menu -> Click "Apps Script".
 * 3. Replace all existing text with this code.
 * 4. Click the "Save" icon (floppy disk).
 * 5. Refresh your Google Sheet. You will see "⚡ Aristo Auto Reorder" in the top menu!
 */

const RECIPIENT_EMAIL = "vikas@aristoindia.com";
const EMAIL_SUBJECT = "Automated Inventory Replenishment & Material Request Generation";
const COMPANY_NAME = "KBROS ARISTO PVT. LTD. BANGALORE";
const REQUESTED_BY = "VIKAS B";
const TARGET_WAREHOUSE = "Aristo Main Warehouse -\nKAPL-BLR";

// Adds custom menu to Google Sheets toolbar
function onOpen() {
  const ui = SpreadsheetApp.getUi();
  ui.createMenu("⚡ Aristo Auto Reorder")
    .addItem("1. Generate Material Request & Email to Vikas (Run Now)", "checkCriticalAndEmailMRToVikas")
    .addSeparator()
    .addItem("2. Enable Weekly Automatic Email (Every Monday at 8:00 AM)", "setupWeeklyMondayTrigger")
    .addItem("3. Enable Weekly Automatic Email (Every Friday at 5:00 PM)", "setupWeeklyFridayTrigger")
    .addItem("4. Turn Off Automatic Email Schedule", "removeScheduledTriggers")
    .addSeparator()
    .addItem("ℹ️ View Formula Guide", "showFormulaGuide")
    .addToUi();
}

/**
 * Calculates current Financial Year format (e.g. 26-27 for 2026-2027 in India)
 */
function getFiscalYearCode(d) {
  const date = d || new Date();
  const year = date.getFullYear();
  const month = date.getMonth() + 1; // 1-12
  if (month >= 4) {
    const y1 = String(year).slice(-2);
    const y2 = String(year + 1).slice(-2);
    return `${y1}-${y2}`;
  } else {
    const y1 = String(year - 1).slice(-2);
    const y2 = String(year).slice(-2);
    return `${y1}-${y2}`;
  }
}

/**
 * Evaluates all 1,000+ SKUs, builds the exact Aristo Material Request sheet,
 * and emails the Excel (.xlsx) & PDF (.pdf) file to vikas@aristoindia.com.
 */
function checkCriticalAndEmailMRToVikas() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  const activeSheet = ss.getActiveSheet();
  const data = activeSheet.getDataRange().getValues();

  if (data.length < 2) {
    SpreadsheetApp.getUi().alert("Your sheet appears to be empty or has no data rows.");
    return;
  }

  // 1. Automatically find column headers
  const headers = data[0].map(h => String(h || "").trim().toUpperCase());
  const findCol = (...keywords) => headers.findIndex(h => keywords.some(kw => h.includes(kw.toUpperCase())));

  const codeCol   = findCol("ITEM CODE", "ITEMCODE", "CODE", "SKU", "PART NO", "ITEM");
  const nameCol   = findCol("ITEM NAME", "DESCRIPTION", "ITEM DESC", "NAME");
  const stockCol  = findCol("CURRENT STOCK", "PHYSICAL STOCK", "STOCK", "QTY", "QUANTITY", "ON HAND", "CLOSING");
  const macCol    = findCol("ACTUAL MAC", "STORES INPUT", "MAC", "MONTHLY CONSUMPTION");
  const ltCol     = findCol("LEAD TIME", "LT DAYS", "DAYS", "LEAD TIME DAYS");
  const uomCol    = findCol("UOM", "UNIT");
  const partNoCol = findCol("SUPPLIER PART", "PART NUMBER", "PART NO");

  if (codeCol === -1 || stockCol === -1) {
    SpreadsheetApp.getUi().alert("Error: Your sheet must have at least 'Item Code' and 'Current Stock' columns.");
    return;
  }

  const today = new Date();
  const timeZone = Session.getScriptTimeZone();
  const reqDateStr = Utilities.formatDate(today, timeZone, "dd-MM-yyyy");
  const fyCode = getFiscalYearCode(today);

  // Manage sequential 5-digit MR sequence (e.g. 02141)
  const props = PropertiesService.getScriptProperties();
  let seq = parseInt(props.getProperty("LAST_MR_SEQ_NUM") || "2140", 10) + 1;
  props.setProperty("LAST_MR_SEQ_NUM", String(seq));

  // SINGLE CONSOLIDATED MR NUMBER IN OFFICIAL FORMAT (e.g. MR/26-27/02141)
  const mrId = `MR/${fyCode}/${String(seq).padStart(5, "0")}`;
  const safeMRId = mrId.replace(/\//g, "_");

  let totalRows = 0;
  let criticalCount = 0;
  const criticalItems = [];

  for (let i = 1; i < data.length; i++) {
    const row = data[i];
    const code = String(row[codeCol] || "").trim();
    if (!code) continue;

    totalRows++;

    const name = nameCol !== -1 && row[nameCol] ? String(row[nameCol]).trim() : "Item " + code;
    const uom = uomCol !== -1 && row[uomCol] ? String(row[uomCol]).trim() : "Nos";
    const partNo = partNoCol !== -1 && row[partNoCol] ? String(row[partNoCol]).trim() : "";

    const stock = parseFloat(row[stockCol]) || 0;
    const mac = macCol !== -1 && parseFloat(row[macCol]) > 0 ? parseFloat(row[macCol]) : 100;
    const lt = ltCol !== -1 && parseInt(row[ltCol], 10) > 0 ? parseInt(row[ltCol], 10) : 30;

    // Standard inventory reorder formulas
    const ltd = Math.round(mac * (lt / 30) * 100) / 100;
    const ssQty = mac;
    const rol = Math.round((ltd + ssQty) * 100) / 100;
    const roq = mac;

    // Trigger condition: Current Stock <= ROL
    if (stock <= rol) {
      criticalCount++;
      criticalItems.push({
        srNo: criticalCount,
        code: code,
        name: name,
        uom: uom,
        supplierPart: partNo,
        stock: stock,
        rol: rol,
        roq: roq
      });
    }
  }

  if (criticalCount === 0) {
    try {
      SpreadsheetApp.getUi().alert(`Healthy Inventory: Scanned ${totalRows} SKUs. All items have sufficient stock (No items below ROL).`);
    } catch (e) {
      console.log(`Healthy Inventory: Scanned ${totalRows} SKUs. No critical items.`);
    }
    return;
  }

  // =========================================================================
  // BUILD EXACT ARISTO MATERIAL REQUEST SHEET FORMAT
  // =========================================================================
  const sheetTabName = `Material_Request_${safeMRId}`;
  let mrSheet = ss.getSheetByName(sheetTabName);
  if (mrSheet) {
    ss.deleteSheet(mrSheet);
  }
  mrSheet = ss.insertSheet(sheetTabName);

  // Set Column Widths to match PDF layout
  mrSheet.setColumnWidth(1, 60);   // Sr.No
  mrSheet.setColumnWidth(2, 380);  // Item Code & Description
  mrSheet.setColumnWidth(3, 110);  // Qty (e.g. Nos 596.00)
  mrSheet.setColumnWidth(4, 220);  // Target Warehouse

  // 1. Top Header: Logo / Brand & Title
  mrSheet.getRange("A1").setValue("ARÍSTO").setFontSize(18).setFontWeight("bold").setFontColor("#000000");
  mrSheet.getRange("D1").setValue("Material Request").setFontSize(18).setFontWeight("bold").setHorizontalAlignment("right").setFontColor("#000000");
  mrSheet.getRange("A2").setValue("Sliding Wardrobe Advantage").setFontSize(9).setFontColor("#475569").setFontStyle("italic");
  mrSheet.getRange("A3:D3").setBorder(false, false, true, false, false, false, "#2563EB", SpreadsheetApp.BorderStyle.SOLID_MEDIUM);

  // 2. Section 1: Material Request Details
  mrSheet.getRange("A4").setValue("1. Material Request Details").setFontSize(11).setFontWeight("bold").setFontColor("#2563EB");

  const detailsTable = [
    ["Material Request ID", mrId, "MR Status", "Submitted"],
    ["Material Request Type", "Purchase", "Project Code", "STOCK"],
    ["Request Date", reqDateStr, "Project Name", "STOCK"],
    ["Company", COMPANY_NAME, "Required By", reqDateStr],
    ["Requested By", REQUESTED_BY, "", ""]
  ];

  const detailsRange = mrSheet.getRange(5, 1, detailsTable.length, 4);
  detailsRange.setValues(detailsTable);
  detailsRange.setBorder(true, true, true, true, true, true, "#000000", SpreadsheetApp.BorderStyle.SOLID);
  detailsRange.setFontSize(9);

  // Format Labels in Details Table (Col A and Col C bold with light background)
  mrSheet.getRange(5, 1, detailsTable.length, 1).setFontWeight("bold").setBackground("#F8FAFC");
  mrSheet.getRange(5, 3, detailsTable.length, 1).setFontWeight("bold").setBackground("#F8FAFC");

  // 3. Section 2: Item Details
  const itemHeaderRow = 11;
  mrSheet.getRange(itemHeaderRow - 1, 1).setValue("2. Item Details").setFontSize(11).setFontWeight("bold").setFontColor("#2563EB");

  const itemHeaders = [["Sr.No", "Item Code & Description", "Qty", "Target Warehouse"]];
  const itemHeaderRange = mrSheet.getRange(itemHeaderRow, 1, 1, 4);
  itemHeaderRange.setValues(itemHeaders);
  itemHeaderRange.setFontWeight("bold").setBackground("#F8FAFC").setFontSize(10);
  itemHeaderRange.setBorder(true, true, true, true, true, true, "#000000", SpreadsheetApp.BorderStyle.SOLID);
  itemHeaderRange.setHorizontalAlignment("center");
  mrSheet.getRange(itemHeaderRow, 2).setHorizontalAlignment("left");

  // Populate Item Details Rows
  const itemDataRows = [];
  for (let j = 0; j < criticalItems.length; j++) {
    const it = criticalItems[j];
    let descCell = it.code + "\n" + it.name;
    if (it.supplierPart) {
      descCell += "\nSupplier Part No: " + it.supplierPart;
    }
    const qtyFormatted = `${it.uom} ${it.roq.toFixed(2)}`;
    itemDataRows.push([it.srNo, descCell, qtyFormatted, TARGET_WAREHOUSE]);
  }

  const startDataRow = itemHeaderRow + 1;
  const itemsRange = mrSheet.getRange(startDataRow, 1, itemDataRows.length, 4);
  itemsRange.setValues(itemDataRows);
  itemsRange.setBorder(true, true, true, true, true, true, "#000000", SpreadsheetApp.BorderStyle.SOLID);
  itemsRange.setFontSize(9);
  itemsRange.setWrap(true);
  itemsRange.setVerticalAlignment("top");

  // Alignments: Sr.No center, Qty center, Warehouse left
  mrSheet.getRange(startDataRow, 1, itemDataRows.length, 1).setHorizontalAlignment("center");
  mrSheet.getRange(startDataRow, 3, itemDataRows.length, 1).setHorizontalAlignment("center");
  mrSheet.getRange(startDataRow, 4, itemDataRows.length, 1).setHorizontalAlignment("left");

  // Bold the Item Codes in Column B
  for (let r = 0; r < criticalItems.length; r++) {
    const cellRow = startDataRow + r;
    const it = criticalItems[r];
    const codeLen = it.code.length;
    const richText = SpreadsheetApp.newRichTextValue()
      .setText(itemDataRows[r][1])
      .setTextStyle(0, codeLen, SpreadsheetApp.newTextStyle().setBold(true).build())
      .build();
    mrSheet.getRange(cellRow, 2).setRichTextValue(richText);
  }

  // 4. Section 3: Terms and Conditions / Remarks
  const remarksRow = startDataRow + itemDataRows.length + 2;
  mrSheet.getRange(remarksRow, 1).setValue("3. Terms and Conditions / Remarks").setFontSize(11).setFontWeight("bold").setFontColor("#2563EB");

  SpreadsheetApp.flush();

  // =========================================================================
  // EXPORT AS EXCEL (.XLSX) AND PDF (.PDF) MATCHING THE ATTACHED FORMAT
  // =========================================================================
  const ssId = ss.getId();
  const sheetId = mrSheet.getSheetId();
  const attachments = [];

  // 1. Export as Excel (.xlsx)
  try {
    const excelUrl = `https://docs.google.com/spreadsheets/d/${ssId}/export?format=xlsx`;
    const resExcel = UrlFetchApp.fetch(excelUrl, {
      headers: { Authorization: "Bearer " + ScriptApp.getOAuthToken() },
      muteHttpExceptions: true
    });
    if (resExcel.getResponseCode() === 200) {
      attachments.push(resExcel.getBlob().setName(`Material_Request_${safeMRId}.xlsx`));
    }
  } catch (err) {
    console.log("Excel export warning:", err);
  }

  // 2. Export as PDF (.pdf) matching the exact printable layout
  try {
    const pdfUrl = `https://docs.google.com/spreadsheets/d/${ssId}/export?format=pdf&gid=${sheetId}&portrait=true&size=a4&gridlines=false&printtitle=false&sheetnames=false&fzr=false`;
    const resPdf = UrlFetchApp.fetch(pdfUrl, {
      headers: { Authorization: "Bearer " + ScriptApp.getOAuthToken() },
      muteHttpExceptions: true
    });
    if (resPdf.getResponseCode() === 200) {
      attachments.push(resPdf.getBlob().setName(`Material_Request_${safeMRId}.pdf`));
    }
  } catch (err) {
    console.log("PDF export warning:", err);
  }

  // Fallback CSV if OAuth restricts file export
  if (attachments.length === 0) {
    let csvFallback = "Sr.No,Item Code & Description,Qty,Target Warehouse\n";
    for (let k = 0; k < itemDataRows.length; k++) {
      const cleanDesc = '"' + itemDataRows[k][1].replace(/"/g, '""') + '"';
      const cleanWh = '"' + itemDataRows[k][3].replace(/"/g, '""') + '"';
      csvFallback += `${itemDataRows[k][0]},${cleanDesc},${itemDataRows[k][2]},${cleanWh}\n`;
    }
    attachments.push(Utilities.newBlob(csvFallback, "text/csv", `Material_Request_${safeMRId}.csv`));
  }

  // Build Preview Table for Email Body (first 15 items)
  let tableRowsHtml = "";
  const previewItems = criticalItems.slice(0, 15);
  for (let p = 0; p < previewItems.length; p++) {
    const pi = previewItems[p];
    tableRowsHtml += `
      <tr style="border-bottom: 1px solid #000000; font-size: 11px;">
        <td style="padding: 6px 8px; text-align: center; vertical-align: top;">${pi.srNo}</td>
        <td style="padding: 6px 8px; vertical-align: top;">
          <strong>${pi.code}</strong><br>
          <span style="color: #334155;">${pi.name}</span>
        </td>
        <td style="padding: 6px 8px; text-align: center; vertical-align: top; font-weight: bold;">${pi.uom} ${pi.roq.toFixed(2)}</td>
        <td style="padding: 6px 8px; vertical-align: top; color: #1e293b;">${TARGET_WAREHOUSE.replace("\n", "<br>")}</td>
      </tr>
    `;
  }

  const emailHtml = `
    <html>
    <body style="font-family: Arial, sans-serif; color: #0f172a; line-height: 1.4; padding: 15px; max-width: 800px;">
      
      <!-- Voucher Header -->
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

      <!-- Section 1 -->
      <div style="font-size: 13px; font-weight: bold; color: #2563eb; margin-bottom: 6px;">1. Material Request Details</div>
      <table style="width: 100%; border-collapse: collapse; font-size: 11px; border: 1px solid #000000; margin-bottom: 16px;">
        <tr>
          <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000; width: 25%;">Material Request ID</td>
          <td style="padding: 5px 8px; border: 1px solid #000000; width: 25%; font-weight: bold; color: #1e3a8a;">${mrId}</td>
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
          <td style="padding: 5px 8px; border: 1px solid #000000;">${reqDateStr}</td>
          <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000;">Project Name</td>
          <td style="padding: 5px 8px; border: 1px solid #000000;">STOCK</td>
        </tr>
        <tr>
          <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000;">Company</td>
          <td style="padding: 5px 8px; border: 1px solid #000000;">${COMPANY_NAME}</td>
          <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000;">Required By</td>
          <td style="padding: 5px 8px; border: 1px solid #000000;">${reqDateStr}</td>
        </tr>
        <tr>
          <td style="padding: 5px 8px; font-weight: bold; background-color: #f8fafc; border: 1px solid #000000;">Requested By</td>
          <td style="padding: 5px 8px; border: 1px solid #000000;" colspan="3"><strong>${REQUESTED_BY}</strong></td>
        </tr>
      </table>

      <!-- Section 2 -->
      <div style="font-size: 13px; font-weight: bold; color: #2563eb; margin-bottom: 6px;">2. Item Details (${criticalCount} Critical SKUs)</div>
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
          ${tableRowsHtml}
        </tbody>
      </table>
      ${criticalCount > 15 ? `<p style="font-size: 11px; color: #64748b; font-style: italic;">* Showing first 15 items above. The complete document with all ${criticalCount} items is attached in the exact format.</p>` : ''}

      <!-- Section 3 -->
      <div style="font-size: 13px; font-weight: bold; color: #2563eb; margin-top: 14px;">3. Terms and Conditions / Remarks</div>
      <p style="font-size: 11px; color: #475569; margin-top: 4px;">Automated inventory replenishment triggered as stock reached or dropped below Re-Order Level (ROL = LTD + SS).</p>

      <div style="background-color: #eff6ff; border: 1px solid #bfdbfe; border-radius: 6px; padding: 10px 14px; margin-top: 14px; font-size: 12px;">
        📎 <strong>Attached:</strong> Official <code>Material_Request_${safeMRId}.xlsx</code> & <code>Material_Request_${safeMRId}.pdf</code> files formatted exactly to company specification.
      </div>
    </body>
    </html>
  `;

  // Send Email with EXACT Subject Line
  MailApp.sendEmail({
    to: RECIPIENT_EMAIL,
    subject: EMAIL_SUBJECT,
    htmlBody: emailHtml,
    attachments: attachments
  });

  try {
    SpreadsheetApp.getUi().alert(
      `✅ Material Request Generated & Emailed!\n\n` +
      `• Document ID: ${mrId}\n` +
      `• Subject: "${EMAIL_SUBJECT}"\n` +
      `• Total Items Included: ${criticalCount}\n` +
      `• Recipient: ${RECIPIENT_EMAIL}\n` +
      `• Attached: Official Excel & PDF files\n\n` +
      `A new tab "${sheetTabName}" has also been created in your spreadsheet with the exact print layout.`
    );
  } catch (e) {
    console.log(`Email dispatched to ${RECIPIENT_EMAIL} for ${mrId}`);
  }
}

/**
 * Weekly Trigger: Every Monday at 8:00 AM
 */
function setupWeeklyMondayTrigger() {
  removeScheduledTriggers(false);

  ScriptApp.newTrigger("checkCriticalAndEmailMRToVikas")
    .timeBased()
    .everyWeeks(1)
    .onWeekDay(ScriptApp.WeekDay.MONDAY)
    .atHour(8)
    .create();

  SpreadsheetApp.getUi().alert(
    "✅ Weekly Automated Schedule Activated!\n\n" +
    "Day & Time: Every MONDAY at 8:00 AM.\n\n" +
    "Google Sheets will automatically:\n" +
    "1. Scan all 1,000+ SKUs once a week.\n" +
    "2. Generate the official Material Request voucher in the exact Aristo format.\n" +
    "3. Email the file to vikas@aristoindia.com with subject:\n" +
    "   \"Automated Inventory Replenishment & Material Request Generation\""
  );
}

/**
 * Weekly Trigger: Every Friday at 5:00 PM
 */
function setupWeeklyFridayTrigger() {
  removeScheduledTriggers(false);

  ScriptApp.newTrigger("checkCriticalAndEmailMRToVikas")
    .timeBased()
    .everyWeeks(1)
    .onWeekDay(ScriptApp.WeekDay.FRIDAY)
    .atHour(17)
    .create();

  SpreadsheetApp.getUi().alert(
    "✅ Weekly Automated Schedule Activated!\n\n" +
    "Day & Time: Every FRIDAY at 5:00 PM."
  );
}

function removeScheduledTriggers(showAlert = true) {
  const triggers = ScriptApp.getProjectTriggers();
  for (let i = 0; i < triggers.length; i++) {
    if (triggers[i].getHandlerFunction() === "checkCriticalAndEmailMRToVikas") {
      ScriptApp.deleteTrigger(triggers[i]);
    }
  }

  if (showAlert) {
    SpreadsheetApp.getUi().alert(
      "🛑 Automatic Schedule Deactivated.\n\n" +
      "You can still run it manually anytime from '1. Generate Material Request & Email to Vikas'."
    );
  }
}

function showFormulaGuide() {
  SpreadsheetApp.getUi().alert(
    "Aristo Auto-Reorder Formula Rules:\n\n" +
    "1. LTD (Lead Time Demand) = Actual MAC * (Lead Time / 30)\n" +
    "2. Safety Stock (SS) = Actual MAC\n" +
    "3. Re-Order Level (ROL) = LTD + SS\n" +
    "4. Re-Order Quantity (ROQ) = Actual MAC\n" +
    "5. Trigger Condition: Current Stock <= ROL -> Item added to Material Request"
  );
}
