"use client";

import { useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { Html, OrbitControls, RoundedBox } from "@react-three/drei";
import type { Group, Mesh } from "three";
import type { Range } from "@shared/schemas";
import { formatMetric } from "@/lib/format";
import type { FiledRange } from "./price-points";

// A cinematic 3D view of the same football field for the presentation. The
// 2D field stays the default and the source of truth: only there do numbers
// open their source passages. Everything here is drawing geometry; the
// prices come straight from the backend.

const UNIT = "USD_per_share";
const TICK_STEP = 2;
const WORLD_WIDTH = 12;
const ROW_GAP = 1.6;

interface Props {
  implied?: Range;
  filed: FiledRange[];
  actual?: number;
}

interface Palette {
  implied: string;
  filed: string;
  actual: string;
  grid: string;
  muted: string;
  ink: string;
}

function readPalette(): Palette {
  const css = getComputedStyle(document.documentElement);
  const v = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback;
  return {
    implied: v("--chart-1", "#7cc4ff"),
    filed: v("--chart-2", "#b79cff"),
    actual: v("--chart-actual", "#f5d76e"),
    grid: v("--chart-grid", "#20262f"),
    muted: v("--text-muted", "#8a93a1"),
    ink: v("--text-primary", "#eceff3"),
  };
}

interface BarRow {
  key: string;
  label: string;
  low: number;
  high: number;
  median?: number;
  color: string;
  ghost: boolean;
  tick: string;
}

export default function FootballField3D({ implied, filed, actual }: Props) {
  const [palette] = useState<Palette>(readPalette);

  const rows: BarRow[] = useMemo(() => {
    const out: BarRow[] = [];
    if (implied) {
      out.push({
        key: "implied",
        label: "Peer-implied",
        low: implied.low,
        high: implied.high,
        median: implied.median,
        color: palette.implied,
        ghost: true,
        tick: palette.ink,
      });
    }
    for (const r of filed) {
      if (!r.low || !r.high) continue;
      out.push({
        key: r.filing.id,
        label: `${r.filing.form} filed`,
        low: r.low.value,
        high: r.high.value,
        color: palette.filed,
        ghost: false,
        tick: palette.ink,
      });
    }
    return out;
  }, [implied, filed, palette]);

  const values = rows.flatMap((r) => [r.low, r.high]).concat(actual ?? []);
  if (values.length === 0) return null;
  const min = Math.floor((Math.min(...values) - 0.5) / TICK_STEP) * TICK_STEP;
  const max = Math.ceil((Math.max(...values) + 0.5) / TICK_STEP) * TICK_STEP;
  const x = (price: number) => ((price - min) / (max - min) - 0.5) * WORLD_WIDTH;
  const ticks: number[] = [];
  for (let t = min; t <= max; t += TICK_STEP) ticks.push(t);
  const z = (i: number) => (i - (rows.length - 1) / 2) * ROW_GAP;
  const depth = rows.length * ROW_GAP + 1;

  return (
    <div className="relative h-[420px] overflow-hidden rounded-xl border border-line bg-[radial-gradient(ellipse_at_50%_30%,var(--bg-elevated),var(--bg-base)_70%)]">
      <Canvas camera={{ position: [0, 5.5, 9.5], fov: 42 }} dpr={[1, 2]}>
        <ambientLight intensity={0.35} />
        <directionalLight position={[4, 8, 6]} intensity={1.1} />
        <pointLight position={[-6, 4, -4]} intensity={18} color={palette.implied} />

        {/* Floor grid: one line per price tick, labels at the front edge. */}
        <group position={[0, -0.01, 0]}>
          <mesh rotation={[-Math.PI / 2, 0, 0]}>
            <planeGeometry args={[WORLD_WIDTH + 2, depth]} />
            <meshStandardMaterial color={palette.grid} transparent opacity={0.35} />
          </mesh>
          {ticks.map((t) => (
            <group key={t} position={[x(t), 0, 0]}>
              <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.005, 0]}>
                <planeGeometry args={[0.02, depth]} />
                <meshBasicMaterial color={palette.muted} transparent opacity={0.35} />
              </mesh>
              <Html position={[0, 0, depth / 2 + 0.3]} center zIndexRange={[1, 0]}>
                <span className="text-[11px] whitespace-nowrap text-ink-muted tabular-nums">${t}</span>
              </Html>
            </group>
          ))}
        </group>

        {rows.map((row, i) => (
          <Bar3D
            key={row.key}
            row={row}
            from={x(row.low)}
            to={x(row.high)}
            medianX={row.median !== undefined ? x(row.median) : undefined}
            z={z(i)}
            delay={i * 0.12}
            leftEdge={-WORLD_WIDTH / 2 - 0.4}
          />
        ))}

        {actual !== undefined && (
          <ActualPillar x={x(actual)} depth={depth} color={palette.actual} label={formatMetric(actual, UNIT)} />
        )}

        <OrbitControls
          enableZoom={false}
          enablePan={false}
          autoRotate
          autoRotateSpeed={0.5}
          minPolarAngle={Math.PI / 5}
          maxPolarAngle={Math.PI / 2.4}
          minAzimuthAngle={-Math.PI / 4}
          maxAzimuthAngle={Math.PI / 4}
        />
      </Canvas>
      <p className="pointer-events-none absolute bottom-3 left-4 text-[12px]/[16px] text-ink-muted">
        3D view · drag to orbit · numbers open their sources in the 2D view
      </p>
    </div>
  );
}

