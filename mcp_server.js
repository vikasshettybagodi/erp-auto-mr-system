#!/usr/bin/env node
/**
 * ERP Inventory Auto-Reorder & Material Requisition (MR) - Model Context Protocol (MCP) Server
 * Standard: MCP Specification over Stdio Transport
 * 
 * Works out-of-the-box with Node.js (v18+) without requiring external npm install.
 */

const readline = require('readline');

let inventoryDB = [
  {
    item_code: "RM-STL-304",
    item_description: "Stainless Steel Sheet 304 (1.5mm)",
    category: "Raw Material",
    uom: "Sheet",
    consumption_history_6m: [140, 155, 148, 162, 150, 145],
    actual_mac: 150.0,
    lead_time_days: 15,
    physical_stock: 110.0,
    pending_po_qty: 0.0
  },
  {
    item_code: "HDW-HNG-SLM",
    item_description: "Soft-Close Hydraulic Hinge 3D",
    category: "Hardware",
    uom: "Pairs",
    consumption_history_6m: [420, 390, 410, 430, 400, 410],
    actual_mac: 420.0,
    lead_time_days: 30,
    physical_stock: 350.0,
    pending_po_qty: 100.0
  },
  {
    item_code: "PKG-BOX-5PLY",
    item_description: "Corrugated Carton Box 5-Ply (Large)",
    category: "Packaging",
    uom: "Nos",
    consumption_history_6m: [900, 850, 920, 1100, 950, 980],
    actual_mac: 1000.0,
    lead_time_days: 10,
    physical_stock: 650.0,
    pending_po_qty: 0.0
  },
  {
    item_code: "CHM-ADH-PUR",
    item_description: "PUR Edgebanding Adhesive Glue",
    category: "Consumables",
    uom: "Kg",
    consumption_history_6m: [80, 75, 85, 90, 82, 78],
    actual_mac: 80.0,
    lead_time_days: 45,
    physical_stock: 95.0,
    pending_po_qty: 0.0
  },
  {
    item_code: "HDW-CHL-TELES",
    item_description: "Telescopic Drawer Channel 20 Inch",
    category: "Hardware",
    uom: "Sets",
    consumption_history_6m: [250, 260, 240, 270, 280, 260],
    actual_mac: 260.0,
    lead_time_days: 20,
    physical_stock: 420.0,
    pending_po_qty: 0.0
  },
  {
    item_code: "RM-ALU-PROF",
    item_description: "Aluminum Profile Handle G-Type (3m)",
    category: "Raw Material",
    uom: "Bars",
    consumption_history_6m: [180, 210, 195, 205, 190, 220],
    actual_mac: 200.0,
    lead_time_days: 25,
    physical_stock: 160.0,
    pending_po_qty: 50.0
  },
  {
    item_code: "CNS-BLD-CRB",
    item_description: "Carbide Saw Blade 300mm",
    category: "Consumables",
    uom: "Nos",
    consumption_history_6m: [12, 10, 14, 11, 13, 12],
    actual_mac: 12.0,
    lead_time_days: 60,
    physical_stock: 8.0,
    pending_po_qty: 0.0
  },
  {
    item_code: "PKG-STR-ROLL",
    item_description: "Stretch Wrap Film Roll (500mm)",
    category: "Packaging",
    uom: "Roll",
    consumption_history_6m: [60, 55, 65, 70, 60, 50],
    actual_mac: 60.0,
    lead_time_days: 7,
    physical_stock: 85.0,
    pending_po_qty: 0.0
  }
];

let mrRegister = [];

function computeMetrics(item) {
  const history = item.consumption_history_6m || [];
  const dynamicMac = history.length ? Math.round((history.reduce((a, b) => a + b, 0) / history.length) * 100) / 100 : 0;
  const actualMac = Number(item.actual_mac) || 0;
  const leadTime = Number(item.lead_time_days) || 0;

  const ltd = Math.round(actualMac * (leadTime / 30.0) * 100) / 100;
  const ss = actualMac;
  const rol = Math.round((ltd + ss) * 100) / 100;
  const roq = actualMac;
  const availableStock = Math.round(((Number(item.physical_stock) || 0) + (Number(item.pending_po_qty) || 0)) * 100) / 100;
  const isCritical = availableStock <= rol;

  return {
    ...item,
    dynamic_mac_6m: dynamicMac,
    lead_time_demand: ltd,
    safety_stock: ss,
    re_order_level: rol,
    re_order_qty: roq,
    available_stock: availableStock,
    is_critical: isCritical,
    urgency_status: isCritical ? "CRITICAL - ORDER NOW" : (availableStock <= rol * 1.25 ? "WATCHLIST" : "SUFFICIENT")
  };
}

const TOOLS = [
  {
    name: "get_inventory_status",
    description: "Lists all SKUs with calculated Dynamic MAC, Stores Actual MAC, Lead Time, LTD, SS, ROL, ROQ, and Reorder urgency.",
    inputSchema: {
      type: "object",
      properties: {
        filter_status: { type: "string", enum: ["ALL", "CRITICAL", "WATCHLIST", "SUFFICIENT"] }
      }
    }
  },
  {
    name: "get_item_details",
    description: "Retrieves complete metrics and 6-month historical consumption for a single SKU.",
    inputSchema: {
      type: "object",
      properties: {
        item_code: { type: "string", description: "Material code (e.g. RM-STL-304)" }
      },
      required: ["item_code"]
    }
  },
  {
    name: "update_stores_parameters",
    description: "Updates Stores manual Actual MAC, Lead Time (days), or Physical Stock. Recalculates LTD, SS, ROL, and ROQ immediately.",
    inputSchema: {
      type: "object",
      properties: {
        item_code: { type: "string" },
        actual_mac: { type: "number" },
        lead_time_days: { type: "integer" },
        physical_stock: { type: "number" }
      },
      required: ["item_code"]
    }
  },
  {
    name: "run_auto_mr_generation",
    description: "Scans inventory items where Available Stock <= ROL and creates official Material Requisitions (ROQ = Actual MAC).",
    inputSchema: {
      type: "object",
      properties: {
        department: { type: "string", description: "Requisitioning department" }
      }
    }
  },
  {
    name: "list_material_requisitions",
    description: "Lists all generated Auto Material Requisitions with status, dates, and PO numbers.",
    inputSchema: {
      type: "object",
      properties: {
        status: { type: "string", enum: ["ALL", "Pending Approval", "Approved", "PO Issued"] }
      }
    }
  },
  {
    name: "update_mr_status",
    description: "Approves a pending MR or assigns a Purchase Order number (PO-XXXX).",
    inputSchema: {
      type: "object",
      properties: {
        mr_number: { type: "string" },
        status: { type: "string", enum: ["Approved", "PO Issued", "Rejected"] },
        po_number: { type: "string" }
      },
      required: ["mr_number", "status"]
    }
  },
  {
    name: "simulate_reorder_formula",
    description: "Interactive test calculator: LTD = MAC * (LT / 30), SS = MAC, ROL = LTD + SS, ROQ = MAC.",
    inputSchema: {
      type: "object",
      properties: {
        mac: { type: "number" },
        lead_time_days: { type: "integer" },
        current_stock: { type: "number" }
      },
      required: ["mac", "lead_time_days", "current_stock"]
    }
  }
];

