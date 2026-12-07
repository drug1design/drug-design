import { useEffect, useRef } from "react";

const BOND_DISTANCE = 168;
const ATTRACT_DISTANCE = 280;
const HIGHLIGHT_DISTANCE = 320;
const REFERENCE_AREA = 1440 * 900;

export default function MolecularBackground() {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d", { alpha: true });
    if (!context) return undefined;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const pointer = { x: -10000, y: -10000, touchedAt: 0, active: false };
    let width = 0;
    let height = 0;
    let pixelRatio = 1;
    let nodes = [];
    let animationFrame = 0;
    let previousFrame = 0;
    let isVisible = !document.hidden;
    let disposed = false;

    const createNode = (index) => {
      const x = Math.random() * width;
      const y = Math.random() * height;
      const speed = 6 + Math.random() * 4;
      return {
        x,
        y,
        easedX: x,
        easedY: y,
        phase: Math.random() * Math.PI * 2,
        phaseSpeed: 0.12 + Math.random() * 0.18,
        speed,
        radius: 2.3 + Math.random() * 2.2,
        index,
      };
    };

    const resize = () => {
      const oldWidth = width;
      const oldHeight = height;
      width = window.innerWidth;
      height = window.innerHeight;
      pixelRatio = window.devicePixelRatio || 1;
      canvas.width = Math.round(width * pixelRatio);
      canvas.height = Math.round(height * pixelRatio);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);

      const count = Math.max(1, Math.round(58 * (window.innerWidth * window.innerHeight) / REFERENCE_AREA));
      if (nodes.length !== count) {
        nodes = Array.from({ length: count }, (_, index) => createNode(index));
      } else if (oldWidth && oldHeight) {
        const scaleX = width / oldWidth;
        const scaleY = height / oldHeight;
        nodes.forEach((node) => {
          node.x *= scaleX;
          node.easedX *= scaleX;
          node.y *= scaleY;
          node.easedY *= scaleY;
        });
      }
      drawFrame(0, true);
    };

    const updatePointer = (event) => {
      pointer.x = event.clientX;
      pointer.y = event.clientY;
      pointer.active = pointer.x >= 0 && pointer.x <= width && pointer.y >= 0 && pointer.y <= height;
      pointer.touchedAt = event.pointerType === "touch" ? performance.now() : 0;
      if (reducedMotion.matches && isVisible) drawFrame(0, true);
    };

    const drawFrame = (time, staticFrame = false) => {
      if (disposed || !isVisible) return;
      const dt = staticFrame || !previousFrame ? 0 : Math.min((time - previousFrame) / 1000, 0.04);
      previousFrame = time || previousFrame;
      const touchAge = performance.now() - pointer.touchedAt;
      const touchFade = pointer.touchedAt ? Math.max(0, 1 - touchAge / 3500) : 1;
      if (pointer.touchedAt && touchFade === 0) {
        pointer.active = false;
        pointer.x = -10000;
        pointer.y = -10000;
        pointer.touchedAt = 0;
      }
      const cursorX = pointer.active ? pointer.x : -10000;
      const cursorY = pointer.active ? pointer.y : -10000;
      const cursorInfluence = pointer.active ? touchFade : 0;

      context.clearRect(0, 0, width, height);
      nodes.forEach((node) => {
        if (!staticFrame) {
          node.phase += node.phaseSpeed * dt;
          node.x += Math.cos(node.phase) * node.speed * dt;
          node.y += Math.sin(node.phase) * node.speed * dt;
          if (node.x < 0) { node.x += width; node.easedX += width; }
          if (node.x > width) { node.x -= width; node.easedX -= width; }
          if (node.y < 0) { node.y += height; node.easedY += height; }
          if (node.y > height) { node.y -= height; node.easedY -= height; }
        }

        const cursorDx = cursorX - node.easedX;
        const cursorDy = cursorY - node.easedY;
        const cursorDistance = Math.hypot(cursorDx, cursorDy);
        const normalized = Math.max(0, 1 - cursorDistance / ATTRACT_DISTANCE);
        const pull = normalized ** 1.6 * 0.55 * cursorInfluence;
        let targetX = node.x + cursorDx * pull;
        let targetY = node.y + cursorDy * pull;
        if (targetX < 0) { targetX += width; node.x += width; node.easedX += width; }
        if (targetX > width) { targetX -= width; node.x -= width; node.easedX -= width; }
        if (targetY < 0) { targetY += height; node.y += height; node.easedY += height; }
        if (targetY > height) { targetY -= height; node.y -= height; node.easedY -= height; }
        const ease = staticFrame ? 1 : 1 - Math.exp(-dt / 0.12);
        node.easedX += (targetX - node.easedX) * ease;
        node.easedY += (targetY - node.easedY) * ease;
      });

      const cellSize = BOND_DISTANCE;
      const buckets = new Map();
      nodes.forEach((node, index) => {
        const cellX = Math.floor(node.easedX / cellSize);
        const cellY = Math.floor(node.easedY / cellSize);
        const key = `${cellX},${cellY}`;
        const bucket = buckets.get(key) || [];
        bucket.push(index);
        buckets.set(key, bucket);
      });
      for (let i = 0; i < nodes.length; i += 1) {
        const first = nodes[i];
        const cellX = Math.floor(first.easedX / cellSize);
        const cellY = Math.floor(first.easedY / cellSize);
        for (let offsetY = -1; offsetY <= 1; offsetY += 1) {
          for (let offsetX = -1; offsetX <= 1; offsetX += 1) {
            const candidates = buckets.get(`${cellX + offsetX},${cellY + offsetY}`) || [];
            for (const j of candidates) {
              if (j <= i) continue;
              const second = nodes[j];
              const dx = first.easedX - second.easedX;
              const dy = first.easedY - second.easedY;
              const distance = Math.hypot(dx, dy);
              if (distance >= BOND_DISTANCE) continue;

              const midpointX = (first.easedX + second.easedX) / 2;
              const midpointY = (first.easedY + second.easedY) / 2;
              const cursorDistance = Math.hypot(cursorX - midpointX, cursorY - midpointY);
              const near = cursorDistance < HIGHLIGHT_DISTANCE;
              const highlight = (near ? Math.max(0, 1 - cursorDistance / HIGHLIGHT_DISTANCE) : 0) * cursorInfluence;
              const slate = [125, 144, 155];
              const teal = [11, 107, 91];
              const color = slate.map((channel, index) => Math.round(channel + (teal[index] - channel) * highlight));
              context.strokeStyle = `rgba(${color.join(",")},0.18)`;
              context.lineWidth = 1;
              context.beginPath();
              context.moveTo(first.easedX, first.easedY);
              context.lineTo(second.easedX, second.easedY);
              context.stroke();
            }
          }
        }
      }

      nodes.forEach((node) => {
        const distance = Math.hypot(cursorX - node.easedX, cursorY - node.easedY);
        const near = distance < HIGHLIGHT_DISTANCE;
        const blend = (near ? Math.max(0, 1 - distance / HIGHLIGHT_DISTANCE) : 0) * cursorInfluence;
        const radius = node.radius + 1.4 * blend;
        const slate = [125, 144, 155];
        const teal = [11, 107, 91];
        const color = slate.map((channel, index) => Math.round(channel + (teal[index] - channel) * blend));
        context.fillStyle = `rgba(${color.join(",")},${0.1 + 0.12 * blend})`;
        context.beginPath();
        context.arc(node.easedX, node.easedY, radius, 0, Math.PI * 2);
        context.fill();
        if (near && node.index % 9 === 0 && blend > 0.001) {
          context.strokeStyle = `rgba(11,107,91,${0.16 * blend})`;
          context.lineWidth = 1;
          context.beginPath();
          context.arc(node.easedX, node.easedY, radius + 3.2, 0, Math.PI * 2);
          context.stroke();
        }
      });

      const hero = document.querySelector(".hero");
      if (hero) {
        const bounds = hero.getBoundingClientRect();
        const left = Math.max(0, bounds.left);
        const top = Math.max(0, bounds.top);
        const right = Math.min(width, bounds.right);
        const bottom = Math.min(height, bounds.bottom);
        if (right > left && bottom > top) context.clearRect(left, top, right - left, bottom - top);
      }

      if (!staticFrame && !reducedMotion.matches && isVisible) {
        animationFrame = window.requestAnimationFrame(drawFrame);
      }
    };

    const handleVisibility = () => {
      isVisible = !document.hidden;
      if (!isVisible) {
        window.cancelAnimationFrame(animationFrame);
        previousFrame = 0;
      } else {
        previousFrame = 0;
        if (reducedMotion.matches) drawFrame(0, true);
        else animationFrame = window.requestAnimationFrame(drawFrame);
      }
    };

    const handleMotionPreference = () => {
      window.cancelAnimationFrame(animationFrame);
      previousFrame = 0;
      if (!isVisible) return;
      if (reducedMotion.matches) drawFrame(0, true);
      else animationFrame = window.requestAnimationFrame(drawFrame);
    };

    const handleScroll = () => {
      if (reducedMotion.matches && isVisible) drawFrame(0, true);
    };

    resize();
    if (!reducedMotion.matches && isVisible) animationFrame = window.requestAnimationFrame(drawFrame);
    const resizeObserver = new ResizeObserver(resize);
    if (canvas.parentElement) resizeObserver.observe(canvas.parentElement);
    window.addEventListener("resize", resize, { passive: true });
    window.addEventListener("pointermove", updatePointer, { passive: true });
    window.addEventListener("pointerdown", updatePointer, { passive: true });
    window.addEventListener("scroll", handleScroll, { passive: true });
    document.addEventListener("visibilitychange", handleVisibility);
    reducedMotion.addEventListener("change", handleMotionPreference);

    return () => {
      disposed = true;
      window.cancelAnimationFrame(animationFrame);
      resizeObserver.disconnect();
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", updatePointer);
      window.removeEventListener("pointerdown", updatePointer);
      window.removeEventListener("scroll", handleScroll);
      document.removeEventListener("visibilitychange", handleVisibility);
      reducedMotion.removeEventListener("change", handleMotionPreference);
    };
  }, []);

  return <canvas ref={canvasRef} className="molecular-background" aria-hidden="true" />;
}
