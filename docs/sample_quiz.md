# DS 301 practice quiz (sample notes)

Every question is generated from, and cited to, your notes.

**1. How does Spark handle data that is too large for one machine?**

- A) By splitting it into partitions and working on them in parallel across a cluster
- B) By compressing it to fit on a single machine
- C) By processing it sequentially on a single machine
- D) By storing it on multiple disks

**2. Why is Spark's processing faster than MapReduce for iterative work?**

- A) It uses a more complex algorithm
- B) It keeps intermediate data in memory where it can
- C) It processes data sequentially
- D) It uses more machines

**3. What is the role of the driver in a Spark application?**

- A) Runs tasks on its share of the data
- B) Holds cached partitions only
- C) Runs the program and schedules tasks
- D) Hands out resources to the application

**4. What is the role of a cluster manager in a Spark application?**

- A) Runs tasks on its share of the data
- B) Caches data partitions
- C) Schedules tasks for execution
- D) Hands out resources to the application

**5. What happens when you write a transformation in Spark?**

- A) It is recorded in a plan but does not execute immediately.
- B) It throws an error.
- C) It executes immediately.
- D) It is ignored.

**6. Why can Spark's optimizer reorder and combine steps in a plan?**

- A) Because actions are executed immediately.
- B) Because Spark sees the whole plan first.
- C) Because transformations are executed immediately.
- D) Because Catalyst is a fast optimizer.

**7. What happens during a wide transformation in Spark?**

- A) No data movement occurs between machines.
- B) Data is kept within a single partition.
- C) Rows are redistributed across the network.
- D) Only one machine is used for computation.

**8. Why are shuffles considered expensive in a Spark job?**

- A) They reduce the amount of data processed.
- B) They are limited to a single machine.
- C) They only occur during narrow transformations.
- D) They involve redistributing rows across the network.

**9. What is the default number of partitions produced by a shuffle?**

- A) 200
- B) 500
- C) 100
- D) 1

**10. What is the result of having too many partitions?**

- A) Large tasks with low overhead
- B) Tiny tasks with high overhead
- C) Underuse of the cluster
- D) Optimal task size

**11. What is a DataFrame?**

- A) A type of Python function
- B) An optimizer for RDD operations
- C) A distributed table with named columns and a schema
- D) A raw RDD

**12. Why are DataFrames preferred over raw RDDs?**

- A) DataFrames are easier to code
- B) RDDs are not distributed
- C) DataFrames are raw data
- D) The optimizer understands DataFrame operations

**13. What should you do to a DataFrame if you reuse it several times?**

- A) Call `cache()` or `persist()`
- B) Recreate it every time
- C) Delete it after use
- D) Call `unpersist()` immediately

**14. When is the data stored in memory when using `cache()` or `persist()`?**

- A) When `unpersist()` is called
- B) The first time an action runs
- C) When the DataFrame is created
- D) Immediately after calling `cache()` or `persist()`

**15. What is the role of an orchestrator in task management?**

- A) Only tracking the result of tasks
- B) Processing the data itself
- C) Deciding when tasks run and their order
- D) Manually executing each task

**16. What does Airflow do with the data it is managing?**

- A) It triggers SQL engines to process the data
- B) It directly manipulates the data
- C) It processes the data using Spark
- D) It does not process the data itself

**17. What does 'Acyclic' imply in the context of a DAG?**

- A) No task can depend on itself through a loop
- B) Tasks can be executed in any order
- C) All tasks must be executed sequentially
- D) A task can depend on itself directly

**18. What is a sensor in the context of DAG tasks?**

- A) A PythonOperator for data processing
- B) A special operator that waits for a condition
- C) An operator that runs a Bash script
- D) A task that executes immediately

**19. What is the role of the Scheduler?**

- A) stores DAG runs and task states
- B) provides the UI for monitoring runs
- C) reads DAG files and queues task instances
- D) determines where tasks run

**20. What is stored in the Metadata database?**

