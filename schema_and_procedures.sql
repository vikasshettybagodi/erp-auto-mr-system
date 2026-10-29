-- =========================================================================================
-- ERP AUTO REORDER & AUTONOMOUS MATERIAL REQUISITION (MR) MODULE
-- Architecture Blueprint & Production Database Scripts
-- Developed for Stores, Procurement & IT Integration
-- =========================================================================================

/*
BUSINESS LOGIC SUMMARY:
1. Dynamic MAC (Monthly Average Consumption): Dynamic moving average of last 6 months consumption.
2. Actual MAC: Manual entry by Stores (via Excel upload to IT). Source of truth for reorders.
3. Lead Time (LT in days): Manual entry by Stores (via Excel upload to IT).
4. Lead Time Demand (LTD): Actual_MAC * (LT / 30)
5. Safety Stock (SS): Actual_MAC
6. Re-Order Level (ROL): LTD + SS = (Actual_MAC * (LT / 30)) + Actual_MAC
7. Re-Order Quantity (ROQ): Actual_MAC
8. Order Frequency: 1 Month
9. Auto MR Trigger Rule: When (Physical_Stock + Pending_PO_Qty - Allocated_Stock) <= ROL,
   trigger Auto MR for Quantity = ROQ.
*/

-- =========================================================================================
-- 1. TABLE: ERP_Item_Reorder_Master
-- Stores reorder parameters, dynamic MAC, actual MAC, and calculated thresholds
-- =========================================================================================
IF OBJECT_ID('ERP_Item_Reorder_Master', 'U') IS NOT NULL
    DROP TABLE ERP_Item_Reorder_Master;
GO

CREATE TABLE ERP_Item_Reorder_Master (
    Item_Code VARCHAR(50) NOT NULL PRIMARY KEY,
    Item_Description VARCHAR(255) NOT NULL,
    Category VARCHAR(100) NULL,
    UOM VARCHAR(20) NOT NULL,
    
    -- Dynamic Consumption Tracking
    Dynamic_MAC_6M DECIMAL(18, 4) DEFAULT 0.0000,
    Last_Dynamic_Calc_Date DATETIME NULL,
    
    -- Manual Overrides from Stores
    Actual_MAC DECIMAL(18, 4) NOT NULL DEFAULT 0.0000,
    Lead_Time_Days INT NOT NULL DEFAULT 1,
    
    -- Calculated Parameters (Can be stored or computed column)
    Lead_Time_Demand AS (Actual_MAC * (CAST(Lead_Time_Days AS DECIMAL(18,4)) / 30.0000)),
    Safety_Stock AS (Actual_MAC),
    Re_Order_Level AS ((Actual_MAC * (CAST(Lead_Time_Days AS DECIMAL(18,4)) / 30.0000)) + Actual_MAC),
    Re_Order_Qty AS (Actual_MAC),
    
    Order_Frequency_Months INT NOT NULL DEFAULT 1,
    Is_Auto_MR_Active BIT NOT NULL DEFAULT 1,
    Stores_Remarks VARCHAR(500) NULL,
    Updated_By VARCHAR(100) DEFAULT SYSTEM_USER,
    Last_Updated_At DATETIME DEFAULT GETDATE()
);
GO

-- =========================================================================================
-- 2. TABLE: ERP_Auto_MR_Header
-- Stores header details for Auto-Generated Material Requisitions
-- =========================================================================================
IF OBJECT_ID('ERP_Auto_MR_Header', 'U') IS NOT NULL
    DROP TABLE ERP_Auto_MR_Header;
GO

CREATE TABLE ERP_Auto_MR_Header (
    MR_Number VARCHAR(50) NOT NULL PRIMARY KEY,
    MR_Date DATE NOT NULL,
    Requisition_Type VARCHAR(30) DEFAULT 'AUTO_REORDER',
    Department VARCHAR(50) DEFAULT 'Stores / Material Planning',
    Status VARCHAR(30) NOT NULL DEFAULT 'Pending Approval', -- 'Pending Approval', 'Approved', 'PO Issued', 'Rejected'
    Trigger_Mode VARCHAR(30) DEFAULT 'SCHEDULED_BATCH',    -- 'SCHEDULED_BATCH', 'MANUAL_DISPATCH'
    Created_By VARCHAR(50) DEFAULT 'AUTO_SYSTEM_JOB',
    Created_At DATETIME DEFAULT GETDATE(),
    Approved_By VARCHAR(50) NULL,
    Approved_At DATETIME NULL,
    Rejection_Reason VARCHAR(255) NULL
);
GO

-- =========================================================================================
-- 3. TABLE: ERP_Auto_MR_Lines
-- Stores itemized details of requisitioned materials
-- =========================================================================================
IF OBJECT_ID('ERP_Auto_MR_Lines', 'U') IS NOT NULL
    DROP TABLE ERP_Auto_MR_Lines;
GO

