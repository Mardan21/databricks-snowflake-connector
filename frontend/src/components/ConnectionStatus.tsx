/**
 * ConnectionStatus Component
 * 
 * Displays the connection status for Databricks and Snowflake.
 * Shows a visual indicator (green/red) for each platform.
 */

'use client';

interface ConnectionStatusProps {
    databricks: {
        connected: boolean;
        shares_found?: number;
        error?: string;
    } | null;
    snowflake: {
        connected: boolean;
        user?: string;
        database?: string;
        error?: string;
    } | null;
    loading?: boolean;
    onRefresh?: () => void;
}

export default function ConnectionStatus({
    databricks,
    snowflake,
    loading = false,
    onRefresh,
}: ConnectionStatusProps) {
    return (
        <div className="flex gap-4">
            {/* Databricks Status */}
            <div className={`
        flex items-center gap-2 px-4 py-2 rounded-lg border
        ${databricks?.connected
                    ? 'border-green-500/50 bg-green-500/10'
                    : 'border-red-500/50 bg-red-500/10'
                }
      `}>
                <div className={`
          w-2 h-2 rounded-full
          ${loading ? 'bg-yellow-500 animate-pulse' : databricks?.connected ? 'bg-green-500' : 'bg-red-500'}
        `}></div>
                <span className="font-medium text-sm">Databricks</span>
                {databricks?.connected && databricks.shares_found !== undefined && (
                    <span className="text-xs text-gray-500">({databricks.shares_found} shares)</span>
                )}
            </div>

            {/* Snowflake Status */}
            <div className={`
        flex items-center gap-2 px-4 py-2 rounded-lg border
        ${snowflake?.connected
                    ? 'border-green-500/50 bg-green-500/10'
                    : 'border-red-500/50 bg-red-500/10'
                }
      `}>
                <div className={`
          w-2 h-2 rounded-full
          ${loading ? 'bg-yellow-500 animate-pulse' : snowflake?.connected ? 'bg-green-500' : 'bg-red-500'}
        `}></div>
                <span className="font-medium text-sm">Snowflake</span>
                {snowflake?.connected && snowflake.database && (
                    <span className="text-xs text-gray-500">({snowflake.database})</span>
                )}
            </div>

            {/* Refresh button */}
            {onRefresh && (
                <button
                    onClick={onRefresh}
                    disabled={loading}
                    className="p-2 text-gray-400 hover:text-white transition-colors disabled:opacity-50"
                    title="Refresh connection status"
                >
                    <svg
                        className={`w-5 h-5 ${loading ? 'animate-spin' : ''}`}
                        fill="none"
                        viewBox="0 0 24 24"
                        stroke="currentColor"
                    >
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                    </svg>
                </button>
            )}
        </div>
    );
}
