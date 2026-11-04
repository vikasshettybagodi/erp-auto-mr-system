/**
 * ARISTO INDIA — AUTOMATED INVENTORY REORDER & MATERIAL REQUISITION (MR) TRIGGER
 * 
 * Instructions for Non-Coders:
 * 1. Open your Google Sheet containing your 1,000+ SKUs.
 * 2. Click "Extensions" in the top menu -> Click "Apps Script".
 * 3. Delete any code there, and paste this entire file.
 * 4. Click the "Save" icon (floppy disk).
 * 5. Refresh your Google Sheet. You will now see a new menu: "⚡ Aristo Auto Reorder"!
 */

const RECIPIENT_EMAIL = "vikas@aristoindia.com";

// Creates custom menu in Google Sheets on open
function onOpen() {
  const ui = SpreadsheetApp.getUi();
  ui.createMenu("⚡ Aristo Auto Reorder")
    .addItem("1. Check Critical Stock & Email MR to Vikas", "checkCriticalAndEmailMRToVikas")
    .addItem("2. Setup Daily Automatic Check (8:00 AM)", "setupDailyAutomatedTrigger")
    .addSeparator()
    .addItem("ℹ️ View Formula Guide", "showFormulaGuide")
    .addToUi();
}

/**
 * Scans all 1,000+ SKUs in the active sheet, identifies items where Current Stock <= ROL,
 * creates the Material Requisition Register, and emails it to vikas@aristoindia.com.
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
  const prefix = "MR-" + Utilities.formatDate(today, Session.getScriptTimeZone(), "yyyyMM") + "-";

  let criticalCount = 0;
  let totalRows = 0;
  const criticalItems = [];

  // CSV Content for Excel attachment
  let csvContent = "MR Number,MR Date,Item Code,Item Description,Category,UOM,Current Stock,Lead Time (Days),LTD,Safety Stock (SS),Re-Order Level (ROL),Stock Deficit,Requisition Qty (ROQ),Status\n";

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

    // Trigger condition: Current Stock <= ROL
    if (stock <= rol) {
      criticalCount++;
      const mrNo = prefix + String(criticalCount).padStart(4, "0");
      const deficit = Math.max(0, rol - stock);

      criticalItems.push({
        mrNo: mrNo,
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

      // Escape quotes for CSV
      const safeDesc = '"' + name.replace(/"/g, '""') + '"';
      csvContent += `${mrNo},${dateStr},${code},${safeDesc},${cat},${uom},${stock},${lt},${ltd},${ss},${rol},${deficit},${roq},Pending Approval\n`;
    }
  }

  if (criticalCount === 0) {
    SpreadsheetApp.getUi().alert(`Healthy Inventory: Scanned ${totalRows} SKUs. All items have sufficient stock (No items below ROL).`);
    return;
  }

  // Create email attachment (Excel-compatible CSV)
  const attachment = Utilities.newBlob(csvContent, "text/csv", `Aristo_Auto_MR_Register_${dateStr}.csv`);

  // Build HTML Table preview for email body (first 20 items)
  let tableRows = "";
  const previewList = criticalItems.slice(0, 20);
  for (let j = 0; j < previewList.length; j++) {
    const it = previewList[j];
    tableRows += `
      <tr style="border-bottom: 1px solid #e2e8f0; font-size: 12px;">
        <td style="padding: 6px 10px; font-weight: bold; color: #4338ca;">${it.mrNo}</td>
        <td style="padding: 6px 10px; font-weight: 600;">${it.code}</td>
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
      <div style="background-color: #1e3a8a; color: white; padding: 16px 20px; border-radius: 8px;">
        <h2 style="margin: 0; font-size: 18px;">Aristo India — Automated Material Requisition (MR) Alert</h2>
        <p style="margin: 4px 0 0 0; font-size: 13px; color: #cbd5e1;">Stores & Supply Chain Operations</p>
      </div>

      <p style="font-size: 14px; margin-top: 16px;">
        Dear Vikas,<br><br>
        The automated scan of your Google Sheet has completed across <strong>${totalRows} operational SKUs</strong>.
      </p>

      <div style="background-color: #fff1f2; border: 1px solid #fecdd3; border-radius: 8px; padding: 12px 16px; margin: 15px 0;">
        <span style="font-size: 15px; font-weight: bold; color: #9f1239;">🚨 ${criticalCount} SKUs are at CRITICAL Level (Current Stock &le; ROL)</span><br>
        <span style="font-size: 12px; color: #475569;">Automated Material Requisitions have been triggered for immediate procurement.</span>
      </div>

      <h3 style="font-size: 14px; margin-top: 20px; color: #0f172a;">Critical Items Requisition Summary:</h3>
      <table style="width: 100%; border-collapse: collapse; border: 1px solid #cbd5e1;">
        <thead>
          <tr style="background-color: #0f766e; color: white; font-size: 12px;">
            <th style="padding: 8px 10px;">MR No</th>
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
      ${criticalCount > 20 ? `<p style="font-size: 11px; color: #64748b; font-style: italic;">* Showing first 20 items above. All ${criticalCount} items are in the attached file.</p>` : ''}

      <p style="font-size: 13px; margin-top: 20px;">
        📎 <strong>Attached:</strong> Complete Excel/CSV file containing all ${criticalCount} Material Requisitions.
      </p>

      <p style="font-size: 11px; color: #64748b; border-top: 1px solid #e2e8f0; padding-top: 10px; margin-top: 30px;">
        Triggered automatically from Aristo Google Sheets Auto-Reorder Engine.
      </p>
    </body>
    </html>
  `;

  // Send Email directly via Google Apps Script MailApp
  MailApp.sendEmail({
    to: RECIPIENT_EMAIL,
    subject: `[URGENT] Automated Material Requisitions — Aristo Operations (${criticalCount} Critical SKUs)`,
    htmlBody: emailHtml,
    attachments: [attachment]
  });

  SpreadsheetApp.getUi().alert(
    `✅ Requisitions Triggered & Emailed!\n\n` +
    `• Total SKUs Scanned: ${totalRows}\n` +
    `• Critical SKUs Found: ${criticalCount}\n` +
    `• Excel/CSV File Sent to: ${RECIPIENT_EMAIL}\n\n` +
    `Please check your inbox at ${RECIPIENT_EMAIL}.`
  );
}

/**
 * Configures an automatic daily schedule so Google Sheets runs the check
 * and sends the email every morning at 8:00 AM automatically.
 */
