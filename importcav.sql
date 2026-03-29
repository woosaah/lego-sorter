-- LEGO F1 Sorter - CSV Import Script (Pure SQL)
-- Run with: psql -U stuart -d lego_sorter -f import_csvs.sql
-- Make sure you're in the ~/lego-sorter directory when running this

-- Set the CSV directory path (update if different)
\set csv_dir '/home/woosaah/lego-sorter/downloads/'

\echo 'Starting CSV import...'
\echo ''

-- Import part categories
\echo 'Importing part_categories.csv...'
\COPY lego_part_categories FROM '/home/woosaah/lego-sorter/downloads/part_categories.csv' WITH (FORMAT csv, HEADER true);

-- Import parts
\echo 'Importing parts.csv (this may take a minute)...'
\COPY lego_parts FROM '/home/woosaah/lego-sorter/downloads/parts.csv' WITH (FORMAT csv, HEADER true);

-- Import colors
\echo 'Importing colors.csv...'
\COPY lego_colors FROM '/home/woosaah/lego-sorter/downloads/colors.csv' WITH (FORMAT csv, HEADER true);

\echo ''
\echo 'Creating temporary table for inventories...'

-- Create temporary table for inventories (we only need specific ones)
CREATE TEMP TABLE temp_inventories (
    id INT,
    version INT,
    set_num VARCHAR(20)
);

-- Import all inventories to temp table
\echo 'Importing inventories.csv...'
\COPY temp_inventories FROM '/home/woosaah/lego-sorter/downloads/inventories.csv' WITH (FORMAT csv, HEADER true);

\echo ''
\echo 'Finding inventory IDs for your F1 sets...'

-- Find the inventory IDs for our target sets (latest version only)
CREATE TEMP TABLE target_inventories AS
SELECT DISTINCT ON (set_num) 
    id as inventory_id,
    set_num,
    version
FROM temp_inventories
WHERE set_num IN ('77250-1', '77248-1', '76919-1', '76909-1')
ORDER BY set_num, version DESC;

-- Show what we found
SELECT 'Found inventory for ' || set_num || ' (inventory_id: ' || inventory_id || ', version: ' || version || ')' as status
FROM target_inventories;

\echo ''
\echo 'Creating temporary table for inventory parts...'

-- Create temporary table for all inventory parts
CREATE TEMP TABLE temp_inventory_parts (
    inventory_id INT,
    part_num VARCHAR(20),
    color_id INT,
    quantity INT,
    is_spare BOOLEAN,
    img_url TEXT
);

-- Import all inventory parts
\echo 'Importing inventory_parts.csv (this is the big one, may take 2-3 minutes)...'
\COPY temp_inventory_parts FROM '/home/woosaah/lego-sorter/downloads/inventory_parts.csv' WITH (FORMAT csv, HEADER true);

\echo ''
\echo 'Filtering and importing parts for your F1 sets...'

-- Insert only the parts for our target sets
INSERT INTO set_parts_required (set_num, part_num, color_id, quantity_needed, is_spare, img_url)
SELECT 
    ti.set_num,
    tip.part_num,
    tip.color_id,
    tip.quantity,
    COALESCE(tip.is_spare, false),
    tip.img_url
FROM temp_inventory_parts tip
JOIN target_inventories ti ON tip.inventory_id = ti.inventory_id
ON CONFLICT (set_num, part_num, color_id, is_spare) 
DO UPDATE SET quantity_needed = EXCLUDED.quantity_needed;

\echo ''
\echo 'Updating set part counts...'

-- Update the num_parts field in f1_sets
UPDATE f1_sets 
SET num_parts = (
    SELECT SUM(quantity_needed) 
    FROM set_parts_required 
    WHERE set_num = f1_sets.set_num 
      AND (is_spare = false OR is_spare IS NULL)
);

\echo ''
\echo '============================================================'
\echo 'IMPORT COMPLETE!'
\echo '============================================================'
\echo ''

-- Show results
\echo 'Your F1 Sets:'
SELECT 
    team_name,
    set_num,
    num_parts || ' parts' as total_parts
FROM f1_sets
ORDER BY team_name;

\echo ''
\echo 'Overall Progress:'
SELECT * FROM parts_progress;

\echo ''
\echo '============================================================'
\echo 'Next Steps:'
\echo '  1. Check missing parts: SELECT * FROM missing_parts LIMIT 20;'
\echo '  2. View by team: SELECT * FROM missing_parts WHERE team_name = ''McLaren'';'
\echo '  3. Ready to build the web UI!'
\echo '============================================================'
