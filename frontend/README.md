# Crypto Arbitrage Dashboard - Frontend

Modern React TypeScript dashboard for visualizing and analyzing cryptocurrency arbitrage opportunities.

## 🎨 Features

- **10 Interactive Pages** with real-time data visualization
- **Responsive Design** optimized for desktop and tablet
- **Dark Theme** with Tailwind CSS styling
- **Efficient Data Fetching** using TanStack Query
- **Client-Side Routing** with React Router
- **Interactive Charts** powered by Recharts
- **Real-Time Updates** from FastAPI backend

---

## 🚀 Quick Start

### Prerequisites

- Node.js 18+ and npm
- Backend server running at `http://localhost:8000` (see main README)

### Installation

```bash
# Navigate to frontend directory
cd frontend

# Install dependencies
npm install

# Start development server
npm run dev
```

The dashboard will be available at `http://localhost:5173`

### Production Build

```bash
# Build for production
npm run build

# Preview production build
npm run preview
```

---

## 📱 Pages Overview

### 1. Home (`/`)
Landing page featuring:
- Key system metrics (total opportunities, profit, ML accuracy)
- Real-time opportunity count
- Quick navigation to other pages

### 2. Dashboard (`/dashboard`)
Comprehensive overview with:
- Summary statistics cards
- Recent opportunities feed
- System health indicators
- Performance metrics

### 3. Opportunities (`/opportunities`)
Detailed opportunity feed with:
- Filterable table of arbitrage opportunities
- Profit percentage sorting
- Confidence score display
- Cycle path visualization

### 4. Analytics (`/analytics`)
Statistical analysis featuring:
- Profit distribution histograms
- Exchange breakdown pie charts
- Temporal patterns
- Cumulative profit curves

### 5. Network Graph (`/graph`)
Interactive visualization showing:
- Force-directed currency graph
- Arbitrage cycle highlighting
- Exchange route overlays
- Node degree centrality

### 6. ML Performance (`/ml`)
Machine learning metrics including:
- Accuracy, precision, recall, F1 score
- Confusion matrix heatmap
- Feature importance rankings
- Prediction confidence distribution

### 7. Flash Loans (`/flash-loans`)
Profitability analysis with:
- Adjustable parameters (borrow amount, gas price, ETH price)
- Net profit calculations
- Gas cost breakdown
- Profitable opportunity filtering

### 8. AMM Slippage (`/amm`)
Interactive slippage calculator featuring:
- Pool configuration (reserves, fee)
- Slippage curve visualization
- Optimal trade size finder
- Multi-pool comparison

### 9. MEV Risk (`/mev`)
Competition analysis tools:
- MEV risk scoring (0-100)
- Priority gas auction simulator
- Bot competition modeling
- Expected value calculations
- Flashbots bundle success rates

### 10. Multi-Path (`/multi-path`)
Capital allocation optimizer with:
- Multi-pool capital splitting
- Slippage comparison (single vs multi-path)
- ROI and profit improvement metrics
- Capital sweep analysis charts

---

## 🛠️ Technology Stack

### Core
- **React 19** - UI framework
- **TypeScript** - Type safety and better DX
- **Vite** - Fast build tool and dev server

### Routing & State
- **React Router 7** - Client-side routing
- **TanStack Query 5** - Server state management with caching

### UI & Styling
- **Tailwind CSS 4** - Utility-first styling
- **Lucide React** - Icon library
- **Recharts 3** - Data visualization

### Build Tools
- **TypeScript ESLint** - Code quality
- **Vite Plugin React** - Fast refresh

---

## 📁 Project Structure

```
frontend/
├── src/
│   ├── pages/              # Page components
│   │   ├── Home.tsx        # Landing page
│   │   ├── Dashboard.tsx   # Overview dashboard
│   │   ├── Opportunities.tsx
│   │   ├── Analytics.tsx
│   │   ├── NetworkGraph.tsx
│   │   ├── MLPerformance.tsx
│   │   ├── FlashLoans.tsx
│   │   ├── AMMSlippage.tsx
│   │   ├── MEVRisk.tsx
│   │   └── MultiPath.tsx
│   │
│   ├── components/         # Reusable components
│   │   ├── Layout.tsx      # Main layout with navigation
│   │   ├── Navbar.tsx      # Navigation bar
│   │   ├── Card.tsx        # Card component
│   │   ├── Button.tsx      # Button component
│   │   └── InsightTooltip.tsx  # Info tooltips
│   │
│   ├── api/                # API client functions
│   │   └── client.ts       # Fetch utilities
│   │
│   ├── App.tsx             # Main app with routing
│   ├── main.tsx            # Entry point
│   └── index.css           # Global styles
│
├── public/                 # Static assets
├── index.html              # HTML template
├── package.json            # Dependencies
├── tsconfig.json           # TypeScript config
├── vite.config.ts          # Vite config
└── tailwind.config.js      # Tailwind config
```

