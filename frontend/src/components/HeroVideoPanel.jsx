import { useEffect, useRef, useState } from "react";

export default function HeroVideoPanel() {
  const panelRef = useRef(null);
  const videoRef = useRef(null);
  const [reducedMotion, setReducedMotion] = useState(() =>
    window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );

  useEffect(() => {
    const preference = window.matchMedia("(prefers-reduced-motion: reduce)");
    const updatePreference = () => setReducedMotion(preference.matches);
    preference.addEventListener("change", updatePreference);
    return () => preference.removeEventListener("change", updatePreference);
  }, []);

  useEffect(() => {
    const panel = panelRef.current;
    const video = videoRef.current;
    if (!panel || !video) return undefined;

    let inView = false;
    const syncPlayback = () => {
      if (reducedMotion || !inView) {
        video.pause();
        return;
      }
      video.play().catch(() => {});
    };
    const observer = new IntersectionObserver(([entry]) => {
      inView = entry.isIntersecting;
      syncPlayback();
    }, { threshold: 0.15 });
    observer.observe(panel);
    syncPlayback();

    return () => {
      observer.disconnect();
      video.pause();
    };
  }, [reducedMotion]);

  return (
    <div className="hero-video-panel" ref={panelRef}>
      <video
        ref={videoRef}
        src="/video/hero-loop.mp4"
        poster="/video/hero-poster.jpg"
        autoPlay={!reducedMotion}
        muted
        loop
        playsInline
        preload="metadata"
        aria-label="Drug Design molecular visualization"
      />
      <div className="hero-video-gradient" aria-hidden="true" />
    </div>
  );
}
