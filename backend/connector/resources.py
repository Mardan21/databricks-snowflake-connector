"""
Resources Module - Connection Handlers for Databricks and Snowflake

This module defines Dagster "resources" which are reusable connection objects.
Think of resources as connection pools that Dagster manages for you.

HOW IT WORKS:
1. Resources are configured once with credentials
2. Dagster injects them into jobs/assets that need them
3. Resources handle connection lifecycle (open, use, close)

ARCHITECTURE:
┌─────────────────────────────────────────────────────┐
│                   Dagster Job                        │
│  ┌─────────────┐          ┌─────────────────────┐   │
│  │ Databricks  │          │     Snowflake       │   │
│  │  Resource   │──Read───▶│     Resource        │   │
│  │             │   Data   │                     │   │
│  └─────────────┘          └─────────────────────┘   │
└─────────────────────────────────────────────────────┘
"""

import os
from typing import List, Dict, Any, Optional
from contextlib import contextmanager

import pandas as pd
from dagster import ConfigurableResource, InitResourceContext
from dotenv import load_dotenv
import requests

# Load environment variables from .env file
load_dotenv()


class DatabricksResource(ConfigurableResource):
    """
    Databricks Connection Resource
    
    This resource manages the connection to Databricks and provides methods
    to list tables and read data from Delta Sharing catalogs.
    
    WHAT IT DOES:
    - Connects to Databricks workspace using REST API
    - Lists available tables from Delta Sharing catalog
    - Reads table data as Pandas DataFrames
    """
    
    host: str = os.getenv("DATABRICKS_HOST", "")
    token: str = os.getenv("DATABRICKS_TOKEN", "")
    catalog: str = os.getenv("DATABRICKS_CATALOG", "")
    
    def _get_headers(self) -> Dict[str, str]:
        """Get authentication headers for Databricks API calls"""
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }
    
    def _api_request(self, endpoint: str, method: str = "GET", data: Dict = None) -> Dict:
        """
        Make an authenticated request to Databricks REST API
        
        Args:
            endpoint: API endpoint path (e.g., "/api/2.1/unity-catalog/tables")
            method: HTTP method (GET, POST, etc.)
            data: Optional JSON body for POST requests
            
        Returns:
            JSON response from Databricks API
        """
        url = f"{self.host.rstrip('/')}{endpoint}"
        
        # Use longer timeout for SQL operations (warehouses can take 60-90s to cold start)
        timeout = 120 if "/sql/" in endpoint else 30
        
        try:
            if method == "GET":
                response = requests.get(url, headers=self._get_headers(), timeout=timeout)
            else:
                response = requests.post(url, headers=self._get_headers(), json=data, timeout=timeout)
            
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            # Return error info for debugging
            return {"error": str(e), "url": url}
    
    def list_shares(self) -> List[Dict[str, Any]]:
        """
        List all available Delta Shares
        
        Delta Sharing is Databricks' protocol for sharing data across organizations.
        A "share" contains one or more schemas, each with tables.
        
        Returns:
            List of share objects with name and other metadata
        """
        result = self._api_request("/api/2.1/unity-catalog/shares")
        return result.get("shares", [])
    
    def list_schemas_in_share(self, share_name: str) -> List[Dict[str, Any]]:
        """
        List all schemas within a Delta Share
        
        Args:
            share_name: Name of the share to list schemas from
            
        Returns:
            List of schema objects
        """
        result = self._api_request(f"/api/2.1/unity-catalog/shares/{share_name}/schemas")
        return result.get("schemas", [])
    
    def list_tables_in_share(self, share_name: str) -> List[Dict[str, Any]]:
        """
        List all tables within a Delta Share
        
        This is the main method used by the frontend to display available tables.
        
        Args:
            share_name: Name of the share (e.g., "accuweather")
            
        Returns:
            List of table objects with name, schema, and metadata
        """
        result = self._api_request(f"/api/2.1/unity-catalog/shares/{share_name}/all-tables")
        return result.get("items", [])
    
    def list_catalogs(self) -> List[Dict[str, Any]]:
        """
        List all Unity Catalog catalogs accessible to this token
        
        Returns:
            List of catalog objects
        """
        result = self._api_request("/api/2.1/unity-catalog/catalogs")
        return result.get("catalogs", [])
    
    def list_schemas(self, catalog_name: str) -> List[Dict[str, Any]]:
        """
        List all schemas in a Unity Catalog
        
        Args:
            catalog_name: Name of the catalog
            
        Returns:
            List of schema objects
        """
        result = self._api_request(f"/api/2.1/unity-catalog/schemas?catalog_name={catalog_name}")
        return result.get("schemas", [])
    
    def list_tables(self, catalog_name: str, schema_name: str) -> List[Dict[str, Any]]:
        """
        List all tables in a schema within Unity Catalog
        
        Args:
            catalog_name: Name of the catalog
            schema_name: Name of the schema
            
        Returns:
            List of table objects with full metadata
        """
        result = self._api_request(
            f"/api/2.1/unity-catalog/tables?catalog_name={catalog_name}&schema_name={schema_name}"
        )
        return result.get("tables", [])
    
    def get_table_info(self, full_table_name: str) -> Dict[str, Any]:
        """
        Get detailed information about a specific table
        
        Args:
            full_table_name: Fully qualified table name (catalog.schema.table)
            
        Returns:
            Table metadata including columns, properties, etc.
        """
        result = self._api_request(f"/api/2.1/unity-catalog/tables/{full_table_name}")
        return result
    
    def read_table_sample(self, catalog: str, schema: str, table: str, limit: int = 100) -> pd.DataFrame:
        """
        Read a sample of data from a Databricks table using SQL
        
        This uses the Databricks SQL Statement API to execute a query
        and return results as a Pandas DataFrame.
        
        Args:
            catalog: Catalog name
            schema: Schema name  
            table: Table name
            limit: Maximum rows to return (default 100)
            
        Returns:
            Pandas DataFrame with table data
        """
        # For Delta Sharing, we use a different approach
        # First, try to get the data using the SQL Statement API
        sql = f"SELECT * FROM `{catalog}`.`{schema}`.`{table}` LIMIT {limit}"
        
        payload = {
            "statement": sql,
            "warehouse_id": self._get_sql_warehouse_id(),
            "wait_timeout": "30s",
            "on_wait_timeout": "CANCEL"
        }
        
        result = self._api_request("/api/2.0/sql/statements", method="POST", data=payload)
        
        if "error" in result or result.get("status", {}).get("state") == "FAILED":
            # Return DataFrame with error info for downstream error handling
            error_msg = result.get("error") or result.get("status", {}).get("error", {}).get("message", str(result))
            return pd.DataFrame({"error": [error_msg]})
        
        # Check if the query is still running (PENDING state)
        state = result.get("status", {}).get("state", "")
        if state in ("PENDING", "RUNNING"):
            return pd.DataFrame({"error": [f"Query still {state}. Try increasing wait_timeout."]})
        
        # Parse the result into a DataFrame
        # Databricks SQL API returns: manifest.schema.columns for column info
        # and result.data_array for the actual data rows
        if "manifest" in result:
            columns = [col["name"] for col in result["manifest"]["schema"]["columns"]]
            # data_array is inside the 'result' key, not at top level
            data = result.get("result", {}).get("data_array", [])
            
            if not data:
                return pd.DataFrame({"error": ["Query returned no data. The table may be empty."]})
            
            return pd.DataFrame(data, columns=columns)
        
        return pd.DataFrame({"error": ["Unexpected response format from Databricks SQL API"]})
    
    def _get_sql_warehouse_id(self) -> Optional[str]:
        """Get the first available SQL warehouse ID"""
        result = self._api_request("/api/2.0/sql/warehouses")
        warehouses = result.get("warehouses", [])
        if warehouses:
            return warehouses[0].get("id")
        return None
    
    def get_warehouse_status(self, warehouse_id: str = None) -> Dict[str, Any]:
        """
        Check if the SQL warehouse is running and ready to execute queries
        
        Returns:
            Dict with status, name, health, and can_execute flag
        """
        wh_id = warehouse_id or self._get_sql_warehouse_id()
        if not wh_id:
            return {
                "status": "NO_WAREHOUSE",
                "error": "No SQL warehouse found in this workspace",
                "can_execute": False
            }
        
        result = self._api_request(f"/api/2.0/sql/warehouses/{wh_id}")
        
        if "error" in result:
            return {
                "status": "ERROR",
                "error": result.get("error"),
                "can_execute": False
            }
        
        state = result.get("state", "UNKNOWN")
        health = result.get("health", {})
        
        return {
            "status": state,
            "name": result.get("name"),
            "health": health.get("status"),
            "health_message": health.get("message"),
            "can_execute": state == "RUNNING"
        }


