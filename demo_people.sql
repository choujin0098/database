-- Fictional LibriNova demo readers and staff for an already initialized database.
-- INSERT IGNORE avoids changing a record if its unique card/employee number exists.
USE harbor_library;

INSERT IGNORE INTO members(card_number,name,phone,email,status) VALUES
('M-1004','Clara Lim','+62-800-555-0104','clara.lim@example.test','active'),
('M-1005','Yusuf Pratama','+62-800-555-0105','yusuf.pratama@example.test','active'),
('M-1006','Siti Amalia','+62-800-555-0106','siti.amalia@example.test','active'),
('M-1007','Theo Hartono','+62-800-555-0107','theo.hartono@example.test','active');

INSERT IGNORE INTO staff(employee_number,name,status) VALUES
('E-03','Maya Santoso','active'),
('E-04','Raka Wijaya','active'),
('E-05','Nina Prameswari','active');
