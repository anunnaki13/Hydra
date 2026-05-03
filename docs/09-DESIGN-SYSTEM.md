# 09 — Design System (Cyberpunk / TRON aesthetic)

## 🎨 Filosofi Design

**"Cyberpunk yang dewasa"** — bukan norak. Inspirasi:
- TRON Legacy interface (clean, geometric, restrained neon)
- Bloomberg Terminal (dense data, professional)
- Mass Effect UI (subtle scanlines, holographic feel)
- Westworld control room

**Prinsip:**
1. **Black is canvas** — deep dark backgrounds (`#04060A`, `#0A0E16`)
2. **Neon as accent only** — gunakan glow sparingly untuk "live data" indicators
3. **Mono fonts utama** — JetBrains Mono / IBM Plex Mono untuk semua data
4. **Sharp + geometric** — corners bukan rounded, atau radius kecil (2-4px)
5. **Subtle scanlines** — overlay halus, opacity 0.03
6. **Glow pulsing** — animation halus untuk indicate liveness
7. **Information density tinggi** — banyak data tampil sekaligus

---

## 🎨 Color Tokens

`frontend/src/styles/tokens.css`:

```css
:root {
  /* === Base canvas === */
  --bg-void: #04060A;          /* Deepest black, main bg */
  --bg-deep: #0A0E16;          /* Slightly lighter, panel bg */
  --bg-surface: #0F1420;       /* Card surfaces */
  --bg-elevated: #151B2C;      /* Modal, dropdown */
  --bg-hover: #1A2138;         /* Hover state */
  
  /* === Borders === */
  --border-subtle: #1A2238;    /* Default borders */
  --border-default: #243049;   /* Standard */
  --border-strong: #2E3D5C;    /* Emphasis */
  --border-glow: #00E5FF33;    /* Cyan with alpha for glow effect */
  
  /* === Text === */
  --text-primary: #E4ECFF;     /* Main text, soft white */
  --text-secondary: #8B96B5;   /* Muted */
  --text-tertiary: #5A6680;    /* Hint, placeholder */
  --text-disabled: #3A4258;    
  --text-mono: #B8C5E0;        /* Monospace data */
  
  /* === Accents (use SPARINGLY) === */
  --accent-cyan: #00E5FF;      /* Primary action, live indicator */
  --accent-cyan-glow: #00E5FF;
  --accent-cyan-dim: #00E5FF66;
  
  --accent-magenta: #FF2B86;   /* Critical alert, short positions */
  --accent-magenta-glow: #FF2B86;
  
  --accent-amber: #FFB800;     /* Warning, pending */
  --accent-violet: #8B5CF6;    /* AI agent indicator */
  
  /* === Semantic === */
  --success: #00FF9C;          /* Long, profit */
  --success-bg: #00FF9C0F;
  --success-dim: #00FF9C44;
  
  --danger: #FF4757;           /* Loss, error */
  --danger-bg: #FF47570F;
  --danger-dim: #FF475744;
  
  --warning: #FFB800;
  --warning-bg: #FFB8000F;
  
  --info: #4A9FFF;
  --info-bg: #4A9FFF0F;
  
  /* === Agent Colors === */
  --agent-bull: #00FF9C;       /* Green */
  --agent-bear: #FF4757;       /* Red */
  --agent-risk: #FFB800;       /* Amber */
  --agent-trader: #00E5FF;     /* Cyan */
  --agent-quant: #8B5CF6;      /* Violet */
  --agent-technical: #4A9FFF;  /* Blue */
  --agent-sentiment: #FF2B86;  /* Magenta */
  --agent-macro: #00FFB3;      /* Teal */
  
  /* === Shadows & Glow === */
  --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.4);
  --shadow-md: 0 4px 12px rgba(0, 0, 0, 0.5);
  --shadow-glow-cyan: 0 0 20px rgba(0, 229, 255, 0.3);
  --shadow-glow-success: 0 0 20px rgba(0, 255, 156, 0.3);
  --shadow-glow-danger: 0 0 20px rgba(255, 71, 87, 0.3);
  
  /* === Typography === */
  --font-mono: 'JetBrains Mono', 'IBM Plex Mono', 'Courier New', monospace;
  --font-sans: 'Inter', -apple-system, sans-serif;
  --font-display: 'Orbitron', 'Rajdhani', sans-serif;  /* Untuk headings keren */
  
  /* === Sizes === */
  --radius-sm: 2px;
  --radius-md: 4px;
  --radius-lg: 6px;
  --radius-xl: 8px;
  
  /* === Spacing === */
  --space-1: 4px;
  --space-2: 8px;
  --space-3: 12px;
  --space-4: 16px;
  --space-5: 20px;
  --space-6: 24px;
  --space-8: 32px;
  --space-10: 40px;
  --space-12: 48px;
  
  /* === Transitions === */
  --transition-fast: 100ms ease;
  --transition-base: 200ms ease;
  --transition-slow: 400ms ease;
}
```

