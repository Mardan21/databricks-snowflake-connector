/**
 * API Client for FastAPI Backend
 * 
 * This module provides functions to communicate with the Python FastAPI backend.
 * It handles all HTTP requests including authentication.
 * 
 * SECURITY ARCHITECTURE:
 * - Uses httpOnly cookies for authentication (XSS protection)
 * - Automatically refreshes tokens when they expire
 * - Includes credentials in all requests
 * 
 * PROXY SETUP:
 * - All /api/* requests are proxied through Next.js to the backend
 * - This solves cross-origin cookie issues (browser sees same-origin)
 * - Configured in next.config.ts rewrites
 */

// Use relative URLs - Next.js proxies /api/* to the backend
// This ensures cookies work correctly (same-origin)
const API_BASE_URL = '';

/**
 * Custom error class for authentication errors
 */
export class AuthError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'AuthError';
  }
}

/**
 * Table information from Databricks
 */
export interface TableInfo {
    name: string;
    schema_name?: string;
    catalog?: string;
    share?: string;
    type?: string;
}

/**
 * Response from sync operation
 */
export interface SyncResponse {
    success: boolean;
    message: string;
    synced_tables: string[];
    errors: string[];
}

/**
 * Job status response
 */
export interface JobStatus {
    job_id: string;
    status: 'pending' | 'running' | 'success' | 'partial' | 'failed';
    tables_requested: string[];
    tables_succeeded: string[];
    tables_failed: string[];
    total_rows_synced: number;
    duration_seconds?: number;
    error_message?: string;
    created_at: string;
    started_at?: string;
    completed_at?: string;
}

/**
 * Job creation response
 */
export interface JobCreatedResponse {
    job_id: string;
    status: string;
    message: string;
}

/**
 * Connection test results
 */
export interface ConnectionTestResult {
    databricks: {
        connected: boolean;
        shares_found?: number;
        shares?: string[];
        error?: string;
    };
    snowflake: {
        connected: boolean;
        success?: boolean;
        user?: string;
        database?: string;
        warehouse?: string;
        error?: string;
    };
}

/**
 * User info response
 */
export interface UserInfo {
    id: number;
    email: string;
    created_at: string;
    last_login?: string;
}

/**
 * Credential metadata (never contains actual secrets)
 */
export interface CredentialInfo {
    id: number;
    platform: 'databricks' | 'snowflake';
    name: string;
    created_at: string;
    last_used_at?: string;
}

/**
 * Try to refresh the access token using the refresh token
 */
async function tryRefreshToken(): Promise<boolean> {
    try {
        const response = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
            method: 'POST',
            credentials: 'include'  // Include cookies
        });
        return response.ok;
    } catch {
        return false;
    }
}

/**
 * Make a request to the backend API
 * 
 * This is a helper function that handles common request logic:
 * - Adds correct headers
 * - Includes credentials (cookies)
 * - Handles token refresh on 401
 * - Handles errors
 */
async function apiRequest<T>(
    endpoint: string,
    options: RequestInit = {},
    skipAuth: boolean = false
): Promise<T> {
    const url = `${API_BASE_URL}${endpoint}`;

    const response = await fetch(url, {
        ...options,
        credentials: 'include',  // CRITICAL: Send cookies
        headers: {
            'Content-Type': 'application/json',
            ...options.headers,
        },
    });

    // Handle 401 Unauthorized
    if (response.status === 401 && !skipAuth) {
        // Try to refresh token
        const refreshed = await tryRefreshToken();
        if (refreshed) {
            // Retry original request
            return apiRequest<T>(endpoint, options, true);
        } else {
            // Refresh failed, user needs to login
            throw new AuthError('Authentication required');
        }
    }

    if (!response.ok) {
        const error = await response.text();
        throw new Error(`API Error: ${response.status} - ${error}`);
    }

    return response.json();
}

// =============================================================================
// AUTHENTICATION
// =============================================================================

/**
 * Register a new user account
 */
export async function register(email: string, password: string): Promise<{ message: string; user_id: number; email: string }> {
    return apiRequest('/api/v1/auth/register', {
        method: 'POST',
        body: JSON.stringify({ email, password })
    }, true);  // Skip auth for registration
}

/**
 * Login user and receive auth cookies
 */
export async function login(email: string, password: string): Promise<{ message: string; user: UserInfo }> {
    return apiRequest('/api/v1/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password })
    }, true);  // Skip auth for login
}

/**
 * Logout user and clear auth cookies
 */
export async function logout(): Promise<{ message: string }> {
    return apiRequest('/api/v1/auth/logout', { method: 'POST' });
}

/**
 * Get current user information
 * Returns null if not logged in
 */
export async function getCurrentUser(): Promise<UserInfo | null> {
    try {
        return await apiRequest<UserInfo>('/api/v1/auth/me');
    } catch (error) {
        if (error instanceof AuthError) {
            return null;
        }
        throw error;
    }
}

// =============================================================================
// CREDENTIALS
// =============================================================================

/**
 * Save Databricks credentials
 */
export async function saveDatabricksCredentials(creds: {
    name: string;
    host: string;
    token: string;
    catalog: string;
}): Promise<{ message: string; credential_id: number; name: string }> {
    return apiRequest('/api/v1/credentials/databricks', {
        method: 'POST',
        body: JSON.stringify(creds)
    });
}

