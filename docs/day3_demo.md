# Day 3 demo: the agent on the sample notes

Model: `databricks-llama-4-maverick` on Databricks Free Edition. Notes: `sample_notes/` (fictional DS 301 course).
Single runs at temperature 0; wording can change if the prompt or model changes.

## Answerable from the notes

**Question:** Why are shuffles expensive in Spark?

**Status:** `answered` &nbsp; **Tokens:** 2952

- Searched `{"query": "Spark shuffle expensive"}` -> `week1_spark_basics.md#narrow-vs-wide-transformations-0`, `week1_spark_basics.md#partitions-0`, `week1_spark_basics.md#why-spark-0`, `week1_spark_basics.md#architecture-0`
- Answer rejected by verification, model asked to revise: No citation on: "This is due to the fact that wide transformations, such as `groupBy`, `join`, or"

**Answer:**

> Shuffles are expensive in Spark because they involve redistributing data across the network [week1_spark_basics.md > Narrow vs wide transformations]. A common tuning goal is to reduce how many shuffles you do and how much data goes through them [week1_spark_basics.md > Narrow vs wide transformations]. The notes do not cover why shuffles are expensive beyond the fact that they involve data redistribution across the network.

## Partly in the notes

**Question:** Explain slowly changing dimension type 2, and how Delta Lake MERGE implements it.

**Status:** `answered` &nbsp; **Tokens:** 3117

- Searched `{"query": "slowly changing dimension type 2 Delta Lake MERGE"}` -> `week3_data_modeling.md#slowly-changing-dimensions-0`, `week4_data_quality.docx#schema-validation-0`, `week4_data_quality.docx#dimensions-of-data-quality-0`, `week5_sql_performance_slides.pdf#page-2-0`
- Answer rejected by verification, model asked to revise: The answer contains tool-call text. Call the tool properly or answer.; No citation on: "Delta Lake MERGE is not directly mentioned in the search results, so I will sear"; No citation on: "search_notes(query=Delta Lake MERGE SCD Type 2)"

**Answer:**

> Slowly Changing Dimension (SCD) Type 2 is a method of handling changes to dimension attributes over time by adding a new row for the changed entity, with `valid_from`, `valid_to`, and a current-row flag, thus keeping a full history [week3_data_modeling.md > Slowly changing dimensions].
>
> I can't find how Delta Lake MERGE implements SCD Type 2 in your notes.

## Not in the notes

**Question:** How does Kafka consumer group rebalancing work?

**Status:** `answered` &nbsp; **Tokens:** 1385

- Searched `{"query": "Kafka consumer group rebalancing"}` -> `week4_data_quality.docx#dimensions-of-data-quality-0`

**Answer:**

> I can't find this in your notes.
