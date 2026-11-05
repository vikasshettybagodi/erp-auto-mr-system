/**
 * ARISTO INDIA — AUTOMATED INVENTORY REORDER & MATERIAL REQUISITION (MR) TRIGGER
 * 
 * Features:
 * 1. SINGLE CONSOLIDATED MR NUMBER: All critical items in the file/email share the SAME MR Number (with Line 1, 2, 3...).
 * 2. WEEKLY AUTOMATION: Automatically scans 1,000+ SKUs once a week (Every Monday at 8:00 AM) and emails vikas@aristoindia.com.
 * 3. 1-CLICK MANUAL RUN: Can also be triggered manually anytime from the Google Sheet toolbar.
 * 
 * Instructions for Non-Coders:
 * 1. Open your Google Sheet with your 1,000+ SKUs.
 * 2. Click "Extensions" in top menu -> Click "Apps Script".
 * 3. Replace all existing text with this file.
 * 4. Click the "Save" icon (floppy disk).
 * 5. Refresh your Google Sheet. You will see "⚡ Aristo Auto Reorder" in your top menu!
 */

const RECIPIENT_EMAIL = "vikas@aristoindia.com";

// Creates custom menu in Google Sheets toolbar on open
function onOpen() {
  const ui = SpreadsheetApp.getUi();
  ui.createMenu("⚡ Aristo Auto Reorder")
    .addItem("1. Check Critical Stock & Email MR to Vikas (Run Now)", "checkCriticalAndEmailMRToVikas")
    .addSeparator()
    .addItem("2. Enable Weekly Automatic Email (Every Monday at 8:00 AM)", "setupWeeklyMondayTrigger")
    .addItem("3. Enable Weekly Automatic Email (Every Friday at 5:00 PM)", "setupWeeklyFridayTrigger")
    .addItem("4. Remove / Turn Off Automatic Email Schedule", "removeScheduledTriggers")
    .addSeparator()
    .addItem("ℹ️ View Reorder Formula Guide", "showFormulaGuide")
    .addToUi();
}

/**
 * Scans all 1,000+ SKUs in the sheet.
 * Generates ONE single MR Number for all critical items in this batch.
 * Emails the consolidated Excel/CSV file to vikas@aristoindia.com.
 */
