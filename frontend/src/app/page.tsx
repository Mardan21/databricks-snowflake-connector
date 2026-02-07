/**
 * Main Dashboard Page
 * 
 * This is the main page of the Databricks-Snowflake Connector application.
 * It displays:
 * 1. Connection status for both platforms
 * 2. List of available Databricks tables
 * 3. Sync button to transfer data to Snowflake
 * 4. List of tables already in Snowflake
 * 
 * HOW THE PAGE WORKS:
 * 
 * ┌─────────────────────────────────────────────────────────────┐
 * │  Header with Connection Status                              │
 * ├─────────────────────────────────────────────────────────────┤
 * │                                                             │
 * │  ┌─────────────────────┐    ┌──────────────────────────┐   │
 * │  │  Databricks Tables  │    │   Snowflake Tables       │   │
 * │  │                     │    │                          │   │
 * │  │  ☑ Table 1         │    │   • SYNCED_TABLE_1       │   │
 * │  │  ☐ Table 2         │───▶│   • SYNCED_TABLE_2       │   │
 * │  │  ☑ Table 3         │    │                          │   │
 * │  │                     │    │                          │   │
 * │  └─────────────────────┘    └──────────────────────────┘   │
 * │                                                             │
 * │  [═══════ Sync Selected Tables ═══════]                    │
 * │                                                             │
 * └─────────────────────────────────────────────────────────────┘
 */

'use client';

import { useState, useEffect, useCallback } from 'react';
import Link from 'next/link';
import TableList from '@/components/TableList';
import SyncButton from '@/components/SyncButton';
import ConnectionStatus from '@/components/ConnectionStatus';
import {
  fetchUserDatabricksTables,
  fetchUserSnowflakeTables,
  testUserConnections,
  syncUserTables,
  getCurrentUser,
  logout,
  listCredentials,
  getCredentialsSelection,
  setCredentialsSelection,
  TableInfo,
  ConnectionTestResult,
  UserInfo,
  CredentialInfo,
} from '@/lib/api-client';