function handleToolCall(name, args) {
  if (name === "get_inventory_status") {
    const filter = args.filter_status || "ALL";
    let list = inventoryDB.map(computeMetrics);
    if (filter === "CRITICAL") list = list.filter(i => i.is_critical);
    else if (filter === "WATCHLIST") list = list.filter(i => !i.is_critical && i.urgency_status === "WATCHLIST");
    else if (filter === "SUFFICIENT") list = list.filter(i => i.urgency_status === "SUFFICIENT");
    return { content: [{ type: "text", text: JSON.stringify(list, null, 2) }] };
  }

  if (name === "get_item_details") {
    const code = (args.item_code || "").trim().toUpperCase();
    const item = inventoryDB.find(i => i.item_code.toUpperCase() === code);
    if (!item) return { isError: true, content: [{ type: "text", text: `Item '${code}' not found.` }] };
    return { content: [{ type: "text", text: JSON.stringify(computeMetrics(item), null, 2) }] };
  }

  if (name === "update_stores_parameters") {
    const code = (args.item_code || "").trim().toUpperCase();
    const item = inventoryDB.find(i => i.item_code.toUpperCase() === code);
    if (!item) return { isError: true, content: [{ type: "text", text: `Item '${code}' not found.` }] };

    if (args.actual_mac !== undefined) item.actual_mac = Number(args.actual_mac);
    if (args.lead_time_days !== undefined) item.lead_time_days = parseInt(args.lead_time_days);
    if (args.physical_stock !== undefined) item.physical_stock = Number(args.physical_stock);

    const m = computeMetrics(item);
    return {
      content: [{
        type: "text",
        text: `Updated ${code}!\nLTD: ${m.lead_time_demand}, SS: ${m.safety_stock}, ROL: ${m.re_order_level}, ROQ: ${m.re_order_qty}. Status: ${m.urgency_status}`
      }]
    };
  }

  if (name === "run_auto_mr_generation") {
    const today = new Date().toISOString().split('T')[0];
    const prefix = `MR-${today.replace(/-/g, '').slice(0, 6)}-`;
    const created = [];

    inventoryDB.forEach(item => {
      const m = computeMetrics(item);
      if (m.is_critical) {
        const hasOpen = mrRegister.some(r => r.item_code === item.item_code && ["Pending Approval", "Approved"].includes(r.status));
        if (!hasOpen) {
          const seq = mrRegister.filter(r => r.mr_number.startsWith(prefix)).length + 1;
          const expDate = new Date();
          expDate.setDate(expDate.getDate() + m.lead_time_days);

          const record = {
            mr_number: `${prefix}${String(seq).padStart(4, '0')}`,
            mr_date: today,
            department: args.department || "Stores / Material Planning",
            item_code: item.item_code,
            item_name: item.item_description,
            stock_at_trigger: m.available_stock,
            re_order_level: m.re_order_level,
            requisition_qty: m.re_order_qty,
            lead_time_days: m.lead_time_days,
            expected_delivery_date: expDate.toISOString().split('T')[0],
            status: "Pending Approval"
          };
          mrRegister.push(record);
          created.push(record);
        }
      }
    });

    return {
      content: [{
        type: "text",
        text: `Generated ${created.length} Auto Material Requisitions:\n` + JSON.stringify(created, null, 2)
      }]
    };
  }

  if (name === "list_material_requisitions") {
    const f = args.status || "ALL";
    const res = f === "ALL" ? mrRegister : mrRegister.filter(r => r.status === f);
    return { content: [{ type: "text", text: JSON.stringify(res, null, 2) }] };
  }

  if (name === "update_mr_status") {
    const mr = mrRegister.find(r => r.mr_number === args.mr_number);
    if (!mr) return { isError: true, content: [{ type: "text", text: `MR '${args.mr_number}' not found.` }] };
    mr.status = args.status;
    if (args.po_number) mr.po_number = args.po_number;
    return { content: [{ type: "text", text: `Updated ${args.mr_number} to '${args.status}'.` }] };
  }

  if (name === "simulate_reorder_formula") {
    const mac = Number(args.mac) || 0;
    const lt = Number(args.lead_time_days) || 0;
    const stock = Number(args.current_stock) || 0;
    const ltd = Math.round(mac * (lt / 30.0) * 100) / 100;
    const ss = mac;
    const rol = Math.round((ltd + ss) * 100) / 100;
    const roq = mac;
    const trigger = stock <= rol;

    return {
      content: [{
        type: "text",
        text: JSON.stringify({
          inputs: { actual_mac: mac, lead_time_days: lt, current_stock: stock },
          calculations: {
            ltd: `LTD = ${mac} * (${lt} / 30) = ${ltd}`,
            ss: `SS = ${mac}`,
            rol: `ROL = ${ltd} + ${ss} = ${rol}`,
            roq: `ROQ = ${mac}`
          },
          reorder_triggered: trigger,
          decision: trigger ? `Available Stock (${stock}) <= ROL (${rol}) -> CREATE AUTO MR FOR ${roq} UNITS` : `Stock (${stock}) > ROL (${rol}) -> SUFFICIENT`
        }, null, 2)
      }]
    };
  }

  return { isError: true, content: [{ type: "text", text: `Unknown tool: ${name}` }] };
}

const rl = readline.createInterface({ input: process.stdin, output: process.stdout, terminal: false });

rl.on('line', (line) => {
  if (!line.trim()) return;
  try {
    const req = JSON.parse(line);
    const { id, method, params } = req;

    if (method === "initialize") {
      process.stdout.write(JSON.stringify({
        jsonrpc: "2.0",
        id,
        result: {
          protocolVersion: "2024-11-05",
          serverInfo: { name: "erp-auto-reorder-mcp", version: "1.0.0" },
          capabilities: { tools: {} }
        }
      }) + "\n");
    } else if (method === "tools/list") {
      process.stdout.write(JSON.stringify({
        jsonrpc: "2.0",
        id,
        result: { tools: TOOLS }
      }) + "\n");
    } else if (method === "tools/call") {
      const result = handleToolCall(params.name, params.arguments || {});
      process.stdout.write(JSON.stringify({
        jsonrpc: "2.0",
        id,
        result
      }) + "\n");
    } else {
      process.stdout.write(JSON.stringify({
        jsonrpc: "2.0",
        id,
        error: { code: -32601, message: `Method ${method} not found` }
      }) + "\n");
    }
  } catch (err) {
    process.stdout.write(JSON.stringify({
      jsonrpc: "2.0",
      id: null,
      error: { code: -32603, message: err.message }
    }) + "\n");
  }
});
