#!/usr/bin/env python3
"""
ERP Inventory Auto-Reorder & Material Requisition (MR) - Model Context Protocol (MCP) Server
Standard: MCP Specification over Stdio Transport
Configured with Operational Aristo & Door Fittings Inventory Dataset
"""

import sys
import json
import datetime
from typing import Any, Dict, List
import re
import csv
import io
import urllib.request

# Operational Daily Inventory DB (9 Active SKUs)
INVENTORY_DB = [
    {
        "item_code": "15-ARISTO-12185",
        "item_description": "Vertical Profile C Champagne ED 5.5mtr CKRU0010",
        "category": "Profile",
        "uom": "Nos",
        "consumption_history_6m": [1050, 980, 1020, 990, 1010, 950],
        "actual_mac": 900.0,
        "lead_time_days": 30,
        "physical_stock": 600.0,
        "pending_po_qty": 0.0,
        "stores_remarks": "Stores to review Actual MAC & LT"
    },
    {
        "item_code": "15-ARISTO-12265",
        "item_description": "Top Frame C Champagne ED 4.6mtr CKRU0004",
        "category": "Profile",
        "uom": "Nos",
        "consumption_history_6m": [260, 240, 255, 245, 250, 250],
        "actual_mac": 225.0,
        "lead_time_days": 30,
        "physical_stock": 200.0,
        "pending_po_qty": 0.0,
        "stores_remarks": "Stores to review Actual MAC & LT"
    },
    {
        "item_code": "15-ARISTO-12235",
        "item_description": "Bottom Frame C Champagne ED 4.6mtr CKRU0006",
        "category": "Profile",
        "uom": "Nos",
        "consumption_history_6m": [260, 240, 255, 245, 250, 250],
        "actual_mac": 225.0,
        "lead_time_days": 30,
        "physical_stock": 200.0,
        "pending_po_qty": 0.0,
        "stores_remarks": "Stores to review Actual MAC & LT"
    },
    {
        "item_code": "15-ARISTO-12240",
        "item_description": "Middle Frame C Champagne ED 4.6mtr CKRU0640",
        "category": "Profile",
        "uom": "Nos",
        "consumption_history_6m": [510, 490, 520, 480, 500, 500],
        "actual_mac": 450.0,
        "lead_time_days": 30,
        "physical_stock": 300.0,
        "pending_po_qty": 0.0,
        "stores_remarks": "Stores to review Actual MAC & LT"
    },
    {
        "item_code": "15-ARISTO-10940",
        "item_description": "Top Track Double C Champagne ED 5.4mtr CKRU0046",
        "category": "Profile",
        "uom": "Nos",
        "consumption_history_6m": [360, 340, 350, 355, 345, 350],
        "actual_mac": 330.0,
        "lead_time_days": 30,
        "physical_stock": 100.0,
        "pending_po_qty": 0.0,
        "stores_remarks": "Stores to review Actual MAC & LT"
    },
    {
        "item_code": "15-ARISTO-10170",
        "item_description": "Bottom Track C Double Champagne 5.4mtr CKRU0504",
        "category": "Profile",
        "uom": "Nos",
        "consumption_history_6m": [360, 340, 350, 355, 345, 350],
        "actual_mac": 330.0,
        "lead_time_days": 30,
        "physical_stock": 100.0,
        "pending_po_qty": 0.0,
        "stores_remarks": "Stores to review Actual MAC & LT"
    },
    {
        "item_code": "25-LOCK-10095",
        "item_description": "Lock Champagne RL804",
        "category": "Lock",
        "uom": "Nos",
        "consumption_history_6m": [520, 480, 510, 490, 500, 500],
        "actual_mac": 450.0,
        "lead_time_days": 60,
        "physical_stock": 500.0,
        "pending_po_qty": 0.0,
        "stores_remarks": "Stores to review Actual MAC & LT"
    },
    {
        "item_code": "16-DRFITTING-10310",
        "item_description": "Hole Cover Champagne AB53",
        "category": "Hardware",
        "uom": "Nos",
        "consumption_history_6m": [310, 290, 305, 295, 300, 300],
        "actual_mac": 280.0,
        "lead_time_days": 30,
        "physical_stock": 1000.0,
        "pending_po_qty": 0.0,
        "stores_remarks": "Stores to review Actual MAC & LT"
    },
    {
        "item_code": "16-DRFITTING-10765",
        "item_description": "Weather Strip Bronze ST9*5-5P5L",
        "category": "Hardware",
        "uom": "Mtr",
        "consumption_history_6m": [7300, 7100, 7250, 7150, 7200, 7200],
        "actual_mac": 6000.0,
        "lead_time_days": 30,
        "physical_stock": 7000.0,
        "pending_po_qty": 0.0,
        "stores_remarks": "Stores to review Actual MAC & LT"
    }
]

