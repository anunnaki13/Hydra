# 10 — Frontend Pages & State Management

## 🗺️ Routing Structure

`frontend/src/App.tsx`:

```tsx
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { Sidebar } from './components/layout/Sidebar';
import { Header } from './components/layout/Header';
import { Dashboard } from './pages/Dashboard';
import { LiveDebate } from './pages/LiveDebate';
import { Swarm } from './pages/Swarm';
import { Positions } from './pages/Positions';
import { History } from './pages/History';
import { Analytics } from './pages/Analytics';
import { Settings } from './pages/Settings';
import { SystemControl } from './pages/SystemControl';

export default function App() {
  return (
    <BrowserRouter>
      <div className="scanlines flex h-screen bg-bg-void text-text-primary">
        <Sidebar />
        <div className="flex flex-1 flex-col overflow-hidden">
          <Header />
          <main className="flex-1 overflow-y-auto p-6">
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/debate" element={<LiveDebate />} />
              <Route path="/swarm" element={<Swarm />} />
              <Route path="/positions" element={<Positions />} />
              <Route path="/history" element={<History />} />
              <Route path="/analytics" element={<Analytics />} />
              <Route path="/system" element={<SystemControl />} />
              <Route path="/settings" element={<Settings />} />
            </Routes>
          </main>
        </div>
      </div>
    </BrowserRouter>
  );
}
```

---

## 🗂️ Sidebar Navigation

`frontend/src/components/layout/Sidebar.tsx`:

```tsx
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  MessageSquare,
  Users,
  Briefcase,
  Clock,
  BarChart3,
  Power,
  Settings as SettingsIcon,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { LiveIndicator } from '@/components/ui/LiveIndicator';
import { useSystemStore } from '@/store/systemStore';

const navItems = [
  { to: '/', icon: LayoutDashboard, label: 'Dashboard', code: 'DASH' },
  { to: '/debate', icon: MessageSquare, label: 'Live Debate', code: 'DBT' },
  { to: '/swarm', icon: Users, label: 'Swarm', code: 'SWM' },
  { to: '/positions', icon: Briefcase, label: 'Positions', code: 'POS' },
  { to: '/history', icon: Clock, label: 'History', code: 'HST' },
  { to: '/analytics', icon: BarChart3, label: 'Analytics', code: 'ANL' },
  { to: '/system', icon: Power, label: 'System', code: 'SYS' },
  { to: '/settings', icon: SettingsIcon, label: 'Settings', code: 'CFG' },
];

export const Sidebar = () => {
  const { tradingEnabled, currentCycle } = useSystemStore();
  
  return (
    <aside className="flex w-60 flex-col border-r border-border-subtle bg-bg-deep">
      {/* Logo */}
      <div className="border-b border-border-subtle px-6 py-5">
        <div className="font-display text-xl font-semibold tracking-widest text-accent-cyan drop-shadow-[0_0_8px_rgba(0,229,255,0.5)]">
          HYDRA
        </div>
        <div className="mt-1 font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
          v0.1.0 · DEMO MODE
        </div>
      </div>
      
      {/* Status panel */}
      <div className="border-b border-border-subtle px-6 py-4">
        <div className="flex items-center justify-between">
          <span className="font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
            STATUS
          </span>
          <LiveIndicator label={tradingEnabled ? 'ONLINE' : 'PAUSED'} />
        </div>
        {currentCycle && (
          <div className="mt-2 font-mono text-xs text-text-secondary">
            Cycle: <span className="text-accent-cyan">{currentCycle.id.slice(0, 8)}</span>
          </div>
        )}
      </div>
      
      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto py-4">
        {navItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === '/'}
            className={({ isActive }) =>
              cn(
                'group relative flex items-center gap-3 px-6 py-2.5 transition-all',
                'border-l-2 border-transparent',
                isActive
                  ? 'border-accent-cyan bg-bg-surface text-accent-cyan'
                  : 'text-text-secondary hover:bg-bg-hover hover:text-text-primary'
              )
            }
          >
            <item.icon size={16} strokeWidth={1.5} />
            <span className="font-sans text-sm">{item.label}</span>
            <span className="ml-auto font-mono text-[10px] tracking-widest text-text-tertiary">
              {item.code}
            </span>
          </NavLink>
        ))}
      </nav>
      
      {/* Footer with system info */}
      <div className="border-t border-border-subtle px-6 py-3">
        <div className="font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
          UPTIME
        </div>
        <div className="font-mono text-xs text-text-mono">
          {/* Live uptime from store */}
          02:14:53
        </div>
      </div>
    </aside>
  );
};
```