- A) task execution results only
- B) only DAG runs
- C) only task states
- D) DAG runs, task states, and history

**21. What happens when `catchup` is enabled in Airflow?**

- A) Airflow creates runs for every interval it missed since the start date.
- B) Airflow skips runs for past intervals.
- C) Airflow re-runs a DAG over a past date range.
- D) Airflow creates a single run for the current interval.

**22. What is a **backfill** in Airflow?**

- A) Enabling `catchup` for a DAG.
- B) Re-running a DAG over a past date range on purpose.
- C) Creating a new DAG run for the current interval.
- D) Skipping task instances in a DAG run.

**23. What is the result of running an idempotent task twice with the same inputs?**

- A) A different result each time
- B) No result on the second run
- C) The same result as running it once
- D) An error on the second run

**24. What should be done first when designing tasks that may be retried?**

- A) Enable retries
- B) Test tasks with different inputs
- C) Use date partitions
- D) Design tasks to be idempotent

**25. What happens to a task after its retries are used up?**

- A) It is marked failed and downstream tasks are not run
- B) It is paused
- C) It is retried indefinitely
- D) It is marked successful

**26. How can you react to a failed task run?**

- A) By increasing its retries
- B) Using failure callbacks and email alerts
- C) By decreasing its retry delay
- D) By manually restarting it

**27. What is the primary purpose of XComs?**

- A) To handle task failures
- B) To store large datasets
- C) To pass small pieces of data between tasks
- D) To manage task execution order

**28. How should large data be handled when passing between tasks?**

- A) Use a different data transfer mechanism
- B) Store it directly in the metadata database
- C) Split it into smaller pieces and pass via XComs
- D) Write it to storage and pass the location

**29. What type of system is a data warehouse?**

- A) OLAP
- B) OLTP
- C) Both OLAP and OLTP
- D) Neither OLAP nor OLTP

**30. What is characteristic of the queries in OLAP systems?**

- A) Normalized tables
- B) Fewer, larger queries that scan and aggregate many rows
- C) Many small reads and writes
- D) Strong consistency

**31. What is stored in a fact table?**

- A) descriptive context for customers, products, or dates
- B) only foreign keys to dimension tables
- C) measurable events with numeric measures and foreign keys to dimensions
- D) one row per entity with descriptive attributes

**32. Why are star schemas popular?**

- A) they store all data in a single table
- B) they require multiple joins between fact and dimension tables
- C) they are complex and hard to read
- D) queries need only one join from the fact table to each dimension

**33. What does the term 'grain' represent in the context of a fact table?**

- A) What one row of the fact table represents
- B) The number of measures in the fact table
- C) The number of dimensions in the fact table
- D) The total number of rows in the fact table

**34. What is the consequence of mixing grains in a single fact table?**

- A) Decreases data complexity
- B) Gives wrong totals
- C) Gives correct totals
- D) Increases data storage

**35. What is a characteristic of a snowflake schema?**

- A) It denormalizes dimensions into a single table
- B) It increases data redundancy
- C) It normalizes dimensions into sub-tables
- D) It is easier to query than a star schema

**36. Why is a snowflake schema harder to use than a star schema?**

- A) It has less storage
- B) It is less normalized
- C) It is more redundant
- D) It needs more joins

**37. What happens to the old value when using Type 1 dimension attribute handling?**

- A) It is overwritten
- B) It is stored in a new row
- C) It is deleted permanently
- D) It is moved to a new column

**38. How many steps of history are kept when using Type 3 dimension attribute handling?**

- A) No history
- B) Only one step
- C) All changes are lost
- D) Multiple steps

**39. How do warehouses typically store data?**

- A) By row
- B) By value
- C) By column
- D) By query

**40. Why do analytic scans on Parquet format run fast?**

- A) All data is stored in memory
- B) Data is stored in a compressed format by default
- C) Queries are optimized at compile time
- D) Similar values compress well and only required columns are read

**41. What is the common column used for partitioning a large table?**

