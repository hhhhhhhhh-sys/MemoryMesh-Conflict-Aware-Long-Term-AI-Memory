USE memorymesh_db;

-- Demo-only data. Password: DemoUser123!
INSERT IGNORE INTO users (id, name, email, password_hash, role)
VALUES ('11111111-1111-4111-8111-111111111111', 'MemoryMesh Demo', 'demo-sample@example.com',
        'pbkdf2_sha256$8ad2dd775108ba8131af362e9857125e$6c681d2b776b9963b84a008bbb04c9c0693af25a513db6a19f2f78febb973735',
        'user');

INSERT IGNORE INTO memories
(id, user_id, information, category, entity, subject, source, confidence, status, verification_status, original_statement, valid_from, valid_until)
VALUES
('20000000-0000-4000-8000-000000000001','11111111-1111-4111-8111-111111111111','The company used MySQL in January 2026','Technology','Company','MySQL','sample',0.95,'historical','verified','The company used MySQL in January 2026','2026-01-01 09:00:00','2026-03-01 09:00:00'),
('20000000-0000-4000-8000-000000000002','11111111-1111-4111-8111-111111111111','The company migrated to PostgreSQL in March 2026','Technology','Company','PostgreSQL','sample',0.95,'active','verified','The company migrated to PostgreSQL in March 2026','2026-03-01 09:00:00',NULL),
('20000000-0000-4000-8000-000000000003','11111111-1111-4111-8111-111111111111','Aisha Sharma works in the IT department','People','Aisha Sharma','IT department','sample',0.90,'active','verified','Aisha Sharma works in the IT department','2026-02-10 09:00:00',NULL),
('20000000-0000-4000-8000-000000000004','11111111-1111-4111-8111-111111111111','The Atlas project status is completed','Projects','Atlas','Completed','sample',0.88,'active','verified','The Atlas project status is completed','2026-05-20 09:00:00',NULL),
('20000000-0000-4000-8000-000000000005','11111111-1111-4111-8111-111111111111','The engineering team prefers TypeScript','Preferences','Engineering','TypeScript','sample',0.75,'context-dependent','unverified','The engineering team prefers TypeScript','2026-06-15 09:00:00',NULL);

INSERT IGNORE INTO memory_relationships
(id, source_memory_id, target_memory_id, relationship_type, label)
VALUES
('30000000-0000-4000-8000-000000000001','20000000-0000-4000-8000-000000000001','20000000-0000-4000-8000-000000000002','updated_by','Database migration'),
('30000000-0000-4000-8000-000000000002','20000000-0000-4000-8000-000000000003','20000000-0000-4000-8000-000000000004','related','Company knowledge');

INSERT IGNORE INTO memory_sources
(id, memory_id, source_type, source_reference, original_statement, confidence, verification_status)
VALUES
('40000000-0000-4000-8000-000000000001','20000000-0000-4000-8000-000000000001','sample','demo-workflow','The company used MySQL in January 2026',0.95,'verified'),
('40000000-0000-4000-8000-000000000002','20000000-0000-4000-8000-000000000002','sample','demo-workflow','The company migrated to PostgreSQL in March 2026',0.95,'verified'),
('40000000-0000-4000-8000-000000000003','20000000-0000-4000-8000-000000000003','sample','demo-workflow','Aisha Sharma works in the IT department',0.90,'verified'),
('40000000-0000-4000-8000-000000000004','20000000-0000-4000-8000-000000000004','sample','demo-workflow','The Atlas project status is completed',0.88,'verified'),
('40000000-0000-4000-8000-000000000005','20000000-0000-4000-8000-000000000005','sample','demo-workflow','The engineering team prefers TypeScript',0.75,'unverified');

INSERT IGNORE INTO memory_versions
(id, memory_id, information, status, valid_from, valid_until, reason, source)
VALUES
('50000000-0000-4000-8000-000000000001','20000000-0000-4000-8000-000000000001','The company used MySQL in January 2026','historical','2026-01-01 09:00:00','2026-03-01 09:00:00','Company migrated to PostgreSQL','sample');

INSERT IGNORE INTO memory_conflicts
(id, user_id, memory_id, new_memory_id, conflict_type, status, details, recommendation)
VALUES
('60000000-0000-4000-8000-000000000001','11111111-1111-4111-8111-111111111111','20000000-0000-4000-8000-000000000001','20000000-0000-4000-8000-000000000002','updated','pending','Review the recorded MySQL-to-PostgreSQL database migration.','Check source and dates, then confirm or reject the new database.');
