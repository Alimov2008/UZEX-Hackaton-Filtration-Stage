# UZEX DuckDB Analytical Database Schema

## Overview
The UZEX Intelligence engine uses an embedded, high-performance **DuckDB** database stored at `data/uzex.duckdb`.
The analytical database normalizes 500,000 transaction records spanning 2022 through 2026, contracts, participants, brokers, and daily official exchange rates.

## Tables & Columns

### 1. `deals` (500,000 rows)
Primary analytical fact table containing individual transactions.
- `deal_id` (VARCHAR, PK): Unique trade identifier.
- `deal_date` (DATE, Indexed): Date when transaction occurred.
- `deal_year` (INTEGER, Indexed): Extracted calendar year (2022-2026).
- `deal_month` (INTEGER): Extracted calendar month (1-12).
- `deal_time` (VARCHAR): Transaction timestamp (Tashkent time).
- `trading_type` (VARCHAR): Auction type (Английский аукцион, Обратный аукцион, Двусторонний аукцион).
- `quantity_lots` (DOUBLE): Number of lots traded.
- `lot_size` (DOUBLE): Measurement units per single lot.
- `unit` (VARCHAR): Physical unit of measurement (kg, ton, piece, m3, etc.).
- `volume_units` (DOUBLE): Physical volume calculated as `quantity_lots * lot_size`.
- `deal_amount` (DOUBLE): Nominal transaction amount in contract currency.
- `currency` (VARCHAR): 'UZS' for domestic contracts or 'USD' for export contracts.
- `usd_rate` (DOUBLE): Official exchange rate on `deal_date`.
- `amount_uzs` (DOUBLE): Standardized financial volume in UZS (`deal_amount * usd_rate` for USD, `deal_amount` for UZS).
- `start_price` (DOUBLE): Auction starting price per unit.
- `unit_price` (DOUBLE): Effective traded unit price (`deal_amount / volume_units`).
- `contract_id` (VARCHAR, FK -> contracts.contract_id, Indexed).
- `product_name` (VARCHAR, Indexed): Full product specification.
- `region` (VARCHAR): Warehouse region of seller.
- `contract_type` (VARCHAR): 'Внутренний' or 'Экспортный'.
- `contract_form` (VARCHAR): 'Спот', 'Форвард', or 'Фьючерс'.
- `deal_status` (VARCHAR, Indexed): Status on snapshot date (Исполнен, Оплачен, Новый, Аннулирован(Не оплачен), etc.).
- `seller_inn` (VARCHAR, FK -> participants.inn, Indexed).
- `buyer_inn` (VARCHAR, FK -> participants.inn, Indexed).
- `seller_broker` (VARCHAR, FK -> brokers.broker_code).
- `buyer_broker` (VARCHAR, FK -> brokers.broker_code).
- `payment_date` (DATE): Actual payment date (NULL if unpaid).
- `delivery_date` (DATE): Actual goods delivery date (NULL if undelivered).
- `delivered_lots` (DOUBLE): Quantity of lots physically delivered.

### 2. `contracts` (6,616 rows)
Contract master data catalog registered by commodity producers/sellers.
- `contract_id` (VARCHAR, PK): Contract number.
- `product_name` (VARCHAR): Commodity name.
- `brand` (VARCHAR): Commodity brand.
- `size` (VARCHAR): Dimensions/sizing.
- `grade` (VARCHAR): Grade/quality class.
- `product_type` (VARCHAR): Product type specification.
- `product_class` (VARCHAR): Product classification.
- `tnved_code` (VARCHAR): Harmonized System (HS / TN VED) code.
- `product_group` (VARCHAR): Broad commodity grouping.
- `category` (VARCHAR): Category of commodity.
- `industry` (VARCHAR): Sector / industry branch.
- `unit` (VARCHAR): Measurement unit.
- `lot_size` (DOUBLE): Size per lot.
- `currency` (VARCHAR): 'Узбекский сум' or 'Доллар США'.
- `base_price` (DOUBLE): Baseline catalog registration price.
- `deposit_pct` (DOUBLE): Required deposit %.
- `delivery_basis` (VARCHAR): Incoterms delivery basis (e.g., EXW, FCA, CPT).
- `packaging` (VARCHAR): Packaging specifications.
- `region` (VARCHAR): Storage region.
- `warehouse_address` (VARCHAR): Storage facility address.
- `trading_type` (VARCHAR): Trading auction format.
- `contract_type` (VARCHAR): 'Внутренний' or 'Экспортный'.
- `contract_form` (VARCHAR): 'Спот', 'Форвард', or 'Фьючерс'.
- `payment_deadline_days` (INTEGER): Payment timeline (calendar days from deal).
- `delivery_deadline_days` (INTEGER): Delivery timeline (calendar days from payment).
- `seller_inn` (VARCHAR, FK -> participants.inn).
- `reg_date` (DATE): Contract listing date.
- `valid_until` (DATE): Contract validity expiration date.

### 3. `participants` (14,392 rows)
Registered market legal entities acting as buyers or sellers.
- `inn` (VARCHAR, PK): 9-digit tax identification number.
- `name` (VARCHAR, Indexed): Registered company name.
- `region` (VARCHAR): Administrative region of registration.
- `activity_type` (VARCHAR): Economic industry activity.
- `role` (VARCHAR): Primary participant role ('Продавец' / 'Покупатель').
- `vat_payer` (BOOLEAN): VAT payer flag.

### 4. `brokers` (120 rows)
Licensed exchange brokerage firms.
- `broker_code` (VARCHAR, PK): Official exchange broker identifier.
- `broker_name` (VARCHAR): Brokerage firm legal name.
- `inn` (VARCHAR): Broker INN.
- `region` (VARCHAR): Region of broker headquarters.

### 5. `usd_rates` (1,765 rows)
Daily official exchange rates used for accurate financial conversions.
- `rate_date` (DATE, PK): Calendar date (2022-01-01 to 2026-10-31).
- `usd_rate` (DOUBLE): UZS per 1 USD.

## Views

- `v_active_deals`: Filtered subset excluding `Аннулирован(Не оплачен)` (cancelled trades).
- `v_deals_enriched`: Complete multi-table view pre-joining seller and buyer participant names, broker names, and contract metadata.
