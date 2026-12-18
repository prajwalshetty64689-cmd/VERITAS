import { useEffect, useRef } from "react";

interface DustMote {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
  phase: number;
}

interface HiddenNode {
  x: number;
  y: number;
  r: number;
}

interface PulseRing {
  x: number;
  y: number;
  radius: number;
  maxRadius: number;
  alpha: number;
}

export function CinematicBackground() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);

    let targetX = width * 0.5;
    let targetY = height * 0.42;
    let lightX = targetX;
    let lightY = targetY;
    let beamBoost = 0;

    const pulseRings: PulseRing[] = [];

    const handleResize = () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    };

    const handleMouseMove = (e: MouseEvent) => {
      targetX = e.clientX;
      targetY = e.clientY;
    };

    const handleMouseDown = (e: MouseEvent) => {
      targetX = e.clientX;
      targetY = e.clientY;
      beamBoost = 1.2;
      pulseRings.push({
        x: e.clientX,
        y: e.clientY,
        radius: 16,
        maxRadius: 420,
        alpha: 0.75,
      });
    };

    const handleTouchMove = (e: TouchEvent) => {
      const touch = e.touches[0];
      if (!touch) return;
      targetX = touch.clientX;
      targetY = touch.clientY;
    };

    window.addEventListener("resize", handleResize);
    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mousedown", handleMouseDown);
    window.addEventListener("touchmove", handleTouchMove, { passive: true });

    const motes: DustMote[] = Array.from({ length: 110 }, (_, i) => ({
      x: ((i * 173) % 1000) / 1000,
      y: ((i * 317) % 1000) / 1000,
      vx: (((i % 7) - 3) * 0.00018) || 0.0001,
      vy: (((i % 5) - 2) * 0.00018) || -0.00009,
      r: 1.2 + (i % 3) * 0.75,
      phase: i * 0.8,
    }));

    const hiddenNodes: HiddenNode[] = Array.from({ length: 48 }, (_, i) => ({
      x: ((i * 227 + 61) % 1000) / 1000,
      y: ((i * 389 + 43) % 1000) / 1000,
      r: 2 + (i % 3),
    }));

    let animId = 0;

    const render = (timeMs: number) => {
      const t = timeMs * 0.001;
      lightX += (targetX - lightX) * 0.2;
      lightY += (targetY - lightY) * 0.2;
      beamBoost *= 0.9;

      // Deep dark base
      ctx.fillStyle = "#010206";
      ctx.fillRect(0, 0, width, height);

      const outerRadius = 470 + beamBoost * 120;
      const midRadius = 240 + beamBoost * 60;
      const innerRadius = 110 + beamBoost * 35;

      // Strong illuminated ambient cone
      const ambientBeam = ctx.createRadialGradient(lightX, lightY, 8, lightX, lightY, outerRadius);
      ambientBeam.addColorStop(0, `rgba(224, 242, 254, ${0.34 + beamBoost * 0.18})`);
      ambientBeam.addColorStop(0.22, `rgba(56, 189, 248, ${0.24 + beamBoost * 0.12})`);
      ambientBeam.addColorStop(0.5, `rgba(99, 102, 241, ${0.15 + beamBoost * 0.07})`);
      ambientBeam.addColorStop(0.78, "rgba(244, 63, 94, 0.07)");
      ambientBeam.addColorStop(1, "rgba(1, 2, 6, 0)");
      ctx.fillStyle = ambientBeam;
      ctx.fillRect(0, 0, width, height);

      // Crisp blueprint grid + nodes revealed dramatically inside flashlight cone
      const spacing = 38;
      const startCol = Math.max(0, Math.floor((lightX - outerRadius) / spacing));
      const endCol = Math.min(Math.ceil(width / spacing), Math.ceil((lightX + outerRadius) / spacing));
      const startRow = Math.max(0, Math.floor((lightY - outerRadius) / spacing));
      const endRow = Math.min(Math.ceil(height / spacing), Math.ceil((lightY + outerRadius) / spacing));

      ctx.save();
      ctx.beginPath();
      ctx.arc(lightX, lightY, outerRadius, 0, Math.PI * 2);
      ctx.clip();

      const gridGrad = ctx.createRadialGradient(lightX, lightY, 6, lightX, lightY, outerRadius);
      gridGrad.addColorStop(0, "rgba(255, 255, 255, 0.45)");
      gridGrad.addColorStop(0.35, "rgba(56, 189, 248, 0.3)");
      gridGrad.addColorStop(0.7, "rgba(244, 63, 94, 0.14)");
      gridGrad.addColorStop(1, "rgba(1, 2, 6, 0)");

      ctx.strokeStyle = gridGrad;
      ctx.lineWidth = 1.1;
      for (let c = startCol; c <= endCol; c++) {
        const gx = c * spacing;
        ctx.beginPath();
        ctx.moveTo(gx, startRow * spacing);
        ctx.lineTo(gx, endRow * spacing);
        ctx.stroke();
      }
      for (let r = startRow; r <= endRow; r++) {
        const gy = r * spacing;
        ctx.beginPath();
        ctx.moveTo(startCol * spacing, gy);
        ctx.lineTo(endCol * spacing, gy);
        ctx.stroke();
      }

      // Bright grid intersection markers
      for (let r = startRow; r <= endRow; r++) {
        for (let c = startCol; c <= endCol; c++) {
          const dx = c * spacing;
          const dy = r * spacing;
          const dist = Math.hypot(dx - lightX, dy - lightY);
          if (dist < outerRadius) {
            const falloff = Math.pow(1 - dist / outerRadius, 1.5);
            ctx.fillStyle = `rgba(255, 255, 255, ${0.75 * falloff})`;
            ctx.fillRect(dx - 1.2, dy - 1.2, 2.4, 2.4);
          }
        }
      }

      // Hidden neural verification constellation revealed in the beam
      for (let i = 0; i < hiddenNodes.length; i++) {
        const a = hiddenNodes[i];
        const ax = a.x * width;
        const ay = a.y * height;
        const distA = Math.hypot(ax - lightX, ay - lightY);
        if (distA > outerRadius) continue;

        const intensityA = Math.pow(1 - distA / outerRadius, 1.3);

        for (let j = i + 1; j < hiddenNodes.length; j++) {
          const b = hiddenNodes[j];
          const bx = b.x * width;
          const by = b.y * height;
          const linkDist = Math.hypot(ax - bx, ay - by);
          if (linkDist < 220) {
            ctx.strokeStyle = `rgba(56, 189, 248, ${0.42 * intensityA})`;
            ctx.lineWidth = 1.1;
            ctx.beginPath();
            ctx.moveTo(ax, ay);
            ctx.lineTo(bx, by);
            ctx.stroke();
          }
        }

        ctx.fillStyle = `rgba(244, 63, 94, ${0.85 * intensityA})`;
        ctx.beginPath();
        ctx.arc(ax, ay, a.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      // Glowing dust motes inside the flashlight beam
      for (const m of motes) {
        m.x += m.vx;
        m.y += m.vy;
        if (m.x < 0) m.x = 1;
        if (m.x > 1) m.x = 0;
        if (m.y < 0) m.y = 1;
        if (m.y > 1) m.y = 0;

        const px = m.x * width;
        const py = m.y * height;
        const dist = Math.hypot(px - lightX, py - lightY);

        if (dist < outerRadius) {
          const proximity = Math.pow(1 - dist / outerRadius, 1.35);
          const twinkle = 0.72 + 0.28 * Math.sin(t * 2.8 + m.phase);
          ctx.fillStyle = `rgba(255, 255, 255, ${0.95 * proximity * twinkle})`;
          ctx.beginPath();
          ctx.arc(px, py, m.r, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      // Mid-beam lens ring glow
      const midBeam = ctx.createRadialGradient(lightX, lightY, 4, lightX, lightY, midRadius);
      midBeam.addColorStop(0, `rgba(255, 255, 255, ${0.26 + beamBoost * 0.14})`);
      midBeam.addColorStop(0.45, "rgba(56, 189, 248, 0.14)");
      midBeam.addColorStop(1, "rgba(1, 2, 6, 0)");
      ctx.fillStyle = midBeam;
      ctx.fillRect(0, 0, width, height);

      // Crisp bright flashlight center core
      const coreBeam = ctx.createRadialGradient(lightX, lightY, 1, lightX, lightY, innerRadius);
      coreBeam.addColorStop(0, `rgba(255, 255, 255, ${0.35 + beamBoost * 0.18})`);
      coreBeam.addColorStop(0.6, "rgba(186, 230, 253, 0.14)");
      coreBeam.addColorStop(1, "rgba(1, 2, 6, 0)");
      ctx.fillStyle = coreBeam;
      ctx.fillRect(0, 0, width, height);

      // Click flare rings
      for (let i = pulseRings.length - 1; i >= 0; i--) {
        const ring = pulseRings[i];
        ring.radius += 7.5;
        const life = 1 - ring.radius / ring.maxRadius;
        if (life <= 0) {
          pulseRings.splice(i, 1);
          continue;
        }
        ctx.strokeStyle = `rgba(186, 230, 253, ${ring.alpha * life})`;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(ring.x, ring.y, ring.radius, 0, Math.PI * 2);
        ctx.stroke();
      }

      animId = requestAnimationFrame(render);
    };

    animId = requestAnimationFrame(render);

    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", handleResize);
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mousedown", handleMouseDown);
      window.removeEventListener("touchmove", handleTouchMove);
    };
  }, []);

  return <canvas ref={canvasRef} className="pointer-events-none fixed inset-0 z-0 h-full w-full" />;
}