- A) date
- B) id
- C) category
- D) name

**42. What happens when a query filters on the partition column?**

- A) It reads none of the pieces.
- B) It reads only the matching pieces and skips the rest.
- C) It reads all the pieces and filters the results.
- D) It reads a random piece.

**43. What does a job finishing without errors indicate about the output?**

- A) The output needs manual verification
- B) The output is likely to be incorrect
- C) Nothing about whether the output is correct
- D) The output is definitely correct

**44. Why are quality checks necessary in a pipeline?**

- A) Because pipelines are complex
- B) Because data is always incorrect
- C) Because pipelines often fail
- D) Because a successful run doesn't guarantee correct output

**45. What is the term for ensuring that data values match the expected type, format, and range?**

- A) Validity
- B) Consistency
- C) Uniqueness
- D) Completeness

**46. What characteristic ensures that the same fact agrees across different tables and systems?**

- A) Timeliness
- B) Consistency
- C) Completeness
- D) Validity

**47. When should raw data be validated?**

- A) After it is published
- B) Before it is transformed
- C) When it lands
- D) During data transformation

**48. Why is catching a problem at ingestion important?**

- A) It slows down data processing
- B) It is more expensive than finding it later
- C) It complicates data validation
- D) It is cheaper than finding it in a dashboard

**49. What is the primary purpose of a schema check?**

- A) To confirm column names and types match downstream expectations
- B) To delay failure until downstream processing is complete
- C) To silently correct data corruption
- D) To notify upstream systems of changes

**50. What happens when upstream systems change without warning and there is no schema check?**

- A) Column names and types are automatically adjusted
- B) Data corruption remains silent
- C) Downstream code is automatically updated
- D) A loud, early failure occurs

**51. What happens when a check fails and the run is failed?**

- A) Bad rows are sent to a separate table
- B) The bad records are deleted
- C) Bad data is stopped from spreading
- D) The system continues with good rows

**52. When is quarantining bad rows suitable?**

- A) For low-volume feeds with many bad records
- B) For tables that never have bad data
- C) For critical tables with no bad records
- D) For high-volume feeds where a few bad records are expected

**53. What type of input tables should be used for unit tests of transformation logic?**

- A) Small, hand-made input tables
- B) Tables with random data
- C) Live data tables
- D) Large, automatically generated tables

**54. What should unit tests for transformation logic avoid depending on?**

- A) Hand-made tables
- B) Live data or the current date
- C) Small input tables
- D) Known expected output

**55. What does a large gap between estimated and actual rows usually indicate?**

- A) Outdated query plan
- B) Inefficient indexing
- C) Stale table statistics
- D) Insufficient memory

**56. What should you look for when reading a query plan to identify potential performance issues?**

- A) Query execution time
- B) Index usage on small tables
- C) Number of joins used
- D) Full table scans on large tables

**57. What is the primary benefit of using an index?**

- A) Faster row retrieval without scanning the whole table
- B) Reduced storage requirements
- C) Improved data security
- D) Faster inserts and updates

**58. Why might an index not be used for a query?**

- A) The query is too complex
- B) The indexed column is wrapped in a function
- C) The indexed column is used in a join
- D) The query is too simple

**59. Which join strategy is suitable when both inputs are sorted on the join key?**

- A) Hash join
- B) Sort-merge join
- C) Merge join
- D) Nested loop

**60. When one input is small and the other is indexed, which join strategy is preferred?**

- A) Hash join
- B) Merge join
- C) Sort join
- D) Nested loop

**61. What should you do when selecting columns from a table?**

- A) Select only the columns you need
- B) Select columns based on data type
- C) Select columns in alphabetical order
- D) Select all columns by default

**62. When should you use DISTINCT or ORDER BY in a query?**

- A) Always, for data consistency
- B) Only when the result needs them
- C) When the query is complex
- D) When the table is large

---

## Answers

