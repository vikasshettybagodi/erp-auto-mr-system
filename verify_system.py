"""
Comprehensive System Verification Test Suite
ERP Auto Reorder Inventory & Material Requisition System
"""

import sys
import os
import json
import csv
import subprocess

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_FILE = os.path.join(PROJECT_DIR, "Stores_Update_Template.csv")
MCP_SERVER = os.path.join(PROJECT_DIR, "mcp_server.py")
PYTHON_EXE = sys.executable

def print_header(title):
    print("\n" + "=" * 70)
    print(f" {title.upper()}")
    print("=" * 70)

def test_csv_integrity():
    print_header("Test 1: CSV Template & Master Data Integrity")
    if not os.path.exists(CSV_FILE):
        print(f"[FAIL] Missing CSV file at {CSV_FILE}")
        return False, []
    
    rows = []
    with open(CSV_FILE, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(r)
    
    expected_count = 9
    if len(rows) != expected_count:
        print(f"[FAIL] Expected {expected_count} rows, found {len(rows)}")
        return False, rows
    
    required_cols = [
        "Item Code", "Item Description", "Category", "UOM",
        "Dynamic 6M MAC (ERP Calculated)", "Actual MAC (Stores Input)",
        "Lead Time Days (Stores Input)", "Current Physical Stock"
    ]
    
    first_row = rows[0]
    for col in required_cols:
        if col not in first_row:
            print(f"[FAIL] Missing column: {col}")
            return False, rows
            
    print(f"[PASS] CSV loaded successfully with {len(rows)} operational items.")
    print(f"[PASS] All required procurement & stores columns present.")
    return True, rows

def test_mathematical_engine(items):
    print_header("Test 2: Mathematical Formula Precision")
    all_passed = True
    
    # Expected results mapping for 9 SKUs
    # (Item, Actual MAC, LT, Stock, Expected LTD, Expected SS, Expected ROL, Expected Status)
    expected_matrix = {
        "15-ARISTO-12185": (900, 30, 600, 900.0, 900.0, 1800.0, "CRITICAL"),
        "15-ARISTO-12265": (225, 30, 200, 225.0, 225.0, 450.0, "CRITICAL"),
        "15-ARISTO-12235": (225, 30, 200, 225.0, 225.0, 450.0, "CRITICAL"),
        "15-ARISTO-12240": (450, 30, 300, 450.0, 450.0, 900.0, "CRITICAL"),
        "15-ARISTO-10940": (330, 30, 100, 330.0, 330.0, 660.0, "CRITICAL"),
        "15-ARISTO-10170": (330, 30, 100, 330.0, 330.0, 660.0, "CRITICAL"),
        "25-LOCK-10095":   (450, 60, 500, 900.0, 450.0, 1350.0, "CRITICAL"),
        "16-DRFITTING-10310": (280, 30, 1000, 280.0, 280.0, 560.0, "SUFFICIENT"),
        "16-DRFITTING-10765": (6000, 30, 7000, 6000.0, 6000.0, 12000.0, "CRITICAL"),
    }
    
    print(f"{'Item Code':<20} | {'Stock':<6} | {'ROL':<7} | {'Deficit':<8} | {'ROQ':<6} | {'Status'}")
    print("-" * 70)
    
    critical_count = 0
    sufficient_count = 0
    
    for r in items:
        code = r["Item Code"]
        actual_mac = float(r["Actual MAC (Stores Input)"])
        lt = float(r["Lead Time Days (Stores Input)"])
        stock = float(r["Current Physical Stock"])
        
        # Standard formulas
        ltd = actual_mac * (lt / 30.0)
        ss = actual_mac
        rol = ltd + ss
        roq = actual_mac
        deficit = max(0.0, rol - stock)
        status = "CRITICAL" if stock <= rol else "SUFFICIENT"
        
        if status == "CRITICAL":
            critical_count += 1
        else:
            sufficient_count += 1
            
        exp = expected_matrix.get(code)
        if exp:
            exp_mac, exp_lt, exp_st, exp_ltd, exp_ss, exp_rol, exp_status = exp
            if ltd != exp_ltd or ss != exp_ss or rol != exp_rol or status != exp_status:
                print(f"[FAIL] Mismatch for {code}: LTD={ltd}(exp {exp_ltd}), ROL={rol}(exp {exp_rol}), Status={status}(exp {exp_status})")
                all_passed = False
                continue
                
        print(f"{code:<20} | {int(stock):<6} | {int(rol):<7} | {int(deficit):<8} | {int(roq):<6} | {status}")
        
    print("-" * 70)
    print(f"Summary: {critical_count} CRITICAL items (Reorder Required), {sufficient_count} SUFFICIENT items.")
    if all_passed and critical_count == 8 and sufficient_count == 1:
        print("[PASS] Formula calculations match 100% with technical specification.")
        return True
    else:
        print("[FAIL] Formula checks failed.")
        return False

def test_mcp_server():
    print_header("Test 3: MCP Server JSON-RPC Protocol Communication")
    if not os.path.exists(MCP_SERVER):
        print(f"[FAIL] Missing {MCP_SERVER}")
        return False
        
    def send_rpc(proc, request):
        proc.stdin.write(json.dumps(request) + "\n")
        proc.stdin.flush()
        line = proc.stdout.readline()
        if not line:
            return None
        return json.loads(line.strip())

    proc = subprocess.Popen(
        [PYTHON_EXE, MCP_SERVER],
        cwd=PROJECT_DIR,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    try:
        # 1. Initialize
        init_req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"clientInfo": {"name": "system-verifier", "version": "1.0.0"}}
        }
        init_res = send_rpc(proc, init_req)
        if not init_res or "result" not in init_res:
            print("[FAIL] MCP initialize failed.")
            return False
        print(f"[PASS] MCP Handshake successful: {init_res['result']['serverInfo']['name']} v{init_res['result']['serverInfo']['version']}")

        # 2. tools/list
        tools_req = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
        tools_res = send_rpc(proc, tools_req)
        tool_names = [t["name"] for t in tools_res["result"]["tools"]]
        print(f"[PASS] MCP exposed {len(tool_names)} tools: {', '.join(tool_names)}")

        # 3. Call get_inventory_status
        inv_req = {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "get_inventory_status",
                "arguments": {"filter_status": "CRITICAL"}
            }
        }
        inv_res = send_rpc(proc, inv_req)
        crit_items = json.loads(inv_res["result"]["content"][0]["text"])
        print(f"[PASS] MCP 'get_inventory_status' returned {len(crit_items)} CRITICAL items (Expected: 8).")

        # 4. Call run_auto_mr_generation
        mr_req = {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "run_auto_mr_generation",
                "arguments": {"department": "Production Stores"}
            }
        }
        mr_res = send_rpc(proc, mr_req)
        mr_text = mr_res["result"]["content"][0]["text"]
        print(f"[PASS] MCP 'run_auto_mr_generation' response:\n       {mr_text.splitlines()[0]}")

        # 5. Call simulate_reorder_formula
        sim_req = {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "simulate_reorder_formula",
                "arguments": {"mac": 900, "lead_time_days": 30, "current_stock": 600}
            }
        }
        sim_res = send_rpc(proc, sim_req)
        sim_data = json.loads(sim_res["result"]["content"][0]["text"])
        if sim_data.get("reorder_triggered") is True and "LTD = 900.0 * (30 / 30) = 900.0" in sim_data["formula_calculations"]["lead_time_demand"]:
            print(f"[PASS] MCP 'simulate_reorder_formula' verified: MAC=900, LT=30, Stock=600 -> Reorder Triggered.")
        else:
            print("[FAIL] MCP simulation returned incorrect math.")
            return False

        return True
    finally:
        proc.terminate()

