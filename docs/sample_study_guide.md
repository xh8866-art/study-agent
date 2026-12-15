# DS 301 study guide (sample notes)

Every point is generated from, and cited to, your notes. "Must know" and "If time" are the model's judgement of each section on its own.

## Must know

**week1_spark_basics.md**

- Spark processes large data by splitting it into partitions and working on them in parallel across a cluster. [week1_spark_basics.md > Why Spark]
- A Spark application consists of one driver and many executors. [week1_spark_basics.md > Architecture]
- Spark does not execute transformations until an action is called. [week1_spark_basics.md > Lazy evaluation]
- Data is divided into partitions, and one task processes one partition. [week1_spark_basics.md > Partitions]
- A DataFrame is a distributed table with named columns and a schema. [week1_spark_basics.md > DataFrames vs RDDs]
- Spark caches DataFrame data in memory when `cache()` or `persist()` is called. [week1_spark_basics.md > Caching]

**week2_airflow_orchestration.md**

- An orchestrator decides when tasks run, in what order, and what happens when one fails. [week2_airflow_orchestration.md > What orchestration does]
- A DAG is a set of tasks with dependencies between them. [week2_airflow_orchestration.md > Core concepts]
- Scheduler reads DAG files and queues due task instances. [week2_airflow_orchestration.md > Components]
- A DAG run is produced by each scheduled interval. [week2_airflow_orchestration.md > Schedules and runs]
- A task is idempotent if running it twice with the same inputs gives the same result as running it once. [week2_airflow_orchestration.md > Idempotency]
- Tasks can be configured with retries and a retry delay. [week2_airflow_orchestration.md > Retries and failure handling]
- XComs are used to pass small pieces of data between tasks. [week2_airflow_orchestration.md > Passing data between tasks]

**week3_data_modeling.md**

- OLTP systems run an application's day-to-day transactions with many small reads and writes. [week3_data_modeling.md > OLTP vs OLAP]
- A star schema has one central fact table surrounded by dimension tables. [week3_data_modeling.md > Star schema]
- Grain is what one row of the fact table represents. [week3_data_modeling.md > Grain]
- A snowflake schema normalizes dimensions into sub-tables. [week3_data_modeling.md > Snowflake schema]
- Dimension attributes can change over time. [week3_data_modeling.md > Slowly changing dimensions]
- Warehouses typically store data by column instead of by row. [week3_data_modeling.md > Columnar storage]
- Partitioning splits a large table into pieces by a column. [week3_data_modeling.md > Partitioning]

**week4_data_quality.docx**

- Pipelines can deliver wrong data even if they run successfully. [week4_data_quality.docx > Why data quality matters]
- Data validity means values match the expected type, format, and range. [week4_data_quality.docx > Dimensions of data quality]
- A schema check confirms that column names and types match downstream code expectations. [week4_data_quality.docx > Schema validation]
- Failing the run stops bad data from spreading. [week4_data_quality.docx > Fail loudly or quarantine]
- Unit tests for transformation logic use small, hand-made input tables. [week4_data_quality.docx > Testing transformations]

**week5_sql_performance_slides.pdf**

- EXPLAIN shows how the engine intends to run a query. [week5_sql_performance_slides.pdf > page 2]
- An index helps the database engine find rows without scanning the whole table. [week5_sql_performance_slides.pdf > page 3]
- Nested loop join is good when one input is small and the other is indexed. [week5_sql_performance_slides.pdf > page 4]
- Filtering early on the partition column improves performance. [week5_sql_performance_slides.pdf > page 6]

## If time

**week1_spark_basics.md**

- Spark keeps intermediate data in memory where possible. [week1_spark_basics.md > Why Spark]
- Spark's in-memory processing makes iterative work faster than disk-based MapReduce. [week1_spark_basics.md > Why Spark]
- Executors run tasks on their share of the data and hold cached partitions. [week1_spark_basics.md > Architecture]
- Transformations include select, filter, withColumn, groupBy, and join. [week1_spark_basics.md > Lazy evaluation]
- Actions include count, collect, show, and write. [week1_spark_basics.md > Lazy evaluation]
- Wide transformations cause a shuffle, redistributing rows across the network. [week1_spark_basics.md > Narrow vs wide transformations]
- Shuffles are the most expensive operations in a Spark job. [week1_spark_basics.md > Narrow vs wide transformations]
- A shuffle produces a default number of partitions. [week1_spark_basics.md > Partitions]
- DataFrames are preferred over raw RDDs. [week1_spark_basics.md > DataFrames vs RDDs]
- The optimizer understands DataFrame operations but not Python functions used with RDDs. [week1_spark_basics.md > DataFrames vs RDDs]
- Caching is lazy and occurs when the first action runs. [week1_spark_basics.md > Caching]

