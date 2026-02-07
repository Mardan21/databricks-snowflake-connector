/**
 * TableList Component
 *
 * Displays Databricks tables in a tree: Catalog → Schema → Table.
 * Users expand/collapse catalogs and schemas, then select tables to sync.
 */

'use client';

import { useState, useMemo } from 'react';
import { TableInfo } from '@/lib/api-client';

/** Tree node: catalog name → list of { schema, tables } */
export type TableTree = { catalog: string; schemas: { schema: string; tables: TableInfo[] }[] }[];

function buildTableTree(tables: TableInfo[]): TableTree {
    const byCatalog = new Map<string, Map<string, TableInfo[]>>();
    for (const t of tables) {
        const catalog = t.catalog || t.share || 'Default';
        if (!byCatalog.has(catalog)) byCatalog.set(catalog, new Map());
        const bySchema = byCatalog.get(catalog)!;
        const schema = t.schema_name ?? 'default';
        if (!bySchema.has(schema)) bySchema.set(schema, []);
        bySchema.get(schema)!.push(t);
    }
    return Array.from(byCatalog.entries()).map(([catalog, bySchema]) => ({
        catalog,
        schemas: Array.from(bySchema.entries()).map(([schema, tables]) => ({ schema, tables })),
    }));
}

function getTableKey(table: TableInfo, index: number): string {
    if (table.catalog && table.schema_name) return `${table.catalog}.${table.schema_name}.${table.name}`;
    if (table.schema_name) return `${table.schema_name}.${table.name}`;
    return `${index}-${table.name}`;
}

interface TableListProps {
    tables: TableInfo[];
    selectedTables: Set<string>;
    onSelectionChange: (tableName: string) => void;
    onSelectAll: () => void;
    onDeselectAll: () => void;
    loading?: boolean;
}

