import React, { useEffect, useRef } from 'react';

interface ConfettiBurstProps {
  trigger: number;
}

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  size: number;
  color: string;
  rotation: number;
  vr: number;
  opacity: number;
  shape: 'rect' | 'circle';
  tilt: number;
  vtilt: number;
}

const CONFETTI_COLORS = [
  '#2563eb', // blue
  '#10b981', // emerald
  '#f59e0b', // amber
  '#ec4899', // pink
  '#6366f1', // indigo
  '#06b6d4', // cyan
  '#f97316', // orange
];

export const ConfettiBurst: React.FC<ConfettiBurstProps> = ({ trigger }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    if (!trigger) return;
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      return;
    }

    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    const resize = () => {
      canvas.width = Math.floor(window.innerWidth * dpr);
      canvas.height = Math.floor(window.innerHeight * dpr);
      canvas.style.width = `${window.innerWidth}px`;
      canvas.style.height = `${window.innerHeight}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();

    const w = window.innerWidth;
    const h = window.innerHeight;
    const particles: Particle[] = [];

    const spawnBurst = (originX: number, originY: number, count: number, spreadMin: number, spreadMax: number) => {
      for (let i = 0; i < count; i++) {
        const angle = spreadMin + Math.random() * (spreadMax - spreadMin);
        const speed = 7 + Math.random() * 11;
        particles.push({
          x: originX + (Math.random() - 0.5) * 40,
          y: originY + (Math.random() - 0.5) * 20,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed - 3,
          size: 6 + Math.random() * 6,
          color: CONFETTI_COLORS[Math.floor(Math.random() * CONFETTI_COLORS.length)],
          rotation: Math.random() * Math.PI * 2,
          vr: (Math.random() - 0.5) * 0.22,
          opacity: 1,
          shape: Math.random() > 0.25 ? 'rect' : 'circle',
          tilt: Math.random() * Math.PI,
          vtilt: 0.08 + Math.random() * 0.1,
        });
      }
    };

    // Launch celebratory confetti from left, center-top, and right
    spawnBurst(w * 0.2, h * 0.28, 42, -Math.PI * 0.65, -Math.PI * 0.12);
    spawnBurst(w * 0.5, h * 0.16, 56, -Math.PI * 0.85, -Math.PI * 0.15);
    spawnBurst(w * 0.8, h * 0.28, 42, -Math.PI * 0.88, -Math.PI * 0.35);

    let rafId = 0;
    const startedAt = performance.now();
    const maxDuration = 2800;

    const frame = (now: number) => {
      const elapsed = now - startedAt;
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);

      let alive = false;
      for (const p of particles) {
        p.vy += 0.24; // gravity
        p.vx *= 0.99; // air drag
        p.x += p.vx;
        p.y += p.vy;
        p.rotation += p.vr;
        p.tilt += p.vtilt;

        if (elapsed > 1700) {
          p.opacity = Math.max(0, 1 - (elapsed - 1700) / (maxDuration - 1700));
        }

        if (p.opacity > 0.02 && p.y < window.innerHeight + 40) {
          alive = true;
          ctx.save();
          ctx.globalAlpha = p.opacity;
          ctx.translate(p.x, p.y);
          ctx.rotate(p.rotation);
          ctx.fillStyle = p.color;
          if (p.shape === 'rect') {
            const scaleY = Math.cos(p.tilt);
            ctx.fillRect(-p.size / 2, (-p.size * scaleY) / 2, p.size, p.size * 0.62 * (Math.abs(scaleY) + 0.35));
          } else {
            ctx.beginPath();
            ctx.arc(0, 0, p.size * 0.35, 0, Math.PI * 2);
            ctx.fill();
          }
          ctx.restore();
        }
      }

      if (alive && elapsed < maxDuration) {
        rafId = window.requestAnimationFrame(frame);
      } else {
        ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
      }
    };

    rafId = window.requestAnimationFrame(frame);
    window.addEventListener('resize', resize);
    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener('resize', resize);
      ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    };
  }, [trigger]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="no-print fixed inset-0 pointer-events-none z-50"
    />
  );
};