**week2_airflow_orchestration.md**

- Airflow triggers other systems and tracks the result. [week2_airflow_orchestration.md > What orchestration does]
- Airflow does not process data itself. [week2_airflow_orchestration.md > What orchestration does]
- A task in a DAG is created from an operator. [week2_airflow_orchestration.md > Core concepts]
- A sensor is a special operator that waits for a condition. [week2_airflow_orchestration.md > Core concepts]
- Metadata database stores DAG runs and task states. [week2_airflow_orchestration.md > Components]
- Airflow creates DAG runs for missed intervals if catchup is enabled. [week2_airflow_orchestration.md > Schedules and runs]
- A backfill re-runs a DAG over a past date range. [week2_airflow_orchestration.md > Schedules and runs]
- Retries and backfills re-run tasks. [week2_airflow_orchestration.md > Idempotency]
- Tasks should be designed to be idempotent before enabling retries. [week2_airflow_orchestration.md > Idempotency]
- After retries are exhausted, a task is marked as failed. [week2_airflow_orchestration.md > Retries and failure handling]
- Failure callbacks and email alerts can be used to react to task failures. [week2_airflow_orchestration.md > Retries and failure handling]
- XComs are stored in the metadata database. [week2_airflow_orchestration.md > Passing data between tasks]
- XComs are not suitable for large datasets. [week2_airflow_orchestration.md > Passing data between tasks]

**week3_data_modeling.md**

- A data warehouse is an OLAP system. [week3_data_modeling.md > OLTP vs OLAP]
- Fact tables store measurable events with numeric measures and foreign keys to dimensions. [week3_data_modeling.md > Star schema]
- Dimension tables store descriptive context with one row per entity. [week3_data_modeling.md > Star schema]
- Mixing grains in a single fact table gives wrong totals. [week3_data_modeling.md > Grain]
- Snowflake schema saves storage and reduces redundancy. [week3_data_modeling.md > Snowflake schema]
- Snowflake schema requires more joins and is harder to query than a star schema. [week3_data_modeling.md > Snowflake schema]
- Type 1 handling overwrites the old value. [week3_data_modeling.md > Slowly changing dimensions]
- Type 2 handling adds a new row with `valid_from`, `valid_to`, and a current-row flag. [week3_data_modeling.md > Slowly changing dimensions]
- Columnar formats like Parquet have fast analytic scans. [week3_data_modeling.md > Columnar storage]
- Similar values stored together compress well. [week3_data_modeling.md > Columnar storage]
- A query that filters on the partition column reads only the matching pieces. [week3_data_modeling.md > Partitioning]

**week4_data_quality.docx**

- A job finishing without errors doesn't guarantee output correctness. [week4_data_quality.docx > Why data quality matters]
- Quality checks must be built into the pipeline. [week4_data_quality.docx > Why data quality matters]
- Consistency means the same fact agrees across tables and systems. [week4_data_quality.docx > Dimensions of data quality]
- Raw data validation includes schema, row counts, and null rates. [week4_data_quality.docx > Where to check]
- Transformed data validation includes key uniqueness, referential integrity, and totals reconciling with the source. [week4_data_quality.docx > Where to check]
- Upstream systems can change without warning. [week4_data_quality.docx > Schema validation]
- Schema checks turn silent corruption into loud, early failures. [week4_data_quality.docx > Schema validation]
- Quarantining sends bad rows to a separate table for review. [week4_data_quality.docx > Fail loudly or quarantine]
- Quarantining suits high-volume feeds with a few bad records. [week4_data_quality.docx > Fail loudly or quarantine]
- Tests should have known expected output. [week4_data_quality.docx > Testing transformations]
- Tests should be deterministic and not depend on live data or the current date. [week4_data_quality.docx > Testing transformations]

**week5_sql_performance_slides.pdf**

- A large gap between estimated and actual rows usually means stale table statistics. [week5_sql_performance_slides.pdf > page 2]
- Full table scans on large tables can be identified in a query plan. [week5_sql_performance_slides.pdf > page 2]
- Indexes are most effective for selective filters and join keys. [week5_sql_performance_slides.pdf > page 3]
- Using a function on an indexed column can prevent the index from being used. [week5_sql_performance_slides.pdf > page 3]
- Hash join builds a hash table on the smaller input. [week5_sql_performance_slides.pdf > page 4]
- Merge join requires both inputs to be sorted on the join key. [week5_sql_performance_slides.pdf > page 4]
- SELECT * should be avoided on columnar tables. [week5_sql_performance_slides.pdf > page 6]
