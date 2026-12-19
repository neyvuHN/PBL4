'use client';

import React, { useMemo, useState } from 'react';
import { Terminal, Trash2 } from 'lucide-react';
import { EventCategory, UnifiedEventLogEntry } from '@/types/network';

interface EventConsoleProps {
  logs: UnifiedEventLogEntry[];
  onClear: () => void;
}

const CATEGORIES: ('ALL' | EventCategory)[] = ['ALL', 'CONTROL', 'PORT', 'WARNING', 'ERROR'];

function categoryBadgeClass(category: EventCategory): string {
  switch (category) {
    case 'CONTROL':
      return 'bg-blue-500/15 text-blue-400 border-blue-500/40';
    case 'PORT':
      return 'bg-purple-500/15 text-purple-400 border-purple-500/40';
    case 'WARNING':
      return 'bg-amber-500/15 text-amber-400 border-amber-500/40';
    case 'ERROR':
      return 'bg-red-500/15 text-red-400 border-red-500/40';
  }
}

export function EventConsole({ logs, onClear }: EventConsoleProps) {
  const [categoryFilter, setCategoryFilter] = useState<'ALL' | EventCategory>('ALL');
  const [textFilter, setTextFilter] = useState<string>('');

  const filtered = useMemo(() => {
    const q = textFilter.trim().toLowerCase();
    return logs.filter((entry) => {
      if (categoryFilter !== 'ALL' && entry.category !== categoryFilter) {
        return false;
      }
      if (!q) {
        return true;
      }
      return (
        entry.title.toLowerCase().includes(q) ||
        (entry.details?.toLowerCase().includes(q) ?? false) ||
        entry.source.toLowerCase().includes(q)
      );
    });
  }, [logs, categoryFilter, textFilter]);

  return (
    <section className="noc-panel rounded-2xl p-4 flex flex-col gap-3">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-noc-border pb-3">
        <div className="flex items-center gap-2">
          <Terminal className="w-4 h-4 text-noc-accent" />
          <h3 className="text-sm font-bold text-noc-text">
            Unified Event Console ({filtered.length}/{logs.length})
          </h3>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1">
            {CATEGORIES.map((cat) => (
              <button
                key={cat}
                type="button"
                onClick={() => setCategoryFilter(cat)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold border transition-colors ${
                  categoryFilter === cat
                    ? 'border-noc-accent bg-blue-500/15 text-noc-accent'
                    : 'noc-card border-noc-border text-noc-muted hover:text-noc-text'
                }`}
              >
                {cat}
              </button>
            ))}
          </div>

          <input
            type="text"
            placeholder="Filter logs..."
            value={textFilter}
            onChange={(e) => setTextFilter(e.target.value)}
            className="rounded-lg px-2.5 py-1 text-xs bg-noc-input text-noc-text border border-noc-borderStrong w-36"
          />

          <button
            type="button"
            onClick={onClear}
            className="px-2.5 py-1 rounded-lg text-xs font-medium noc-card border border-noc-border text-noc-muted hover:text-red-400 flex items-center gap-1"
            title="Clear event console"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>Clear</span>
          </button>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="noc-card rounded-xl p-4 text-xs text-noc-muted text-center">
          No events matching current filter.
        </div>
      ) : (
        <div className="flex flex-col gap-1.5 max-h-[240px] overflow-y-auto pr-1">
          {filtered.map((entry) => (
            <div
              key={entry.id}
              className="noc-card rounded-lg px-3 py-2 text-xs flex items-start gap-2.5"
            >
              <span className="font-mono text-[11px] text-noc-muted shrink-0 mt-0.5">
                {entry.timestamp}
              </span>
              <span
                className={`px-1.5 py-0.5 text-[10px] font-bold rounded border shrink-0 ${categoryBadgeClass(
                  entry.category
                )}`}
              >
                {entry.category}
              </span>
              <div className="min-w-0 flex-1">
                <span className="font-semibold text-noc-text">{entry.title}</span>
                {entry.details && (
                  <p className="text-[11px] text-noc-muted mt-0.5 break-words">{entry.details}</p>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