function checkCriticalAndEmailMRToVikas() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getActiveSheet();
  const data = sheet.getDataRange().getValues();
  
  if (data.length < 2) {
    SpreadsheetApp.getUi().alert("Your sheet appears to be empty or has no data rows.");
    return;
  }

  // 1. Identify columns automatically
  const headers = data[0].map(h => String(h || "").trim().toUpperCase());
  const findCol = (...keywords) => headers.findIndex(h => keywords.some(kw => h.includes(kw.toUpperCase())));

  const codeCol   = findCol("ITEM CODE", "ITEMCODE", "CODE", "SKU", "PART NO", "ITEM");
  const nameCol   = findCol("ITEM NAME", "DESCRIPTION", "ITEM DESC", "NAME");
  const stockCol  = findCol("CURRENT STOCK", "PHYSICAL STOCK", "STOCK", "QTY", "QUANTITY", "ON HAND", "CLOSING");
  const macCol    = findCol("ACTUAL MAC", "STORES INPUT", "MAC", "MONTHLY CONSUMPTION");
  const ltCol     = findCol("LEAD TIME", "LT DAYS", "DAYS", "LEAD TIME DAYS");
  const catCol    = findCol("CATEGORY", "GROUP");
  const uomCol    = findCol("UOM", "UNIT");

  if (codeCol === -1 || stockCol === -1) {
    SpreadsheetApp.getUi().alert("Error: Your sheet must have at least 'Item Code' and 'Current Stock' columns.");
    return;
  }

  const today = new Date();
  const dateStr = Utilities.formatDate(today, Session.getScriptTimeZone(), "yyyy-MM-dd");
  const dateCompact = Utilities.formatDate(today, Session.getScriptTimeZone(), "yyyyMMdd");

  // Get or increment weekly sequential MR Batch Number
  const props = PropertiesService.getScriptProperties();
  let lastBatchDate = props.getProperty("LAST_MR_DATE") || "";
  let batchSeq = parseInt(props.getProperty("LAST_MR_SEQ") || "0", 10);
  
  if (lastBatchDate !== dateCompact) {
    batchSeq = 1;
    props.setProperty("LAST_MR_DATE", dateCompact);
  } else {
    batchSeq += 1;
  }
  props.setProperty("LAST_MR_SEQ", String(batchSeq));

  // =========================================================================
  // ONE SINGLE MR NUMBER FOR ALL ITEMS IN THIS FILE
  // Format: MR-YYYYMMDD-001 (e.g. MR-20261105-001)
  // =========================================================================
  const singleMRNumber = `MR-${dateCompact}-${String(batchSeq).padStart(3, "0")}`;

  let totalRows = 0;
  let criticalCount = 0;
  const criticalItems = [];

  // CSV Content for Excel attachment (MR Number is the same for all lines)
  let csvContent = "MR Number,Line No,MR Date,Item Code,Item Description,Category,UOM,Current Stock,Lead Time (Days),LTD,Safety Stock (SS),Re-Order Level (ROL),Stock Deficit,Requisition Qty (ROQ),Department,Status\n";

  for (let i = 1; i < data.length; i++) {
    const row = data[i];
    const code = String(row[codeCol] || "").trim();
    if (!code) continue;

    totalRows++;

    const name = nameCol !== -1 && row[nameCol] ? String(row[nameCol]).trim() : "Item " + code;
    const cat = catCol !== -1 && row[catCol] ? String(row[catCol]).trim() : "Profile";
    const uom = uomCol !== -1 && row[uomCol] ? String(row[uomCol]).trim() : "Nos";

    const stock = parseFloat(row[stockCol]) || 0;
    const mac = macCol !== -1 && parseFloat(row[macCol]) > 0 ? parseFloat(row[macCol]) : 100;
    const lt = ltCol !== -1 && parseInt(row[ltCol], 10) > 0 ? parseInt(row[ltCol], 10) : 30;

    // Formulas
    const ltd = Math.round(mac * (lt / 30) * 100) / 100;
    const ss = mac;
    const rol = Math.round((ltd + ss) * 100) / 100;
    const roq = mac;

    // Condition: Current Stock <= ROL
    if (stock <= rol) {
      criticalCount++;
      const lineNo = criticalCount;
      const deficit = Math.max(0, rol - stock);

      criticalItems.push({
        mrNo: singleMRNumber,
        lineNo: lineNo,
        code: code,
        name: name,
        cat: cat,
        uom: uom,
        stock: stock,
        lt: lt,
        ltd: ltd,
        ss: ss,
        rol: rol,
        deficit: deficit,
        roq: roq
      });

      const safeDesc = '"' + name.replace(/"/g, '""') + '"';
      csvContent += `${singleMRNumber},${lineNo},${dateStr},${code},${safeDesc},${cat},${uom},${stock},${lt},${ltd},${ss},${rol},${deficit},${roq},Stores / Material Planning,Pending Approval\n`;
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

  // Create Excel-compatible CSV file with single MR Number in filename
  const filename = `Aristo_${singleMRNumber}_Weekly_MR_Register.csv`;
  const attachment = Utilities.newBlob(csvContent, "text/csv", filename);

  // Build HTML Table preview for email body (first 25 items)
  let tableRows = "";
  const previewList = criticalItems.slice(0, 25);
  for (let j = 0; j < previewList.length; j++) {
    const it = previewList[j];
    tableRows += `
      <tr style="border-bottom: 1px solid #e2e8f0; font-size: 12px;">
        <td style="padding: 6px 10px; text-align: center; color: #64748b; font-weight: bold;">${it.lineNo}</td>
        <td style="padding: 6px 10px; font-weight: 600; color: #1e3a8a;">${it.code}</td>
        <td style="padding: 6px 10px;">${it.name}</td>
        <td style="padding: 6px 10px; text-align: center;">${it.stock} ${it.uom}</td>
        <td style="padding: 6px 10px; text-align: center; color: #b91c1c; font-weight: bold;">${it.rol}</td>
        <td style="padding: 6px 10px; text-align: center; background-color: #fef2f2; font-weight: bold; color: #991b1b;">${it.roq} ${it.uom}</td>
        <td style="padding: 6px 10px; text-align: center;">${it.lt} days</td>
      </tr>
    `;
  }

  const emailHtml = `
    <html>
    <body style="font-family: Arial, sans-serif; color: #1e293b; line-height: 1.5; padding: 15px;">
      <div style="background-color: #1e3a8a; color: white; padding: 18px 24px; border-radius: 8px;">
        <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 1px; color: #93c5fd; font-weight: bold;">Weekly Procurement & Reorder Cycle</div>
        <h2 style="margin: 4px 0 0 0; font-size: 20px;">Aristo India — Material Requisition Reorder Alert</h2>
        <p style="margin: 4px 0 0 0; font-size: 13px; color: #cbd5e1;">Consolidated MR Document: <strong>${singleMRNumber}</strong></p>
      </div>

      <p style="font-size: 14px; margin-top: 16px;">
        Dear Vikas,<br><br>
        The weekly automated inventory scan has evaluated your operational master of <strong>${totalRows} SKUs</strong> in Google Sheets.
      </p>

      <div style="background-color: #fff1f2; border: 1px solid #fecdd3; border-radius: 8px; padding: 14px 18px; margin: 16px 0;">
        <span style="font-size: 16px; font-weight: bold; color: #9f1239;">🚨 Single Consolidated MR Generated: ${singleMRNumber}</span><br>
        <span style="font-size: 13px; color: #334155; margin-top: 4px; display: inline-block;">
          Contains <strong>${criticalCount} critical items</strong> where Current Stock &le; ROL. All items are combined under this single requisition number.
        </span>
      </div>

      <h3 style="font-size: 14px; margin-top: 22px; color: #0f172a;">Requisition Line Items Summary (Document: ${singleMRNumber}):</h3>
      <table style="width: 100%; border-collapse: collapse; border: 1px solid #cbd5e1; margin-top: 8px;">
        <thead>
          <tr style="background-color: #0f766e; color: white; font-size: 12px;">
            <th style="padding: 8px 10px; width: 40px;">Line</th>
            <th style="padding: 8px 10px;">Item Code</th>
            <th style="padding: 8px 10px;">Description</th>
            <th style="padding: 8px 10px;">Current Stock</th>
            <th style="padding: 8px 10px;">ROL</th>
            <th style="padding: 8px 10px;">Reorder Qty</th>
            <th style="padding: 8px 10px;">Lead Time</th>
          </tr>
        </thead>
        <tbody>
          ${tableRows}
        </tbody>
      </table>
      ${criticalCount > 25 ? `<p style="font-size: 11px; color: #64748b; font-style: italic; margin-top: 6px;">* Showing first 25 line items above. The complete consolidated list of all ${criticalCount} items is in the attached file.</p>` : ''}

      <div style="background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px 16px; margin-top: 20px;">
        <p style="margin: 0; font-size: 13px; color: #0f172a;">
          📎 <strong>Attached:</strong> <code>${filename}</code> (Excel-ready CSV format containing all lines under <strong>${singleMRNumber}</strong>).
        </p>
      </div>

      <p style="font-size: 11px; color: #64748b; border-top: 1px solid #e2e8f0; padding-top: 12px; margin-top: 28px;">
        Automated Weekly Cycle • Aristo Stores & Material Planning Engine
      </p>
    </body>
    </html>
  `;

  // Send Email with single consolidated MR Number
  MailApp.sendEmail({
    to: RECIPIENT_EMAIL,
    subject: `[WEEKLY MR] Consolidated Material Requisition ${singleMRNumber} — Aristo Operations (${criticalCount} Critical SKUs)`,
    htmlBody: emailHtml,
    attachments: [attachment]
  });

  try {
    SpreadsheetApp.getUi().alert(
      `✅ Consolidated MR Generated & Emailed!\n\n` +
      `• Single MR Number: ${singleMRNumber}\n` +
      `• Total SKUs Scanned: ${totalRows}\n` +
      `• Critical Line Items Included: ${criticalCount}\n` +
      `• Excel/CSV File Sent to: ${RECIPIENT_EMAIL}\n\n` +
      `All items are grouped under the single requisition number: ${singleMRNumber}.`
    );
  } catch (e) {
    console.log(`Weekly email dispatched to ${RECIPIENT_EMAIL} for ${singleMRNumber}`);
  }
}

/**
 * Sets up an automatic weekly schedule:
 * Runs once a week every MONDAY at 8:00 AM.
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
    "1. Scan your 1,000+ SKUs once a week.\n" +
    "2. Group all critical items under ONE single MR Number.\n" +
    "3. Email the consolidated Excel file to vikas@aristoindia.com automatically."
  );
}

/**
 * Alternate weekly option: Every FRIDAY at 5:00 PM (end-of-week reorder).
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
    "Day & Time: Every FRIDAY at 5:00 PM.\n\n" +
    "Google Sheets will automatically check all 1,000+ SKUs once a week and email the consolidated MR to vikas@aristoindia.com."
  );
}

/**
 * Removes any existing triggers so no duplicate emails are sent.
 */
function removeScheduledTriggers(showAlert = true) {
  const triggers = ScriptApp.getProjectTriggers();
  let count = 0;
  for (let i = 0; i < triggers.length; i++) {
    if (triggers[i].getHandlerFunction() === "checkCriticalAndEmailMRToVikas") {
      ScriptApp.deleteTrigger(triggers[i]);
      count++;
    }
  }

  if (showAlert) {
    SpreadsheetApp.getUi().alert(
      "🛑 Automatic Schedule Deactivated.\n\n" +
      "No automated emails will be sent. You can still run it manually anytime from '1. Check Critical Stock & Email MR to Vikas'."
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
    "5. Trigger Condition: Current Stock <= ROL -> Item added as line item to Consolidated MR\n" +
    "6. MR Number: Single unified document number for the entire weekly batch."
  );
}