1. **A**: By splitting it into partitions and working on them in parallel across a cluster  
   Source: [week1_spark_basics.md > Why Spark]  
   Evidence: "Spark processes data that is too large for one machine by splitting it into partitions and working on them in parallel across a cluster"
2. **B**: It keeps intermediate data in memory where it can  
   Source: [week1_spark_basics.md > Why Spark]  
   Evidence: "It keeps intermediate data in memory where it can, which makes iterative work much faster than disk-based MapReduce"
3. **C**: Runs the program and schedules tasks  
   Source: [week1_spark_basics.md > Architecture]  
   Evidence: "The driver runs your program, builds the execution plan, and schedules tasks."
4. **D**: Hands out resources to the application  
   Source: [week1_spark_basics.md > Architecture]  
   Evidence: "A cluster manager (YARN, Kubernetes, or Spark standalone) hands out resources to the application."
5. **A**: It is recorded in a plan but does not execute immediately.  
   Source: [week1_spark_basics.md > Lazy evaluation]  
   Evidence: "Spark does not run a transformation when you write it. It records the transformation in a plan"
6. **B**: Because Spark sees the whole plan first.  
   Source: [week1_spark_basics.md > Lazy evaluation]  
   Evidence: "Because Spark sees the whole plan first, its optimizer (Catalyst) can reorder and combine steps"
7. **C**: Rows are redistributed across the network.  
   Source: [week1_spark_basics.md > Narrow vs wide transformations]  
   Evidence: "causes a shuffle: rows are redistributed across the network"
8. **D**: They involve redistributing rows across the network.  
   Source: [week1_spark_basics.md > Narrow vs wide transformations]  
   Evidence: "Shuffles are the most expensive operations in a Spark job"
9. **A**: 200  
   Source: [week1_spark_basics.md > Partitions]  
   Evidence: "a shuffle produces 200 partitions (`spark.sql.shuffle.partitions`)"
10. **B**: Tiny tasks with high overhead  
   Source: [week1_spark_basics.md > Partitions]  
   Evidence: "too many create tiny tasks with high overhead"
11. **C**: A distributed table with named columns and a schema  
   Source: [week1_spark_basics.md > DataFrames vs RDDs]  
   Evidence: "A DataFrame is a distributed table with named columns and a schema"
12. **D**: The optimizer understands DataFrame operations  
   Source: [week1_spark_basics.md > DataFrames vs RDDs]  
   Evidence: "Prefer DataFrames over raw RDDs, because the optimizer understands DataFrame operations"
13. **A**: Call `cache()` or `persist()`  
   Source: [week1_spark_basics.md > Caching]  
   Evidence: "call `cache()` or `persist()` so Spark keeps it in memory instead of recomputing it"
14. **B**: The first time an action runs  
   Source: [week1_spark_basics.md > Caching]  
   Evidence: "the data is stored the first time an action runs"
15. **C**: Deciding when tasks run and their order  
   Source: [week2_airflow_orchestration.md > What orchestration does]  
   Evidence: "An orchestrator decides **when** tasks run, **in what order**"
16. **D**: It does not process the data itself  
   Source: [week2_airflow_orchestration.md > What orchestration does]  
   Evidence: "Airflow does not process the data itself; it triggers other systems"
17. **A**: No task can depend on itself through a loop  
   Source: [week2_airflow_orchestration.md > Core concepts]  
   Evidence: ""Acyclic" means no task can depend on itself through a loop."
18. **B**: A special operator that waits for a condition  
   Source: [week2_airflow_orchestration.md > Core concepts]  
   Evidence: "A **sensor** is a special operator that waits for a condition, such as a file landing in storage."
19. **C**: reads DAG files and queues task instances  
   Source: [week2_airflow_orchestration.md > Components]  
   Evidence: "Scheduler: reads DAG files, decides which task instances are due, and queues them."
20. **D**: DAG runs, task states, and history  
   Source: [week2_airflow_orchestration.md > Components]  
   Evidence: "Metadata database: stores DAG runs, task states, and history."
