-- Fictional LibriNova demo readers and staff for an already initialized database.
-- INSERT IGNORE avoids changing a record if its unique card/employee number exists.
USE librinova;

INSERT IGNORE INTO members(card_number,name,phone,email,address,status) VALUES
('M-1004','Clara Lim','+62-800-555-0104','clara.lim@example.test','Jl. Kemang Raya No. 12, Jakarta Selatan','active'),
('M-1005','Yusuf Pratama','+62-800-555-0105','yusuf.pratama@example.test','Jl. Menteng Raya No. 45, Jakarta Pusat','active'),
('M-1006','Siti Amalia','+62-800-555-0106','siti.amalia@example.test','Jl. Kelapa Gading Boulevard No. 8, Jakarta Utara','active'),
('M-1007','Theo Hartono','+62-800-555-0107','theo.hartono@example.test','Jl. Puri Indah Raya No. 21, Jakarta Barat','active');

INSERT IGNORE INTO staff(employee_number,name,status) VALUES
('E-03','Maya Santoso','active'),
('E-04','Raka Wijaya','active'),
('E-05','Nina Prameswari','active');

-- Optional cleanup example (uncomment to remove old cancelled reservations):
-- DELETE FROM reservations
-- WHERE status = 'cancelled' AND cancelled_at < NOW() - INTERVAL 1 YEAR;
