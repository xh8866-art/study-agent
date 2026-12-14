# DS 301 Week 3: Data Modeling for Warehouses

*Fictional course notes written for the study-agent demo.*

## OLTP vs OLAP

**OLTP** systems run an application's day-to-day transactions: many small reads and writes, normalized tables, strong consistency. **OLAP** systems support analysis: fewer, larger queries that scan and aggregate many rows, usually over denormalized tables. A data warehouse is an OLAP system.

## Star schema

A star schema has one central **fact table** surrounded by **dimension tables**.

- A **fact table** stores measurable events, such as one row per order line, with numeric measures (quantity, amount) and foreign keys to dimensions.
- A **dimension table** stores descriptive context, such as customer, product, or date, with one row per entity.

Star schemas are popular because queries need only one join from the fact table to each dimension, which is fast and easy to read.

## Grain

The **grain** is what one row of the fact table represents, for example "one row per order line." Decide the grain first, before choosing dimensions or measures. Mixing grains in a single fact table gives wrong totals.

## Snowflake schema

A snowflake schema normalizes the dimensions into further sub-tables (for example, product splits into product, category, and department). It saves storage and reduces redundancy, but needs more joins and is harder to query than a star schema.

## Slowly changing dimensions

Dimension attributes change over time, such as a customer moving to a new city. The course covers three common approaches:

- **Type 1:** overwrite the old value. Simple, but history is lost.
- **Type 2:** add a new row for the changed entity, with `valid_from`, `valid_to`, and a current-row flag. Full history is kept, and each fact can join to the version that was true at the time.
- **Type 3:** add a column holding the previous value. Keeps only one step of history.

## Columnar storage

Warehouses typically store data by column instead of by row. A query that reads three columns out of fifty only reads those three, and similar values stored together compress well. This is why analytic scans are fast on columnar formats like Parquet.

## Partitioning

Partitioning splits a large table into pieces by a column, commonly the date. A query that filters on the partition column reads only the matching pieces and skips the rest.
