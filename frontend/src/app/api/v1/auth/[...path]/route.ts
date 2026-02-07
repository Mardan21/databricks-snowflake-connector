/**
 * Auth API Proxy Route (Backend-For-Frontend Pattern)
 * 
 * WHY THIS APPROACH:
 * Next.js rewrites() don't reliably forward Set-Cookie headers from the backend.
 * This API route acts as a proper proxy that:
 * 1. Forwards requests to the FastAPI backend
 * 2. Extracts Set-Cookie headers from backend response
 * 3. Sets cookies on the Next.js response (which the browser WILL store)
 * 
 * This is the industry-standard BFF (Backend-For-Frontend) pattern used by
 * companies like Netflix, Airbnb, and others for secure auth flows.
 */

import { NextRequest, NextResponse } from 'next/server';
import { cookies } from 'next/headers';

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:3001';

/**
 * Parse a Set-Cookie header string into its components
 */
function parseSetCookie(setCookieStr: string): {
    name: string;
    value: string;
    options: {
        httpOnly?: boolean;
        secure?: boolean;
        sameSite?: 'lax' | 'strict' | 'none';
        path?: string;
        maxAge?: number;
    };
} | null {
    const parts = setCookieStr.split(';').map(p => p.trim());
    if (parts.length === 0) return null;
    
    // First part is name=value
    const [nameValue, ...attributes] = parts;
    const eqIndex = nameValue.indexOf('=');
    if (eqIndex === -1) return null;
    
    const name = nameValue.substring(0, eqIndex);
    const value = nameValue.substring(eqIndex + 1);
    
    const options: {
        httpOnly?: boolean;
        secure?: boolean;
        sameSite?: 'lax' | 'strict' | 'none';
        path?: string;
        maxAge?: number;
    } = {};
    
    for (const attr of attributes) {
        const lowerAttr = attr.toLowerCase();
        if (lowerAttr === 'httponly') {
            options.httpOnly = true;
        } else if (lowerAttr === 'secure') {
            options.secure = true;
        } else if (lowerAttr.startsWith('samesite=')) {
            const sameSiteValue = attr.split('=')[1]?.toLowerCase();
            if (sameSiteValue === 'lax' || sameSiteValue === 'strict' || sameSiteValue === 'none') {
                options.sameSite = sameSiteValue;
            }
        } else if (lowerAttr.startsWith('path=')) {
            options.path = attr.split('=')[1];
        } else if (lowerAttr.startsWith('max-age=')) {
            options.maxAge = parseInt(attr.split('=')[1], 10);
        }
    }
    
    return { name, value, options };
}

/**
 * Forward request to backend and handle cookies
 */
async function proxyRequest(
    request: NextRequest,
    path: string[],
    method: string
): Promise<NextResponse> {
    const endpoint = `/api/v1/auth/${path.join('/')}`;
    const backendUrl = `${BACKEND_URL}${endpoint}`;
    
    // Build headers to forward
    const headers: HeadersInit = {
        'Content-Type': 'application/json',
    };
    
    // Forward cookies from the browser to the backend
    const cookieHeader = request.headers.get('cookie');
    if (cookieHeader) {
        headers['Cookie'] = cookieHeader;
    }
    
    // Prepare fetch options
    const fetchOptions: RequestInit = {
        method,
        headers,
    };
    
    // Include body for POST/PUT/PATCH requests
    if (['POST', 'PUT', 'PATCH'].includes(method)) {
        try {
            const body = await request.text();
            if (body) {
                fetchOptions.body = body;
            }
        } catch {
            // No body to forward
        }
    }
    
    try {
        // Make request to backend
        const backendResponse = await fetch(backendUrl, fetchOptions);
        
        // Parse response body
        let data;
        const contentType = backendResponse.headers.get('content-type');
        if (contentType?.includes('application/json')) {
            data = await backendResponse.json();
        } else {
            data = await backendResponse.text();
        }
        
        // Get cookies from backend response and set them via Next.js cookies() API
        const setCookieHeaders = backendResponse.headers.getSetCookie();
        
        if (setCookieHeaders.length > 0) {
            const cookieStore = await cookies();
            
            for (const setCookieStr of setCookieHeaders) {
                const parsed = parseSetCookie(setCookieStr);
                if (parsed) {
                    cookieStore.set(parsed.name, parsed.value, {
                        httpOnly: parsed.options.httpOnly,
                        secure: parsed.options.secure,
                        sameSite: parsed.options.sameSite,
                        path: parsed.options.path || '/',
                        maxAge: parsed.options.maxAge,
                    });
                }
            }
        }
        
        // Create and return response
        return NextResponse.json(data, {
            status: backendResponse.status,
        });
        
    } catch (error) {
        console.error('[Auth Proxy] Error:', error);
        return NextResponse.json(
            { detail: 'Authentication service unavailable' },
            { status: 503 }
        );
    }
}

// Handle GET requests (e.g., /api/v1/auth/me)
export async function GET(
    request: NextRequest,
    { params }: { params: Promise<{ path: string[] }> }
) {
    const { path } = await params;
    return proxyRequest(request, path, 'GET');
}

// Handle POST requests (e.g., /api/v1/auth/login, /api/v1/auth/register)
export async function POST(
    request: NextRequest,
    { params }: { params: Promise<{ path: string[] }> }
) {
    const { path } = await params;
    return proxyRequest(request, path, 'POST');
}

// Handle DELETE requests (if needed)
export async function DELETE(
    request: NextRequest,
    { params }: { params: Promise<{ path: string[] }> }
) {
    const { path } = await params;
    return proxyRequest(request, path, 'DELETE');
}