CREATE TABLE ERP_Auto_MR_Lines (
    Line_ID INT IDENTITY(1,1) PRIMARY KEY,
    MR_Number VARCHAR(50) NOT NULL FOREIGN KEY REFERENCES ERP_Auto_MR_Header(MR_Number) ON DELETE CASCADE,
    Item_Code VARCHAR(50) NOT NULL FOREIGN KEY REFERENCES ERP_Item_Reorder_Master(Item_Code),
    Stock_At_Trigger DECIMAL(18, 4) NOT NULL,
    Re_Order_Level DECIMAL(18, 4) NOT NULL,
    Requisition_Qty DECIMAL(18, 4) NOT NULL, -- ROQ = Actual_MAC
    Lead_Time_Days INT NOT NULL,
    Expected_Delivery_Date DATE NOT NULL,
    PO_Number VARCHAR(50) NULL,
    Remarks VARCHAR(255) NULL
);
GO

-- =========================================================================================
-- 4. TABLE: ERP_Stores_Excel_Import_Staging
-- Staging table for IT to bulk-load Stores Excel sheet before updating master table
-- =========================================================================================
IF OBJECT_ID('ERP_Stores_Excel_Import_Staging', 'U') IS NOT NULL
    DROP TABLE ERP_Stores_Excel_Import_Staging;
GO

CREATE TABLE ERP_Stores_Excel_Import_Staging (
    Batch_ID UNIQUEIDENTIFIER DEFAULT NEWID(),
    Item_Code VARCHAR(50),
    Item_Description VARCHAR(255),
    Category VARCHAR(100),
    UOM VARCHAR(20),
    Actual_MAC DECIMAL(18, 4),
    Lead_Time_Days INT,
    Current_Stock DECIMAL(18, 4),
    Remarks VARCHAR(500),
    Imported_By VARCHAR(100) DEFAULT SYSTEM_USER,
    Imported_At DATETIME DEFAULT GETDATE(),
    Validation_Status VARCHAR(50) DEFAULT 'Pending'
);
GO

-- =========================================================================================
-- 5. STORED PROCEDURE: Import and Merge Stores Excel Staging into Master
-- =========================================================================================
CREATE OR ALTER PROCEDURE sp_Process_Stores_Excel_Import
    @Batch_ID UNIQUEIDENTIFIER
AS
BEGIN
    SET NOCOUNT ON;
    
    -- Update existing items in Item Reorder Master
    UPDATE M
    SET 
        M.Actual_MAC = S.Actual_MAC,
        M.Lead_Time_Days = S.Lead_Time_Days,
        M.Stores_Remarks = S.Remarks,
        M.Updated_By = S.Imported_By,
        M.Last_Updated_At = GETDATE()
    FROM ERP_Item_Reorder_Master M
    INNER JOIN ERP_Stores_Excel_Import_Staging S ON M.Item_Code = S.Item_Code
    WHERE S.Batch_ID = @Batch_ID 
      AND S.Actual_MAC > 0
      AND S.Lead_Time_Days > 0;
      
    -- Mark Staging records as Processed
    UPDATE ERP_Stores_Excel_Import_Staging
    SET Validation_Status = 'Processed'
    WHERE Batch_ID = @Batch_ID;
END;
GO

-- =========================================================================================
-- 6. STORED PROCEDURE: Calculate Dynamic MAC from past 6-Months Consumption
-- =========================================================================================
CREATE OR ALTER PROCEDURE sp_Calculate_Dynamic_MAC_6M
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @CutoffDate DATE = DATEADD(MONTH, -6, CAST(GETDATE() AS DATE));
    
    -- Assuming ERP maintains an issue ledger 'ERP_Stock_Ledger_Issues'
    -- If your ERP table is named differently (e.g. OINM in SAP B1, mtl_material_transactions in Oracle),
    -- map the consumption quantity sum over the last 6 calendar months:
    UPDATE M
    SET 
        M.Dynamic_MAC_6M = ISNULL(C.AvgConsumption, 0),
        M.Last_Dynamic_Calc_Date = GETDATE()
    FROM ERP_Item_Reorder_Master M
    LEFT JOIN (
        SELECT 
            Item_Code,
            CAST(SUM(Issue_Quantity) / 6.0 AS DECIMAL(18,4)) AS AvgConsumption
        FROM ERP_Stock_Ledger_Issues
        WHERE Transaction_Date >= @CutoffDate
        GROUP BY Item_Code
    ) C ON M.Item_Code = C.Item_Code;
END;
GO