MR_REGISTER: List[Dict[str, Any]] = []

def compute_metrics(item: Dict[str, Any]) -> Dict[str, Any]:
    history = item.get("consumption_history_6m", [])
    dynamic_mac = round(sum(history) / len(history), 2) if history else 0.0
    actual_mac = float(item["actual_mac"])
    lead_time = int(item["lead_time_days"])
    
    # 1. Lead Time Demand (LTD) = MAC * (LT / 30)
    ltd = round(actual_mac * (lead_time / 30.0), 2)
    # 2. Safety Stock (SS) = MAC
    ss = round(actual_mac, 2)
    # 3. Re-Order Level (ROL) = LTD + SS
    rol = round(ltd + ss, 2)
    # 4. Re-Order Qty (ROQ) = MAC
    roq = round(actual_mac, 2)
    
    available_stock = round(float(item["physical_stock"]) + float(item.get("pending_po_qty", 0.0)), 2)
    is_critical = available_stock <= rol
    deficit_qty = round(rol - available_stock, 2) if is_critical else 0.0
    variance_pct = round(((actual_mac - dynamic_mac) / dynamic_mac) * 100, 1) if dynamic_mac else 0.0

    return {
        **item,
        "dynamic_mac_6m": dynamic_mac,
        "lead_time_demand": ltd,
        "safety_stock": ss,
        "re_order_level": rol,
        "re_order_qty": roq,
        "available_stock": available_stock,
        "deficit_qty": deficit_qty,
        "variance_pct": variance_pct,
        "is_critical": is_critical,
        "urgency_status": "CRITICAL - ORDER NOW" if is_critical else ("WATCHLIST" if available_stock <= rol * 1.25 else "SUFFICIENT")
    }

def get_tools_list():
    return [
        {
            "name": "get_inventory_status",
            "description": "Lists all SKUs with calculated Dynamic MAC, Stores Actual MAC, Lead Time, LTD, SS, ROL, ROQ, and Reorder urgency.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "filter_status": {
                        "type": "string",
                        "enum": ["ALL", "CRITICAL", "WATCHLIST", "SUFFICIENT"],
                        "description": "Filter by inventory status."
                    }
                }
            }
        },
        {
            "name": "get_item_details",
            "description": "Retrieves comprehensive reorder metrics, formula breakdown, and 6-month historical consumption for a specific item code.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "item_code": {
                        "type": "string",
                        "description": "Unique material code (e.g. 15-ARISTO-12185)"
                    }
                },
                "required": ["item_code"]
            }
        },
        {
            "name": "update_stores_parameters",
            "description": "Updates Stores manual Actual MAC, Lead Time (days), or Physical Stock. Automatically recalculates LTD, SS, ROL, and ROQ.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "item_code": {"type": "string", "description": "Material code"},
                    "actual_mac": {"type": "number", "description": "New Actual MAC"},
                    "lead_time_days": {"type": "integer", "description": "New supplier lead time in days"},
                    "physical_stock": {"type": "number", "description": "New physical stock quantity"}
                },
                "required": ["item_code"]
            }
        },
        {
            "name": "run_auto_mr_generation",
            "description": "Evaluates all inventory items where Available Stock <= ROL and creates sequential Material Requisitions (MR-YYYYMM-XXXX) with Order Qty = Actual MAC.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "department": {
                        "type": "string",
                        "description": "Requisitioning department (default: Stores / Material Planning)"
                    }
                }
            }
        },
        {
            "name": "list_material_requisitions",
            "description": "Lists all generated Auto Material Requisitions with status and expected delivery dates.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "enum": ["ALL", "Pending Approval", "Approved", "PO Issued"],
                        "description": "Filter by MR status"
                    }
                }
            }
        },
        {
            "name": "update_mr_status",
            "description": "Approves a pending MR or converts an approved MR into a Purchase Order (PO-XXXX).",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "mr_number": {"type": "string", "description": "Requisition Number (e.g. MR-202611-0001)"},
                    "status": {"type": "string", "enum": ["Approved", "PO Issued", "Rejected"]},
                    "po_number": {"type": "string", "description": "Vendor PO number (required if status is 'PO Issued')"}
                },
                "required": ["mr_number", "status"]
            }
        },
        {
            "name": "simulate_reorder_formula",
            "description": "Interactive calculator to test formulas: LTD = MAC * (LT / 30), SS = MAC, ROL = LTD + SS, ROQ = MAC.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "mac": {"type": "number", "description": "Monthly Average Consumption"},
                    "lead_time_days": {"type": "integer", "description": "Lead time in days"},
                    "current_stock": {"type": "number", "description": "Current on-hand + open PO stock"}
                },
                "required": ["mac", "lead_time_days", "current_stock"]
            }
        },
        {
            "name": "sync_google_sheet",
            "description": "Live sync Current Stock, Item Code, and Item Name directly from a Google Sheet URL (with 'Anyone with link can view' access).",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "sheet_url": {
                        "type": "string",
                        "description": "Full Google Sheet sharing or viewer URL"
                    }
                },
                "required": ["sheet_url"]
            }
        }
    ]

