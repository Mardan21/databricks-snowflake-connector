'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import {
  getCurrentUser,
  listCredentials,
  saveDatabricksCredentials,
  saveSnowflakeCredentials,
  deleteCredential,
  logout,
  UserInfo,
  CredentialInfo,
} from '@/lib/api-client';

/**
 * Settings Page
 * 
 * Allows users to:
 * - View their account info
 * - Manage Databricks credentials
 * - Manage Snowflake credentials
 * - Logout
 */
export default function SettingsPage() {
  const router = useRouter();
  
  // User state
  const [user, setUser] = useState<UserInfo | null>(null);
  const [credentials, setCredentials] = useState<CredentialInfo[]>([]);
  const [loading, setLoading] = useState(true);
  
  // Form states
  const [activeTab, setActiveTab] = useState<'databricks' | 'snowflake'>('databricks');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  
  // Databricks form
  const [databricksForm, setDatabricksForm] = useState({
    name: '',
    host: '',
    token: '',
    catalog: ''
  });
  
  // Snowflake form
  const [snowflakeForm, setSnowflakeForm] = useState({
    name: '',
    account: '',
    user: '',
    password: '',
    database: '',
    schema_name: '',
    warehouse: ''
  });

  // Load user and credentials on mount
  useEffect(() => {
    async function loadData() {
      try {
        const currentUser = await getCurrentUser();
        if (!currentUser) {
          router.push('/login');
          return;
        }
        setUser(currentUser);
        
        const creds = await listCredentials();
        setCredentials(creds);
      } catch (err) {
        console.error('Failed to load data:', err);
        router.push('/login');
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, [router]);

  const handleSaveDatabricks = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    setSaving(true);

    try {
      await saveDatabricksCredentials(databricksForm);
      setSuccess('Databricks credentials saved successfully!');
      
      // Refresh credentials list
      const creds = await listCredentials();
      setCredentials(creds);
      
      // Clear form
      setDatabricksForm({ name: '', host: '', token: '', catalog: '' });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save credentials');
    } finally {
      setSaving(false);
    }
  };

  const handleSaveSnowflake = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    setSaving(true);

    try {
      await saveSnowflakeCredentials(snowflakeForm);
      setSuccess('Snowflake credentials saved successfully!');
      
      // Refresh credentials list
      const creds = await listCredentials();
      setCredentials(creds);
      
      // Clear form
      setSnowflakeForm({
        name: '', account: '', user: '', password: '',
        database: '', schema_name: '', warehouse: ''
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save credentials');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteCredential = async (id: number) => {
    if (!confirm('Are you sure you want to delete this credential?')) return;
    
    try {
      await deleteCredential(id);
      setCredentials(credentials.filter(c => c.id !== id));
      setSuccess('Credential deleted');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete credential');
    }
  };

  const handleLogout = async () => {
    try {
      await logout();
      router.push('/login');
    } catch (err) {
      console.error('Logout failed:', err);
      router.push('/login');
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-gray-900 via-gray-800 to-gray-900 flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500"></div>
      </div>
    );
  }

  const databricksCredentials = credentials.filter(c => c.platform === 'databricks');
  const snowflakeCredentials = credentials.filter(c => c.platform === 'snowflake');

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-900 via-gray-800 to-gray-900">
      {/* Header */}
      <header className="border-b border-gray-800 bg-gray-900/50 backdrop-blur-sm sticky top-0 z-10">
        <div className="max-w-4xl mx-auto px-6 py-4">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-2xl font-bold bg-gradient-to-r from-blue-400 to-purple-500 bg-clip-text text-transparent">
                Settings
              </h1>
              <p className="text-gray-500 text-sm mt-1">
                Manage your account and credentials
              </p>
            </div>
            <div className="flex items-center gap-4">
              <Link
                href="/"
                className="text-gray-400 hover:text-white transition-colors"
              >
                ← Back to Dashboard
              </Link>
              <button
                onClick={handleLogout}
                className="px-4 py-2 bg-red-500/10 text-red-400 rounded-lg hover:bg-red-500/20 transition-colors"
              >
                Logout
              </button>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-4xl mx-auto px-6 py-8">
        {/* Messages */}
        {error && (
          <div className="mb-6 p-4 bg-red-500/10 border border-red-500/50 rounded-lg text-red-400">
            {error}
          </div>
        )}
        {success && (
          <div className="mb-6 p-4 bg-green-500/10 border border-green-500/50 rounded-lg text-green-400">
            {success}
          </div>
        )}

        {/* Account Info */}
        <div className="bg-gray-800/50 rounded-2xl border border-gray-700 p-6 mb-8">
          <h2 className="text-xl font-semibold text-white mb-4">Account Information</h2>
          <div className="grid grid-cols-2 gap-4 text-sm">
            <div>
              <span className="text-gray-500">Email:</span>
              <span className="text-white ml-2">{user?.email}</span>
            </div>
            <div>
              <span className="text-gray-500">Member since:</span>
              <span className="text-white ml-2">
                {user?.created_at ? new Date(user.created_at).toLocaleDateString() : 'N/A'}
              </span>
            </div>
          </div>
        </div>

        {/* Saved Credentials */}
        <div className="bg-gray-800/50 rounded-2xl border border-gray-700 p-6 mb-8">
          <h2 className="text-xl font-semibold text-white mb-4">Saved Credentials</h2>
          
          {credentials.length === 0 ? (
            <p className="text-gray-500">No credentials saved yet. Add your first connection below.</p>
          ) : (
            <div className="space-y-3">
              {credentials.map((cred) => (
                <div
                  key={cred.id}
                  className="flex items-center justify-between p-4 bg-gray-900/50 rounded-lg border border-gray-700"
                >
                  <div className="flex items-center gap-4">
                    <div className={`p-2 rounded-lg ${
                      cred.platform === 'databricks' ? 'bg-orange-500/20' : 'bg-blue-500/20'
                    }`}>
                      <span className={`text-lg ${
                        cred.platform === 'databricks' ? 'text-orange-400' : 'text-blue-400'
                      }`}>
                        {cred.platform === 'databricks' ? '🧱' : '❄️'}
                      </span>
                    </div>
                    <div>
                      <div className="text-white font-medium">{cred.name}</div>
                      <div className="text-gray-500 text-sm capitalize">{cred.platform}</div>
                    </div>
                  </div>
                  <button
                    onClick={() => handleDeleteCredential(cred.id)}
                    className="text-red-400 hover:text-red-300 transition-colors"
                  >
                    Delete
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Add New Credentials */}
        <div className="bg-gray-800/50 rounded-2xl border border-gray-700 p-6">
          <h2 className="text-xl font-semibold text-white mb-4">Add New Credentials</h2>
          
          {/* Tabs */}
          <div className="flex gap-2 mb-6">
            <button
              onClick={() => setActiveTab('databricks')}
              className={`px-4 py-2 rounded-lg font-medium transition-colors ${
                activeTab === 'databricks'
                  ? 'bg-orange-500/20 text-orange-400'
                  : 'bg-gray-900/50 text-gray-400 hover:text-white'
              }`}
            >
              Databricks
            </button>
            <button
              onClick={() => setActiveTab('snowflake')}
              className={`px-4 py-2 rounded-lg font-medium transition-colors ${
                activeTab === 'snowflake'
                  ? 'bg-blue-500/20 text-blue-400'
                  : 'bg-gray-900/50 text-gray-400 hover:text-white'
              }`}
            >
              Snowflake
            </button>
          </div>

          {/* Databricks Form */}
          {activeTab === 'databricks' && (
            <form onSubmit={handleSaveDatabricks} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-300 mb-2">
                  Connection Name
                </label>
                <input
                  type="text"
                  value={databricksForm.name}
                  onChange={(e) => setDatabricksForm({ ...databricksForm, name: e.target.value })}
                  required
                  placeholder="e.g., Production Workspace"
                  className="w-full px-4 py-3 bg-gray-900/50 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-transparent"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-300 mb-2">
                  Workspace URL
                </label>
                <input
                  type="url"
                  value={databricksForm.host}
                  onChange={(e) => setDatabricksForm({ ...databricksForm, host: e.target.value })}
                  required
                  placeholder="https://your-workspace.cloud.databricks.com"
                  className="w-full px-4 py-3 bg-gray-900/50 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-transparent"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-300 mb-2">
                  Personal Access Token
                </label>
                <input
                  type="password"
                  value={databricksForm.token}
                  onChange={(e) => setDatabricksForm({ ...databricksForm, token: e.target.value })}
                  required
                  placeholder="dapi..."
                  className="w-full px-4 py-3 bg-gray-900/50 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-transparent"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-300 mb-2">
                  Catalog Name
                </label>
                <input
                  type="text"
                  value={databricksForm.catalog}
                  onChange={(e) => setDatabricksForm({ ...databricksForm, catalog: e.target.value })}
                  required
                  placeholder="samples"
                  className="w-full px-4 py-3 bg-gray-900/50 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-orange-500 focus:border-transparent"
                />
              </div>
              <button
                type="submit"
                disabled={saving}
                className="w-full py-3 px-4 bg-gradient-to-r from-orange-500 to-orange-600 text-white font-medium rounded-lg hover:from-orange-600 hover:to-orange-700 disabled:opacity-50 transition-all"
              >
                {saving ? 'Saving...' : 'Save Databricks Credentials'}
              </button>
            </form>
          )}

          {/* Snowflake Form */}
          {activeTab === 'snowflake' && (
            <form onSubmit={handleSaveSnowflake} className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-300 mb-2">
                  Connection Name
                </label>
                <input
                  type="text"
                  value={snowflakeForm.name}
                  onChange={(e) => setSnowflakeForm({ ...snowflakeForm, name: e.target.value })}
                  required
                  placeholder="e.g., Production Snowflake"
                  className="w-full px-4 py-3 bg-gray-900/50 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-300 mb-2">
                    Account
                  </label>
                  <input
                    type="text"
                    value={snowflakeForm.account}
                    onChange={(e) => setSnowflakeForm({ ...snowflakeForm, account: e.target.value })}
                    required
                    placeholder="abc12345.us-east-1"
                    className="w-full px-4 py-3 bg-gray-900/50 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-300 mb-2">
                    Username
                  </label>
                  <input
                    type="text"
                    value={snowflakeForm.user}
                    onChange={(e) => setSnowflakeForm({ ...snowflakeForm, user: e.target.value })}
                    required
                    placeholder="your_username"
                    className="w-full px-4 py-3 bg-gray-900/50 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                  />
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-300 mb-2">
                  Password
                </label>
                <input
                  type="password"
                  value={snowflakeForm.password}
                  onChange={(e) => setSnowflakeForm({ ...snowflakeForm, password: e.target.value })}
                  required
                  placeholder="••••••••"
                  className="w-full px-4 py-3 bg-gray-900/50 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                />
              </div>
              <div className="grid grid-cols-3 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-300 mb-2">
                    Database
                  </label>
                  <input
                    type="text"
                    value={snowflakeForm.database}
                    onChange={(e) => setSnowflakeForm({ ...snowflakeForm, database: e.target.value })}
                    required
                    placeholder="MY_DATABASE"
                    className="w-full px-4 py-3 bg-gray-900/50 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-300 mb-2">
                    Schema
                  </label>
                  <input
                    type="text"
                    value={snowflakeForm.schema_name}
                    onChange={(e) => setSnowflakeForm({ ...snowflakeForm, schema_name: e.target.value })}
                    required
                    placeholder="PUBLIC"
                    className="w-full px-4 py-3 bg-gray-900/50 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-300 mb-2">
                    Warehouse
                  </label>
                  <input
                    type="text"
                    value={snowflakeForm.warehouse}
                    onChange={(e) => setSnowflakeForm({ ...snowflakeForm, warehouse: e.target.value })}
                    required
                    placeholder="COMPUTE_WH"
                    className="w-full px-4 py-3 bg-gray-900/50 border border-gray-700 rounded-lg text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                  />
                </div>
              </div>
              <button
                type="submit"
                disabled={saving}
                className="w-full py-3 px-4 bg-gradient-to-r from-blue-500 to-blue-600 text-white font-medium rounded-lg hover:from-blue-600 hover:to-blue-700 disabled:opacity-50 transition-all"
              >
                {saving ? 'Saving...' : 'Save Snowflake Credentials'}
              </button>
            </form>
          )}
        </div>
      </main>
    </div>
  );
}
