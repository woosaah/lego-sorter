-- LEGO F1 Multi-Set Sorter Database Schema
-- For tracking parts across McLaren, Alpine, Haas, Mercedes builds

-- Drop existing tables if recreating
DROP TABLE IF EXISTS parts_found_log CASCADE;
DROP TABLE IF EXISTS set_parts_required CASCADE;
DROP TABLE IF EXISTS f1_sets CASCADE;
DROP TABLE IF EXISTS lego_colors CASCADE;
DROP TABLE IF EXISTS lego_parts CASCADE;
DROP TABLE IF EXISTS lego_part_categories CASCADE;

-- Part categories (from Rebrickable)
CREATE TABLE lego_part_categories (
    id INT PRIMARY KEY,
    name VARCHAR(200)
);

-- Parts master list (from Rebrickable parts.csv)
CREATE TABLE lego_parts (
    part_num VARCHAR(20) PRIMARY KEY,
    name TEXT,
    part_cat_id INT REFERENCES lego_part_categories(id),
    part_material VARCHAR(20)
);

-- Colors (from Rebrickable colors.csv)
CREATE TABLE lego_colors (
    id INT PRIMARY KEY,
    name VARCHAR(50),
    rgb VARCHAR(6),
    is_trans BOOLEAN
);

-- Your F1 sets
CREATE TABLE f1_sets (
    set_num VARCHAR(20) PRIMARY KEY,
    set_name TEXT NOT NULL,
    team_name VARCHAR(50),
    theme_color VARCHAR(20),
    num_parts INT,
    year INT
);

-- Required parts per set (from Rebrickable inventory_parts.csv)
CREATE TABLE set_parts_required (
    id SERIAL PRIMARY KEY,
    set_num VARCHAR(20) REFERENCES f1_sets(set_num) ON DELETE CASCADE,
    part_num VARCHAR(20) REFERENCES lego_parts(part_num),
    color_id INT REFERENCES lego_colors(id),
    quantity_needed INT NOT NULL,
    quantity_found INT DEFAULT 0,
    is_spare BOOLEAN DEFAULT false,
    img_url TEXT,
    UNIQUE(set_num, part_num, color_id, is_spare)
);

-- Log of found parts (audit trail)
CREATE TABLE parts_found_log (
    id SERIAL PRIMARY KEY,
    set_num VARCHAR(20) REFERENCES f1_sets(set_num),
    part_num VARCHAR(20),
    color_id INT,
    found_at TIMESTAMP DEFAULT NOW(),
    found_by VARCHAR(20) DEFAULT 'Stuart',
    notes TEXT
);

-- Create indexes for performance
CREATE INDEX idx_set_parts_set ON set_parts_required(set_num);
CREATE INDEX idx_set_parts_part ON set_parts_required(part_num);
CREATE INDEX idx_set_parts_color ON set_parts_required(color_id);
CREATE INDEX idx_found_log_set ON parts_found_log(set_num);
CREATE INDEX idx_found_log_time ON parts_found_log(found_at);

-- Insert your F1 sets
INSERT INTO f1_sets (set_num, set_name, team_name, theme_color, year) VALUES
    ('77250-1', 'MoneyGram Haas F1 Team VF-24', 'Haas', '#B6BABD', 2025),
    ('77248-1', 'BWT Alpine F1 Team A524', 'Alpine', '#0090FF', 2025),
    ('76919-1', '2023 McLaren Formula 1 Car', 'McLaren', '#FF8700', 2024),
    ('76909-1', 'Mercedes-AMG F1 W12 E Performance & Project One', 'Mercedes', '#00D2BE', 2022);

-- Useful views for quick queries
CREATE VIEW parts_progress AS
SELECT 
    s.set_num,
    s.team_name,
    s.set_name,
    COUNT(DISTINCT spr.id) as total_parts_unique,
    SUM(spr.quantity_needed) as total_parts_count,
    SUM(spr.quantity_found) as parts_found_count,
    ROUND(100.0 * SUM(spr.quantity_found) / NULLIF(SUM(spr.quantity_needed), 0), 1) as completion_percent
FROM f1_sets s
LEFT JOIN set_parts_required spr ON s.set_num = spr.set_num
WHERE spr.is_spare = false OR spr.is_spare IS NULL
GROUP BY s.set_num, s.team_name, s.set_name
ORDER BY s.team_name;

CREATE VIEW missing_parts AS
SELECT 
    s.set_num,
    s.team_name,
    spr.part_num,
    p.name as part_name,
    c.name as color_name,
    c.rgb as color_rgb,
    spr.quantity_needed,
    spr.quantity_found,
    (spr.quantity_needed - spr.quantity_found) as still_needed,
    spr.img_url
FROM set_parts_required spr
JOIN f1_sets s ON spr.set_num = s.set_num
JOIN lego_parts p ON spr.part_num = p.part_num
JOIN lego_colors c ON spr.color_id = c.id
WHERE spr.quantity_found < spr.quantity_needed
  AND (spr.is_spare = false OR spr.is_spare IS NULL)
ORDER BY s.team_name, (spr.quantity_needed - spr.quantity_found) DESC;

COMMENT ON TABLE lego_parts IS 'Master list of all LEGO parts from Rebrickable';
COMMENT ON TABLE f1_sets IS 'The F1 car sets Stuart is building';
COMMENT ON TABLE set_parts_required IS 'Parts needed for each set with tracking';
COMMENT ON TABLE parts_found_log IS 'Audit log of when parts were found';
COMMENT ON VIEW parts_progress IS 'Overall completion percentage per set';
COMMENT ON VIEW missing_parts IS 'Parts still needed to complete each set';-- LEGO F1 Multi-Set Sorter Database Schema
-- For tracking parts across McLaren, Alpine, Haas, Mercedes builds

