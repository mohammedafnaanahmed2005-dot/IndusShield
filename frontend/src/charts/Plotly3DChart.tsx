import React, { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";
import { useTheme } from "../context/ThemeContext";

interface Plotly3DProps {
  title: string;
  xLabel: string;
  yLabel: string;
  zLabel: string;
  points: Array<{
    x: number;
    y: number;
    z: number;
    color: string;
    label: string;
    group: string;
  }>;
  height?: number;
}

export const Plotly3DChart: React.FC<Plotly3DProps> = ({
  title,
  xLabel,
  yLabel,
  zLabel,
  points,
  height = 380,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const { dark } = useTheme();

  useEffect(() => {
    if (!containerRef.current || !points.length) return;
    const textColor = dark ? "#E2E8F0" : "#0F172A";
    const gridColor = dark ? "#334155" : "#CBD5E1";

    const groups = Array.from(new Set(points.map((p) => p.group)));
    const traces = groups.map((g) => {
      const subset = points.filter((p) => p.group === g);
      return {
        type: "scatter3d",
        mode: "markers",
        name: g,
        x: subset.map((p) => p.x),
        y: subset.map((p) => p.y),
        z: subset.map((p) => p.z),
        text: subset.map((p) => p.label),
        hovertemplate: `<b>%{text}</b><br>${xLabel}: %{x}<br>${yLabel}: %{y}<br>${zLabel}: %{z}<extra>${g}</extra>`,
        marker: {
          size: 6,
          color: subset[0]?.color || "#2563EB",
          opacity: 0.88,
          line: { color: dark ? "#0F172A" : "#FFFFFF", width: 0.5 },
        },
      };
    });

    const layout = {
      title: { text: title, font: { size: 13, color: textColor } },
      paper_bgcolor: "rgba(0,0,0,0)",
      plot_bgcolor: "rgba(0,0,0,0)",
      font: { family: "Inter, sans-serif", color: textColor, size: 11 },
      margin: { l: 0, r: 0, b: 0, t: 36 },
      legend: { orientation: "h", y: 0, font: { size: 10, color: textColor } },
      scene: {
        xaxis: { title: xLabel, gridcolor: gridColor, color: textColor },
        yaxis: { title: yLabel, gridcolor: gridColor, color: textColor },
        zaxis: { title: zLabel, gridcolor: gridColor, color: textColor },
        bgcolor: "rgba(0,0,0,0)",
      },
    };

    Plotly.newPlot(containerRef.current, traces as never, layout as never, {
      responsive: true,
      displayModeBar: true,
      displaylogo: false,
    });

    return () => {
      if (containerRef.current) {
        Plotly.purge(containerRef.current);
      }
    };
  }, [points, dark, title, xLabel, yLabel, zLabel]);

  return <div ref={containerRef} style={{ width: "100%", height }} />;
};