export default function Home() {
  // State for Databricks tables
  const [databricksTables, setDatabricksTables] = useState<TableInfo[]>([]);
  const [loadingDatabricks, setLoadingDatabricks] = useState(true);

  // State for Snowflake tables
  const [snowflakeTables, setSnowflakeTables] = useState<TableInfo[]>([]);
  const [loadingSnowflake, setLoadingSnowflake] = useState(true);

  // State for selected tables
  const [selectedTables, setSelectedTables] = useState<Set<string>>(new Set());

  // State for connection status
  const [connectionStatus, setConnectionStatus] = useState<ConnectionTestResult | null>(null);
  const [testingConnection, setTestingConnection] = useState(false);

  // Error state
  const [error, setError] = useState<string | null>(null);

  // User state (for authentication)
  const [user, setUser] = useState<UserInfo | null>(null);
  const [loadingUser, setLoadingUser] = useState(true);
  
  // User credentials state
  const [credentials, setCredentials] = useState<CredentialInfo[]>([]);
  const [loadingCredentials, setLoadingCredentials] = useState(false);
  // Current credential selection (which Databricks / Snowflake account to use)
  const [credentialSelection, setCredentialSelection] = useState<{
    databricks_credential_id: number | null;
    snowflake_credential_id: number | null;
  }>({ databricks_credential_id: null, snowflake_credential_id: null });

  /**
   * Load Databricks tables using the current user's saved credentials
   */
  const loadUserDatabricksTables = useCallback(async () => {
    setLoadingDatabricks(true);
    setError(null);
    try {
      const tables = await fetchUserDatabricksTables();
      setDatabricksTables(tables);
    } catch (err) {
      console.error('Failed to fetch user Databricks tables:', err);
      setError(err instanceof Error ? err.message : 'Failed to load Databricks tables');
      setDatabricksTables([]);
    } finally {
      setLoadingDatabricks(false);
    }
  }, []);

  /**
   * Load Snowflake tables using the current user's saved credentials
   */
  const loadUserSnowflakeTables = useCallback(async () => {
    setLoadingSnowflake(true);
    try {
      const tables = await fetchUserSnowflakeTables();
      setSnowflakeTables(tables);
    } catch (err) {
      console.error('Failed to fetch user Snowflake tables:', err);
      setSnowflakeTables([]);
    } finally {
      setLoadingSnowflake(false);
    }
  }, []);

  /**
   * Test connections using the current user's saved credentials
   */
  const testUserConnectionsForStatus = useCallback(async () => {
    setTestingConnection(true);
    try {
      const status = await testUserConnections();
      setConnectionStatus(status);
    } catch (err) {
      console.error('Failed to test user connections:', err);
      setConnectionStatus({
        databricks: { connected: false, error: 'Failed to test' },
        snowflake: { connected: false, error: 'Failed to test' },
      });
    } finally {
      setTestingConnection(false);
    }
  }, []);

  /**
   * Load user credentials and current selection
   */
  const loadCredentials = useCallback(async () => {
    if (!user) return;

    setLoadingCredentials(true);
    try {
      const [creds, selection] = await Promise.all([
        listCredentials(),
        getCredentialsSelection(),
      ]);
      setCredentials(creds);
      setCredentialSelection(selection);
    } catch (err) {
      console.error('Failed to load credentials:', err);
    } finally {
      setLoadingCredentials(false);
    }
  }, [user]);

  // Check if user has both Databricks and Snowflake credentials
  const hasDatabricksCredentials = credentials.some(c => c.platform === 'databricks');
  const hasSnowflakeCredentials = credentials.some(c => c.platform === 'snowflake');
  const hasAllCredentials = hasDatabricksCredentials && hasSnowflakeCredentials;

  // Load user on mount
  useEffect(() => {
    async function loadUser() {
      try {
        const currentUser = await getCurrentUser();
        setUser(currentUser);
      } catch (err) {
        console.error('Failed to load user:', err);
      } finally {
        setLoadingUser(false);
      }
    }
    loadUser();
  }, []);

  // Load credentials when user is loaded
  useEffect(() => {
    if (user) {
      loadCredentials();
    }
  }, [user, loadCredentials]);

  // Load tables and connection status: v1 only — user must be logged in and add credentials in Settings
  useEffect(() => {
    if (!user) {
      // No default tables: guest sees empty state and must sign in
      setDatabricksTables([]);
      setSnowflakeTables([]);
      setLoadingDatabricks(false);
      setLoadingSnowflake(false);
      setConnectionStatus({
        databricks: { connected: false, error: 'Sign in and add credentials in Settings' },
        snowflake: { connected: false, error: 'Sign in and add credentials in Settings' },
      });
      return;
    }
    if (loadingCredentials) return; // Wait for credentials list

    // Logged in: use only user's saved credentials (v1)
    if (hasDatabricksCredentials) {
      loadUserDatabricksTables();
    } else {
      setDatabricksTables([]);
      setLoadingDatabricks(false);
    }
    if (hasSnowflakeCredentials) {
      loadUserSnowflakeTables();
    } else {
      setSnowflakeTables([]);
      setLoadingSnowflake(false);
    }
    if (hasDatabricksCredentials || hasSnowflakeCredentials) {
      testUserConnectionsForStatus();
    } else {
      setConnectionStatus({
        databricks: { connected: false, error: 'Add credentials in Settings' },
        snowflake: { connected: false, error: 'Add credentials in Settings' },
      });
    }
  }, [
    user,
    loadingCredentials,
    hasDatabricksCredentials,
    hasSnowflakeCredentials,
    loadUserDatabricksTables,
    loadUserSnowflakeTables,
    testUserConnectionsForStatus,
  ]);

  // Handle logout
  const handleLogout = async () => {
    try {
      await logout();
      setUser(null);
    } catch (err) {
      console.error('Logout failed:', err);
    }
  };

  /**
   * Handle table selection toggle
   */
  const handleSelectionChange = (tableName: string) => {
    setSelectedTables((prev) => {
      const next = new Set(prev);
      if (next.has(tableName)) {
        next.delete(tableName);
      } else {
        next.add(tableName);
      }
      return next;
    });
  };

  /**
   * Select all tables
   */
  const handleSelectAll = () => {
    const allTableNames = databricksTables.map((t) => t.name);
    setSelectedTables(new Set(allTableNames));
  };

  /**
   * Deselect all tables
   */
  const handleDeselectAll = () => {
    setSelectedTables(new Set());
  };

  /**
   * Change active Databricks account and refetch tables/connection
   */
  const handleDatabricksAccountChange = async (credentialId: string) => {
    const id = credentialId === '' ? null : parseInt(credentialId, 10);
    try {
      const next = await setCredentialsSelection({
        ...credentialSelection,
        databricks_credential_id: id,
      });
      setCredentialSelection(next);
      if (hasDatabricksCredentials) {
        await loadUserDatabricksTables();
        if (hasSnowflakeCredentials || credentialSelection.snowflake_credential_id != null) {
          await testUserConnectionsForStatus();
        }
      }
    } catch (err) {
      console.error('Failed to set Databricks account:', err);
    }
  };

  /**
   * Change active Snowflake account and refetch tables/connection
   */
  const handleSnowflakeAccountChange = async (credentialId: string) => {
    const id = credentialId === '' ? null : parseInt(credentialId, 10);
    try {
      const next = await setCredentialsSelection({
        ...credentialSelection,
        snowflake_credential_id: id,
      });
      setCredentialSelection(next);
      if (hasSnowflakeCredentials) {
        await loadUserSnowflakeTables();
        if (hasDatabricksCredentials || credentialSelection.databricks_credential_id != null) {
          await testUserConnectionsForStatus();
        }
      }
    } catch (err) {
      console.error('Failed to set Snowflake account:', err);
    }
  };

  /**
   * Handle sync operation. V1 only: sync runs only with user's saved credentials.
   */
  const handleSync = async () => {
    if (!user || !hasAllCredentials) {
      return {
        success: false,
        message: 'Sign in and add both Databricks and Snowflake credentials in Settings to sync.',
        synced_tables: [],
        errors: ['Credentials required'],
      };
    }
    const tableNames = Array.from(selectedTables);
    const result = await syncUserTables(tableNames);
    if (result.success) {
      await loadUserSnowflakeTables();
    }
    return result;
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-900 via-gray-800 to-gray-900">
      {/* Header */}
      <header className="border-b border-gray-800 bg-gray-900/50 backdrop-blur-sm sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-6 py-4">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-2xl font-bold bg-gradient-to-r from-blue-400 to-purple-500 bg-clip-text text-transparent">
                Databricks ↔ Snowflake Connector
              </h1>
              <p className="text-gray-500 text-sm mt-1">
                One-click data sync from Databricks to Snowflake
              </p>
            </div>

            <div className="flex items-center gap-4">
              <ConnectionStatus
                databricks={connectionStatus?.databricks || null}
                snowflake={connectionStatus?.snowflake || null}
                loading={testingConnection}
                onRefresh={user && (hasDatabricksCredentials || hasSnowflakeCredentials) ? testUserConnectionsForStatus : undefined}
              />
              
              {/* User Menu */}
              {loadingUser ? (
                <div className="w-8 h-8 bg-gray-700 rounded-full animate-pulse" />
              ) : user ? (
                <div className="flex items-center gap-3">
                  <Link
                    href="/settings"
                    className="px-3 py-1.5 text-sm text-gray-400 hover:text-white transition-colors"
                  >
                    Settings
                  </Link>
                  <div className="flex items-center gap-2 px-3 py-1.5 bg-gray-800 rounded-lg">
                    <div className="w-6 h-6 bg-gradient-to-br from-blue-400 to-purple-500 rounded-full flex items-center justify-center text-xs text-white font-medium">
                      {user.email.charAt(0).toUpperCase()}
                    </div>
                    <span className="text-sm text-gray-300 hidden sm:inline">
                      {user.email}
                    </span>
                    <button
                      onClick={handleLogout}
                      className="ml-2 text-gray-500 hover:text-red-400 transition-colors"
                      title="Logout"
                    >
                      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
                      </svg>
                    </button>
                  </div>
                </div>
              ) : (
                <Link
                  href="/login"
                  className="px-4 py-2 bg-gradient-to-r from-blue-500 to-purple-600 text-white text-sm font-medium rounded-lg hover:from-blue-600 hover:to-purple-700 transition-all"
                >
                  Sign In
                </Link>
              )}
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-6 py-8">
        {/* Error Banner */}
        {error && (
          <div className="mb-6 p-4 bg-red-500/10 border border-red-500/50 rounded-lg text-red-400">
            <div className="flex items-center gap-3">
              <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
              </svg>
              <span>{error}</span>
            </div>
          </div>
        )}

        {/* Credentials Setup Banner - Show when logged in but missing credentials */}
        {user && !loadingCredentials && !hasAllCredentials && (
          <div className="mb-6 p-6 bg-gradient-to-r from-blue-500/10 to-purple-500/10 border border-blue-500/30 rounded-xl">
            <div className="flex items-start gap-4">
              <div className="p-3 bg-blue-500/20 rounded-lg shrink-0">
                <svg className="w-6 h-6 text-blue-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4" />
                </svg>
              </div>
              <div className="flex-1">
                <h3 className="text-lg font-semibold text-white mb-1">Set Up Your Connections</h3>
                <p className="text-gray-400 text-sm mb-4">
                  To sync your own tables, you need to add your Databricks and Snowflake credentials.
                  Your credentials are encrypted and stored securely.
                </p>
                <div className="flex flex-wrap gap-3">
                  {!hasDatabricksCredentials && (
                    <Link
                      href="/settings?tab=databricks"
                      className="inline-flex items-center gap-2 px-4 py-2 bg-orange-500/20 text-orange-400 rounded-lg hover:bg-orange-500/30 transition-colors text-sm font-medium"
                    >
                      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
                      </svg>
                      Add Databricks Credentials
                    </Link>
                  )}
                  {!hasSnowflakeCredentials && (
                    <Link
                      href="/settings?tab=snowflake"
                      className="inline-flex items-center gap-2 px-4 py-2 bg-blue-500/20 text-blue-400 rounded-lg hover:bg-blue-500/30 transition-colors text-sm font-medium"
                    >
                      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
                      </svg>
                      Add Snowflake Credentials
                    </Link>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Account selection - when user has credentials */}
        {user && !loadingCredentials && (hasDatabricksCredentials || hasSnowflakeCredentials) && (
          <div className="mb-6 flex flex-wrap items-center gap-6 p-4 bg-gray-800/50 rounded-xl border border-gray-700">
            <span className="text-sm text-gray-400">Active accounts:</span>
            {hasDatabricksCredentials && (
              <label className="flex items-center gap-2">
                <span className="text-sm text-gray-500">Databricks</span>
                <select
                  value={String(credentialSelection.databricks_credential_id ?? credentials.find(c => c.platform === 'databricks')?.id ?? '')}
                  onChange={(e) => handleDatabricksAccountChange(e.target.value)}
                  className="bg-gray-700 border border-gray-600 rounded-lg px-3 py-2 text-sm text-white focus:ring-2 focus:ring-blue-500 focus:border-transparent min-w-[180px]"
                >
                  {credentials
                    .filter(c => c.platform === 'databricks')
                    .map(c => (
                      <option key={c.id} value={c.id}>
                        {c.name || `Databricks ${c.id}`}
                      </option>
                    ))}
                </select>
              </label>
            )}
            {hasSnowflakeCredentials && (
              <label className="flex items-center gap-2">
                <span className="text-sm text-gray-500">Snowflake</span>
                <select
                  value={String(credentialSelection.snowflake_credential_id ?? credentials.find(c => c.platform === 'snowflake')?.id ?? '')}
                  onChange={(e) => handleSnowflakeAccountChange(e.target.value)}
                  className="bg-gray-700 border border-gray-600 rounded-lg px-3 py-2 text-sm text-white focus:ring-2 focus:ring-blue-500 focus:border-transparent min-w-[180px]"
                >
                  {credentials
                    .filter(c => c.platform === 'snowflake')
                    .map(c => (
                      <option key={c.id} value={c.id}>
                        {c.name || `Snowflake ${c.id}`}
                      </option>
                    ))}
                </select>
              </label>
            )}
          </div>
        )}

        {/* Two-column layout */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          {/* Left Column - Databricks Tables */}
          <div className="bg-gray-800/50 rounded-2xl border border-gray-700 p-6">
            <div className="flex items-center gap-3 mb-6">
              <div className="p-2 bg-orange-500/20 rounded-lg">
                <svg className="w-6 h-6 text-orange-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" />
                </svg>
              </div>
              <div>
                <h2 className="text-xl font-semibold text-white">Databricks Tables</h2>
                <p className="text-sm text-gray-500">Select tables to sync to Snowflake</p>
              </div>
            </div>

            <TableList
              tables={databricksTables}
              selectedTables={selectedTables}
              onSelectionChange={handleSelectionChange}
              onSelectAll={handleSelectAll}
              onDeselectAll={handleDeselectAll}
              loading={loadingDatabricks}
            />
          </div>

          {/* Right Column - Snowflake Tables */}
          <div className="bg-gray-800/50 rounded-2xl border border-gray-700 p-6">
            <div className="flex items-center gap-3 mb-6">
              <div className="p-2 bg-blue-500/20 rounded-lg">
                <svg className="w-6 h-6 text-blue-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 14v3m4-3v3m4-3v3M3 21h18M3 10h18M3 7l9-4 9 4M4 10h16v11H4V10z" />
                </svg>
              </div>
              <div>
                <h2 className="text-xl font-semibold text-white">Snowflake Tables</h2>
                <p className="text-sm text-gray-500">Tables synced from Databricks</p>
              </div>
            </div>

            {loadingSnowflake ? (
              <div className="flex items-center justify-center py-12">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-500"></div>
                <span className="ml-3 text-gray-400">Loading Snowflake tables...</span>
              </div>
            ) : snowflakeTables.length === 0 ? (
              <div className="text-center py-12 text-gray-500">
                <svg className="mx-auto h-12 w-12 text-gray-400 mb-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 8h14M5 8a2 2 0 110-4h14a2 2 0 110 4M5 8v10a2 2 0 002 2h10a2 2 0 002-2V8m-9 4h4" />
                </svg>
                <p>No tables synced yet</p>
                <p className="text-sm mt-2">Select tables from Databricks and click Sync</p>
              </div>
            ) : (
              <div className="space-y-2 max-h-[400px] overflow-y-auto">
                {snowflakeTables.map((table) => (
                  <div
                    key={table.name}
                    className="p-4 rounded-lg border border-gray-700 bg-gray-800/50"
                  >
                    <div className="flex items-center gap-3">
                      <div className="p-1 bg-green-500/20 rounded">
                        <svg className="w-4 h-4 text-green-400" fill="currentColor" viewBox="0 0 20 20">
                          <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                        </svg>
                      </div>
                      <div>
                        <div className="font-medium text-white">{table.name}</div>
                        <div className="text-sm text-gray-500">
                          {table.catalog}.{table.schema_name}
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Sync Button */}
        <div className="mt-8 max-w-md mx-auto">
          <SyncButton
            selectedCount={selectedTables.size}
            onSync={handleSync}
            disabled={!user || !hasAllCredentials || !connectionStatus?.databricks?.connected || !connectionStatus?.snowflake?.connected}
          />
        </div>

        {/* Architecture Info */}
        <div className="mt-12 text-center text-gray-600 text-sm">
          <p>
            Data flows: Databricks → This App → Snowflake
          </p>
        </div>
      </main>
    </div>
  );
}