---

## 📊 Dashboard Page

`frontend/src/pages/Dashboard.tsx`:

```tsx
import { motion } from 'framer-motion';
import { Card } from '@/components/ui/Card';
import { DataGrid } from '@/components/ui/DataGrid';
import { LiveIndicator } from '@/components/ui/LiveIndicator';
import { NeonText } from '@/components/ui/NeonText';
import { PriceChart } from '@/components/trading/PriceChart';
import { AgentStatus } from '@/components/agents/AgentStatus';
import { PositionCard } from '@/components/trading/PositionCard';
import { Sparkline } from '@/components/viz/Sparkline';
import { useTradingStore } from '@/store/tradingStore';
import { useSystemStore } from '@/store/systemStore';

export const Dashboard = () => {
  const { positions, equity, dailyPnL, marketData } = useTradingStore();
  const { agents, currentCycle } = useSystemStore();
  
  const headlineMetrics = [
    {
      label: 'TOTAL EQUITY',
      value: `$${equity?.toFixed(2) ?? '—'}`,
      change: dailyPnL?.pct,
    },
    {
      label: 'OPEN POSITIONS',
      value: positions.length,
    },
    {
      label: 'DAILY PNL',
      value: `$${dailyPnL?.usd?.toFixed(2) ?? '0.00'}`,
      change: dailyPnL?.pct,
    },
    {
      label: 'WIN RATE (20)',
      value: `${((useTradingStore.getState().winRate20 ?? 0) * 100).toFixed(1)}%`,
    },
  ];
  
  return (
    <div className="space-y-6">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-2xl font-semibold tracking-wider uppercase text-text-primary">
            Operations Dashboard
          </h1>
          <p className="mt-1 font-mono text-xs uppercase tracking-widest text-text-tertiary">
            REAL-TIME · 4H CYCLE · BYBIT DEMO
          </p>
        </div>
        <LiveIndicator />
      </div>
      
      {/* Headline metrics */}
      <Card glow="cyan">
        <DataGrid items={headlineMetrics} />
      </Card>
      
      {/* Main grid */}
      <div className="grid grid-cols-12 gap-6">
        {/* Price chart */}
        <Card className="col-span-8 p-4">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-display text-sm font-medium tracking-wider uppercase">
              BTCUSDT · 4H
            </h2>
            <NeonText size="lg">
              ${marketData?.btc?.price.toFixed(2) ?? '—'}
            </NeonText>
          </div>
          <PriceChart symbol="BTCUSDT" timeframe="240" height={400} />
        </Card>
        
        {/* Agent status panel */}
        <div className="col-span-4 space-y-4">
          <Card className="p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-display text-xs font-medium tracking-wider uppercase">
                Agent Status
              </h2>
              {currentCycle && (
                <span className="font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
                  CYCLE {currentCycle.id.slice(0, 6)}
                </span>
              )}
            </div>
            <div className="space-y-2">
              {Object.entries(agents).map(([role, status]) => (
                <AgentStatus key={role} role={role} status={status} />
              ))}
            </div>
          </Card>
        </div>
      </div>
      
      {/* Open positions row */}
      <div>
        <h2 className="mb-3 font-display text-sm font-medium tracking-wider uppercase">
          ACTIVE POSITIONS
        </h2>
        {positions.length === 0 ? (
          <Card className="p-12">
            <div className="text-center">
              <p className="font-mono text-sm text-text-tertiary">
                No open positions
              </p>
              <p className="mt-1 font-mono text-xs text-text-tertiary">
                Next cycle in {currentCycle?.nextCycleIn ?? '—'}
              </p>
            </div>
          </Card>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {positions.map((pos) => (
              <motion.div
                key={pos.id}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
              >
                <PositionCard position={pos} />
              </motion.div>
            ))}
          </div>
        )}
      </div>
      
      {/* Recent cycles strip */}
      <Card className="p-4">
        <h2 className="mb-3 font-display text-sm font-medium tracking-wider uppercase">
          Cycle Performance · Last 24h
        </h2>
        <Sparkline data={useTradingStore.getState().last24hPnL ?? []} height={60} />
      </Card>
    </div>
  );
};
```

