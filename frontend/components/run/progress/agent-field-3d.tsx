"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls, Text } from "@react-three/drei";
import type { Group, Mesh } from "three";
import type { Stage } from "@shared/schemas";
import { confetti } from "@/components/motion/confetti";

// The pipeline as a drive down a football field: each agent is a player
// standing on its yard line, and the ball is passed forward one stage at a
// time until the run reaches the end zone (export ready). On load the drive
// replays from kickoff to the run's current stage. Purely illustrative: no
// numbers, only `run.stage`.

const FIELD_LENGTH = 22;
const FIELD_WIDTH = 10;
const GOAL_X = -FIELD_LENGTH / 2;
const END_ZONE_X = FIELD_LENGTH / 2;
const STEP_SECONDS = 0.95;

interface Player {
  stage: Stage;
  name: string;
  job: string;
  colorVar: string;
}

// One player per pipeline stage, in Stage order.
const players: Player[] = [
  { stage: "ingesting", name: "Reader", job: "Reads the S-1 and S-1/A", colorVar: "--chart-1" },
  { stage: "peers_proposed", name: "Scout", job: "Finds peers that IPO'd earlier", colorVar: "--chart-3" },
  { stage: "extracting", name: "Extractor", job: "Pulls numbers with quotes", colorVar: "--chart-2" },
  { stage: "valued", name: "Valuer", job: "Peer multiples in Python", colorVar: "--chart-1" },
  { stage: "diffed", name: "Differ", job: "S-1 vs S-1/A changes", colorVar: "--chart-3" },
  { stage: "review", name: "Analyst", job: "Clears the review queue", colorVar: "--chart-actual" },
];

const stageOrder: Stage[] = [
  "created",
  "ingesting",
  "peers_proposed",
  "extracting",
  "valued",
  "diffed",
  "review",
  "export_ready",
  "exported",
];

// Waypoints the ball visits: kickoff, one per player, then the end zone.
function targetWaypoint(stage: Stage): number {
  const index = stageOrder.indexOf(stage);
  if (index <= 0) return 0;
  return Math.min(index, players.length + 1);
}

