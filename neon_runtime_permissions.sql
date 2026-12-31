-- Run as transactiq_migrator in the dedicated TransactIQ database.
-- Re-run before migrations to set defaults, and after migrations to grant existing
-- objects (including the alerts identity sequence). This script does not create roles,
-- change role attributes, grant schema CREATE, or require superuser privileges.

BEGIN;

DO $$
BEGIN
    IF current_user <> 'transactiq_migrator' THEN
        RAISE EXCEPTION
            'Run neon_runtime_permissions.sql as transactiq_migrator; current role is %',
            current_user;
    END IF;
END
$$;

ALTER DEFAULT PRIVILEGES FOR ROLE transactiq_migrator IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO transactiq_app;

ALTER DEFAULT PRIVILEGES FOR ROLE transactiq_migrator IN SCHEMA public
    GRANT USAGE ON SEQUENCES TO transactiq_app;

GRANT SELECT, INSERT, UPDATE, DELETE
    ON ALL TABLES IN SCHEMA public
    TO transactiq_app;

GRANT USAGE
    ON ALL SEQUENCES IN SCHEMA public
    TO transactiq_app;

COMMIT;
