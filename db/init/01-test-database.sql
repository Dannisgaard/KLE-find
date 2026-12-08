-- Runs once, when the database volume is created for the first time.
-- Creates the separate test database used by pytest (see app/tests/conftest.py).
CREATE DATABASE kle_test;