---

## 🌌 Background Effects

`frontend/src/styles/animations.css`:

```css
/* === Subtle scanlines overlay === */
.scanlines::before {
  content: "";
  position: fixed;
  inset: 0;
  pointer-events: none;
  background: repeating-linear-gradient(
    0deg,
    transparent 0,
    transparent 2px,
    rgba(0, 229, 255, 0.015) 2px,
    rgba(0, 229, 255, 0.015) 4px
  );
  z-index: 9999;
}

/* === Hexagon grid background === */
.hex-grid {
  background-image: 
    radial-gradient(circle at 1px 1px, rgba(0, 229, 255, 0.04) 1px, transparent 0);
  background-size: 24px 24px;
}

/* === Pulsing glow === */
@keyframes pulse-glow {
  0%, 100% {
    box-shadow: 0 0 0 rgba(0, 229, 255, 0.4);
  }
  50% {
    box-shadow: 0 0 20px rgba(0, 229, 255, 0.4);
  }
}

.pulse-glow {
  animation: pulse-glow 2s ease-in-out infinite;
}

/* === Live indicator dot === */
@keyframes live-pulse {
  0%, 100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.5;
    transform: scale(0.85);
  }
}

.live-dot {
  animation: live-pulse 1.5s ease-in-out infinite;
}

/* === Data scan effect === */
@keyframes data-scan {
  0% { transform: translateX(-100%); }
  100% { transform: translateX(100%); }
}

.data-scanner::after {
  content: "";
  position: absolute;
  inset: 0;
  background: linear-gradient(
    90deg,
    transparent,
    rgba(0, 229, 255, 0.1),
    transparent
  );
  animation: data-scan 3s linear infinite;
}

/* === Glitch effect (sparingly) === */
@keyframes glitch {
  0%, 100% { transform: translate(0); }
  20% { transform: translate(-1px, 1px); }
  40% { transform: translate(-1px, -1px); }
  60% { transform: translate(1px, 1px); }
  80% { transform: translate(1px, -1px); }
}

.glitch:hover {
  animation: glitch 0.3s ease-in-out;
}

/* === Border drawing animation === */
@keyframes draw-border {
  from {
    stroke-dashoffset: 1000;
  }
  to {
    stroke-dashoffset: 0;
  }
}

/* === Number count-up === */
.tabular-nums {
  font-variant-numeric: tabular-nums;
}
```

---

## 🧱 Core Components

### Card (panel utama)

```tsx
// components/ui/Card.tsx
import { cn } from "@/lib/utils";

interface CardProps {
  children: React.ReactNode;
  className?: string;
  glow?: 'cyan' | 'success' | 'danger' | 'warning' | 'none';
  bordered?: boolean;
  interactive?: boolean;
}

export const Card = ({
  children,
  className,
  glow = 'none',
  bordered = true,
  interactive = false,
}: CardProps) => {
  const glowMap = {
    none: '',
    cyan: 'shadow-[0_0_20px_rgba(0,229,255,0.15)]',
    success: 'shadow-[0_0_20px_rgba(0,255,156,0.15)]',
    danger: 'shadow-[0_0_20px_rgba(255,71,87,0.15)]',
    warning: 'shadow-[0_0_20px_rgba(255,184,0,0.15)]',
  };
  
  return (
    <div
      className={cn(
        "relative bg-[var(--bg-surface)]",
        bordered && "border border-[var(--border-subtle)]",
        "rounded-[var(--radius-md)]",
        interactive && "transition-all hover:border-[var(--border-strong)] cursor-pointer",
        glowMap[glow],
        className
      )}
    >
      {/* Optional corner accents */}
      <div className="absolute top-0 left-0 w-2 h-2 border-t border-l border-[var(--accent-cyan)]" />
      <div className="absolute top-0 right-0 w-2 h-2 border-t border-r border-[var(--accent-cyan)]" />
      <div className="absolute bottom-0 left-0 w-2 h-2 border-b border-l border-[var(--accent-cyan)]" />
      <div className="absolute bottom-0 right-0 w-2 h-2 border-b border-r border-[var(--accent-cyan)]" />
      
      {children}
    </div>
  );
};
```

