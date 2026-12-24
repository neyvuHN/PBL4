'use client';

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  Cable,
  FlaskConical,
  Play,
  Square,
  WifiOff,
} from 'lucide-react';
import { networkService } from '@/services/networkService';
import {
  EventCategory,
  EventSource,
  OperationalConnectionState,
  ScenarioCatalogResponse,
  TopologyData,
} from '@/types/network';

export const SCENARIO_POLL_INTERVAL_MS = 2000;

interface ScenarioFaultLabPanelProps {
  connectionState: OperationalConnectionState;
  topology?: TopologyData | null;
  onRefreshTelemetry?: () => Promise<void>;
  onAppendLog?: (
    category: EventCategory,
    source: EventSource,
    title: string,
    details: string
  ) => void;
  /** Optional injected catalog primarily for deterministic unit testing */
  initialCatalog?: ScenarioCatalogResponse | null;
}

export function ScenarioFaultLabPanel({
  connectionState,
  topology = null,
  onRefreshTelemetry,
  onAppendLog,
  initialCatalog = null,
}: ScenarioFaultLabPanelProps) {
  const isDisconnected =
    connectionState === 'BACKEND_CONFIG_ERROR' ||
    connectionState === 'BACKEND_OFFLINE';

  const [catalog, setCatalog] = useState<ScenarioCatalogResponse | null>(initialCatalog);
  const [selectedScenarioFile, setSelectedScenarioFile] = useState<string>(
    initialCatalog?.scenarios[0]?.scenario_file ?? ''
  );
  const [seedInput, setSeedInput] = useState<string>('');
  const [selectedLinkId, setSelectedLinkId] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [labError, setLabError] = useState<string | null>(null);

  const loadCatalog = useCallback(async () => {
    if (isDisconnected) {
      return;
    }
    try {
      const next = await networkService.getScenarios();
      setCatalog(next);
      setLabError(null);
      setSelectedScenarioFile((prev) => {
        if (prev && next.scenarios.some((s) => s.scenario_file === prev)) {
          return prev;
        }
        return next.scenarios[0]?.scenario_file ?? '';
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to load scenario catalog';
      console.error('[ScenarioFaultLabPanel] Failed loading scenarios:', err);
      setLabError(msg);
    }
  }, [isDisconnected]);

  useEffect(() => {
    if (initialCatalog !== null) {
      setCatalog(initialCatalog);
    }
  }, [initialCatalog]);

  useEffect(() => {
    if (isDisconnected) {
      return;
    }
    let cancelled = false;

    const runFetch = async () => {
      if (cancelled) return;
      try {
        const next = await networkService.getScenarios();
        if (cancelled) return;
        setCatalog(next);
        setLabError(null);
        setSelectedScenarioFile((prev) => {
          if (prev && next.scenarios.some((s) => s.scenario_file === prev)) {
            return prev;
          }
          return next.scenarios[0]?.scenario_file ?? '';
        });
      } catch (err) {
        if (cancelled) return;
        const msg = err instanceof Error ? err.message : 'Unable to load scenario catalog';
        console.error('[ScenarioFaultLabPanel] Scenario catalog fetch error:', err);
        setLabError(msg);
      }
    };

    void runFetch();
    const timer = setInterval(() => {
      void runFetch();
    }, SCENARIO_POLL_INTERVAL_MS);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [isDisconnected]);

  const discoveredLinks = useMemo(() => {
    const allLinks = topology?.links ?? [];
    const switchOrDownLinks = allLinks.filter(
      (lk) => lk.discovery_status === 'DISCOVERED' || lk.discovery_status === 'DOWN'
    );
    return switchOrDownLinks.length > 0 ? switchOrDownLinks : allLinks;
  }, [topology?.links]);

  useEffect(() => {
    if (discoveredLinks.length === 0) {
      setSelectedLinkId('');
      return;
    }
    if (!discoveredLinks.some((lk) => lk.id === selectedLinkId)) {
      setSelectedLinkId(discoveredLinks[0].id);
    }
  }, [discoveredLinks, selectedLinkId]);

  const selectedScenario = useMemo(
    () =>
      catalog?.scenarios.find((s) => s.scenario_file === selectedScenarioFile) ?? null,
    [catalog?.scenarios, selectedScenarioFile]
  );

  const selectedLink = useMemo(
    () => discoveredLinks.find((lk) => lk.id === selectedLinkId) ?? null,
    [discoveredLinks, selectedLinkId]
  );

  const runtime = catalog?.runtime_status ?? null;
  const runnerConnected = Boolean(catalog?.runner_connected);
  const isScenarioRunning = Boolean(runtime?.running);
  const totalSec = runtime?.total_duration_sec ?? selectedScenario?.total_duration_sec ?? 0;
  const elapsedSec = runtime?.elapsed_sec ?? 0;
  const progressPct =
    totalSec > 0 ? Math.min(100, Math.max(0, Math.round((elapsedSec / totalSec) * 100))) : 0;

  const handleRunScenario = async () => {
    setLabError(null);
    if (!selectedScenarioFile) {
      setLabError('Select a YAML scenario file before starting.');
      return;
    }

    let parsedSeed: number | undefined;
    if (seedInput.trim() !== '') {
      const val = Number(seedInput.trim());
      if (!Number.isInteger(val)) {
        setLabError('Random seed must be a valid integer (leave empty to use YAML seed).');
        return;
      }
      parsedSeed = val;
    }

    setIsSubmitting(true);
    try {
      const res = await networkService.runScenario(selectedScenarioFile, parsedSeed);
      onAppendLog?.(
        'CONTROL',
        'USER_ACTION',
        `Start Scenario → ${res.status.scenario_name ?? selectedScenarioFile}`,
        `Seed: ${res.status.seed ?? 'YAML default'} · Duration: ${res.status.total_duration_sec}s`
      );
      await loadCatalog();
      await onRefreshTelemetry?.();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to start scenario';
      console.error('[ScenarioFaultLabPanel] Start scenario failed:', err);
      setLabError(msg);
      onAppendLog?.('ERROR', 'USER_ACTION', 'Start Scenario Failed', msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleStopScenario = async () => {
    setLabError(null);
    setIsSubmitting(true);
    try {
      const res = await networkService.stopScenario();
      onAppendLog?.(
        'CONTROL',
        'USER_ACTION',
        'Stop & Clean Scenario',
        `State: ${res.status.state} · Stopped at ${res.status.elapsed_sec}s`
      );
      await loadCatalog();
      await onRefreshTelemetry?.();
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to stop scenario';
      console.error('[ScenarioFaultLabPanel] Stop scenario failed:', err);
      setLabError(msg);
      onAppendLog?.('ERROR', 'USER_ACTION', 'Stop Scenario Failed', msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleLinkStatusAction = async (action: 'down' | 'up') => {
    setLabError(null);
    if (!selectedLink) {
      setLabError('Select a physical link from topology before toggling status.');
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await networkService.setLinkStatus(
        selectedLink.source,
        selectedLink.target,
        action
      );
      onAppendLog?.(
        action === 'down' ? 'WARNING' : 'CONTROL',
        'USER_ACTION',
        `Link ${res.node1} ↔ ${res.node2} → ${action.toUpperCase()}`,
        `Applied via Mininet net.configLinkStatus`
      );
      await onRefreshTelemetry?.();
    } catch (err) {
      const msg = err instanceof Error ? err.message : `Failed to set link ${action}`;
      console.error('[ScenarioFaultLabPanel] Link status update failed:', err);
      setLabError(msg);
      onAppendLog?.('ERROR', 'USER_ACTION', `Link ${action.toUpperCase()} Failed`, msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  const runnerUnavailable = isDisconnected || !runnerConnected || isSubmitting;

  return (
    <section
      aria-label="Scenario and Fault Lab"
      className="noc-panel rounded-2xl p-5 flex flex-col gap-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-bold text-noc-text flex items-center gap-2">
            <FlaskConical className="w-4 h-4 text-noc-accent" />
            Scenario & Fault Lab (Live Mininet Control)
          </h3>
          <p className="text-[11px] text-noc-muted mt-0.5">
            Run YAML scenarios or inject link UP/DOWN faults directly against the running Mininet topology (`make topo`).
          </p>
        </div>

        <div className="flex items-center gap-2">
          {catalog && (
            <span
              className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
                runnerConnected
                  ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                  : 'bg-amber-500/15 border-amber-500/40 text-amber-300'
              }`}
            >
              {runnerConnected ? 'Mininet Runner Connected' : 'Mininet Runner Offline'}
            </span>
          )}
          {runtime && (
            <span className="px-2.5 py-1 rounded-full text-[11px] font-mono border border-noc-border bg-noc-elevated text-noc-secondary">
              {runtime.state}
            </span>
          )}
        </div>
      </div>

      {catalog && !runnerConnected && (
        <div
          role="status"
          className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-300 flex items-start gap-2"
        >
          <WifiOff className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
          <span>
            Mininet Runner unreachable ({catalog.runner_error || 'not started'}). Start{' '}
            <code className="font-mono">make topo</code> to enable 1-click scenario execution and link fault injection.
          </span>
        </div>
      )}

      {labError && (
        <div
          role="alert"
          className="rounded-xl border border-red-500/45 bg-red-500/10 p-3 text-xs text-red-300 flex items-start gap-2"
        >
          <AlertCircle className="w-4 h-4 text-red-400 shrink-0 mt-0.5" />
          <span>{labError}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Scenario Runner */}
        <div className="noc-card rounded-xl p-4 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-noc-text">
              YAML Scenario Runner ({catalog?.scenarios.length ?? 0})
            </span>
            {selectedScenario && (
              <span className="text-[11px] font-mono text-noc-muted">
                {selectedScenario.total_duration_sec}s · {selectedScenario.events_count} events
              </span>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <select
              aria-label="Select Scenario"
              disabled={isDisconnected || (catalog?.scenarios.length ?? 0) === 0 || isSubmitting}
              value={selectedScenarioFile}
              onChange={(e) => setSelectedScenarioFile(e.target.value)}
              className="sm:col-span-2 noc-input rounded-xl px-3 py-2 text-xs font-mono"
            >
              {(catalog?.scenarios ?? []).length === 0 ? (
                <option value="">No YAML scenarios discovered</option>
              ) : (
                catalog?.scenarios.map((sc) => (
                  <option key={sc.scenario_file} value={sc.scenario_file}>
                    {sc.scenario_name} ({sc.total_duration_sec}s)
                  </option>
                ))
              )}
            </select>

            <input
              type="number"
              aria-label="Scenario Seed Override"
              placeholder={
                selectedScenario?.seed !== null && selectedScenario?.seed !== undefined
                  ? `Seed (${selectedScenario.seed})`
                  : 'Seed (YAML)'
              }
              disabled={isDisconnected || isSubmitting}
              value={seedInput}
              onChange={(e) => setSeedInput(e.target.value)}
              className="noc-input rounded-xl px-3 py-2 text-xs font-mono"
            />
          </div>

          {selectedScenario && (
            <p className="text-[11px] text-noc-secondary leading-relaxed">
              {selectedScenario.description || selectedScenario.scenario_file}
            </p>
          )}

          {/* Ground-truth Backend Progress Bar */}
          {runtime && (
            <div className="flex flex-col gap-1.5">
              <div className="flex items-center justify-between text-[11px] font-mono text-noc-secondary">
                <span className="truncate">
                  {runtime.scenario_name ?? runtime.scenario_file ?? 'Idle'}
                </span>
                <span>
                  {elapsedSec}s / {totalSec}s ({progressPct}%)
                </span>
              </div>
              <div className="w-full h-2 rounded-full bg-noc-elevated overflow-hidden border border-noc-border">
                <div
                  className={`h-full transition-all duration-300 ${
                    runtime.state === 'FAILED'
                      ? 'bg-red-500'
                      : runtime.state === 'COMPLETED'
                        ? 'bg-emerald-500'
                        : 'bg-blue-500'
                  }`}
                  style={{ width: `${progressPct}%` }}
                />
              </div>
              {runtime.last_error && (
                <p className="text-[11px] text-red-400 font-mono">{runtime.last_error}</p>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2.5 pt-1">
            <button
              type="button"
              disabled={runnerUnavailable || !selectedScenarioFile}
              onClick={() => void handleRunScenario()}
              className="px-3.5 py-2 rounded-xl text-xs font-bold bg-blue-600 hover:bg-blue-500 text-white disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5 transition-colors"
            >
              <Play className="w-3.5 h-3.5" />
              {isScenarioRunning ? 'Restart Scenario' : 'Run Scenario'}
            </button>

            <button
              type="button"
              disabled={runnerUnavailable || !isScenarioRunning}
              onClick={() => void handleStopScenario()}
              className="px-3.5 py-2 rounded-xl text-xs font-bold noc-card border border-noc-borderStrong hover:bg-noc-elevated text-noc-text disabled:opacity-40 disabled:cursor-not-allowed flex items-center gap-1.5 transition-colors"
            >
              <Square className="w-3.5 h-3.5" />
              Stop &amp; Clean
            </button>
          </div>
        </div>

        {/* Dynamic Fault Injector (Link UP / DOWN) */}
        <div className="noc-card rounded-xl p-4 flex flex-col gap-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-noc-text flex items-center gap-1.5">
              <Cable className="w-3.5 h-3.5 text-amber-400" />
              Physical Link Fault Injector ({discoveredLinks.length})
            </span>
            {selectedLink && (
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-mono border ${
                  selectedLink.discovery_status === 'DOWN'
                    ? 'bg-red-500/20 border-red-500/40 text-red-300'
                    : 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                }`}
              >
                {selectedLink.discovery_status}
              </span>
            )}
          </div>

          <select
            aria-label="Select Physical Link"
            disabled={isDisconnected || discoveredLinks.length === 0 || isSubmitting}
            value={selectedLinkId}
            onChange={(e) => setSelectedLinkId(e.target.value)}
            className="noc-input rounded-xl px-3 py-2 text-xs font-mono"
          >
            {discoveredLinks.length === 0 ? (
              <option value="">No topology links available</option>
            ) : (
              discoveredLinks.map((lnk) => (
                <option key={lnk.id} value={lnk.id}>
                  {lnk.source} ↔ {lnk.target} ({lnk.capacity} · {lnk.discovery_status})
                </option>
              ))
            )}
          </select>

          <p className="text-[11px] text-noc-secondary leading-relaxed">
            Dynamically toggles any link between UP and DOWN via Mininet{' '}
            <code className="font-mono">net.configLinkStatus</code> to verify SDN failover and path restoration without restarting switches.
          </p>

          <div className="flex flex-wrap items-center gap-2.5 pt-1 mt-auto">
            <button
              type="button"
              disabled={runnerUnavailable || !selectedLink}
              onClick={() => void handleLinkStatusAction('down')}
              className="px-3.5 py-2 rounded-xl text-xs font-bold bg-red-600/90 hover:bg-red-500 text-white disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              Set DOWN
            </button>
            <button
              type="button"
              disabled={runnerUnavailable || !selectedLink}
              onClick={() => void handleLinkStatusAction('up')}
              className="px-3.5 py-2 rounded-xl text-xs font-bold bg-emerald-600/90 hover:bg-emerald-500 text-white disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              Set UP
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