---

## 💬 Live Debate Page

`frontend/src/pages/LiveDebate.tsx`:

```tsx
import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Card } from '@/components/ui/Card';
import { NeonText } from '@/components/ui/NeonText';
import { LiveIndicator } from '@/components/ui/LiveIndicator';
import { ConfidenceMeter } from '@/components/agents/ConfidenceMeter';
import { useDebate } from '@/hooks/useDebate';

export const LiveDebate = () => {
  const { currentDebate, isLive } = useDebate();
  const [selectedRound, setSelectedRound] = useState(0);
  
  if (!currentDebate) {
    return (
      <Card className="flex h-96 items-center justify-center">
        <div className="text-center">
          <p className="font-mono text-sm text-text-tertiary">
            No debate in progress
          </p>
          <p className="mt-1 font-mono text-xs text-text-tertiary">
            Waiting for next cycle
          </p>
        </div>
      </Card>
    );
  }
  
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-2xl font-semibold tracking-wider uppercase">
            Live Debate Arena
          </h1>
          <p className="mt-1 font-mono text-xs uppercase tracking-widest text-text-tertiary">
            {currentDebate.symbol} · ROUND {selectedRound + 1}/{currentDebate.totalRounds}
          </p>
        </div>
        {isLive && <LiveIndicator label="DEBATING" />}
      </div>
      
      {/* Round selector */}
      <div className="flex gap-2">
        {Array.from({ length: currentDebate.totalRounds }).map((_, i) => (
          <button
            key={i}
            onClick={() => setSelectedRound(i)}
            className={`px-4 py-2 font-mono text-xs uppercase tracking-widest transition-all
              ${selectedRound === i
                ? 'border border-accent-cyan bg-accent-cyan/10 text-accent-cyan'
                : 'border border-border-subtle text-text-tertiary hover:border-border-strong'
              }`}
          >
            Round {i + 1}
          </button>
        ))}
      </div>
      
      {/* Two-column debate view */}
      <div className="grid grid-cols-2 gap-6">
        {/* Bull side */}
        <Card glow="success" className="p-6">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="h-3 w-3 rounded-full bg-agent-bull shadow-[0_0_8px_var(--agent-bull)]" />
              <h2 className="font-display font-medium tracking-wider uppercase text-agent-bull">
                Bull Researcher
              </h2>
            </div>
            <span className="font-mono text-xs text-text-tertiary">
              P(correct) = {currentDebate.bull[selectedRound]?.probability.toFixed(2)}
            </span>
          </div>
          
          <h3 className="mb-2 font-sans text-sm font-medium text-text-primary">
            {currentDebate.bull[selectedRound]?.thesis}
          </h3>
          
          <div className="space-y-3">
            {currentDebate.bull[selectedRound]?.arguments.map((arg, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, x: -10 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.1 }}
                className="border-l-2 border-agent-bull/30 pl-3"
              >
                <p className="font-sans text-sm text-text-secondary">{arg.point}</p>
                <p className="mt-1 font-mono text-xs text-text-tertiary">
                  Evidence: {arg.evidence}
                </p>
                <ConfidenceMeter value={arg.strength} color="bull" />
              </motion.div>
            ))}
          </div>
        </Card>
        
        {/* Bear side */}
        <Card glow="danger" className="p-6">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <div className="h-3 w-3 rounded-full bg-agent-bear shadow-[0_0_8px_var(--agent-bear)]" />
              <h2 className="font-display font-medium tracking-wider uppercase text-agent-bear">
                Bear Researcher
              </h2>
            </div>
            <span className="font-mono text-xs text-text-tertiary">
              P(correct) = {currentDebate.bear[selectedRound]?.probability.toFixed(2)}
            </span>
          </div>
          
          <h3 className="mb-2 font-sans text-sm font-medium text-text-primary">
            {currentDebate.bear[selectedRound]?.thesis}
          </h3>
          
          <div className="space-y-3">
            {currentDebate.bear[selectedRound]?.arguments.map((arg, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, x: 10 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.1 }}
                className="border-l-2 border-agent-bear/30 pl-3"
              >
                <p className="font-sans text-sm text-text-secondary">{arg.point}</p>
                <p className="mt-1 font-mono text-xs text-text-tertiary">
                  Evidence: {arg.evidence}
                </p>
                <ConfidenceMeter value={arg.strength} color="bear" />
              </motion.div>
            ))}
          </div>
        </Card>
      </div>
      
      {/* Convergence indicator */}
      <Card className="p-4">
        <div className="flex items-center justify-between">
          <span className="font-mono text-xs uppercase tracking-widest text-text-tertiary">
            CONVERGENCE
          </span>
          <NeonText color={currentDebate.convergenceScore > 0.7 ? 'success' : 'amber'}>
            {(currentDebate.convergenceScore * 100).toFixed(0)}%
          </NeonText>
        </div>
        <div className="mt-2 h-1 overflow-hidden rounded-full bg-bg-deep">
          <motion.div
            className="h-full bg-gradient-to-r from-agent-bear via-accent-amber to-agent-bull"
            initial={{ width: 0 }}
            animate={{ width: `${currentDebate.convergenceScore * 100}%` }}
            transition={{ duration: 0.8 }}
          />
        </div>
      </Card>
      
      {/* Final decision (if available) */}
      <AnimatePresence>
        {currentDebate.finalDecision && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
          >
            <Card glow="cyan" className="p-6">
              <h2 className="mb-3 font-display text-sm font-medium tracking-wider uppercase text-accent-cyan">
                Final Decision · Trader Synthesis
              </h2>
              <div className="grid grid-cols-4 gap-6">
                <div>
                  <div className="font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
                    ACTION
                  </div>
                  <NeonText size="xl" color={currentDebate.finalDecision.action === 'LONG' ? 'success' : 'danger'}>
                    {currentDebate.finalDecision.action}
                  </NeonText>
                </div>
                <div>
                  <div className="font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
                    CONFIDENCE
                  </div>
                  <div className="font-mono text-2xl tabular-nums text-text-primary">
                    {(currentDebate.finalDecision.confidence * 100).toFixed(0)}%
                  </div>
                </div>
                <div>
                  <div className="font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
                    SIZE
                  </div>
                  <div className="font-mono text-2xl tabular-nums text-text-primary">
                    {(currentDebate.finalDecision.sizePct * 100).toFixed(1)}%
                  </div>
                </div>
                <div>
                  <div className="font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
                    LEVERAGE
                  </div>
                  <div className="font-mono text-2xl tabular-nums text-text-primary">
                    {currentDebate.finalDecision.leverage}x
                  </div>
                </div>
              </div>
            </Card>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
```