### Live Indicator

```tsx
// components/ui/LiveIndicator.tsx
export const LiveIndicator = ({ label = "LIVE" }: { label?: string }) => (
  <div className="inline-flex items-center gap-2 font-mono text-xs uppercase tracking-wider">
    <span className="relative flex h-2 w-2">
      <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[var(--accent-cyan)] opacity-75" />
      <span className="relative inline-flex h-2 w-2 rounded-full bg-[var(--accent-cyan)]" />
    </span>
    <span className="text-[var(--accent-cyan)]">{label}</span>
  </div>
);
```

### Neon Text

```tsx
// components/ui/NeonText.tsx
interface NeonTextProps {
  children: React.ReactNode;
  color?: 'cyan' | 'magenta' | 'success' | 'danger' | 'amber';
  size?: 'sm' | 'md' | 'lg' | 'xl';
  className?: string;
}

export const NeonText = ({ children, color = 'cyan', size = 'md', className }: NeonTextProps) => {
  const colorMap = {
    cyan: 'text-[var(--accent-cyan)] drop-shadow-[0_0_8px_rgba(0,229,255,0.5)]',
    magenta: 'text-[var(--accent-magenta)] drop-shadow-[0_0_8px_rgba(255,43,134,0.5)]',
    success: 'text-[var(--success)] drop-shadow-[0_0_8px_rgba(0,255,156,0.5)]',
    danger: 'text-[var(--danger)] drop-shadow-[0_0_8px_rgba(255,71,87,0.5)]',
    amber: 'text-[var(--accent-amber)] drop-shadow-[0_0_8px_rgba(255,184,0,0.5)]',
  };
  
  const sizeMap = {
    sm: 'text-xs',
    md: 'text-sm',
    lg: 'text-base',
    xl: 'text-2xl',
  };
  
  return (
    <span className={cn('font-mono font-medium tracking-wider', colorMap[color], sizeMap[size], className)}>
      {children}
    </span>
  );
};
```

### Data Grid (untuk metrics)

```tsx
// components/ui/DataGrid.tsx
interface DataItem {
  label: string;
  value: string | number;
  change?: number;
  color?: 'success' | 'danger' | 'neutral';
}

export const DataGrid = ({ items }: { items: DataItem[] }) => (
  <div className="grid grid-cols-2 gap-px bg-[var(--border-subtle)] md:grid-cols-4">
    {items.map((item) => (
      <div key={item.label} className="bg-[var(--bg-surface)] p-4">
        <div className="text-[10px] font-mono uppercase tracking-widest text-[var(--text-tertiary)]">
          {item.label}
        </div>
        <div className="mt-1 font-mono text-lg font-medium tabular-nums text-[var(--text-primary)]">
          {item.value}
        </div>
        {item.change !== undefined && (
          <div className={cn(
            "mt-0.5 font-mono text-xs tabular-nums",
            item.change > 0 ? "text-[var(--success)]" : item.change < 0 ? "text-[var(--danger)]" : "text-[var(--text-tertiary)]"
          )}>
            {item.change > 0 ? '+' : ''}{item.change.toFixed(2)}%
          </div>
        )}
      </div>
    ))}
  </div>
);
```

### Hex Background

```tsx
// components/ui/HexBackground.tsx
export const HexBackground = ({ className }: { className?: string }) => (
  <svg
    className={cn("absolute inset-0 h-full w-full opacity-[0.04]", className)}
    xmlns="http://www.w3.org/2000/svg"
  >
    <defs>
      <pattern id="hex-pattern" width="60" height="52" patternUnits="userSpaceOnUse">
        <path
          d="M30 1 L58 17 L58 47 L30 63 L2 47 L2 17 Z"
          fill="none"
          stroke="var(--accent-cyan)"
          strokeWidth="0.5"
        />
      </pattern>
    </defs>
    <rect width="100%" height="100%" fill="url(#hex-pattern)" />
  </svg>
);
```

