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

export default function LazyMount({ className = "", placeholder = null, rootMargin, once = false, children }) {
  const ref = useRef(null);
  const near = useNearScreen(ref, { rootMargin, once });
  return <div ref={ref} className={className}>{near ? children : placeholder}</div>;
}