function cssColor(name: string, fallback: string) {
  if (typeof document === "undefined") return fallback;
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

interface Props {
  stage: Stage;
  runId: string;
}

// Runs whose touchdown already celebrated in this page session.
const celebrated = new Set<string>();

export default function AgentField3D({ stage, runId }: Props) {
  const [colors] = useState(() => ({
    line: cssColor("--scene-line", "#a6c3c8"),
    turf: cssColor("--scene-turf", "#1b3540"),
    stripe: cssColor("--scene-stripe", "#244452"),
    label: cssColor("--scene-label", "#f3faf9"),
    brand: cssColor("--accent-primary", "#7cc4ff"),
    ball: cssColor("--chart-actual", "#f5d76e"),
    players: players.map((p) => cssColor(p.colorVar, "#7cc4ff")),
  }));

  const waypoints = useMemo(() => {
    const spacing = FIELD_LENGTH / (players.length + 1);
    const points: [number, number][] = [[GOAL_X + 0.6, 0]];
    players.forEach((_, i) => points.push([GOAL_X + spacing * (i + 1), i % 2 === 0 ? -1.6 : 1.6]));
    points.push([END_ZONE_X + 0.9, 0]);
    return points;
  }, []);

  const target = targetWaypoint(stage);
  const [reached, setReached] = useState(0);
  const touchdown = reached >= players.length + 1;

  useEffect(() => {
    if (!touchdown || celebrated.has(runId)) return;
    celebrated.add(runId);
    const c = (n: string) => cssColor(n, "#7cc4ff");
    void confetti({
      origin: { x: window.innerWidth / 2, y: window.innerHeight / 2 },
      colors: [c("--chart-actual"), c("--chart-1"), c("--chart-2"), c("--chart-3")],
      count: 160,
      spread: 120,
      power: 1.3,
    });
  }, [touchdown, runId]);

  return (
    <div className="relative h-[380px] overflow-hidden rounded-xl border border-line bg-[radial-gradient(ellipse_at_50%_20%,var(--scene-stripe),var(--scene-base)_75%)]">
      <Canvas camera={{ position: [0, 11, 15.5], fov: 38 }} dpr={[1, 2]}>
        <ambientLight intensity={0.45} />
        <directionalLight position={[5, 10, 6]} intensity={1.1} />
        <pointLight position={[END_ZONE_X, 3, 0]} intensity={touchdown ? 40 : 12} color={colors.ball} />

        <Field colors={colors} />

        {players.map((player, i) => (
          <PlayerMesh
            key={player.stage}
            player={player}
            color={colors.players[i]}
            labelColor={colors.label}
            position={waypoints[i + 1]}
            index={i}
            state={i + 1 < reached ? "done" : i + 1 === reached ? "active" : "pending"}
          />
        ))}

        <Ball waypoints={waypoints} target={target} color={colors.ball} onReach={setReached} />

        {touchdown && (
          <Text
            position={[END_ZONE_X + 0.9, 2.6, 0]}
            fontSize={0.38}
            color={colors.ball}
            anchorX="center"
            anchorY="middle"
            outlineWidth={0.018}
            outlineColor={colors.ball}
          >
            Touchdown · export ready
          </Text>
        )}

        <OrbitControls
          enableZoom={false}
          enablePan={false}
          minPolarAngle={Math.PI / 6}
          maxPolarAngle={Math.PI / 2.6}
          minAzimuthAngle={-Math.PI / 5}
          maxAzimuthAngle={Math.PI / 5}
        />
      </Canvas>
      <p className="pointer-events-none absolute bottom-3 left-4 text-[12px]/[16px] text-white/75">
        Each agent is a player; the ball moves one stage at a time. Drag to orbit.
      </p>
    </div>
  );
}

function Field({ colors }: { colors: { line: string; turf: string; stripe: string; brand: string } }) {
  const yards = Array.from({ length: 11 }, (_, i) => GOAL_X + (FIELD_LENGTH / 10) * i);
  return (
    <group>
      {/* Turf with alternating stripes */}
      {yards.slice(0, 10).map((x, i) => (
        <mesh key={x} rotation={[-Math.PI / 2, 0, 0]} position={[x + FIELD_LENGTH / 20, 0, 0]}>
          <planeGeometry args={[FIELD_LENGTH / 10, FIELD_WIDTH]} />
          <meshStandardMaterial color={i % 2 === 0 ? colors.turf : colors.stripe} />
        </mesh>
      ))}
      {/* End zones */}
      {[GOAL_X - 1, END_ZONE_X + 1].map((x, i) => (
        <mesh key={x} rotation={[-Math.PI / 2, 0, 0]} position={[x, 0.002, 0]}>
          <planeGeometry args={[2, FIELD_WIDTH]} />
          <meshStandardMaterial
            color={colors.brand}
            transparent
            opacity={i === 1 ? 0.28 : 0.1}
            emissive={colors.brand}
            emissiveIntensity={i === 1 ? 0.5 : 0.1}
          />
        </mesh>
      ))}
      {/* Yard lines */}
      {yards.map((x) => (
        <mesh key={`l${x}`} rotation={[-Math.PI / 2, 0, 0]} position={[x, 0.004, 0]}>
          <planeGeometry args={[0.05, FIELD_WIDTH]} />
          <meshBasicMaterial color={colors.line} transparent opacity={0.5} />
        </mesh>
      ))}
      {/* Sidelines */}
      {[-FIELD_WIDTH / 2, FIELD_WIDTH / 2].map((z) => (
        <mesh key={z} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.004, z]}>
          <planeGeometry args={[FIELD_LENGTH + 4, 0.06]} />
          <meshBasicMaterial color={colors.line} transparent opacity={0.6} />
        </mesh>
      ))}
      <Text
        position={[END_ZONE_X + 1, 0.02, FIELD_WIDTH / 2 - 0.8]}
        rotation={[-Math.PI / 2, 0, 0]}
        fontSize={0.34}
        color={colors.brand}
        anchorX="center"
        anchorY="middle"
      >
        END ZONE
      </Text>
    </group>
  );
}

