# Gemini API Documentation

## 1. Executive Overview

This documentation specifies the AI integration architecture between the **ERP Inventory Auto-Reorder & Auto Material Requisition (MR) System** and the **Google Gemini API** (using the modern `@google/genai` and `google-genai` SDKs).

By pairing Google Gemini models (`gemini-3.8-flash` and `gemini-3.5-flash-lite`) with the ERP reorder formulas, the system transitions from static reorder math into an intelligent, adaptive procurement co-pilot that predicts stockouts, detects consumption anomalies, and drafts purchase orders autonomously.

```
┌─────────────────────────────────┐       ┌───────────────────────────────────┐
│     ERP Inventory System        │       │         Google Gemini API         │
│  - Dynamic 6M MAC Consumption   │ ────► │  Model: gemini-3.8-flash          │
│  - Stores Actual MAC & Lead Time│       │  - Consumption Trend Analysis     │
│  - Re-Order Level (ROL = LTD+SS)│ ◄──── │  - Anomaly & Variance Alerts      │
│  - Auto MR Queue Generation     │       │  - Automated PO Draft Justification│
└─────────────────────────────────┘       └───────────────────────────────────┘
```

---

## 2. Core Intelligent Capabilities

| Capability | Gemini Model | Operational Purpose |
| :--- | :--- | :--- |
| **Consumption Anomaly Detection** | `gemini-3.8-flash` | Compares Dynamic 6M MAC vs Stores Actual MAC to flag sudden demand surges, seasonality shifts, or hoarding patterns. |
| **Lead Time & Buffer Optimization** | `gemini-3.5-flash-lite` | Evaluates supplier turnaround times (LT in days) and suggests dynamic Safety Stock adjustments before supply chain disruptions occur. |
| **Autonomous MR Justification Drafts** | `gemini-3.8-flash` | Auto-drafts executive procurement summaries and vendor purchase notes attached to each generated `MR-YYYYMM-XXXX`. |
| **Intelligent Stores Excel Ingestion** | `gemini-3.8-flash` | Parses unstructured or messy Excel sheets uploaded by Stores, resolving SKU typos, mismatched UOMs, and duplicate records. |

---

## 3. Mathematical Reorder Rules Integrated with AI

The Gemini API engine validates and reasons over the 7 core ERP reorder parameters:

1. **Dynamic MAC (Monthly Average Consumption)**: $\text{MAC}_{\text{dyn}} = \frac{1}{6}\sum_{i=1}^{6} C_{-i}$ (Moving 6-month historical baseline).
2. **Actual MAC**: Manual entry by Stores; definitive source of truth for all reorders.
3. **Lead Time (LT)**: Vendor fulfillment duration in days.
4. **Lead Time Demand (LTD)**: $\text{Actual MAC} \times \left(\frac{\text{LT}}{30}\right)$
5. **Safety Stock (SS)**: Buffer quantity equal to $\text{Actual MAC}$.
6. **Re-Order Level (ROL)**: Replenishment trigger threshold: $\text{LTD} + \text{SS}$.
7. **Re-Order Quantity (ROQ)**: Fixed replenishment batch size equal to $\text{Actual MAC}$.
8. **Auto MR Condition**: Triggered when $\text{Available Stock} \le \text{ROL}$.

---

## 4. Implementation Code Samples

### A. JavaScript / TypeScript Implementation (`@google/genai` >= 2.29.1)

```typescript
import { GoogleGenAI, Type } from "@google/genai";

const ai = new GoogleGenAI({
  apiKey: process.env.GEMINI_API_KEY,
});

export interface ReorderAnalysisRequest {
  itemCode: string;
  itemName: string;
  dynamicMAC: number;
  actualMAC: number;
  leadTimeDays: number;
  availableStock: number;
  reorderLevel: number;
  reorderQty: number;
}

/**
 * Evaluates SKU health and drafts Auto MR procurement justification
 */
export async function analyzeItemReorder(item: ReorderAnalysisRequest) {
  const prompt = `
Analyze the following inventory item and provide an executive procurement assessment:
- SKU: ${item.itemCode} (${item.itemName})
- Dynamic 6-Month MAC: ${item.dynamicMAC}
- Stores Actual MAC: ${item.actualMAC}
- Lead Time: ${item.leadTimeDays} days
- Available Stock: ${item.availableStock} units
- Re-Order Level (ROL): ${item.reorderLevel} units
- Suggested Re-Order Qty (ROQ): ${item.reorderQty} units