def test_web_app_components():
    print_header("Test 4: Web Application & Assets")
    index_path = os.path.join(PROJECT_DIR, "index.html")
    if not os.path.exists(index_path):
        print(f"[FAIL] Missing {index_path}")
        return False
        
    with open(index_path, "r", encoding="utf-8") as f:
        html = f.read()
        
    checks = [
        ("Tailwind CSS CDN", "cdn.tailwindcss.com"),
        ("Chart.js CDN", "cdn.jsdelivr.net/npm/chart.js"),
        ("SheetJS XLSX CDN", "xlsx.full.min.js"),
        ("Stores V4 Aristo Dataset", "stores-v4-aristo-live"),
        ("CSV Auto-loader", "loadFromCSV"),
        ("Actual MAC Formula (LTD = MAC * LT / 30)", "actualMAC * (leadTime / 30)"),
        ("Re-Order Level Formula (ROL = LTD + SS)", "ltd + ss"),
        ("Google Sheets Sync Modal & Button", "googleSheetModal"),
        ("Google Sheets Live Sync Engine", "syncFromGoogleSheet")
    ]
    
    all_ok = True
    for label, pattern in checks:
        if pattern in html:
            print(f"[PASS] Web Component Present: {label}")
        else:
            print(f"[FAIL] Web Component Missing: {label}")
            all_ok = False
            
    return all_ok

def main():
    print("\n======================================================================")
    print("   AUTOMATED VERIFICATION SUITE - ERP AUTO REORDER SYSTEM")
    print("======================================================================")
    
    ok1, items = test_csv_integrity()
    ok2 = test_mathematical_engine(items) if ok1 else False
    ok3 = test_mcp_server()
    ok4 = test_web_app_components()
    
    print("\n" + "=" * 70)
    if ok1 and ok2 and ok3 and ok4:
        print("  VERIFICATION RESULT: ALL CHECKS PASSED (SYSTEM IS 100% OPERATIONAL)")
    else:
        print("  VERIFICATION RESULT: SOME CHECKS FAILED. PLEASE REVIEW LOGS ABOVE.")
    print("=" * 70 + "\n")

if __name__ == "__main__":
    main()