---

## 🌊 Swarm Page (Persona Visualizer)

`frontend/src/pages/Swarm.tsx`:

```tsx
import { motion } from 'framer-motion';
import { Card } from '@/components/ui/Card';
import { NeonText } from '@/components/ui/NeonText';
import { useSwarm } from '@/hooks/useSwarm';

const PERSONA_TYPES = {
  whale: { color: 'var(--accent-violet)', label: 'WHALE' },
  retail: { color: 'var(--accent-magenta)', label: 'RETAIL' },
  professional: { color: 'var(--accent-cyan)', label: 'PRO' },
  market_maker: { color: 'var(--accent-amber)', label: 'MM' },
};

export const Swarm = () => {
  const { reactions, summary, isSimulating } = useSwarm();
  
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-2xl font-semibold tracking-wider uppercase">
            Sentiment Swarm
          </h1>
          <p className="mt-1 font-mono text-xs uppercase tracking-widest text-text-tertiary">
            30 PERSONAS · MIROFISH ENGINE
          </p>
        </div>
      </div>
      
      {/* Aggregate metrics */}
      <div className="grid grid-cols-4 gap-4">
        <Card className="p-4">
          <div className="font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
            LONG BIAS
          </div>
          <NeonText size="xl" color="success">
            {summary?.longPct.toFixed(1)}%
          </NeonText>
        </Card>
        <Card className="p-4">
          <div className="font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
            SHORT BIAS
          </div>
          <NeonText size="xl" color="danger">
            {summary?.shortPct.toFixed(1)}%
          </NeonText>
        </Card>
        <Card className="p-4">
          <div className="font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
            FEAR INDEX
          </div>
          <NeonText size="xl" color="amber">
            {summary?.fearIndex.toFixed(2)}
          </NeonText>
        </Card>
        <Card className="p-4">
          <div className="font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
            GREED INDEX
          </div>
          <NeonText size="xl" color="success">
            {summary?.greedIndex.toFixed(2)}
          </NeonText>
        </Card>
      </div>
      
      {/* Swarm visualizer - 30 dots */}
      <Card className="p-8">
        <h2 className="mb-6 font-display text-sm font-medium tracking-wider uppercase">
          Persona Reactions · Real-time
        </h2>
        
        <div className="grid grid-cols-6 gap-6 md:grid-cols-10">
          {reactions.map((reaction, i) => {
            const typeInfo = PERSONA_TYPES[reaction.personaType] ?? PERSONA_TYPES.retail;
            const actionColor = 
              reaction.action === 'long' ? 'var(--success)' :
              reaction.action === 'short' ? 'var(--danger)' : 
              'var(--text-tertiary)';
            
            return (
              <motion.div
                key={reaction.personaId}
                initial={{ scale: 0, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ delay: i * 0.03 }}
                className="group relative flex flex-col items-center"
              >
                <div
                  className="relative h-12 w-12 cursor-pointer rounded-full transition-transform hover:scale-110"
                  style={{
                    background: `radial-gradient(circle, ${actionColor}40 0%, transparent 70%)`,
                    border: `2px solid ${actionColor}`,
                    boxShadow: `0 0 ${12 * reaction.conviction}px ${actionColor}`,
                  }}
                >
                  <div
                    className="absolute -bottom-1 -right-1 rounded-sm px-1 font-mono text-[8px] tracking-widest"
                    style={{
                      background: 'var(--bg-deep)',
                      color: typeInfo.color,
                      border: `1px solid ${typeInfo.color}`,
                    }}
                  >
                    {typeInfo.label}
                  </div>
                </div>
                
                <div className="mt-2 font-mono text-[9px] text-text-tertiary">
                  {reaction.personaName.split(' ')[0]}
                </div>
                
                {/* Tooltip on hover */}
                <div className="pointer-events-none absolute -top-32 left-1/2 z-10 w-64 -translate-x-1/2 opacity-0 transition-opacity group-hover:opacity-100">
                  <Card className="p-3">
                    <div className="font-mono text-[10px] uppercase tracking-widest text-text-tertiary">
                      {reaction.personaName}
                    </div>
                    <div className="mt-1 font-sans text-xs text-text-primary">
                      {reaction.reasoning}
                    </div>
                    <div className="mt-2 flex justify-between font-mono text-[10px]">
                      <span style={{ color: actionColor }}>
                        {reaction.action.toUpperCase()}
                      </span>
                      <span className="text-text-tertiary">
                        Conviction: {reaction.conviction.toFixed(2)}
                      </span>
                    </div>
                  </Card>
                </div>
              </motion.div>
            );
          })}
        </div>
      </Card>
    </div>
  );
};
```

