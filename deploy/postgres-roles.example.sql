-- Least-privilege PostgreSQL 16 role template for CampTower.
-- Replace every placeholder password before executing as the PostgreSQL
-- database owner/superuser against the target database (default: fliegerlager).

CREATE ROLE camptower_app WITH LOGIN PASSWORD 'replace-with-app-db-password';
CREATE ROLE camptower_worker WITH LOGIN PASSWORD 'replace-with-worker-db-password';
CREATE ROLE camptower_backup WITH LOGIN PASSWORD 'replace-with-backup-db-password';

GRANT CONNECT ON DATABASE fliegerlager TO camptower_app;
GRANT CONNECT ON DATABASE fliegerlager TO camptower_worker;
GRANT CONNECT ON DATABASE fliegerlager TO camptower_backup;

-- App container: runs Django migrations and reads/writes application data.
-- Before switching APP_DATABASE_URL on an existing installation, transfer
-- ownership of the existing CampTower objects as described in deploy/README.md
-- (PostgreSQL-Rollen). DML grants alone do not allow ALTER TABLE.
GRANT USAGE, CREATE ON SCHEMA public TO camptower_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO camptower_app;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO camptower_app;

-- Background workers: DML only, no schema/DDL privileges.
GRANT USAGE ON SCHEMA public TO camptower_worker;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO camptower_worker;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO camptower_worker;

ALTER DEFAULT PRIVILEGES FOR ROLE camptower_app IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO camptower_worker;
ALTER DEFAULT PRIVILEGES FOR ROLE camptower_app IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO camptower_worker;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO camptower_app, camptower_worker;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO camptower_app, camptower_worker;

-- Backup role (updater / pg_dump): strictly read-only across all schemas and tables.
GRANT pg_read_all_data TO camptower_backup;