21. **A**: Airflow creates runs for every interval it missed since the start date.  
   Source: [week2_airflow_orchestration.md > Schedules and runs]  
   Evidence: "If `catchup` is enabled, Airflow creates runs for every interval it missed since the start date."
22. **B**: Re-running a DAG over a past date range on purpose.  
   Source: [week2_airflow_orchestration.md > Schedules and runs]  
   Evidence: "A **backfill** re-runs a DAG over a past date range on purpose, for example after fixing a bug."
23. **C**: The same result as running it once  
   Source: [week2_airflow_orchestration.md > Idempotency]  
   Evidence: "A task is idempotent if running it twice with the same inputs gives the same result as running it once"
24. **D**: Design tasks to be idempotent  
   Source: [week2_airflow_orchestration.md > Idempotency]  
   Evidence: "Design tasks to be idempotent first, then enable retries"
25. **A**: It is marked failed and downstream tasks are not run  
   Source: [week2_airflow_orchestration.md > Retries and failure handling]  
   Evidence: "After the retries are used up, the task is marked failed and downstream tasks are not run"
26. **B**: Using failure callbacks and email alerts  
   Source: [week2_airflow_orchestration.md > Retries and failure handling]  
   Evidence: "Failure callbacks and email alerts let you react to a failed run"
27. **C**: To pass small pieces of data between tasks  
   Source: [week2_airflow_orchestration.md > Passing data between tasks]  
   Evidence: "XComs let tasks pass small pieces of data, such as a file path or a row count"
28. **D**: Write it to storage and pass the location  
   Source: [week2_airflow_orchestration.md > Passing data between tasks]  
   Evidence: "For large data, write it to storage and pass only the location"
29. **A**: OLAP  
   Source: [week3_data_modeling.md > OLTP vs OLAP]  
   Evidence: "A data warehouse is an OLAP system."
30. **B**: Fewer, larger queries that scan and aggregate many rows  
   Source: [week3_data_modeling.md > OLTP vs OLAP]  
   Evidence: "fewer, larger queries that scan and aggregate many rows"
31. **C**: measurable events with numeric measures and foreign keys to dimensions  
   Source: [week3_data_modeling.md > Star schema]  
   Evidence: "A **fact table** stores measurable events, such as one row per order line, with numeric measures"
32. **D**: queries need only one join from the fact table to each dimension  
   Source: [week3_data_modeling.md > Star schema]  
   Evidence: "Star schemas are popular because queries need only one join from the fact table to each dimension"
33. **A**: What one row of the fact table represents  
   Source: [week3_data_modeling.md > Grain]  
   Evidence: "The **grain** is what one row of the fact table represents"
34. **B**: Gives wrong totals  
   Source: [week3_data_modeling.md > Grain]  
   Evidence: "Mixing grains in a single fact table gives wrong totals"
35. **C**: It normalizes dimensions into sub-tables  
   Source: [week3_data_modeling.md > Snowflake schema]  
   Evidence: "A snowflake schema normalizes the dimensions into further sub-tables"
36. **D**: It needs more joins  
   Source: [week3_data_modeling.md > Snowflake schema]  
   Evidence: "but needs more joins and is harder to query than a star schema"
37. **A**: It is overwritten  
   Source: [week3_data_modeling.md > Slowly changing dimensions]  
   Evidence: "- **Type 1:** overwrite the old value."
38. **B**: Only one step  
   Source: [week3_data_modeling.md > Slowly changing dimensions]  
   Evidence: "- **Type 3:** add a column holding the previous value. Keeps only one step of history."
39. **C**: By column  
   Source: [week3_data_modeling.md > Columnar storage]  
   Evidence: "Warehouses typically store data by column instead of by row."
40. **D**: Similar values compress well and only required columns are read  
   Source: [week3_data_modeling.md > Columnar storage]  
   Evidence: "similar values stored together compress well. This is why analytic scans are fast on columnar formats like Parquet."