/**
 * Save Snowflake credentials
 */
export async function saveSnowflakeCredentials(creds: {
    name: string;
    account: string;
    user: string;
    password?: string;
    token?: string;
    database: string;
    schema_name: string;
    warehouse: string;
}): Promise<{ message: string; credential_id: number; name: string }> {
    return apiRequest('/api/v1/credentials/snowflake', {
        method: 'POST',
        body: JSON.stringify(creds)
    });
}

/**
 * List user's saved credentials (metadata only)
 */
export async function listCredentials(): Promise<CredentialInfo[]> {
    return apiRequest('/api/v1/credentials');
}

/**
 * Delete a credential
 */
export async function deleteCredential(credentialId: number): Promise<{ message: string }> {
    return apiRequest(`/api/v1/credentials/${credentialId}`, {
        method: 'DELETE'
    });
}

/**
 * Get current credential selection (which Databricks and Snowflake accounts are active)
 */
export async function getCredentialsSelection(): Promise<{
    databricks_credential_id: number | null;
    snowflake_credential_id: number | null;
}> {
    return apiRequest('/api/v1/credentials/selection');
}

/**
 * Set current credential selection. Pass null to clear.
 */
export async function setCredentialsSelection(selection: {
    databricks_credential_id?: number | null;
    snowflake_credential_id?: number | null;
}): Promise<{
    databricks_credential_id: number | null;
    snowflake_credential_id: number | null;
}> {
    return apiRequest('/api/v1/credentials/selection', {
        method: 'PUT',
        body: JSON.stringify(selection),
    });
}

// =============================================================================
// SYNC OPERATIONS (v1 API with authentication)
// =============================================================================

/**
 * Create async sync job
 * Returns job ID - poll getJobStatus for progress
 */
export async function syncTablesAsync(tableNames: string[]): Promise<JobCreatedResponse> {
    return apiRequest<JobCreatedResponse>('/api/v1/sync', {
        method: 'POST',
        body: JSON.stringify({ tables: tableNames })
    });
}

/**
 * Get status of a sync job
 */
export async function getJobStatus(jobId: string): Promise<JobStatus> {
    return apiRequest<JobStatus>(`/api/v1/jobs/${jobId}`);
}

/**
 * List user's sync jobs (history)
 */
export async function listJobs(limit: number = 20, status?: string): Promise<Array<{
    job_id: string;
    status: string;
    tables_count: number;
    rows_synced: number;
    created_at: string;
}>> {
    const params = new URLSearchParams({ limit: limit.toString() });
    if (status) {
        params.append('status', status);
    }
    return apiRequest(`/api/v1/jobs?${params.toString()}`);
}

// =============================================================================
// USER-SPECIFIC ENDPOINTS (authenticated - use saved credentials)
// =============================================================================

/**
 * Fetch Databricks tables using the current user's saved credentials
 */
export async function fetchUserDatabricksTables(): Promise<TableInfo[]> {
    return apiRequest<TableInfo[]>('/api/v1/tables');
}

/**
 * Fetch Snowflake tables using the current user's saved credentials
 */
export async function fetchUserSnowflakeTables(): Promise<TableInfo[]> {
    return apiRequest<TableInfo[]>('/api/v1/snowflake/tables');
}

/**
 * Test Databricks and Snowflake connections using the current user's saved credentials
 */
export async function testUserConnections(): Promise<ConnectionTestResult> {
    return apiRequest<ConnectionTestResult>('/api/v1/connection/test');
}

/**
 * Sync selected tables using the current user's saved credentials.
 * Use this when logged in so sync uses the same Databricks/Snowflake as the table lists.
 */
export async function syncUserTables(tableNames: string[]): Promise<SyncResponse> {
    return apiRequest<SyncResponse>('/api/v1/sync/run', {
        method: 'POST',
        body: JSON.stringify({ tables: tableNames }),
    });
}

// =============================================================================
// LEGACY ENDPOINTS (for backwards compatibility - no auth required)
// =============================================================================

/**
 * Fetch all tables available in Databricks (legacy endpoint)
 */
export async function fetchDatabricksTables(): Promise<TableInfo[]> {
    return apiRequest<TableInfo[]>('/api/tables', {}, true);
}

/**
 * Fetch tables currently in Snowflake (legacy endpoint)
 */
export async function fetchSnowflakeTables(): Promise<TableInfo[]> {
    return apiRequest<TableInfo[]>('/api/snowflake/tables', {}, true);
}

/**
 * Sync selected tables (legacy synchronous endpoint)
 */
export async function syncTables(tableNames: string[]): Promise<SyncResponse> {
    return apiRequest<SyncResponse>('/api/sync', {
        method: 'POST',
        body: JSON.stringify({ tables: tableNames }),
    }, true);
}

/**
 * Test connections to Databricks and Snowflake (legacy endpoint)
 */
export async function testConnections(): Promise<ConnectionTestResult> {
    return apiRequest<ConnectionTestResult>('/api/connection/test', {}, true);
}

/**
 * Health check for the backend API
 */
export async function healthCheck(): Promise<{ status: string; service: string }> {
    return apiRequest<{ status: string; service: string }>('/health', {}, true);
}
