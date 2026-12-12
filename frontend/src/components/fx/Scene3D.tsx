import React, { useRef } from "react";
import { motion, useMotionValue, useSpring, useTransform } from "framer-motion";

const FACES = [
  "rotateY(0deg)",
  "rotateY(90deg)",
  "rotateY(180deg)",
  "rotateY(-90deg)",
  "rotateX(90deg)",
  "rotateX(-90deg)",
];

function Cube({ size, className, style }: { size: number; className?: string; style?: React.CSSProperties }) {
  const half = size / 2;
  return (
    <div className={`preserve3d absolute ${className ?? ""}`} style={{ width: size, height: size, left: "50%", top: "50%", marginLeft: -half, marginTop: -half, ...style }}>
      {FACES.map((t) => (
        <div key={t} className="cube-face" style={{ transform: `${t} translateZ(${half}px)` }} />
      ))}
    </div>
  );
}

/**
 * Pure CSS-3D hero object: a glass cube with a counter-rotating core,
 * tilted orbit rings and small floating solids. Follows the cursor.
 */
export function Scene3D({ size = 420 }: { size?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  const mx = useMotionValue(0);
  const my = useMotionValue(0);
  const sx = useSpring(mx, { stiffness: 60, damping: 14 });
  const sy = useSpring(my, { stiffness: 60, damping: 14 });
  const rotY = useTransform(sx, [-1, 1], [-22, 22]);
  const rotX = useTransform(sy, [-1, 1], [16, -16]);

  const onMove = (e: React.MouseEvent) => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    mx.set(((e.clientX - r.left) / r.width - 0.5) * 2);
    my.set(((e.clientY - r.top) / r.height - 0.5) * 2);
  };
  const onLeave = () => { mx.set(0); my.set(0); };

  const cube = size * 0.34;
  return (
    <div ref={ref} onMouseMove={onMove} onMouseLeave={onLeave} className="scene relative mx-auto" style={{ width: size, height: size }} aria-hidden>
      <motion.div className="preserve3d absolute inset-0" style={{ rotateX: rotX, rotateY: rotY }}>
        {/* glow behind */}
        <div className="absolute left-1/2 top-1/2 h-64 w-64 -translate-x-1/2 -translate-y-1/2 rounded-full bg-violet-500/30 blur-3xl" />

        {/* main cube + inner core */}
        <div className="preserve3d absolute inset-0" style={{ animation: "bob 7s ease-in-out infinite" }}>
          <div className="preserve3d absolute inset-0" style={{ animation: "spin-y 22s linear infinite", transform: "rotateX(-22deg)" }}>
            <Cube size={cube} />
            <div className="preserve3d absolute inset-0" style={{ animation: "spin-rev 14s linear infinite" }}>
              <Cube size={cube * 0.45} style={{ filter: "hue-rotate(120deg) brightness(1.3)" }} />
            </div>
          </div>
          <div className="absolute left-1/2 top-1/2 h-6 w-6 -translate-x-1/2 -translate-y-1/2 rounded-full bg-white shadow-[0_0_40px_14px_rgba(139,123,255,.9)]" style={{ animation: "pulse-core 3.2s ease-in-out infinite" }} />
        </div>

        {/* orbit rings */}
        <div className="preserve3d absolute inset-0" style={{ transform: "rotateX(72deg)" }}>
          <div className="ring3d absolute" style={{ inset: size * 0.06, animation: "orbit 16s linear infinite" }}>
            <span className="absolute -top-1.5 left-1/2 h-3 w-3 -translate-x-1/2 rounded-full bg-accent shadow-[0_0_16px_4px_rgba(79,216,232,.8)]" />
          </div>
        </div>
        <div className="preserve3d absolute inset-0" style={{ transform: "rotateX(72deg) rotateY(55deg)" }}>
          <div className="ring3d absolute" style={{ inset: size * 0.14, animation: "orbit 24s linear infinite reverse", borderColor: "rgba(255,184,107,.5)" }}>
            <span className="absolute -bottom-1.5 left-1/2 h-2.5 w-2.5 -translate-x-1/2 rounded-full bg-accent-warm shadow-[0_0_14px_4px_rgba(255,184,107,.8)]" />
          </div>
        </div>

        {/* floating satellites */}
        <div className="preserve3d absolute" style={{ left: "6%", top: "14%", width: 64, height: 64, animation: "bob 6s ease-in-out infinite" }}>
          <div className="preserve3d absolute inset-0" style={{ animation: "spin-y 12s linear infinite" }}><Cube size={34} /></div>
        </div>
        <div className="preserve3d absolute" style={{ right: "8%", bottom: "12%", width: 64, height: 64, animation: "bob 8s ease-in-out infinite -3s" }}>
          <div className="preserve3d absolute inset-0" style={{ animation: "spin-rev 16s linear infinite" }}><Cube size={26} style={{ filter: "hue-rotate(170deg)" }} /></div>
        </div>
        <div className="absolute h-10 w-10 rounded-full" style={{ right: "14%", top: "10%", background: "radial-gradient(circle at 30% 30%, #fff, #8b7bff 45%, #2a2d6b)", boxShadow: "0 0 30px rgba(139,123,255,.6)", animation: "bob 9s ease-in-out infinite -5s" }} />
      </motion.div>
    </div>
  );
}