function PlayerMesh({
  player,
  index,
  color,
  labelColor,
  position,
  state,
}: {
  player: Player;
  index: number;
  color: string;
  labelColor: string;
  position: [number, number];
  state: "done" | "active" | "pending";
}) {
  const body = useRef<Group>(null);
  const phase = index * 1.3;

  useFrame(({ clock }) => {
    const g = body.current;
    if (!g) return;
    const t = clock.elapsedTime + phase;
    // Active player bounces on the spot; others idle gently.
    const bounce = state === "active" ? Math.abs(Math.sin(t * 6)) * 0.35 : Math.sin(t * 1.5) * 0.04;
    g.position.y = bounce;
    g.rotation.z = state === "active" ? Math.sin(t * 6) * 0.08 : 0;
  });

  const dim = state === "pending";
  return (
    <group position={[position[0], 0, position[1]]}>
      <group ref={body}>
        <mesh position={[0, 0.75, 0]}>
          <capsuleGeometry args={[0.32, 0.7, 6, 16]} />
          <meshStandardMaterial
            color={color}
            emissive={color}
            emissiveIntensity={state === "active" ? 0.9 : dim ? 0.05 : 0.35}
            transparent={dim}
            opacity={dim ? 0.35 : 1}
            roughness={0.4}
          />
        </mesh>
        <mesh position={[0, 1.55, 0]}>
          <sphereGeometry args={[0.26, 20, 20]} />
          <meshStandardMaterial
            color={color}
            emissive={color}
            emissiveIntensity={state === "active" ? 0.9 : dim ? 0.05 : 0.35}
            transparent={dim}
            opacity={dim ? 0.35 : 1}
          />
        </mesh>
      </group>
      {/* Glow ring under the active player */}
      {state === "active" && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.01, 0]}>
          <ringGeometry args={[0.5, 0.75, 40]} />
          <meshBasicMaterial color={color} transparent opacity={0.7} toneMapped={false} />
        </mesh>
      )}
      <Text
        position={[0, 2.5, 0]}
        fontSize={0.31}
        color={labelColor}
        fillOpacity={dim ? 0.72 : 1}
        anchorX="center"
        anchorY="middle"
      >
        {player.name}{state === "done" ? " ✓" : ""}
      </Text>
      <Text
        position={[0, 2.15, 0]}
        fontSize={0.2}
        color={labelColor}
        fillOpacity={dim ? 0.62 : 0.8}
        anchorX="center"
        anchorY="middle"
        maxWidth={2.8}
        textAlign="center"
      >
        {player.job}
      </Text>
    </group>
  );
}

// The ball is passed along the waypoints in arcs, one stage per step,
// until it reaches the run's current stage.
function Ball({
  waypoints,
  target,
  color,
  onReach,
}: {
  waypoints: [number, number][];
  target: number;
  color: string;
  onReach: (index: number) => void;
}) {
  const ball = useRef<Mesh>(null);
  const progress = useRef(0);
  const lastReached = useRef(0);

  useFrame((_, delta) => {
    const m = ball.current;
    if (!m) return;
    const goal = target;
    if (progress.current < goal) {
      progress.current = Math.min(progress.current + delta / STEP_SECONDS, goal);
    } else if (progress.current > goal) {
      progress.current = goal;
    }
    const p = progress.current;
    const from = Math.floor(p);
    const to = Math.min(from + 1, waypoints.length - 1);
    const f = p - from;
    const a = waypoints[from];
    const b = waypoints[to];
    const eased = f < 0.5 ? 2 * f * f : 1 - Math.pow(-2 * f + 2, 2) / 2;
    m.position.x = a[0] + (b[0] - a[0]) * eased;
    m.position.z = a[1] + (b[1] - a[1]) * eased;
    m.position.y = 2.05 + Math.sin(Math.PI * f) * 2.2;
    m.rotation.z -= delta * 8;

    const reached = Math.floor(p + 1e-6);
    if (reached !== lastReached.current) {
      lastReached.current = reached;
      onReach(reached);
    }
  });

  return (
    <mesh ref={ball} position={[waypoints[0][0], 2.05, waypoints[0][1]]} scale={[1.5, 1, 1]}>
      <sphereGeometry args={[0.2, 20, 20]} />
      <meshStandardMaterial color={color} emissive={color} emissiveIntensity={0.9} toneMapped={false} />
    </mesh>
  );
}