export default function TableList({
    tables,
    selectedTables,
    onSelectionChange,
    onSelectAll,
    onDeselectAll,
    loading = false,
}: TableListProps) {
    const tree = useMemo(() => buildTableTree(tables), [tables]);

    const [expandedCatalogs, setExpandedCatalogs] = useState<Set<string>>(() => new Set(tree.map((n) => n.catalog)));
    const [expandedSchemas, setExpandedSchemas] = useState<Set<string>>(() => {
        const s = new Set<string>();
        tree.forEach((n) => n.schemas.forEach(({ schema }) => s.add(`${n.catalog}.${schema}`)));
        return s;
    });

    const toggleCatalog = (catalog: string) => {
        setExpandedCatalogs((prev) => {
            const next = new Set(prev);
            if (next.has(catalog)) next.delete(catalog);
            else next.add(catalog);
            return next;
        });
    };
    const toggleSchema = (catalog: string, schema: string) => {
        const key = `${catalog}.${schema}`;
        setExpandedSchemas((prev) => {
            const next = new Set(prev);
            if (next.has(key)) next.delete(key);
            else next.add(key);
            return next;
        });
    };

    if (loading) {
        return (
            <div className="flex items-center justify-center py-12">
                <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-500"></div>
                <span className="ml-3 text-gray-400">Loading tables from Databricks...</span>
            </div>
        );
    }

    if (tables.length === 0) {
        return (
            <div className="text-center py-12 text-gray-500">
                <svg className="mx-auto h-12 w-12 text-gray-400 mb-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M20 13V6a2 2 0 00-2-2H6a2 2 0 00-2 2v7m16 0v5a2 2 0 01-2 2H6a2 2 0 01-2-2v-5m16 0h-2.586a1 1 0 00-.707.293l-2.414 2.414a1 1 0 01-.707.293h-3.172a1 1 0 01-.707-.293l-2.414-2.414A1 1 0 006.586 13H4" />
                </svg>
                <p>No tables found in Databricks</p>
                <p className="text-sm mt-2">Check your connection settings or catalog name</p>
            </div>
        );
    }

    return (
        <div>
            <div className="flex gap-3 mb-4">
                <button onClick={onSelectAll} className="text-sm text-blue-400 hover:text-blue-300 transition-colors">
                    Select All ({tables.length})
                </button>
                <span className="text-gray-600">|</span>
                <button onClick={onDeselectAll} className="text-sm text-gray-400 hover:text-gray-300 transition-colors">
                    Deselect All
                </button>
                <span className="ml-auto text-sm text-gray-500">{selectedTables.size} selected</span>
            </div>

            <div className="space-y-0 max-h-[400px] overflow-y-auto pr-2 scrollbar-thin scrollbar-thumb-gray-700 scrollbar-track-gray-800">
                {tree.map(({ catalog, schemas }) => {
                    const catalogExpanded = expandedCatalogs.has(catalog);
                    return (
                        <div key={catalog} className="rounded-lg border border-gray-700/80 overflow-hidden mb-1">
                            {/* Catalog row */}
                            <button
                                type="button"
                                onClick={() => toggleCatalog(catalog)}
                                className="w-full flex items-center gap-2 py-2.5 px-3 bg-gray-800/80 hover:bg-gray-700/60 text-left transition-colors"
                            >
                                <svg
                                    className={`w-4 h-4 text-gray-400 shrink-0 transition-transform ${catalogExpanded ? 'rotate-90' : ''}`}
                                    fill="currentColor"
                                    viewBox="0 0 20 20"
                                >
                                    <path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" />
                                </svg>
                                <span className="font-medium text-gray-200">{catalog}</span>
                                <span className="text-xs text-gray-500">(catalog)</span>
                            </button>

                            {catalogExpanded &&
                                schemas.map(({ schema, tables: schemaTables }) => {
                                    const schemaKey = `${catalog}.${schema}`;
                                    const schemaExpanded = expandedSchemas.has(schemaKey);
                                    return (
                                        <div key={schemaKey} className="border-t border-gray-700/50">
                                            {/* Schema row */}
                                            <button
                                                type="button"
                                                onClick={() => toggleSchema(catalog, schema)}
                                                className="w-full flex items-center gap-2 py-2 px-3 pl-6 bg-gray-800/50 hover:bg-gray-700/40 text-left transition-colors"
                                            >
                                                <svg
                                                    className={`w-3.5 h-3.5 text-gray-500 shrink-0 transition-transform ${schemaExpanded ? 'rotate-90' : ''}`}
                                                    fill="currentColor"
                                                    viewBox="0 0 20 20"
                                                >
                                                    <path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" />
                                                </svg>
                                                <span className="text-sm text-gray-300">{schema}</span>
                                                <span className="text-xs text-gray-500">(schema)</span>
                                            </button>

                                            {schemaExpanded &&
                                                schemaTables.map((table, idx) => {
                                                    const uniqueKey = getTableKey(table, idx);
                                                    const isSelected = selectedTables.has(uniqueKey);
                                                    return (
                                                        <div
                                                            key={uniqueKey}
                                                            onClick={() => onSelectionChange(uniqueKey)}
                                                            className={`
                                                                flex items-center gap-3 py-2 px-3 pl-10 cursor-pointer transition-all duration-200 border-t border-gray-700/30
                                                                ${isSelected ? 'bg-blue-500/10 border-l-2 border-l-blue-500' : 'hover:bg-gray-700/30'}
                                                            `}
                                                        >
                                                            <div
                                                                className={`
                                                                    w-4 h-4 rounded flex items-center justify-center border-2 shrink-0 transition-colors
                                                                    ${isSelected ? 'bg-blue-500 border-blue-500' : 'border-gray-500 bg-transparent'}
                                                                `}
                                                            >
                                                                {isSelected && (
                                                                    <svg className="w-2.5 h-2.5 text-white" fill="currentColor" viewBox="0 0 20 20">
                                                                        <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                                                                    </svg>
                                                                )}
                                                            </div>
                                                            <span className="text-sm text-white truncate">{table.name}</span>
                                                            {table.type && (
                                                                <span className="text-xs text-gray-500 shrink-0">{table.type}</span>
                                                            )}
                                                        </div>
                                                    );
                                                })}
                                        </div>
                                    );
                                })}
                        </div>
                    );
                })}
            </div>
        </div>
    );
}
