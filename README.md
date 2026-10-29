# Autonomous Inventory Reorder & Auto MR Engine for ERP

## Overview
This system incorporates the automated inventory replenishment and Auto Material Requisition (MR) generation workflow directly into the ERP environment. It automates calculations, cross-validates dynamic consumption with Stores manual inputs, and raises purchase requisitions before stock-outs occur.

---

## 1. Inventory Formulas Implemented

| Srl | Parameter | Formula / Logic | Description |
|:---|:---|:---|:---|
| **1** | **Dynamic MAC** | $\text{Dynamic MAC} = \frac{\sum_{i=1}^{6} M_{-i}}{6}$ | Moving average of past 6 months actual issue consumption from ERP stock ledger. Used for trend analysis and variance alert. |
| **2** | **Actual MAC** | *Stores Manual Entry / Excel Upload* | Provided by Stores team; **acts as the definitive base for all ERP reorder calculations**. |
| **3** | **Lead Time (LT)** | *Stores Manual Entry / Excel Upload* | Vendor supply lead time in days. |
| **4** | **Lead Time Demand (LTD)** | $\text{Actual MAC} \times \left(\frac{\text{LT}}{30}\right)$ | Expected consumption during supplier lead time. |
| **5** | **Safety Stock (SS)** | $\text{Actual MAC}$ | Buffer stock equal to 1 month of consumption. |
| **6** | **Re-Order Level (ROL)** | $\text{LTD} + \text{SS}$ | Stock trigger threshold: $\text{Actual MAC} \times \left(1 + \frac{\text{LT}}{30}\right)$. |
| **7** | **Re-Order Qty (ROQ)** | $\text{Actual MAC}$ | Economic order batch size equal to 1 month requirement. |
| **8** | **Order Frequency** | **1 Month** | Periodic reorder cycle interval. |
| **9** | **Auto MR Trigger** | $\text{Available Stock} \le \text{ROL}$ | Where $\text{Available Stock} = \text{Physical On-Hand} + \text{Open PO} - \text{Reserved}$. |

---

## 2. Included System Deliverables

1. **`index.html`**: Complete standalone web application for Stores, Procurement & IT.
   - Live KPI dashboard (Critical items, MAC variance alerts, open MRs).
   - Real-time parameter computation and formula tracing.
   - Interactive 6-month consumption vs Actual MAC visual trend chart.
   - Bulk Excel Import and Export engine using SheetJS.
   - Auto MR generator engine with approval & PO tracking workflow.
   - Can be opened directly in any web browser (`Chrome`, `Edge`, etc.).

2. **`Stores_Update_Template.csv`**:
   - Ready-to-use template for the Stores team to populate Actual MAC and Lead Time.
   - Uploadable directly via the "Import Stores Excel" button in `index.html`.

3. **`schema_and_procedures.sql`**:
   - Production SQL scripts (MS SQL Server, PostgreSQL, MySQL compatible).
   - DDL for Master tables (`ERP_Item_Reorder_Master`), Requisition headers, and lines.
   - Stored procedure `sp_Run_Auto_MR_Generation` ready for scheduling via SQL Agent or Cron.

---

## 3. Operational Workflow (SOP)

```
[ Stores Team ]
       │
       ▼ Prepares Excel sheet with revised Actual MAC & Lead Time
[ IT Team ]
       │
       ▼ Imports Excel into ERP Master Table / Web Engine
[ System Calculation Engine ]
       │
       ├─► Calculates LTD = MAC * (LT / 30)
       ├─► Sets SS = MAC
       ├─► Sets ROL = LTD + SS
       └─► Sets ROQ = MAC
       │
[ Nightly ERP Batch Job / Manual Trigger ]
       │
       ▼ Checks: Available Stock <= ROL ?
      / \
    YES  NO ──► No action (Stock healthy)
    /
   ▼
[ Auto MR Generated ]
   │ Status: 'Pending Approval'
   ▼
[ Purchase Head / Manager Approval ]
   │
   ▼ Converts to Purchase Order (PO) to Vendor
```

---

## 4. How to Launch the Web System
Simply double-click `index.html` to open it in Google Chrome or Microsoft Edge, or right-click `index.html` and select **Open with > Google Chrome**.
