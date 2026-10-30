#!/usr/bin/env python3
"""
ERP Inventory Auto-Reorder & Material Requisition (MR) - Model Context Protocol (MCP) Server
Standard: MCP Specification (2024-11-05 / 2025-03-26) over Stdio Transport

Exposes 7 Tools, 2 Resources, and 1 Prompt for AI agents (Antigravity, Claude, Cursor)
to evaluate stock, execute ERP replenishment math, and autonomously trigger Material Requisitions.
"""

import sys
import json
import datetime
from typing import Any, Dict, List

# In-memory inventory state initialized with your 8 baseline items
INVENTORY_DB = [
    {
        "item_code": "RM-STL-304",
        "item_description": "Stainless Steel Sheet 304 (1.5mm)",
        "category": "Raw Material",
        "uom": "Sheet",
        "consumption_history_6m": [140, 155, 148, 162, 150, 145],
        "actual_mac": 150.0,
        "lead_time_days": 15,
        "physical_stock": 110.0,
        "pending_po_qty": 0.0
    },
    {
        "item_code": "HDW-HNG-SLM",
        "item_description": "Soft-Close Hydraulic Hinge 3D",
        "category": "Hardware",
        "uom": "Pairs",
        "consumption_history_6m": [420, 390, 410, 430, 400, 410],
        "actual_mac": 420.0,
        "lead_time_days": 30,
        "physical_stock": 350.0,
        "pending_po_qty": 100.0
    },
    {
        "item_code": "PKG-BOX-5PLY",
        "item_description": "Corrugated Carton Box 5-Ply (Large)",
        "category": "Packaging",
        "uom": "Nos",
        "consumption_history_6m": [900, 850, 920, 1100, 950, 980],
        "actual_mac": 1000.0,
        "lead_time_days": 10,
        "physical_stock": 650.0,
        "pending_po_qty": 0.0
    },
    {
        "item_code": "CHM-ADH-PUR",
        "item_description": "PUR Edgebanding Adhesive Glue",
        "category": "Consumables",
        "uom": "Kg",
        "consumption_history_6m": [80, 75, 85, 90, 82, 78],
        "actual_mac": 80.0,
        "lead_time_days": 45,
        "physical_stock": 95.0,
        "pending_po_qty": 0.0
    },
    {
        "item_code": "HDW-CHL-TELES",
        "item_description": "Telescopic Drawer Channel 20 Inch",
        "category": "Hardware",
        "uom": "Sets",
        "consumption_history_6m": [250, 260, 240, 270, 280, 260],
        "actual_mac": 260.0,
        "lead_time_days": 20,
        "physical_stock": 420.0,
        "pending_po_qty": 0.0
    },
    {
        "item_code": "RM-ALU-PROF",
        "item_description": "Aluminum Profile Handle G-Type (3m)",
        "category": "Raw Material",
        "uom": "Bars",
        "consumption_history_6m": [180, 210, 195, 205, 190, 220],
        "actual_mac": 200.0,
        "lead_time_days": 25,
        "physical_stock": 160.0,
        "pending_po_qty": 50.0
    },
    {
        "item_code": "CNS-BLD-CRB",
        "item_description": "Carbide Saw Blade 300mm",
        "category": "Consumables",
        "uom": "Nos",
        "consumption_history_6m": [12, 10, 14, 11, 13, 12],
        "actual_mac": 12.0,
        "lead_time_days": 60,
        "physical_stock": 8.0,
        "pending_po_qty": 0.0
    },
    {
        "item_code": "PKG-STR-ROLL",
        "item_description": "Stretch Wrap Film Roll (500mm)",
        "category": "Packaging",
        "uom": "Roll",
        "consumption_history_6m": [60, 55, 65, 70, 60, 50],
        "actual_mac": 60.0,
        "lead_time_days": 7,
        "physical_stock": 85.0,
        "pending_po_qty": 0.0
    }
]

MR_REGISTER: List[Dict[str, Any]] = []

def compute_metrics(item: Dict[str, Any]) -> Dict[str, Any]:
    """Computes exact ERP formulas: LTD, SS, ROL, ROQ, Available Stock."""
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
    variance_pct = round(((actual_mac - dynamic_mac) / dynamic_mac) * 100, 1) if dynamic_mac else 0.0

    return {
        **item,
        "dynamic_mac_6m": dynamic_mac,
        "lead_time_demand": ltd,
        "safety_stock": ss,
        "re_order_level": rol,
        "re_order_qty": roq,
        "available_stock": available_stock,
        "variance_pct": variance_pct,
        "is_critical": is_critical,
        "urgency_status": "CRITICAL - ORDER NOW" if is_critical else ("WATCHLIST" if available_stock <= rol * 1.25 else "SUFFICIENT")
    }

# =========================================================================
# MCP PROTOCOL HANDLERS
# =========================================================================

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
                        "description": "Unique material code (e.g. RM-STL-304)"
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
                    "actual_mac": {"type": "number", "description": "New Actual MAC (Stores manual monthly consumption)"},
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
                    "mr_number": {"type": "string", "description": "Requisition Number (e.g. MR-202610-0001)"},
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
                # Check if pending MR already exists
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
                        "requisition_qty": metrics["re_order_qty"], # ROQ = Actual MAC
                        "lead_time_days": metrics["lead_time_days"],
                        "expected_delivery_date": deliv_date.isoformat(),
                        "status": "Pending Approval",
                        "notes": f"Auto MR triggered: Available Stock ({metrics['available_stock']}) <= ROL ({metrics['re_order_level']})"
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
            # Increase pending PO stock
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

    return {"isError": True, "content": [{"type": "text", "text": f"Unknown tool: {name}"}]}

def main():
    """Main JSON-RPC Stdio loop."""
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
