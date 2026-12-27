-- PostgreSQL Row-Level Security (RLS) Policies for Twiggy Genie
--
-- This file contains the RLS policies that should be applied in production.
-- Apply these AFTER creating users and granting permissions.
--
-- NOTE: These policies require PostgreSQL 15+ and the application to connect
-- with a role that has the necessary permissions.

-- Enable RLS on user-owned tables
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE api_tokens ENABLE ROW LEVEL SECURITY;

-- Users table RLS policy
-- Users can only read/write their own row
CREATE POLICY users_self_access ON users
    USING (id = (SELECT current_setting('app.current_user_id', true)::uuid))
    WITH CHECK (id = (SELECT current_setting('app.current_user_id', true)::uuid));

-- User profiles table RLS policy
-- Users can only access their own profile
CREATE POLICY user_profiles_self_access ON user_profiles
    USING (user_id = (SELECT current_setting('app.current_user_id', true)::uuid))
    WITH CHECK (user_id = (SELECT current_setting('app.current_user_id', true)::uuid));

-- API tokens table RLS policy
-- Users can only access their own tokens
CREATE POLICY api_tokens_self_access ON api_tokens
    USING (user_id = (SELECT current_setting('app.current_user_id', true)::uuid));

-- Grant database role permissions
-- Replace 'twiggy_app' with your application's database role
-- GRANT SELECT, INSERT, UPDATE, DELETE ON users TO twiggy_app;
-- GRANT SELECT, INSERT, UPDATE, DELETE ON user_profiles TO twiggy_app;
-- GRANT SELECT, INSERT, UPDATE, DELETE ON api_tokens TO twiggy_app;

-- Note: The application must set the 'app.current_user_id' session variable
-- after authentication using: SET app.current_user_id = '<user-id>';
