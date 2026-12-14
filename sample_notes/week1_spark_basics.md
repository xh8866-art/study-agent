# DS 301 Week 1: Apache Spark Basics

*Fictional course notes written for the study-agent demo.*

## Why Spark

Spark processes data that is too large for one machine by splitting it into partitions and working on them in parallel across a cluster. It keeps intermediate data in memory where it can, which makes iterative work much faster than disk-based MapReduce.

## Architecture

A Spark application has one **driver** and many **executors**. The driver runs your program, builds the execution plan, and schedules tasks. Executors run those tasks on their share of the data and hold cached partitions. A **cluster manager** (YARN, Kubernetes, or Spark standalone) hands out resources to the application.

## Lazy evaluation

Spark does not run a transformation when you write it. It records the transformation in a plan, and nothing executes until you call an **action**.

- **Transformations** build the plan: `select`, `filter`, `withColumn`, `groupBy`, `join`.
- **Actions** trigger execution: `count`, `collect`, `show`, `write`.

Because Spark sees the whole plan first, its optimizer (Catalyst) can reorder and combine steps, for example pushing a filter before a join.

## Narrow vs wide transformations

A **narrow** transformation (such as `filter` or `select`) needs data from only one input partition, so no data moves between machines. A **wide** transformation (such as `groupBy`, `join`, or `distinct`) needs data from many partitions and causes a **shuffle**: rows are redistributed across the network. Shuffles are the most expensive operations in a Spark job, so a common tuning goal is to reduce how many you do and how much data goes through them.

## Partitions

Data is divided into partitions, and one task processes one partition. By default, a shuffle produces 200 partitions (`spark.sql.shuffle.partitions`). Too few partitions underuse the cluster; too many create tiny tasks with high overhead.

## DataFrames vs RDDs

A **DataFrame** is a distributed table with named columns and a schema. Prefer DataFrames over raw **RDDs**, because the optimizer understands DataFrame operations and cannot see inside the Python functions used with RDDs.

## Caching

If you reuse a DataFrame several times, call `cache()` or `persist()` so Spark keeps it in memory instead of recomputing it. Caching is lazy too: the data is stored the first time an action runs. Call `unpersist()` when you are done.
