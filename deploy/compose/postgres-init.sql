-- One database and one role per service: each service owns its data (TR-1).
CREATE ROLE wallet LOGIN PASSWORD 'wallet_dev';
CREATE DATABASE walletdb OWNER wallet;
CREATE ROLE catalog LOGIN PASSWORD 'catalog_dev';
CREATE DATABASE catalogdb OWNER catalog;