---

## 📦 Other Pages (Brief Specs)

### Positions.tsx
- Grid of `PositionCard` showing all open positions
- Each card: symbol, side, entry, current PnL, SL/TP levels
- Click card → modal with full debate transcript that opened it

### History.tsx
- Table of closed trades, last 100
- Columns: cycle, symbol, side, entry, exit, PnL%, duration, debate winner
- Click row → expand full cycle detail
- Filter by: symbol, win/loss, date range

### Analytics.tsx
- Win rate by agent (radar chart)
- PnL distribution (histogram)
- Performance by market regime
- Cumulative PnL curve over time
- Best/worst trades summary

### Settings.tsx
- Trading parameters (read-only display from config.yaml)
- API key status (connected/disconnected, masked)
- LLM model usage stats today
- Cost tracker
- Toggle paper/live trading (with confirmation)

### SystemControl.tsx
- Big START/STOP button for trading
- Manual cycle trigger button
- System health indicators (DB, Redis, OpenRouter, Bybit)
- Recent system logs (live tail)
- Emergency close all positions

---

## 🪝 Key Hooks

`frontend/src/hooks/useWebSocket.ts`:

```tsx
import { useEffect, useRef, useState } from 'react';

export function useWebSocket<T>(url: string) {
  const [data, setData] = useState<T | null>(null);
  const [connected, setConnected] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  
  useEffect(() => {
    const ws = new WebSocket(url);
    wsRef.current = ws;
    
    ws.onopen = () => setConnected(true);
    ws.onclose = () => setConnected(false);
    ws.onmessage = (e) => {
      try {
        setData(JSON.parse(e.data));
      } catch {}
    };
    
    return () => ws.close();
  }, [url]);
  
  return { data, connected, send: (msg: any) => wsRef.current?.send(JSON.stringify(msg)) };
}
```

