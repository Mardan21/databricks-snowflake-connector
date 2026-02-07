"""
Jobs Module - Pipeline Definitions for Data Sync Operations

A "job" in Dagster is a pipeline that executes a series of operations.
Jobs are the main unit of execution - you trigger a job to run your data pipeline.

HOW DATA FLOWS:
1. Job is triggered (manually via UI or API)
2. Job reads configuration (which tables to sync)
3. For each selected table:
   a. Read data from Databricks
   b. Transform if needed
   c. Write to Snowflake
4. Job reports success/failure with metrics

ARCHITECTURE:
┌────────────────────────────────────────────────────────────────┐
│                        Sync Job                                 │
│                                                                 │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────────────┐ │
│  │   Config    │───▶│   Read      │───▶│      Write          │ │
│  │ (tables to  │    │   from      │    │      to             │ │
│  │   sync)     │    │ Databricks  │    │   Snowflake         │ │
│  └─────────────┘    └─────────────┘    └─────────────────────┘ │
│                                                                 │
└────────────────────────────────────────────────────────────────┘
"""

from typing import List, Dict, Any
from dagster import (
    job, 
    op, 
    OpExecutionContext,
    Config,
    Out,
    Output,
    DynamicOut,
    DynamicOutput,
    In,
    Nothing
)
import pandas as pd

from .resources import DatabricksResource, SnowflakeResource


class SyncTableConfig(Config):
    """
    Configuration for syncing a single table
    
    This config is passed to the sync operation to specify:
    - Source table in Databricks
    - Target table name in Snowflake
    """
    source_catalog: str
    source_schema: str
    source_table: str
    target_table: str
    row_limit: int = 10000  # Limit rows for initial sync (safety measure)


class SyncMultipleTablesConfig(Config):
    """
    Configuration for syncing multiple tables at once
    
    The tables field is a list of table specifications, each containing
    the source (Databricks) and target (Snowflake) information.
    """
    tables: List[Dict[str, str]]


# =============================================================================
# OPERATIONS (Ops)
# =============================================================================
# Ops are the individual steps in a job. Each op does one thing well.
# They can be composed together to create complex data pipelines.

@op(
    description="Fetch list of all tables from Databricks Delta Sharing",
    out=Out(dagster_type=List[Dict])
)
def fetch_databricks_tables(
    context: OpExecutionContext,
    databricks: DatabricksResource
) -> List[Dict[str, Any]]:
    """
    Fetch all available tables from Databricks
    
    This op queries the Databricks Unity Catalog API to get a list
    of all tables the user has access to.
    
    Returns:
        List of table metadata dicts with name, schema, catalog info
    """
    context.log.info(f"Connecting to Databricks at {databricks.host}")
    
    # Try to get tables from Delta Sharing first
    share_name = databricks.catalog
    tables = databricks.list_tables_in_share(share_name)
    
    if tables:
        context.log.info(f"Found {len(tables)} tables in share '{share_name}'")
        return tables
    
    # Fallback: try Unity Catalog
    context.log.info(f"No tables in share, trying Unity Catalog...")
    catalogs = databricks.list_catalogs()
    
    all_tables = []
    for catalog in catalogs:
        catalog_name = catalog.get("name", "")
        schemas = databricks.list_schemas(catalog_name)
        
        for schema in schemas:
            schema_name = schema.get("name", "")
            tables = databricks.list_tables(catalog_name, schema_name)
            all_tables.extend(tables)
    
    context.log.info(f"Found {len(all_tables)} tables in Unity Catalog")
    return all_tables