Explain if reorder is urgent, evaluate consumption variance between dynamic and actual MAC, and generate a brief purchase requisition justification.
`;

  const interaction = await ai.interactions.create({
    model: "gemini-3.8-flash",
    input: prompt,
    system_instruction: "You are an expert ERP procurement engineer specializing in lean supply chain and inventory control."
  });

  return interaction.output_text;
}
```

---

### B. Python Implementation (`google-genai` >= 2.30.1)

```python
import os
from google import genai
from google.genai import types

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

def evaluate_inventory_batch(items: list[dict]):
    """
    Evaluates a batch of ERP inventory items using Gemini Structured Outputs.
    """
    prompt = f"Review the following inventory items and produce structured reorder recommendations: {items}"

    # Define strict JSON schema output
    schema = {
        "type": "array",
        "items": {
            "type": "object",
            "properties": {
                "item_code": {"type": "string"},
                "urgency_level": {"type": "string", "enum": ["CRITICAL", "WATCHLIST", "STABLE"]},
                "variance_alert": {"type": "boolean"},
                "suggested_action": {"type": "string"},
                "mr_justification_note": {"type": "string"}
            },
            "required": ["item_code", "urgency_level", "suggested_action", "mr_justification_note"]
        }
    }

    interaction = client.interactions.create(
        model="gemini-3.8-flash",
        input=prompt,
        generation_config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.2
        )
    )

    return interaction.output_text
```

---

## 5. Structured Tool Calling (Function Calling)

Gemini can directly execute reorder checks against your database (Supabase / ERP) via Function Calling:

```typescript
import { GoogleGenAI, Type } from "@google/genai";

const ai = new GoogleGenAI({ apiKey: process.env.GEMINI_API_KEY });

// Define ERP Tool Definitions
const checkStockLevelTool = {
  name: "checkStockLevel",
  description: "Fetches live physical stock, open POs, and ROL for a specific SKU from ERP.",
  parameters: {
    type: Type.OBJECT,
    properties: {
      item_code: { type: Type.STRING, description: "The unique ERP material code (e.g. RM-STL-304)" }
    },
    required: ["item_code"]
  }
};

const createAutoMRTool = {
  name: "createAutoMR",
  description: "Triggers creation of a new Material Requisition record in ERP.",
  parameters: {
    type: Type.OBJECT,
    properties: {
      item_code: { type: Type.STRING },
      requisition_qty: { type: Type.NUMBER },
      justification: { type: Type.STRING }
    },
    required: ["item_code", "requisition_qty", "justification"]
  }
};

export async function processProcurementAgent(userQuery: string) {
  const interaction = await ai.interactions.create({
    model: "gemini-3.8-flash",
    input: userQuery,
    tools: [{ function_declarations: [checkStockLevelTool, createAutoMRTool] }]
  });

  return interaction;
}
```

---

## 6. Environment & Security Configuration

Ensure the following environment variables are securely configured in your deployment settings (e.g., in Vercel or your `.env` file):

```bash
# Google Gemini API Key
GEMINI_API_KEY="AIzaSy..."

# Primary Model Tier
GEMINI_PRIMARY_MODEL="gemini-3.8-flash"
GEMINI_FAST_MODEL="gemini-3.5-flash-lite"

# Supabase ERP Connection
DATABASE_URL="postgresql://postgres:[PASSWORD]@db.eaghclpnofetupxkblir.supabase.co:5432/postgres"
SUPABASE_URL="https://eaghclpnofetupxkblir.supabase.co"
SUPABASE_ANON_KEY="eyJhbGci..."
```

---

## 7. Automated Requisition Flow with Gemini

```
┌──────────────────────────────────────────────┐
│  1. Nightly ERP Job Evaluates Items          │
│     (Stock <= ROL Trigger Detected)          │
└──────────────────────┬───────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────┐
│  2. Gemini Analyzes Consumption Anomalies   │
│     - Validates Actual MAC vs 6M Trend       │
│     - Drafts Supplier Justification Note     │
└──────────────────────┬───────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────┐
│  3. Supabase Record Inserted                 │
│     - Table: erp_auto_mr_header              │
│     - Table: erp_auto_mr_lines               │
│     - Status: 'Pending Approval'             │
└──────────────────────┬───────────────────────┘
                       │
                       ▼
┌──────────────────────────────────────────────┐
│  4. Procurement Manager Dashboard (Vercel)   │
│     - One-click review with AI insights      │
│     - Approved -> Auto-generates Vendor PO   │
└──────────────────────────────────────────────┘
```
