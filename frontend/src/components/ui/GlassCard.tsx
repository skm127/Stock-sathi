import React from "react";
import { cn } from "@/lib/utils";

interface GlassCardProps extends React.HTMLAttributes<HTMLDivElement> {
  subtle?: boolean;
  solid?: boolean;
}

export function GlassCard({
  className,
  subtle = false,
  solid = false,
  children,
  ...props
}: GlassCardProps) {
  return (
    <div
      className={cn(
        solid ? "surface-solid" : subtle ? "glass-subtle" : "glass",
        "transition-colors duration-150",
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}