class SnowflakeResource(ConfigurableResource):
    """
    Snowflake Connection Resource
    
    This resource manages the connection to Snowflake and provides methods
    to write data from Pandas DataFrames into Snowflake tables.
    
    WHAT IT DOES:
    - Connects to Snowflake using username/password or OAuth token
    - Creates tables based on DataFrame schema
    - Writes data to Snowflake tables
    """
    
    account: str = os.getenv("SNOWFLAKE_ACCOUNT", "")
    user: str = os.getenv("SNOWFLAKE_USER", "")
    password: str = os.getenv("SNOWFLAKE_PASSWORD", "")
    token: str = os.getenv("SNOWFLAKE_TOKEN", "")
    database: str = os.getenv("SNOWFLAKE_DATABASE", "")
    schema_name: str = os.getenv("SNOWFLAKE_SCHEMA", "")
    warehouse: str = os.getenv("SNOWFLAKE_WAREHOUSE", "")
    
    @contextmanager
    def get_connection(self):
        """
        Get a Snowflake connection using username/password or OAuth token
        
        This is a context manager that handles connection lifecycle:
        - Opens connection when entering the context
        - Automatically closes when exiting
        
        Usage:
            with snowflake_resource.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1")
        """
        import snowflake.connector
        
        # Use username/password if available, otherwise try OAuth
        if self.user and self.password:
            conn = snowflake.connector.connect(
                account=self.account,
                user=self.user,
                password=self.password,
                database=self.database,
                schema=self.schema_name,
                warehouse=self.warehouse
            )
        else:
            conn = snowflake.connector.connect(
                account=self.account,
                token=self.token,
                authenticator="oauth",
                database=self.database,
                schema=self.schema_name,
                warehouse=self.warehouse
            )
        
        try:
            yield conn
        finally:
            conn.close()
    
    def test_connection(self) -> Dict[str, Any]:
        """
        Test the Snowflake connection
        
        Returns:
            Dict with success status and connection info or error
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT CURRENT_USER(), CURRENT_DATABASE(), CURRENT_WAREHOUSE()")
                row = cursor.fetchone()
                return {
                    "connected": True,
                    "success": True,
                    "user": row[0],
                    "database": row[1],
                    "warehouse": row[2]
                }
        except Exception as e:
            return {
                "connected": False,
                "success": False,
                "error": str(e)
            }
    
    def list_tables(self) -> List[Dict[str, Any]]:
        """
        List all tables in the configured database/schema
        
        Returns:
            List of table info dicts
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(f"SHOW TABLES IN {self.database}.{self.schema_name}")
                tables = []
                for row in cursor.fetchall():
                    tables.append({
                        "name": row[1],
                        "database": row[2],
                        "schema": row[3],
                        "kind": row[4],
                        "rows": row[6] if len(row) > 6 else None
                    })
                return tables
        except Exception as e:
            return [{"error": str(e)}]
    
    def write_dataframe(self, df: pd.DataFrame, table_name: str, if_exists: str = "replace") -> Dict[str, Any]:
        """
        Write a Pandas DataFrame to a Snowflake table
        
        This is the core method for syncing data from Databricks to Snowflake.
        It handles:
        - Creating the table if it doesn't exist
        - Mapping Pandas dtypes to Snowflake types
        - Bulk inserting the data
        
        Args:
            df: Pandas DataFrame to write
            table_name: Target table name in Snowflake
            if_exists: What to do if table exists ("replace", "append", "fail")
            
        Returns:
            Dict with success status and row count or error
        """
        from snowflake.connector.pandas_tools import write_pandas
        
        try:
            with self.get_connection() as conn:
                # Use Snowflake's optimized pandas writer
                success, num_chunks, num_rows, _ = write_pandas(
                    conn=conn,
                    df=df,
                    table_name=table_name.upper(),
                    database=self.database,
                    schema=self.schema_name,
                    auto_create_table=True,
                    overwrite=(if_exists == "replace")
                )
                
                return {
                    "success": success,
                    "rows_written": num_rows,
                    "chunks": num_chunks,
                    "table": f"{self.database}.{self.schema_name}.{table_name.upper()}"
                }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }
