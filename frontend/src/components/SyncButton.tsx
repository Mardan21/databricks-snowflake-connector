/**
 * SyncButton Component
 * 
 * A button that triggers the sync operation from Databricks to Snowflake.
 * Shows loading state during sync and displays results.
 * 
 * STATES:
 * - Idle: Ready to sync
 * - Loading: Sync in progress
 * - Success: Sync completed successfully
 * - Error: Sync failed with error message
 */

'use client';

import { useState } from 'react';
import { SyncResponse } from '@/lib/api-client';

interface SyncButtonProps {
    selectedCount: number;
    onSync: () => Promise<SyncResponse>;
    disabled?: boolean;
}

export default function SyncButton({ selectedCount, onSync, disabled = false }: SyncButtonProps) {
    const [syncing, setSyncing] = useState(false);
    const [result, setResult] = useState<SyncResponse | null>(null);

    const handleSync = async () => {
        setSyncing(true);
        setResult(null);

        try {
            const response = await onSync();
            setResult(response);
        } catch (error) {
            setResult({
                success: false,
                message: error instanceof Error ? error.message : 'Unknown error occurred',
                synced_tables: [],
                errors: [String(error)],
            });
        } finally {
            setSyncing(false);
        }
    };

    const isDisabled = disabled || selectedCount === 0 || syncing;

    return (
        <div className="space-y-4">
            {/* Sync Button */}
            <button
                onClick={handleSync}
                disabled={isDisabled}
                className={`
          w-full py-4 px-6 rounded-xl font-semibold text-lg transition-all duration-300
          flex items-center justify-center gap-3
          ${isDisabled
                        ? 'bg-gray-700 text-gray-500 cursor-not-allowed'
                        : 'bg-gradient-to-r from-blue-600 to-purple-600 hover:from-blue-500 hover:to-purple-500 text-white shadow-lg hover:shadow-xl hover:shadow-blue-500/25 transform hover:-translate-y-0.5'
                    }
        `}
            >
                {syncing ? (
                    <>
                        <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-white"></div>
                        <span>Syncing to Snowflake...</span>
                    </>
                ) : (
                    <>
                        <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16V4m0 0L3 8m4-4l4 4m6 0v12m0 0l4-4m-4 4l-4-4" />
                        </svg>
                        <span>
                            {selectedCount > 0
                                ? `Sync ${selectedCount} Table${selectedCount > 1 ? 's' : ''} to Snowflake`
                                : 'Select Tables to Sync'
                            }
                        </span>
                    </>
                )}
            </button>

            {/* Result Display */}
            {result && (
                <div className={`
          p-4 rounded-lg border animate-fadeIn
          ${result.success
                        ? 'bg-green-500/10 border-green-500/50 text-green-400'
                        : 'bg-red-500/10 border-red-500/50 text-red-400'
                    }
        `}>
                    <div className="flex items-start gap-3">
                        {result.success ? (
                            <svg className="w-6 h-6 flex-shrink-0" fill="currentColor" viewBox="0 0 20 20">
                                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
                            </svg>
                        ) : (
                            <svg className="w-6 h-6 flex-shrink-0" fill="currentColor" viewBox="0 0 20 20">
                                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
                            </svg>
                        )}
                        <div className="flex-1">
                            <p className="font-medium">{result.message}</p>

                            {result.synced_tables.length > 0 && (
                                <div className="mt-2">
                                    <p className="text-sm text-gray-400">Synced tables:</p>
                                    <ul className="text-sm mt-1 space-y-1">
                                        {result.synced_tables.map((table) => (
                                            <li key={table} className="flex items-center gap-2">
                                                <span className="text-green-500">✓</span> {table}
                                            </li>
                                        ))}
                                    </ul>
                                </div>
                            )}

                            {result.errors.length > 0 && (
                                <div className="mt-2">
                                    <p className="text-sm text-gray-400">Errors:</p>
                                    <ul className="text-sm mt-1 space-y-1 text-red-400">
                                        {result.errors.map((error, idx) => (
                                            <li key={idx}>• {error}</li>
                                        ))}
                                    </ul>
                                </div>
                            )}
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}
