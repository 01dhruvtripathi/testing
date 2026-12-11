"use client";
import * as React from "react";
import * as SliderPrimitive from "@radix-ui/react-slider";
import { cn } from "@/lib/utils";

export function Slider({
  value, onValueChange, min = 0, max = 100, step = 1, className,
}: {
  value: number[]; onValueChange: (v: number[]) => void; min?: number; max?: number; step?: number; className?: string;
}) {
  return (
    <SliderPrimitive.Root
      value={value} onValueChange={onValueChange} min={min} max={max} step={step}
      className={cn("relative flex h-5 w-full touch-none items-center", className)}
    >
      <SliderPrimitive.Track className="relative h-1 w-full grow rounded-full bg-white/10">
        <SliderPrimitive.Range className="absolute h-full rounded-full bg-[var(--color-accent)]" />
      </SliderPrimitive.Track>
      {value.map((_, i) => (
        <SliderPrimitive.Thumb
          key={i}
          className="block size-3.5 rounded-full border-2 border-[var(--color-accent)] bg-[var(--color-bg)] focus-ring"
        />
      ))}
    </SliderPrimitive.Root>
  );
}