@op(
    description="Read data from a single Databricks table",
    out=Out(dagster_type=pd.DataFrame)
)
def read_databricks_table(
    context: OpExecutionContext,
    databricks: DatabricksResource,
    config: SyncTableConfig
) -> pd.DataFrame:
    """
    Read data from a specific Databricks table
    
    Uses the Databricks SQL API to execute a SELECT query
    and returns the data as a Pandas DataFrame.
    
    Args:
        config: Table specification (catalog, schema, table name)
        
    Returns:
        DataFrame containing the table data (up to row_limit rows)
    """
    context.log.info(
        f"Reading table: {config.source_catalog}.{config.source_schema}.{config.source_table}"
    )
    
    df = databricks.read_table_sample(
        catalog=config.source_catalog,
        schema=config.source_schema,
        table=config.source_table,
        limit=config.row_limit
    )
    
    context.log.info(f"Read {len(df)} rows, {len(df.columns)} columns")
    return df


@op(
    description="Write DataFrame to Snowflake table",
    out=Out(dagster_type=Dict)
)
def write_to_snowflake(
    context: OpExecutionContext,
    snowflake: SnowflakeResource,
    df: pd.DataFrame,
    config: SyncTableConfig
) -> Dict[str, Any]:
    """
    Write a DataFrame to Snowflake
    
    Uses Snowflake's optimized pandas connector to bulk-insert
    the data into the target table.
    
    Args:
        df: Source data to write
        config: Target table configuration
        
    Returns:
        Dict with success status and metrics
    """
    context.log.info(
        f"Writing {len(df)} rows to Snowflake table: {config.target_table}"
    )
    
    result = snowflake.write_dataframe(
        df=df,
        table_name=config.target_table,
        if_exists="replace"
    )
    
    if result.get("success"):
        context.log.info(f"Successfully wrote {result.get('rows_written')} rows")
    else:
        context.log.error(f"Write failed: {result.get('error')}")
    
    return result


@op(
    description="Test connections to both Databricks and Snowflake",
    out=Out(dagster_type=Dict)
)
def test_connections(
    context: OpExecutionContext,
    databricks: DatabricksResource,
    snowflake: SnowflakeResource
) -> Dict[str, Any]:
    """
    Verify connectivity to both data platforms
    
    This is useful for health checks and debugging connection issues.
    
    Returns:
        Dict with connection status for both platforms
    """
    results = {
        "databricks": {"connected": False},
        "snowflake": {"connected": False}
    }
    
    # Test Databricks
    context.log.info("Testing Databricks connection...")
    try:
        shares = databricks.list_shares()
        results["databricks"] = {
            "connected": True,
            "shares_found": len(shares),
            "host": databricks.host
        }
        context.log.info(f"Databricks OK - Found {len(shares)} shares")
    except Exception as e:
        results["databricks"]["error"] = str(e)
        context.log.error(f"Databricks connection failed: {e}")
    
    # Test Snowflake
    context.log.info("Testing Snowflake connection...")
    sf_result = snowflake.test_connection()
    results["snowflake"] = {
        "connected": sf_result.get("success", False),
        **sf_result
    }
    
    if sf_result.get("success"):
        context.log.info(f"Snowflake OK - User: {sf_result.get('user')}")
    else:
        context.log.error(f"Snowflake connection failed: {sf_result.get('error')}")
    
    return results


# =============================================================================
# JOBS
# =============================================================================
# Jobs define the execution graph - which ops run and in what order

@job(
    description="Sync a single table from Databricks to Snowflake"
)
def sync_single_table_job():
    """
    Job to sync one table from Databricks to Snowflake
    
    EXECUTION FLOW:
    1. Read data from Databricks table
    2. Write data to Snowflake table
    
    Configure with SyncTableConfig to specify source and target tables.
    """
    df = read_databricks_table()
    write_to_snowflake(df)


@job(
    description="Fetch and list all available tables from Databricks"
)
def list_tables_job():
    """
    Job to retrieve all available tables from Databricks
    
    Use this job to populate the UI with available tables for syncing.
    """
    fetch_databricks_tables()


@job(
    description="Test connectivity to Databricks and Snowflake"
)
def connection_test_job():
    """
    Job to verify connections are working
    
    Run this to diagnose connection issues or verify credentials.
    """
    test_connections()