-- Drop existing tables if recreating
DROP TABLE IF EXISTS parts_found_log CASCADE;
DROP TABLE IF EXISTS set_parts_required CASCADE;
DROP TABLE IF EXISTS f1_sets CASCADE;
DROP TABLE IF EXISTS lego_colors CASCADE;
DROP TABLE IF EXISTS lego_parts CASCADE;
DROP TABLE IF EXISTS lego_part_categories CASCADE;

-- Part categories (from Rebrickable)
CREATE TABLE lego_part_categories (
    id INT PRIMARY KEY,
    name VARCHAR(200)
);

-- Parts master list (from Rebrickable parts.csv)
CREATE TABLE lego_parts (
    part_num VARCHAR(20) PRIMARY KEY,
    name TEXT,
    part_cat_id INT REFERENCES lego_part_categories(id),
    part_material VARCHAR(20)
);

-- Colors (from Rebrickable colors.csv)
CREATE TABLE lego_colors (
    id INT PRIMARY KEY,
    name VARCHAR(50),
    rgb VARCHAR(6),
    is_trans BOOLEAN
);

-- Your F1 sets
CREATE TABLE f1_sets (
    set_num VARCHAR(20) PRIMARY KEY,
    set_name TEXT NOT NULL,
    team_name VARCHAR(50),
    theme_color VARCHAR(20),
    num_parts INT,
    year INT
);

-- Required parts per set (from Rebrickable inventory_parts.csv)
CREATE TABLE set_parts_required (
    id SERIAL PRIMARY KEY,
    set_num VARCHAR(20) REFERENCES f1_sets(set_num) ON DELETE CASCADE,
    part_num VARCHAR(20) REFERENCES lego_parts(part_num),
    color_id INT REFERENCES lego_colors(id),
    quantity_needed INT NOT NULL,
    quantity_found INT DEFAULT 0,
    is_spare BOOLEAN DEFAULT false,
    img_url TEXT,
    UNIQUE(set_num, part_num, color_id, is_spare)
);

-- Log of found parts (audit trail)
CREATE TABLE parts_found_log (
    id SERIAL PRIMARY KEY,
    set_num VARCHAR(20) REFERENCES f1_sets(set_num),
    part_num VARCHAR(20),
    color_id INT,
    found_at TIMESTAMP DEFAULT NOW(),
    found_by VARCHAR(20) DEFAULT 'Stuart',
    notes TEXT
);

-- Create indexes for performance
CREATE INDEX idx_set_parts_set ON set_parts_required(set_num);
CREATE INDEX idx_set_parts_part ON set_parts_required(part_num);
CREATE INDEX idx_set_parts_color ON set_parts_required(color_id);
CREATE INDEX idx_found_log_set ON parts_found_log(set_num);
CREATE INDEX idx_found_log_time ON parts_found_log(found_at);

-- Insert your F1 sets
INSERT INTO f1_sets (set_num, set_name, team_name, theme_color, year) VALUES
    ('77250-1', 'MoneyGram Haas F1 Team VF-24', 'Haas', '#B6BABD', 2025),
    ('77248-1', 'BWT Alpine F1 Team A524', 'Alpine', '#0090FF', 2025),
    ('76919-1', '2023 McLaren Formula 1 Car', 'McLaren', '#FF8700', 2024),
    ('76909-1', 'Mercedes-AMG F1 W12 E Performance & Project One', 'Mercedes', '#00D2BE', 2022);

-- Useful views for quick queries
CREATE VIEW parts_progress AS
SELECT 
    s.set_num,
    s.team_name,
    s.set_name,
    COUNT(DISTINCT spr.id) as total_parts_unique,
    SUM(spr.quantity_needed) as total_parts_count,
    SUM(spr.quantity_found) as parts_found_count,
    ROUND(100.0 * SUM(spr.quantity_found) / NULLIF(SUM(spr.quantity_needed), 0), 1) as completion_percent
FROM f1_sets s
LEFT JOIN set_parts_required spr ON s.set_num = spr.set_num
WHERE spr.is_spare = false OR spr.is_spare IS NULL
GROUP BY s.set_num, s.team_name, s.set_name
ORDER BY s.team_name;

CREATE VIEW missing_parts AS
SELECT 
    s.set_num,
    s.team_name,
    spr.part_num,
    p.name as part_name,
    c.name as color_name,
    c.rgb as color_rgb,
    spr.quantity_needed,
    spr.quantity_found,
    (spr.quantity_needed - spr.quantity_found) as still_needed,
    spr.img_url
FROM set_parts_required spr
JOIN f1_sets s ON spr.set_num = s.set_num
JOIN lego_parts p ON spr.part_num = p.part_num
JOIN lego_colors c ON spr.color_id = c.id
WHERE spr.quantity_found < spr.quantity_needed
  AND (spr.is_spare = false OR spr.is_spare IS NULL)
ORDER BY s.team_name, (spr.quantity_needed - spr.quantity_found) DESC;

COMMENT ON TABLE lego_parts IS 'Master list of all LEGO parts from Rebrickable';
COMMENT ON TABLE f1_sets IS 'The F1 car sets Stuart is building';
COMMENT ON TABLE set_parts_required IS 'Parts needed for each set with tracking';
COMMENT ON TABLE parts_found_log IS 'Audit log of when parts were found';
COMMENT ON VIEW parts_progress IS 'Overall completion percentage per set';
COMMENT ON VIEW missing_parts IS 'Parts still needed to complete each set';
