import { forwardRef } from "react";

export const LiquidGlassButton = forwardRef(function LiquidGlassButton(
  { children, className = "", as: Component = "button", ...props },
  ref,
) {
  return (
    <Component
      ref={ref}
      className={`liquid-glass-button ${className}`.trim()}
      {...props}
    >
      <span className="liquid-glass-highlight" />
      <span className="liquid-glass-content">{children}</span>
    </Component>
  );
});