function setupDailyAutomatedTrigger() {
  // Remove existing triggers to prevent duplicates
  const triggers = ScriptApp.getProjectTriggers();
  for (let i = 0; i < triggers.length; i++) {
    if (triggers[i].getHandlerFunction() === "checkCriticalAndEmailMRToVikas") {
      ScriptApp.deleteTrigger(triggers[i]);
    }
  }

  // Create new daily trigger at 8:00 AM
  ScriptApp.newTrigger("checkCriticalAndEmailMRToVikas")
    .timeBased()
    .everyDays(1)
    .atHour(8)
    .create();

  SpreadsheetApp.getUi().alert(
    "✅ Daily Schedule Activated!\n\n" +
    "Google Sheets will now automatically check your 1,000+ SKUs every morning at 8:00 AM.\n" +
    "If any SKU is at or below ROL, the MR Excel file will be automatically emailed to vikas@aristoindia.com."
  );
}

function showFormulaGuide() {
  SpreadsheetApp.getUi().alert(
    "Aristo Auto-Reorder Formula Rules:\n\n" +
    "1. LTD (Lead Time Demand) = Actual MAC * (Lead Time / 30)\n" +
    "2. Safety Stock (SS) = Actual MAC\n" +
    "3. Re-Order Level (ROL) = LTD + SS\n" +
    "4. Re-Order Quantity (ROQ) = Actual MAC\n" +
    "5. Trigger Condition: Current Stock <= ROL -> Generate Auto MR"
  );
}