function Bar3D({
  row,
  from,
  to,
  medianX,
  z,
  delay,
  leftEdge,
}: {
  row: BarRow;
  from: number;
  to: number;
  medianX?: number;
  z: number;
  delay: number;
  leftEdge: number;
}) {
  const group = useRef<Group>(null);
  const started = useRef<number | null>(null);
  const width = Math.max(to - from, 0.05);
  const centre = (from + to) / 2;
  // Grow from the median (implied) or the centre (filed), like the 2D field.
  const origin = medianX ?? centre;

  useFrame(({ clock }) => {
    const g = group.current;
    if (!g) return;
    started.current ??= clock.elapsedTime;
    const t = Math.min(Math.max((clock.elapsedTime - started.current - delay) / 0.9, 0), 1);
    const eased = 1 - Math.pow(2, -10 * t);
    g.scale.x = Math.max(eased, 0.0001);
    g.scale.y = 0.3 + 0.7 * eased;
  });

  return (
    <group position={[origin, 0, z]}>
      <group ref={group}>
        <RoundedBox
          args={[width, 0.5, 0.7]}
          radius={0.08}
          position={[centre - origin, 0.25, 0]}
        >
          <meshStandardMaterial
            color={row.color}
            emissive={row.color}
            emissiveIntensity={row.ghost ? 0.35 : 0.55}
            transparent={row.ghost}
            opacity={row.ghost ? 0.55 : 1}
            roughness={0.35}
            metalness={0.1}
          />
        </RoundedBox>
        {medianX !== undefined && (
          <mesh position={[0, 0.3, 0]}>
            <boxGeometry args={[0.05, 0.62, 0.74]} />
            <meshBasicMaterial color={row.tick} />
          </mesh>
        )}
      </group>
      <Html position={[leftEdge - origin, 0.25, 0]} center zIndexRange={[1, 0]}>
        <span className="text-[12px] whitespace-nowrap text-ink-secondary">{row.label}</span>
      </Html>
      <Html position={[from - origin, 0.85, 0]} center zIndexRange={[1, 0]}>
        <span className="text-[12px] font-medium whitespace-nowrap text-ink tabular-nums">
          {formatMetric(row.low, UNIT)}
        </span>
      </Html>
      <Html position={[to - origin, 0.85, 0]} center zIndexRange={[1, 0]}>
        <span className="text-[12px] font-medium whitespace-nowrap text-ink tabular-nums">
          {formatMetric(row.high, UNIT)}
        </span>
      </Html>
    </group>
  );
}

// The reveal: a glowing pillar of light drops onto the actual IPO price.
function ActualPillar({ x, depth, color, label }: { x: number; depth: number; color: string; label: string }) {
  const pillar = useRef<Mesh>(null);
  const started = useRef<number | null>(null);
  const height = 3.2;

  useFrame(({ clock }) => {
    const m = pillar.current;
    if (!m) return;
    started.current ??= clock.elapsedTime;
    const t = Math.min((clock.elapsedTime - started.current) / 1.1, 1);
    const eased = 1 - Math.pow(2, -10 * t);
    m.position.y = height / 2 + (1 - eased) * 6;
    const material = m.material as { opacity: number };
    material.opacity = 0.35 + 0.25 * eased + 0.08 * Math.sin(clock.elapsedTime * 3);
  });

  return (
    <group position={[x, 0, 0]}>
      <mesh ref={pillar} position={[0, height / 2 + 6, 0]}>
        <boxGeometry args={[0.08, height, depth - 0.6]} />
        <meshBasicMaterial color={color} transparent opacity={0} toneMapped={false} />
      </mesh>
      <Html position={[0, height + 0.35, -(depth - 0.6) / 2]} center zIndexRange={[2, 0]}>
        <span className="rounded-full border border-chart-actual/40 bg-page/80 px-2 py-0.5 text-[12px] font-medium whitespace-nowrap text-chart-actual tabular-nums shadow-[0_0_24px_color-mix(in_oklab,var(--chart-actual)_35%,transparent)]">
          Actual IPO {label}
        </span>
      </Html>
    </group>
  );
}
