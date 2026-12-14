# DS 301 Week 2: Workflow Orchestration with Airflow

*Fictional course notes written for the study-agent demo.*

## What orchestration does

An orchestrator decides **when** tasks run, **in what order**, and **what happens when one fails**. Airflow does not process the data itself; it triggers other systems (Spark, SQL engines, APIs) and tracks the result.

## Core concepts

A **DAG** (directed acyclic graph) is a set of tasks with dependencies between them. "Acyclic" means no task can depend on itself through a loop. Each node in the DAG is a **task**, created from an **operator** such as `BashOperator`, `PythonOperator`, or a provider operator for a specific service. A **sensor** is a special operator that waits for a condition, such as a file landing in storage.

## Components

- **Scheduler:** reads DAG files, decides which task instances are due, and queues them.
- **Executor:** determines how and where queued tasks run (locally, on Celery workers, or on Kubernetes).
- **Metadata database:** stores DAG runs, task states, and history.
- **Web server:** the UI for monitoring and triggering runs.

## Schedules and runs

A DAG has a schedule, for example daily. Each scheduled interval produces a **DAG run**, and each task inside it produces a **task instance**. If `catchup` is enabled, Airflow creates runs for every interval it missed since the start date. A **backfill** re-runs a DAG over a past date range on purpose, for example after fixing a bug.

## Idempotency

A task is **idempotent** if running it twice with the same inputs gives the same result as running it once. This matters because retries and backfills re-run tasks. A task that appends rows blindly will create duplicates on retry; a task that overwrites a date partition will not. Design tasks to be idempotent first, then enable retries.

## Retries and failure handling

Each task can set `retries` and a `retry_delay`. After the retries are used up, the task is marked failed and downstream tasks are not run. Failure callbacks and email alerts let you react to a failed run.

## Passing data between tasks

**XComs** let tasks pass small pieces of data, such as a file path or a row count. They are stored in the metadata database, so they are not meant for large datasets. For large data, write it to storage and pass only the location.