`frontend/src/hooks/useDebate.ts`:

```tsx
import { useWebSocket } from './useWebSocket';
import { useDebateStore } from '@/store/debateStore';

export function useDebate() {
  const { data, connected } = useWebSocket('/ws/debate');
  const { currentDebate, setDebate } = useDebateStore();
  
  // Update store when new debate data arrives
  useEffect(() => {
    if (data) setDebate(data);
  }, [data]);
  
  return { currentDebate, isLive: connected && data?.status === 'running' };
}
```

---

## 🗃️ Zustand Stores

`frontend/src/store/tradingStore.ts`:

```tsx
import { create } from 'zustand';

interface Position {
  id: string;
  symbol: string;
  side: 'long' | 'short';
  entryPrice: number;
  size: number;
  unrealizedPnL: number;
  leverage: number;
  stopLoss: number;
  takeProfit: number;
}

interface TradingState {
  positions: Position[];
  equity: number;
  dailyPnL: { usd: number; pct: number } | null;
  winRate20: number;
  marketData: Record<string, any>;
  last24hPnL: number[];
  
  setPositions: (positions: Position[]) => void;
  setEquity: (equity: number) => void;
  setDailyPnL: (pnl: { usd: number; pct: number }) => void;
}

export const useTradingStore = create<TradingState>((set) => ({
  positions: [],
  equity: 0,
  dailyPnL: null,
  winRate20: 0,
  marketData: {},
  last24hPnL: [],
  
  setPositions: (positions) => set({ positions }),
  setEquity: (equity) => set({ equity }),
  setDailyPnL: (dailyPnL) => set({ dailyPnL }),
}));
```

`frontend/src/store/debateStore.ts`:

```tsx
import { create } from 'zustand';

export const useDebateStore = create((set) => ({
  currentDebate: null,
  history: [],
  setDebate: (debate) => set({ currentDebate: debate }),
  appendToHistory: (debate) => set((s) => ({ history: [debate, ...s.history.slice(0, 49)] })),
}));
```

`frontend/src/store/systemStore.ts`:

```tsx
import { create } from 'zustand';

export const useSystemStore = create((set) => ({
  tradingEnabled: false,
  currentCycle: null,
  agents: {},
  systemHealth: { db: 'unknown', redis: 'unknown', bybit: 'unknown', openrouter: 'unknown' },
  
  setTradingEnabled: (enabled) => set({ tradingEnabled: enabled }),
  setCurrentCycle: (cycle) => set({ currentCycle: cycle }),
  updateAgent: (role, status) => set((s) => ({ agents: { ...s.agents, [role]: status } })),
}));
```
