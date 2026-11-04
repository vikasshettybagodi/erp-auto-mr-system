-- =========================================================================================
-- SUPABASE POSTGRESQL MIGRATION & REORDER AUTOMATION SCRIPT
-- Project: db.eaghclpnofetupxkblir.supabase.co
-- Database: postgres
-- Description: Inventory Reorder Parameters & Auto MR Generation Engine
-- =========================================================================================

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- =========================================================================================
-- CLEAN RESET: Drop existing tables if present to avoid old schema/column conflicts
-- =========================================================================================
DROP TABLE IF EXISTS public.erp_auto_mr_lines CASCADE;
DROP TABLE IF EXISTS public.erp_auto_mr_header CASCADE;
DROP TABLE IF EXISTS public.erp_stock_ledger_issues CASCADE;
DROP TABLE IF EXISTS public.erp_current_stock CASCADE;
DROP TABLE IF EXISTS public.erp_item_reorder_master CASCADE;

-- =========================================================================================
-- 1. TABLE: erp_item_reorder_master
-- Master table storing SKU parameters, consumption, and computed reorder levels
-- =========================================================================================
CREATE TABLE public.erp_item_reorder_master (
    item_code VARCHAR(50) PRIMARY KEY,
    item_description VARCHAR(255) NOT NULL,
    category VARCHAR(100),
    uom VARCHAR(20) NOT NULL DEFAULT 'Nos',
    
    -- Dynamic Consumption (Calculated dynamic moving average of past 6 months)
    dynamic_mac_6m NUMERIC(18, 4) NOT NULL DEFAULT 0.0000,
    last_dynamic_calc_at TIMESTAMPTZ,
    
    -- Stores Manual Inputs (Source of truth for all calculations)
    actual_mac NUMERIC(18, 4) NOT NULL DEFAULT 0.0000,
    lead_time_days INTEGER NOT NULL DEFAULT 15,
    
    -- Computed Reorder Formula Columns (Generated Always in Postgres)
    -- LTD = MAC * (LT / 30)
    lead_time_demand NUMERIC(18, 4) GENERATED ALWAYS AS (ROUND(actual_mac * (lead_time_days::NUMERIC / 30.0), 4)) STORED,
    -- SS = MAC
    safety_stock NUMERIC(18, 4) GENERATED ALWAYS AS (actual_mac) STORED,
    -- ROL = LTD + SS = (MAC * (LT / 30)) + MAC
    re_order_level NUMERIC(18, 4) GENERATED ALWAYS AS (ROUND((actual_mac * (lead_time_days::NUMERIC / 30.0)) + actual_mac, 4)) STORED,
    -- ROQ = MAC
    re_order_qty NUMERIC(18, 4) GENERATED ALWAYS AS (actual_mac) STORED,
    
    order_frequency_months INTEGER NOT NULL DEFAULT 1,
    is_auto_mr_enabled BOOLEAN NOT NULL DEFAULT true,
    stores_remarks TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =========================================================================================
-- 2. TABLE: erp_current_stock
-- Tracks current on-hand physical stock, pending purchase orders, and reserved stock
-- =========================================================================================
CREATE TABLE public.erp_current_stock (
    item_code VARCHAR(50) PRIMARY KEY REFERENCES public.erp_item_reorder_master(item_code) ON DELETE CASCADE,
    physical_on_hand NUMERIC(18, 4) NOT NULL DEFAULT 0.0000,
    pending_po_qty NUMERIC(18, 4) NOT NULL DEFAULT 0.0000,
    allocated_reserved NUMERIC(18, 4) NOT NULL DEFAULT 0.0000,
    available_stock NUMERIC(18, 4) GENERATED ALWAYS AS (physical_on_hand + pending_po_qty - allocated_reserved) STORED,
    last_stock_audit_at TIMESTAMPTZ DEFAULT NOW()
);

-- =========================================================================================
-- 3. TABLE: erp_stock_ledger_issues
-- Historical stock issues used to compute dynamic 6-month monthly average consumption (MAC)
-- =========================================================================================
CREATE TABLE public.erp_stock_ledger_issues (
    issue_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    item_code VARCHAR(50) NOT NULL REFERENCES public.erp_item_reorder_master(item_code) ON DELETE CASCADE,
    issue_date DATE NOT NULL,
    issue_quantity NUMERIC(18, 4) NOT NULL,
    department VARCHAR(100),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_stock_issues_item_date ON public.erp_stock_ledger_issues(item_code, issue_date);

-- =========================================================================================
-- 4. TABLE: erp_auto_mr_header
-- Header records for Auto Material Requisitions
-- =========================================================================================
CREATE TABLE public.erp_auto_mr_header (
    mr_number VARCHAR(50) PRIMARY KEY,
    mr_date DATE NOT NULL DEFAULT CURRENT_DATE,
    department VARCHAR(100) NOT NULL DEFAULT 'Stores / Material Planning',
    status VARCHAR(50) NOT NULL DEFAULT 'Pending Approval', -- 'Pending Approval', 'Approved', 'PO Issued', 'Rejected'
    trigger_mode VARCHAR(50) NOT NULL DEFAULT 'AUTONOMOUS_CRON', -- 'AUTONOMOUS_CRON', 'MANUAL_DISPATCH'
    created_by VARCHAR(100) NOT NULL DEFAULT 'SYSTEM_AUTO_CRON',
    approved_by VARCHAR(100),
    approved_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- =========================================================================================
-- 5. TABLE: erp_auto_mr_lines
-- Line items for each Auto Material Requisition
-- =========================================================================================
CREATE TABLE public.erp_auto_mr_lines (
    line_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    mr_number VARCHAR(50) NOT NULL REFERENCES public.erp_auto_mr_header(mr_number) ON DELETE CASCADE,
    item_code VARCHAR(50) NOT NULL REFERENCES public.erp_item_reorder_master(item_code),
    stock_at_trigger NUMERIC(18, 4) NOT NULL,
    re_order_level NUMERIC(18, 4) NOT NULL,
    requisition_qty NUMERIC(18, 4) NOT NULL, -- ROQ = Actual_MAC
    lead_time_days INTEGER NOT NULL,
    expected_delivery_date DATE NOT NULL,
    po_number VARCHAR(50),
    remarks TEXT
);

CREATE INDEX idx_mr_lines_mr_number ON public.erp_auto_mr_lines(mr_number);
CREATE INDEX idx_mr_lines_item_code ON public.erp_auto_mr_lines(item_code);

-- =========================================================================================
-- 6. FUNCTION: fn_calculate_dynamic_mac_6m
-- Calculates dynamic moving average of past 6 months consumption from stock ledger
-- =========================================================================================
CREATE OR REPLACE FUNCTION public.fn_calculate_dynamic_mac_6m()
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    v_cutoff_date DATE := (CURRENT_DATE - INTERVAL '6 months')::DATE;
BEGIN
    UPDATE public.erp_item_reorder_master m
    SET 
        dynamic_mac_6m = COALESCE(cons.avg_monthly, 0.0000),
        last_dynamic_calc_at = NOW(),
        updated_at = NOW()
    FROM (
        SELECT 
            item_code,
            ROUND(SUM(issue_quantity) / 6.0, 4) AS avg_monthly
        FROM public.erp_stock_ledger_issues
        WHERE issue_date >= v_cutoff_date
        GROUP BY item_code
    ) cons
    WHERE m.item_code = cons.item_code;
END;
$$;

-- =========================================================================================
-- 7. FUNCTION: fn_run_auto_mr_generation
-- Evaluates Available Stock <= ROL and creates Auto MR records
-- =========================================================================================
CREATE OR REPLACE FUNCTION public.fn_run_auto_mr_generation()
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    r RECORD;
    v_today DATE := CURRENT_DATE;
    v_prefix VARCHAR(20) := 'MR-' || TO_CHAR(v_today, 'YYYYMM') || '-';
    v_seq INTEGER := 0;
    v_new_mr_number VARCHAR(50);
    v_created_count INTEGER := 0;
BEGIN
    -- Step 1: Refresh dynamic MAC
    PERFORM public.fn_calculate_dynamic_mac_6m();

    -- Step 2: Iterate over items needing reorder where available_stock <= re_order_level
    -- and no open/pending MR exists
    FOR r IN (
        SELECT 
            m.item_code,
            m.item_description,
            m.category,
            m.uom,
            m.actual_mac,
            m.lead_time_days,
            m.re_order_level,
            m.re_order_qty,
            s.available_stock,
            (v_today + (m.lead_time_days || ' days')::INTERVAL)::DATE AS expected_delivery_date
        FROM public.erp_item_reorder_master m
        JOIN public.erp_current_stock s ON m.item_code = s.item_code
        WHERE m.is_auto_mr_enabled = true
          AND s.available_stock <= m.re_order_level
          AND NOT EXISTS (
              SELECT 1 
              FROM public.erp_auto_mr_lines l
              JOIN public.erp_auto_mr_header h ON l.mr_number = h.mr_number
              WHERE l.item_code = m.item_code
                AND h.status IN ('Pending Approval', 'Approved')
          )
    ) LOOP
        -- Generate Sequential MR Number
        SELECT COALESCE(MAX(SUBSTRING(mr_number FROM LENGTH(v_prefix) + 1)::INTEGER), 0) + 1
        INTO v_seq
        FROM public.erp_auto_mr_header
        WHERE mr_number LIKE v_prefix || '%';

        v_new_mr_number := v_prefix || LPAD(v_seq::TEXT, 4, '0');

        -- Insert Header
        INSERT INTO public.erp_auto_mr_header (
            mr_number, mr_date, department, status, trigger_mode, created_by
        ) VALUES (
            v_new_mr_number, v_today, 'Stores / Material Planning', 'Pending Approval', 'AUTONOMOUS_CRON', 'SYSTEM_AUTO_CRON'
        );

        -- Insert Line
        INSERT INTO public.erp_auto_mr_lines (
            mr_number, item_code, stock_at_trigger, re_order_level, requisition_qty, lead_time_days, expected_delivery_date, remarks
        ) VALUES (
            v_new_mr_number, r.item_code, r.available_stock, r.re_order_level, r.re_order_qty, r.lead_time_days, r.expected_delivery_date,
            'Auto Reorder Triggered: Available Stock (' || r.available_stock || ') <= ROL (' || r.re_order_level || '). ROQ = Actual MAC (' || r.re_order_qty || ')'
        );

        v_created_count := v_created_count + 1;
    END LOOP;

    RETURN v_created_count;
END;
$$;

-- =========================================================================================
-- 8. ROW LEVEL SECURITY (RLS) & POLICIES FOR SUPABASE API ACCESS
-- =========================================================================================
ALTER TABLE public.erp_item_reorder_master ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.erp_current_stock ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.erp_stock_ledger_issues ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.erp_auto_mr_header ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.erp_auto_mr_lines ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Allow full access to erp_item_reorder_master" ON public.erp_item_reorder_master;
DROP POLICY IF EXISTS "Allow full access to erp_current_stock" ON public.erp_current_stock;
DROP POLICY IF EXISTS "Allow full access to erp_stock_ledger_issues" ON public.erp_stock_ledger_issues;
DROP POLICY IF EXISTS "Allow full access to erp_auto_mr_header" ON public.erp_auto_mr_header;
DROP POLICY IF EXISTS "Allow full access to erp_auto_mr_lines" ON public.erp_auto_mr_lines;

CREATE POLICY "Allow full access to erp_item_reorder_master" ON public.erp_item_reorder_master FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "Allow full access to erp_current_stock" ON public.erp_current_stock FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "Allow full access to erp_stock_ledger_issues" ON public.erp_stock_ledger_issues FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "Allow full access to erp_auto_mr_header" ON public.erp_auto_mr_header FOR ALL USING (true) WITH CHECK (true);
CREATE POLICY "Allow full access to erp_auto_mr_lines" ON public.erp_auto_mr_lines FOR ALL USING (true) WITH CHECK (true);

-- =========================================================================================
-- 9. INITIAL SEED DATA (9 Aristo & Door Fitting Operational SKUs)
-- =========================================================================================
INSERT INTO public.erp_item_reorder_master 
(item_code, item_description, category, uom, actual_mac, lead_time_days, stores_remarks)
VALUES
('15-ARISTO-12185', 'Vertical Profile C Champagne ED 5.5mtr CKRU0010', 'Profile', 'Nos', 900.0000, 30, 'Stores to review Actual MAC & LT'),
('15-ARISTO-12265', 'Top Frame C Champagne ED 4.6mtr CKRU0004', 'Profile', 'Nos', 225.0000, 30, 'Stores to review Actual MAC & LT'),
('15-ARISTO-12235', 'Bottom Frame C Champagne ED 4.6mtr CKRU0006', 'Profile', 'Nos', 225.0000, 30, 'Stores to review Actual MAC & LT'),
('15-ARISTO-12240', 'Middle Frame C Champagne ED 4.6mtr CKRU0640', 'Profile', 'Nos', 450.0000, 30, 'Stores to review Actual MAC & LT'),
('15-ARISTO-10940', 'Top Track Double C Champagne ED 5.4mtr CKRU0046', 'Profile', 'Nos', 330.0000, 30, 'Stores to review Actual MAC & LT'),
('15-ARISTO-10170', 'Bottom Track C Double Champagne 5.4mtr CKRU0504', 'Profile', 'Nos', 330.0000, 30, 'Stores to review Actual MAC & LT'),
('25-LOCK-10095', 'Lock Champagne RL804', 'Lock', 'Nos', 450.0000, 60, 'Stores to review Actual MAC & LT'),
('16-DRFITTING-10310', 'Hole Cover Champagne AB53', 'Hardware', 'Nos', 280.0000, 30, 'Stores to review Actual MAC & LT'),
('16-DRFITTING-10765', 'Weather Strip Bronze ST9*5-5P5L', 'Hardware', 'Mtr', 6000.0000, 30, 'Stores to review Actual MAC & LT')
ON CONFLICT (item_code) DO NOTHING;

-- Initial Current Stock
INSERT INTO public.erp_current_stock (item_code, physical_on_hand, pending_po_qty, allocated_reserved)
VALUES
('15-ARISTO-12185', 600.0000, 0.0000, 0.0000),      -- ROL = 1800 -> CRITICAL! (Deficit: 1200)
('15-ARISTO-12265', 200.0000, 0.0000, 0.0000),      -- ROL = 450 -> CRITICAL! (Deficit: 250)
('15-ARISTO-12235', 200.0000, 0.0000, 0.0000),      -- ROL = 450 -> CRITICAL! (Deficit: 250)
('15-ARISTO-12240', 300.0000, 0.0000, 0.0000),      -- ROL = 900 -> CRITICAL! (Deficit: 600)
('15-ARISTO-10940', 100.0000, 0.0000, 0.0000),      -- ROL = 660 -> CRITICAL! (Deficit: 560)
('15-ARISTO-10170', 100.0000, 0.0000, 0.0000),      -- ROL = 660 -> CRITICAL! (Deficit: 560)
('25-LOCK-10095', 500.0000, 0.0000, 0.0000),        -- ROL = 1350 -> CRITICAL! (Deficit: 850)
('16-DRFITTING-10310', 1000.0000, 0.0000, 0.0000),  -- ROL = 560 -> HEALTHY / SUFFICIENT (Stock: 1000)
('16-DRFITTING-10765', 7000.0000, 0.0000, 0.0000)   -- ROL = 12000 -> CRITICAL! (Deficit: 5000)
ON CONFLICT (item_code) DO NOTHING;

-- Seed historical monthly issues for the past 6 months to compute dynamic MAC
INSERT INTO public.erp_stock_ledger_issues (item_code, issue_date, issue_quantity, department)
VALUES
('15-ARISTO-12185', CURRENT_DATE - INTERVAL '150 days', 1050, 'Assembly'),
('15-ARISTO-12185', CURRENT_DATE - INTERVAL '120 days', 980, 'Assembly'),
('15-ARISTO-12185', CURRENT_DATE - INTERVAL '90 days', 1020, 'Assembly'),
('15-ARISTO-12185', CURRENT_DATE - INTERVAL '60 days', 990, 'Assembly'),
('15-ARISTO-12185', CURRENT_DATE - INTERVAL '30 days', 1010, 'Assembly'),
('15-ARISTO-12185', CURRENT_DATE - INTERVAL '5 days', 950, 'Assembly'),

('15-ARISTO-12265', CURRENT_DATE - INTERVAL '150 days', 260, 'Assembly'),
('15-ARISTO-12265', CURRENT_DATE - INTERVAL '120 days', 240, 'Assembly'),
('15-ARISTO-12265', CURRENT_DATE - INTERVAL '90 days', 255, 'Assembly'),
('15-ARISTO-12265', CURRENT_DATE - INTERVAL '60 days', 245, 'Assembly'),
('15-ARISTO-12265', CURRENT_DATE - INTERVAL '30 days', 250, 'Assembly'),
('15-ARISTO-12265', CURRENT_DATE - INTERVAL '5 days', 250, 'Assembly'),

('16-DRFITTING-10765', CURRENT_DATE - INTERVAL '150 days', 7300, 'Assembly'),
('16-DRFITTING-10765', CURRENT_DATE - INTERVAL '120 days', 7100, 'Assembly'),
('16-DRFITTING-10765', CURRENT_DATE - INTERVAL '90 days', 7250, 'Assembly'),
('16-DRFITTING-10765', CURRENT_DATE - INTERVAL '60 days', 7150, 'Assembly'),
('16-DRFITTING-10765', CURRENT_DATE - INTERVAL '30 days', 7200, 'Assembly'),
('16-DRFITTING-10765', CURRENT_DATE - INTERVAL '5 days', 7200, 'Assembly');

-- Calculate initial dynamic MAC
SELECT public.fn_calculate_dynamic_mac_6m();
