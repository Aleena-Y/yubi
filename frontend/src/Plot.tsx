import { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

interface PlotProps {
  data: unknown[];
  layout?: Record<string, unknown>;
  height?: number;
}

const BASE_LAYOUT: Record<string, unknown> = {
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(0,0,0,0)",
  font: { color: "#c9d4e3", family: "Inter, system-ui, sans-serif", size: 12 },
  margin: { l: 55, r: 20, t: 30, b: 45 },
  xaxis: { gridcolor: "rgba(148,163,184,0.15)", zerolinecolor: "rgba(148,163,184,0.25)" },
  yaxis: { gridcolor: "rgba(148,163,184,0.15)", zerolinecolor: "rgba(148,163,184,0.25)" },
  legend: { orientation: "h", y: 1.08 },
};

export default function Plot({ data, layout = {}, height = 340 }: PlotProps) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    void Plotly.react(element, data, { ...BASE_LAYOUT, ...layout, height }, {
      displayModeBar: false,
      responsive: true,
    });
    return () => {
      Plotly.purge(element);
    };
  }, [data, layout, height]);

  return <div ref={ref} style={{ width: "100%", height }} />;
}
