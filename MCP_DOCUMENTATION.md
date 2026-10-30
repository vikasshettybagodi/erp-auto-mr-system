# Model Context Protocol (MCP) Server for ERP Auto-Reorder & Auto MR

## 1. Overview

The **ERP Auto-Reorder MCP Server** connects your inventory replenishment engine directly to AI assistants (including **Google Antigravity**, **Claude Desktop**, **Cursor**, and other MCP-compatible clients).

It allows an AI agent to inspect real-time SKU stock levels, evaluate consumption variances, recalculate reorder formulas ($LTD$, $SS$, $ROL$, $ROQ$), and trigger official **Material Requisitions (MRs)** conversationally.

---

## 2. Tools Exposed by the MCP Server

The server registers **7 specialized procurement tools**:

| Tool Name | Parameters | Purpose |
| :--- | :--- | :--- |
| **`get_inventory_status`** | `filter_status`: `"ALL"`, `"CRITICAL"`, `"WATCHLIST"`, `"SUFFICIENT"` | Returns all SKUs with calculated Dynamic MAC, Actual MAC, LT, LTD, SS, ROL, ROQ, and reorder urgency. |
| **`get_item_details`** | `item_code`: e.g. `"RM-STL-304"` | Returns detailed formula breakdown and 6-month historical consumption data. |
| **`update_stores_parameters`** | `item_code`, `actual_mac`, `lead_time_days`, `physical_stock` | Updates Stores manual values and recalculates LTD, SS, ROL, and ROQ immediately. |
| **`run_auto_mr_generation`** | `department`: optional string | Evaluates inventory: any item where $\text{Available Stock} \le \text{ROL}$ gets an Auto MR (`MR-YYYYMM-XXXX`) for $\text{ROQ} = \text{Actual MAC}$. |
| **`list_material_requisitions`**| `status`: `"ALL"`, `"Pending Approval"`, `"Approved"`, `"PO Issued"` | Lists active MR register records. |
| **`update_mr_status`** | `mr_number`, `status`, `po_number` | Approves an MR or converts it to a Purchase Order (`PO-XXXX`). |
| **`simulate_reorder_formula`** | `mac`, `lead_time_days`, `current_stock` | Interactive test calculator for testing formula behavior on hypothetical numbers. |

---

## 3. Mathematical Formulas Executed by MCP Tools

Every tool calculation strictly enforces your formulas:
1. **Dynamic MAC (6M Avg)**: $\frac{1}{6}\sum_{i=1}^{6} C_{-i}$ (Moving dynamic issue average).
2. **Actual MAC**: Stores manual entry; master baseline.
3. **Lead Time Demand (LTD)**: $\text{Actual MAC} \times \left(\frac{\text{LT}}{30}\right)$
4. **Safety Stock (SS)**: $\text{Actual MAC}$
5. **Re-Order Level (ROL)**: $\text{LTD} + \text{SS}$
6. **Re-Order Quantity (ROQ)**: $\text{Actual MAC}$
7. **Order Frequency**: 1 Month
8. **Auto MR Condition**: $\text{Available Stock} \le \text{ROL}$

---

## 4. How to Configure & Connect

### A. In Google Antigravity
Add the configuration to `~/.gemini/config/mcp_config.json`:
```json
{
  "mcpServers": {
    "erp-reorder-engine": {
      "command": "python",
      "args": [
        "C:\\Users\\Vikas\\OneDrive\\Desktop\\Antigravity Code\\Automation of MR for Procurement\\mcp_server.py"
      ]
    }
  }
}
```

### B. In Claude Desktop
Open `%APPDATA%\Claude\claude_desktop_config.json` and paste:
```json
{
  "mcpServers": {
    "erp-reorder-engine": {
      "command": "python",
      "args": [
        "C:\\Users\\Vikas\\OneDrive\\Desktop\\Antigravity Code\\Automation of MR for Procurement\\mcp_server.py"
      ]
    }
  }
}
```

*(If you prefer Node.js, replace `python` with `node` and target `mcp_server.js`)*.

---

## 5. Example Conversational Prompts for AI

Once connected, you can ask the AI:

* *"Which items in my inventory are currently below their Re-Order Level (ROL)?"*
  $\rightarrow$ The AI calls `get_inventory_status(filter_status="CRITICAL")`.
* *"Stores updated the Actual MAC of RM-STL-304 to 180 and lead time to 20 days. Please update it."*
  $\rightarrow$ The AI calls `update_stores_parameters` and reports the new ROL and ROQ.
* *"Run the Auto MR generator and show me all requisitions created."*
  $\rightarrow$ The AI calls `run_auto_mr_generation` and returns the generated `MR-202610-XXXX` list.
* *"Approve requisition MR-202610-0001 and issue PO-9812 to the vendor."*
  $\rightarrow$ The AI calls `update_mr_status(mr_number="MR-202610-0001", status="PO Issued", po_number="PO-9812")`.
