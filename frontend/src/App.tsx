import { useState } from "react";
import CurveDashboard from "./screens/CurveDashboard";
import BondPricer from "./screens/BondPricer";
import BatchLab from "./screens/BatchLab";
import DemandLab from "./screens/DemandLab";

const SCREENS = [
  { id: "curve", label: "Curve Dashboard", element: CurveDashboard },
  { id: "pricer", label: "Bond Pricer", element: BondPricer },
  { id: "batch", label: "Batch Lab", element: BatchLab },
  { id: "demand", label: "Demand Elasticity", element: DemandLab },
] as const;

export default function App() {
  const [active, setActive] = useState<(typeof SCREENS)[number]["id"]>("curve");
  const Screen = SCREENS.find((s) => s.id === active)!.element;

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">Y</span>
          <div>
            <strong>Yubi Bond Engine</strong>
            <small>High-precision pricing</small>
          </div>
        </div>
        <nav>
          {SCREENS.map((screen) => (
            <button
              key={screen.id}
              className={screen.id === active ? "nav-item active" : "nav-item"}
              onClick={() => setActive(screen.id)}
            >
              {screen.label}
            </button>
          ))}
        </nav>
        <footer>
          <small>Rust core + FastAPI</small>
          <small>NSS · 30/360 · ACT/ACT</small>
        </footer>
      </aside>
      <main className="main">
        <Screen />
      </main>
    </div>
  );
}