def handle_call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    global INVENTORY_DB, MR_REGISTER

    if name == "get_inventory_status":
        filter_status = arguments.get("filter_status", "ALL")
        results = [compute_metrics(it) for it in INVENTORY_DB]
        if filter_status == "CRITICAL":
            results = [r for r in results if r["is_critical"]]
        elif filter_status == "WATCHLIST":
            results = [r for r in results if not r["is_critical"] and r["urgency_status"] == "WATCHLIST"]
        elif filter_status == "SUFFICIENT":
            results = [r for r in results if r["urgency_status"] == "SUFFICIENT"]
        return {"content": [{"type": "text", "text": json.dumps(results, indent=2)}]}

    elif name == "get_item_details":
        code = arguments.get("item_code", "").strip().upper()
        item = next((it for it in INVENTORY_DB if it["item_code"].upper() == code), None)
        if not item:
            return {"isError": True, "content": [{"type": "text", "text": f"SKU '{code}' not found in inventory."}]}
        metrics = compute_metrics(item)
        return {"content": [{"type": "text", "text": json.dumps(metrics, indent=2)}]}

    elif name == "update_stores_parameters":
        code = arguments.get("item_code", "").strip().upper()
        item = next((it for it in INVENTORY_DB if it["item_code"].upper() == code), None)
        if not item:
            return {"isError": True, "content": [{"type": "text", "text": f"SKU '{code}' not found."}]}
        
        if "actual_mac" in arguments:
            item["actual_mac"] = float(arguments["actual_mac"])
        if "lead_time_days" in arguments:
            item["lead_time_days"] = int(arguments["lead_time_days"])
        if "physical_stock" in arguments:
            item["physical_stock"] = float(arguments["physical_stock"])

        metrics = compute_metrics(item)
        return {
            "content": [{
                "type": "text",
                "text": f"Updated parameters for {code} successfully!\nRecalculated LTD: {metrics['lead_time_demand']}, SS: {metrics['safety_stock']}, ROL: {metrics['re_order_level']}, ROQ: {metrics['re_order_qty']}. Status: {metrics['urgency_status']}"
            }]
        }

    elif name == "run_auto_mr_generation":
        today = datetime.date.today()
        prefix = f"MR-{today.strftime('%Y%m')}-"
        dept = arguments.get("department", "Stores / Material Planning")
        created = []

        for item in INVENTORY_DB:
            metrics = compute_metrics(item)
            if metrics["is_critical"]:
                exists = any(m["item_code"] == item["item_code"] and m["status"] in ["Pending Approval", "Approved"] for m in MR_REGISTER)
                if not exists:
                    seq = len([m for m in MR_REGISTER if m["mr_number"].startswith(prefix)]) + 1
                    mr_no = f"{prefix}{seq:04d}"
                    deliv_date = today + datetime.timedelta(days=metrics["lead_time_days"])

                    record = {
                        "mr_number": mr_no,
                        "mr_date": today.isoformat(),
                        "department": dept,
                        "item_code": item["item_code"],
                        "item_name": item["item_description"],
                        "stock_at_trigger": metrics["available_stock"],
                        "re_order_level": metrics["re_order_level"],
                        "requisition_qty": metrics["re_order_qty"],
                        "lead_time_days": metrics["lead_time_days"],
                        "expected_delivery_date": deliv_date.isoformat(),
                        "status": "Pending Approval",
                        "notes": f"Auto MR triggered: Stock ({metrics['available_stock']}) <= ROL ({metrics['re_order_level']}). Deficit: {metrics['deficit_qty']}."
                    }
                    MR_REGISTER.append(record)
                    created.append(record)

        return {
            "content": [{
                "type": "text",
                "text": f"Auto MR Evaluation Completed. Generated {len(created)} Material Requisitions:\n" + json.dumps(created, indent=2)
            }]
        }

    elif name == "list_material_requisitions":
        status_filter = arguments.get("status", "ALL")
        recs = MR_REGISTER if status_filter == "ALL" else [m for m in MR_REGISTER if m["status"] == status_filter]
        return {"content": [{"type": "text", "text": json.dumps(recs, indent=2)}]}

    elif name == "update_mr_status":
        mr_no = arguments.get("mr_number")
        new_status = arguments.get("status")
        po_no = arguments.get("po_number")

        mr = next((m for m in MR_REGISTER if m["mr_number"] == mr_no), None)
        if not mr:
            return {"isError": True, "content": [{"type": "text", "text": f"MR '{mr_no}' not found."}]}

        mr["status"] = new_status
        if po_no:
            mr["po_number"] = po_no
            item = next((it for it in INVENTORY_DB if it["item_code"] == mr["item_code"]), None)
            if item:
                item["pending_po_qty"] = item.get("pending_po_qty", 0.0) + mr["requisition_qty"]

        return {"content": [{"type": "text", "text": f"MR {mr_no} status updated to '{new_status}'."}]}

    elif name == "simulate_reorder_formula":
        mac = float(arguments.get("mac", 0.0))
        lt = int(arguments.get("lead_time_days", 0))
        stock = float(arguments.get("current_stock", 0.0))

        ltd = round(mac * (lt / 30.0), 2)
        ss = round(mac, 2)
        rol = round(ltd + ss, 2)
        roq = round(mac, 2)
        is_reorder = stock <= rol

        res = {
            "inputs": {"actual_mac": mac, "lead_time_days": lt, "current_stock": stock},
            "formula_calculations": {
                "lead_time_demand": f"LTD = {mac} * ({lt} / 30) = {ltd}",
                "safety_stock": f"SS = {mac} = {ss}",
                "re_order_level": f"ROL = {ltd} + {ss} = {rol}",
                "re_order_qty": f"ROQ = {mac} = {roq}"
            },
            "reorder_triggered": is_reorder,
            "conclusion": f"Stock ({stock}) <= ROL ({rol}) -> TRIGGER AUTO MR FOR {roq} UNITS" if is_reorder else f"Stock ({stock}) > ROL ({rol}) -> STOCK ADEQUATE"
        }
        return {"content": [{"type": "text", "text": json.dumps(res, indent=2)}]}

    elif name == "sync_google_sheet":
        sheet_url = arguments.get("sheet_url", "").strip()
        if not sheet_url:
            return {"isError": True, "content": [{"type": "text", "text": "Missing sheet_url parameter."}]}
        
        m = re.search(r"/spreadsheets/d/([a-zA-Z0-9-_]+)", sheet_url)
        if not m:
            return {"isError": True, "content": [{"type": "text", "text": "Invalid Google Sheet URL format."}]}
        sheet_id = m.group(1)
        gid_m = re.search(r"[#&?]gid=([0-9]+)", sheet_url)
        gid = gid_m.group(1) if gid_m else None
        
        csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv"
        if gid:
            csv_url += f"&gid={gid}"
            
        try:
            req = urllib.request.Request(csv_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                csv_text = resp.read().decode("utf-8", errors="replace")
                
            reader = csv.reader(io.StringIO(csv_text))
            rows = list(reader)
            if len(rows) < 2:
                return {"isError": True, "content": [{"type": "text", "text": "Google Sheet is empty or missing data rows."}]}
                
            headers = [h.strip().upper() for h in rows[0]]
            def find_c(*keys):
                for i, h in enumerate(headers):
                    if any(k in h for k in keys):
                        return i
                return -1
                
            code_col = find_c("ITEM CODE", "ITEMCODE", "CODE", "SKU", "PART NO", "ITEM")
            name_col = find_c("ITEM NAME", "DESCRIPTION", "NAME", "ITEM DESC")
            stock_col = find_c("CURRENT STOCK", "PHYSICAL STOCK", "STOCK", "QTY", "QUANTITY", "ON HAND")
            mac_col = find_c("ACTUAL MAC", "MAC", "MONTHLY CONSUMPTION")
            lt_col = find_c("LEAD TIME", "LT DAYS", "DAYS")
            
            if code_col == -1 or stock_col == -1:
                return {"isError": True, "content": [{"type": "text", "text": f"Google Sheet missing Item Code or Current Stock column. Found: {headers}"}]}
                
            updated = 0
            for r in rows[1:]:
                if len(r) <= code_col:
                    continue
                code = r[code_col].strip()
                if not code:
                    continue
                raw_stock = r[stock_col].replace(",", "").strip() if len(r) > stock_col else "0"
                try:
                    stock_val = float(raw_stock)
                except ValueError:
                    stock_val = 0.0
                    
                item = next((it for it in INVENTORY_DB if it["item_code"].upper() == code.upper()), None)
                if item:
                    item["physical_stock"] = stock_val
                    if name_col != -1 and len(r) > name_col and r[name_col].strip():
                        item["item_description"] = r[name_col].strip()
                    if mac_col != -1 and len(r) > mac_col and r[mac_col].strip():
                        try: item["actual_mac"] = float(r[mac_col].replace(",", ""))
                        except ValueError: pass
                    if lt_col != -1 and len(r) > lt_col and r[lt_col].strip():
                        try: item["lead_time_days"] = int(float(r[lt_col].replace(",", "")))
                        except ValueError: pass
                    updated += 1
            
            return {
                "content": [{
                    "type": "text",
                    "text": f"Successfully synced {updated} items from Google Sheet! Live inventory database updated and re-evaluated."
                }]
            }
        except Exception as e:
            return {"isError": True, "content": [{"type": "text", "text": f"Failed to sync Google Sheet: {str(e)}. Ensure 'Anyone with the link can view' is enabled."}]}

    return {"isError": True, "content": [{"type": "text", "text": f"Unknown tool: {name}"}]}

def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            req_id = req.get("id")
            method = req.get("method")
            params = req.get("params", {})

            if method == "initialize":
                res = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "serverInfo": {
                            "name": "erp-auto-reorder-mcp",
                            "version": "1.0.0"
                        },
                        "capabilities": {
                            "tools": {}
                        }
                    }
                }
            elif method == "tools/list":
                res = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "tools": get_tools_list()
                    }
                }
            elif method == "tools/call":
                tool_name = params.get("name")
                tool_args = params.get("arguments", {})
                tool_result = handle_call_tool(tool_name, tool_args)
                res = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": tool_result
                }
            else:
                res = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method {method} not found"}
                }

            sys.stdout.write(json.dumps(res) + "\n")
            sys.stdout.flush()
        except Exception as e:
            err_res = {
                "jsonrpc": "2.0",
                "id": req.get("id") if 'req' in locals() else None,
                "error": {"code": -32603, "message": str(e)}
            }
            sys.stdout.write(json.dumps(err_res) + "\n")
            sys.stdout.flush()

if __name__ == "__main__":
    main()
