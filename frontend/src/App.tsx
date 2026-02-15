import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import Layout from "./components/Layout";
import Home from "./pages/Home";
import Dashboard from "./pages/Dashboard";
import Opportunities from "./pages/Opportunities";
import Analytics from "./pages/Analytics";
import NetworkGraph from "./pages/NetworkGraph";
import MLPerformance from "./pages/MLPerformance";
import FlashLoans from "./pages/FlashLoans";
import AMMSlippage from "./pages/AMMSlippage";
import MEVRisk from "./pages/MEVRisk";
import MultiPath from "./pages/MultiPath";

const qc = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, retry: 1 } },
});

export default function App() {
  return (
    <QueryClientProvider client={qc}>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route path="/" element={<Home />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/opportunities" element={<Opportunities />} />
            <Route path="/analytics" element={<Analytics />} />
            <Route path="/graph" element={<NetworkGraph />} />
            <Route path="/ml" element={<MLPerformance />} />
            <Route path="/flash-loans" element={<FlashLoans />} />
            <Route path="/amm" element={<AMMSlippage />} />
            <Route path="/mev" element={<MEVRisk />} />
            <Route path="/multi-path" element={<MultiPath />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