---

## 🔌 API Integration

The frontend communicates with the FastAPI backend at `http://localhost:8000`.

### API Client

Located in `src/api/client.ts`:

```typescript
export const API_BASE = 'http://localhost:8000'

export async function fetchOpportunities(params) {
  const res = await fetch(`${API_BASE}/api/opportunities?${new URLSearchParams(params)}`)
  return res.json()
}
```

### TanStack Query Integration

Used for efficient data fetching with caching:

```typescript
const { data, isLoading } = useQuery({
  queryKey: ['opportunities', filters],
  queryFn: () => fetchOpportunities(filters),
  staleTime: 30_000,
  retry: 1,
})
```

---

## 🎨 Styling Guidelines

### Tailwind Classes

The project uses Tailwind CSS 4 with a custom color palette:

- **Background:** `bg-zinc-950` (dark), `bg-white` (light)
- **Cards:** `bg-zinc-900` with `border-zinc-800`
- **Text:** `text-zinc-100` (primary), `text-zinc-400` (secondary)
- **Accent:** `text-emerald-400`, `text-blue-400`, `text-purple-400`

### Component Pattern

```tsx
export default function MyComponent() {
  return (
    <div className="p-6 bg-zinc-900 rounded-lg border border-zinc-800">
      <h2 className="text-xl font-semibold text-zinc-100 mb-4">
        Title
      </h2>
      <p className="text-zinc-400">
        Description
      </p>
    </div>
  )
}
```

---

## 📊 Chart Components

### Recharts Usage

All charts use Recharts with consistent theming:

```tsx
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'

<ResponsiveContainer width="100%" height={300}>
  <LineChart data={data}>
    <XAxis dataKey="x" stroke="#71717a" />
    <YAxis stroke="#71717a" />
    <Tooltip
      contentStyle={{
        backgroundColor: '#18181b',
        border: '1px solid #27272a',
        borderRadius: '0.5rem',
      }}
    />
    <Line type="monotone" dataKey="y" stroke="#34d399" strokeWidth={2} />
  </LineChart>
</ResponsiveContainer>
```

---

## 🧪 Development

### Run Development Server

```bash
npm run dev
```

Starts Vite dev server with hot module replacement at `http://localhost:5173`

### Lint Code

```bash
npm run lint
```

Runs ESLint on TypeScript and TSX files.

### Type Check

```bash
tsc --noEmit
```

Type checks without emitting files.

---

## 🚀 Deployment

### Build for Production

```bash
npm run build
```

Generates optimized production build in `dist/` directory.

### Environment Variables

Create `.env` for custom API base URL:

```env
VITE_API_BASE=http://localhost:8000
```

Access in code:

```typescript
const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'
```

### Deployment Platforms

The built static files can be deployed to:
- **Vercel** - `vercel deploy`
- **Netlify** - Drag and drop `dist/` folder
- **GitHub Pages** - Use `gh-pages` branch
- **AWS S3** - Upload to S3 bucket with static hosting

---

## 🎯 Performance Optimizations

1. **Code Splitting** - Vite automatically splits routes
2. **TanStack Query Caching** - Reduces redundant API calls
3. **Lazy Loading** - Components load on demand
4. **Memoization** - React.memo for expensive renders
5. **Optimized Images** - Use WebP format where supported

---

## 🐛 Troubleshooting

### Backend Connection Issues

If API calls fail:
1. Ensure backend is running at `http://localhost:8000`
2. Check CORS configuration in `server.py`
3. Verify API endpoints in browser: `http://localhost:8000/docs`

### Build Errors

Common issues:
- **TypeScript errors:** Run `tsc --noEmit` to identify
- **Missing dependencies:** Run `npm install`
- **Port conflicts:** Change port in `vite.config.ts`

### Styling Not Applied

If Tailwind styles don't work:
- Restart dev server
- Clear `.vite` cache
- Check `tailwind.config.js` content paths

---

## 📝 Contributing

When adding new pages:

1. Create page component in `src/pages/`
2. Add route in `src/App.tsx`
3. Add navigation link in `src/components/Layout.tsx`
4. Follow existing styling patterns
5. Use TanStack Query for data fetching

---

## 📚 Resources

- [React Documentation](https://react.dev)
- [TypeScript Handbook](https://www.typescriptlang.org/docs/)
- [Vite Guide](https://vitejs.dev/guide/)
- [TanStack Query](https://tanstack.com/query/latest)
- [Tailwind CSS](https://tailwindcss.com/docs)
- [Recharts](https://recharts.org/)

---

## 📄 License

MIT License - Part of the Crypto Arbitrage Engine project.

---

**Built with ❤️ using React + TypeScript + Vite**