41. **A**: date  
   Source: [week3_data_modeling.md > Partitioning]  
   Evidence: "Partitioning splits a large table into pieces by a column, commonly the date."
42. **B**: It reads only the matching pieces and skips the rest.  
   Source: [week3_data_modeling.md > Partitioning]  
   Evidence: "A query that filters on the partition column reads only the matching pieces and skips the rest."
43. **C**: Nothing about whether the output is correct  
   Source: [week4_data_quality.docx > Why data quality matters]  
   Evidence: "A job finishing without errors says nothing about whether the output is correct"
44. **D**: Because a successful run doesn't guarantee correct output  
   Source: [week4_data_quality.docx > Why data quality matters]  
   Evidence: "Pipelines that run successfully can still deliver wrong data"
45. **A**: Validity  
   Source: [week4_data_quality.docx > Dimensions of data quality]  
   Evidence: "Validity: values match the expected type, format, and range."
46. **B**: Consistency  
   Source: [week4_data_quality.docx > Dimensions of data quality]  
   Evidence: "Consistency: the same fact agrees across tables and systems."
47. **C**: When it lands  
   Source: [week4_data_quality.docx > Where to check]  
   Evidence: "Validate raw data when it lands"
48. **D**: It is cheaper than finding it in a dashboard  
   Source: [week4_data_quality.docx > Where to check]  
   Evidence: "Catching a problem at ingestion is cheaper than finding it in a dashboard"
49. **A**: To confirm column names and types match downstream expectations  
   Source: [week4_data_quality.docx > Schema validation]  
   Evidence: "A schema check confirms that column names and types match what downstream code expects."
50. **B**: Data corruption remains silent  
   Source: [week4_data_quality.docx > Schema validation]  
   Evidence: "so a schema check turns a silent corruption into a loud, early failure."
51. **C**: Bad data is stopped from spreading  
   Source: [week4_data_quality.docx > Fail loudly or quarantine]  
   Evidence: "Failing the run stops bad data from spreading"
52. **D**: For high-volume feeds where a few bad records are expected  
   Source: [week4_data_quality.docx > Fail loudly or quarantine]  
   Evidence: "which suits high-volume feeds where a few bad records are expected"
53. **A**: Small, hand-made input tables  
   Source: [week4_data_quality.docx > Testing transformations]  
   Evidence: "using small, hand-made input tables with known expected output"
54. **B**: Live data or the current date  
   Source: [week4_data_quality.docx > Testing transformations]  
   Evidence: "they should not depend on live data or the current date"
55. **C**: Stale table statistics  
   Source: [week5_sql_performance_slides.pdf > page 2]  
   Evidence: "A large gap usually means stale table statistics"
56. **D**: Full table scans on large tables  
   Source: [week5_sql_performance_slides.pdf > page 2]  
   Evidence: "Look for full table scans on large tables"
57. **A**: Faster row retrieval without scanning the whole table  
   Source: [week5_sql_performance_slides.pdf > page 3]  
   Evidence: "An index lets the engine find rows without scanning the whole table"
58. **B**: The indexed column is wrapped in a function  
   Source: [week5_sql_performance_slides.pdf > page 3]  
   Evidence: "Wrapping an indexed column in a function, such as UPPER(name), can stop the index being used"
59. **C**: Merge join  
   Source: [week5_sql_performance_slides.pdf > page 4]  
   Evidence: "Merge join: needs both inputs sorted on the join key"
60. **D**: Nested loop  
   Source: [week5_sql_performance_slides.pdf > page 4]  
   Evidence: "Nested loop: good when one side is small and the other is indexed"
61. **A**: Select only the columns you need  
   Source: [week5_sql_performance_slides.pdf > page 6]  
   Evidence: "Select only the columns you need"
62. **B**: Only when the result needs them  
   Source: [week5_sql_performance_slides.pdf > page 6]  
   Evidence: "Do not add DISTINCT or ORDER BY unless the result needs them"