-- =========================================================================================
-- 7. STORED PROCEDURE: sp_Run_Auto_MR_Generation (Scheduled Batch Job)
-- Evaluates Available Stock <= ROL, Checks for duplicate open MRs, Inserts new MR
-- =========================================================================================
CREATE OR ALTER PROCEDURE sp_Run_Auto_MR_Generation
AS
BEGIN
    SET NOCOUNT ON;
    
    DECLARE @Today DATE = CAST(GETDATE() AS DATE);
    DECLARE @MR_Prefix VARCHAR(20) = 'MR-' + FORMAT(@Today, 'yyyyMM') + '-';
    DECLARE @NextSeq INT;
    
    -- 1. Refresh dynamic MAC
    EXEC sp_Calculate_Dynamic_MAC_6M;
    
    -- 2. Find eligible items needing reorder
    -- Rule: (Physical_Stock + Pending_PO - Allocated_Stock) <= Re_Order_Level
    -- Exclude items that already have a pending or approved MR
    SELECT 
        M.Item_Code,
        M.Item_Description,
        M.Category,
        M.UOM,
        M.Actual_MAC,
        M.Lead_Time_Days,
        M.Re_Order_Level,
        M.Re_Order_Qty,
        (ISNULL(Cur.Physical_Stock, 0) + ISNULL(PO.Pending_PO, 0) - ISNULL(Res.Allocated_Qty, 0)) AS Available_Stock,
        DATEADD(DAY, M.Lead_Time_Days, @Today) AS Expected_Delivery_Date
    INTO #Items_Requiring_Reorder
    FROM ERP_Item_Reorder_Master M
    LEFT JOIN (
        SELECT Item_Code, SUM(Quantity) AS Physical_Stock 
        FROM ERP_Current_Stock 
        GROUP BY Item_Code
    ) Cur ON M.Item_Code = Cur.Item_Code
    LEFT JOIN (
        SELECT Item_Code, SUM(Ordered_Qty - Received_Qty) AS Pending_PO 
        FROM ERP_Purchase_Order_Lines 
        WHERE Line_Status = 'Open' 
        GROUP BY Item_Code
    ) PO ON M.Item_Code = PO.Item_Code
    LEFT JOIN (
        SELECT Item_Code, SUM(Allocated_Qty) AS Allocated_Qty 
        FROM ERP_Production_Allocations 
        WHERE Status = 'Reserved' 
        GROUP BY Item_Code
    ) Res ON M.Item_Code = Res.Item_Code
    WHERE M.Is_Auto_MR_Active = 1
      AND (ISNULL(Cur.Physical_Stock, 0) + ISNULL(PO.Pending_PO, 0) - ISNULL(Res.Allocated_Qty, 0)) <= M.Re_Order_Level
      AND NOT EXISTS (
          SELECT 1 
          FROM ERP_Auto_MR_Lines L
          INNER JOIN ERP_Auto_MR_Header H ON L.MR_Number = H.MR_Number
          WHERE L.Item_Code = M.Item_Code
            AND H.Status IN ('Pending Approval', 'Approved')
      );

    -- 3. Cursor to create MR headers and lines
    DECLARE @Item_Code VARCHAR(50), @AvailStock DECIMAL(18,4), @ROL DECIMAL(18,4), 
            @ROQ DECIMAL(18,4), @LT INT, @ExpectedDeliv DATE;

    DECLARE item_cursor CURSOR LOCAL FAST_FORWARD FOR
        SELECT Item_Code, Available_Stock, Re_Order_Level, Re_Order_Qty, Lead_Time_Days, Expected_Delivery_Date
        FROM #Items_Requiring_Reorder;

    OPEN item_cursor;
    FETCH NEXT FROM item_cursor INTO @Item_Code, @AvailStock, @ROL, @ROQ, @LT, @ExpectedDeliv;

    WHILE @@FETCH_STATUS = 0
    BEGIN
        -- Generate Sequential MR Number
        SELECT @NextSeq = ISNULL(MAX(CAST(RIGHT(MR_Number, 4) AS INT)), 0) + 1
        FROM ERP_Auto_MR_Header
        WHERE MR_Number LIKE @MR_Prefix + '%';

        DECLARE @NewMRNumber VARCHAR(50) = @MR_Prefix + RIGHT('0000' + CAST(@NextSeq AS VARCHAR(4)), 4);

        -- Insert MR Header
        INSERT INTO ERP_Auto_MR_Header (
            MR_Number, MR_Date, Requisition_Type, Department, Status, Trigger_Mode, Created_By
        ) VALUES (
            @NewMRNumber, @Today, 'AUTO_REORDER', 'Stores / Material Planning', 'Pending Approval', 'SCHEDULED_BATCH', 'SYSTEM_CRON'
        );

        -- Insert MR Line Item
        INSERT INTO ERP_Auto_MR_Lines (
            MR_Number, Item_Code, Stock_At_Trigger, Re_Order_Level, Requisition_Qty, Lead_Time_Days, Expected_Delivery_Date, Remarks
        ) VALUES (
            @NewMRNumber, @Item_Code, @AvailStock, @ROL, @ROQ, @LT, @ExpectedDeliv, 
            'Autonomous Reorder Triggered: Available Stock (' + CAST(@AvailStock AS VARCHAR(20)) + ') <= ROL (' + CAST(@ROL AS VARCHAR(20)) + ')'
        );

        FETCH NEXT FROM item_cursor INTO @Item_Code, @AvailStock, @ROL, @ROQ, @LT, @ExpectedDeliv;
    END;

    CLOSE item_cursor;
    DEALLOCATE item_cursor;
    DROP TABLE #Items_Requiring_Reorder;
END;
GO
