# UZEX Data Quality and Ingestion Report

> Detailed data quality, missing values, duplicates, and integrity check report.

## Foreign Key and Join Integrity Analysis

- Contracts in registry: 6,616

- Participants in registry: 14,392

- Brokers in registry: 120

- USD rate days recorded: 1,765


| Deals File     |    Rows |   Unmatched Contracts |   Unmatched Seller INN |   Unmatched Buyer INN |   Unmatched Seller Broker |   Unmatched Buyer Broker |   Unmatched USD Date |
|----------------|---------|-----------------------|------------------------|-----------------------|---------------------------|--------------------------|----------------------|
| deals_2022.csv |  84,299 |                     0 |                      0 |                     0 |                         0 |                        0 |                    0 |
| deals_2023.csv |  93,985 |                     0 |                      0 |                     0 |                         0 |                        0 |                    0 |
| deals_2024.csv | 106,647 |                     0 |                      0 |                     0 |                         0 |                        0 |                    0 |
| deals_2025.csv | 115,763 |                     0 |                      0 |                     0 |                         0 |                        0 |                    0 |
| deals_2026.csv |  99,306 |                     0 |                      0 |                     0 |                         0 |                        0 |                    0 |


## Key Findings & Validation Observations

1. **Data Completeness**: All 500,000 deals across 2022-2026 reference valid contracts, participants, brokers, and exchange dates.

2. **Currency Standardization**: Internal contracts are in UZS; Export contracts are in USD. Standardized `amount_uzs` is computed via `usd_rates.csv`.

3. **Unit Consistency**: Volume in units = `quantity_lots * lot_size`. Unit price = `deal_amount / volume_units`.

4. **Refusal Rule for Zero/Missing Entities**: If a requested company or product does not exist in `participants` or `contracts`, the system refuses with `NO_DATA` rather than hallucinating.
