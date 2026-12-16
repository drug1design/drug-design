/* Renders its children only while the box is on or near the screen. Long lists (a page of 300
   protein cards) would otherwise open one live 3D canvas per card, and browsers stop drawing
   after about 16 of them. Off-screen boxes keep their size, so scrolling does not jump. */
import { useEffect, useRef, useState } from "react";

export function useNearScreen(ref, { rootMargin = "300px", once = false } = {}) {
  const [near, setNear] = useState(false);
  useEffect(() => {
    const node = ref.current;
    if (!node) return undefined;
    if (typeof IntersectionObserver === "undefined") {
      setNear(true);
      return undefined;
    }
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setNear(true);
        if (once) observer.disconnect();
      } else if (!once) {
        setNear(false);
      }
    }, { rootMargin });
    observer.observe(node);
    return () => observer.disconnect();
  }, [ref, rootMargin, once]);
  return near;
}

/* onOpen runs on a plain click (not a drag that rotates a 3D view, and not a click on a button inside). */
export default function LazyMount({ className = "", placeholder = null, rootMargin, once = false, onOpen, children }) {
  const ref = useRef(null);
  const down = useRef(null);
  const near = useNearScreen(ref, { rootMargin, once });
  const handlers = onOpen ? {
    onPointerDown: (event) => { down.current = { x: event.clientX, y: event.clientY }; },
    onClick: (event) => {
      const start = down.current;
      down.current = null;
      if (event.target.closest("button, a, input, select")) return;
      if (start && Math.hypot(event.clientX - start.x, event.clientY - start.y) > 5) return;
      onOpen();
    },
  } : {};
  return <div ref={ref} className={className} {...handlers}>{near ? children : placeholder}</div>;
}