---

## 🔠 Typography Scale

```css
/* Display headings (page titles, hero) */
.text-display-1 {
  font-family: var(--font-display);
  font-size: 32px;
  font-weight: 600;
  letter-spacing: 0.02em;
  text-transform: uppercase;
}

.text-display-2 {
  font-family: var(--font-display);
  font-size: 24px;
  font-weight: 500;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

/* Section headers */
.text-h1 {
  font-family: var(--font-sans);
  font-size: 20px;
  font-weight: 600;
}

.text-h2 {
  font-family: var(--font-sans);
  font-size: 16px;
  font-weight: 500;
}

/* Labels (uppercase, monospaced) */
.text-label {
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 500;
  letter-spacing: 0.15em;
  text-transform: uppercase;
  color: var(--text-tertiary);
}

/* Data values */
.text-data-lg {
  font-family: var(--font-mono);
  font-size: 24px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}

.text-data-md {
  font-family: var(--font-mono);
  font-size: 14px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}

.text-data-sm {
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 400;
  font-variant-numeric: tabular-nums;
}

/* Body */
.text-body {
  font-family: var(--font-sans);
  font-size: 14px;
  line-height: 1.5;
}
```

---

## 🎯 Tailwind Configuration

`frontend/tailwind.config.ts`:

```typescript
import type { Config } from 'tailwindcss';

export default {
  content: ['./src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        mono: ['JetBrains Mono', 'monospace'],
        sans: ['Inter', 'sans-serif'],
        display: ['Orbitron', 'Rajdhani', 'sans-serif'],
      },
      colors: {
        // Use CSS variables for runtime theming
        bg: {
          void: 'var(--bg-void)',
          deep: 'var(--bg-deep)',
          surface: 'var(--bg-surface)',
          elevated: 'var(--bg-elevated)',
          hover: 'var(--bg-hover)',
        },
        border: {
          subtle: 'var(--border-subtle)',
          DEFAULT: 'var(--border-default)',
          strong: 'var(--border-strong)',
        },
        text: {
          primary: 'var(--text-primary)',
          secondary: 'var(--text-secondary)',
          tertiary: 'var(--text-tertiary)',
        },
        accent: {
          cyan: 'var(--accent-cyan)',
          magenta: 'var(--accent-magenta)',
          amber: 'var(--accent-amber)',
          violet: 'var(--accent-violet)',
        },
        success: {
          DEFAULT: 'var(--success)',
          bg: 'var(--success-bg)',
        },
        danger: {
          DEFAULT: 'var(--danger)',
          bg: 'var(--danger-bg)',
        },
        agent: {
          bull: 'var(--agent-bull)',
          bear: 'var(--agent-bear)',
          risk: 'var(--agent-risk)',
          trader: 'var(--agent-trader)',
          quant: 'var(--agent-quant)',
          technical: 'var(--agent-technical)',
          sentiment: 'var(--agent-sentiment)',
          macro: 'var(--agent-macro)',
        },
      },
      animation: {
        'live-pulse': 'live-pulse 1.5s ease-in-out infinite',
        'pulse-glow': 'pulse-glow 2s ease-in-out infinite',
        'data-scan': 'data-scan 3s linear infinite',
      },
    },
  },
} satisfies Config;
```

---

## 🎨 Visual Examples

### Live Stat Card
```
┌─────────────────────────────────────┐
│ ┃ BTCUSDT · 4H                  ●LIVE
│                                     │
│   $67,452.20                        │
│   +2.34%  ▲                         │
│                                     │
│ ┃ Spread 0.02%   Vol 1.2B USD       │
└─────────────────────────────────────┘
   ╲                                ╱
    Corner accent borders (cyan)
```

### Agent Status
```
┌─────────────────────────────────────┐
│ AGENT // BULL_RESEARCHER     [STATUS]│
│ ◆ ACTIVE · Round 2/3        ━━━━━━ 67%
│                                     │
│ Last call: 14ms ago                 │
│ Confidence: ████████░░ 0.78         │
│ Model: deepseek-r1                  │
└─────────────────────────────────────┘
```
