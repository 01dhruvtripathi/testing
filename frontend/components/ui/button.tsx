"use client";
import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-xl text-sm font-medium transition-all focus-ring disabled:pointer-events-none disabled:opacity-45 [&_svg]:size-4 [&_svg]:shrink-0 active:translate-y-px",
  {
    variants: {
      variant: {
        default:
          "bg-[var(--color-accent)] text-white shadow-[0_10px_30px_-12px_rgba(91,140,255,.9)] hover:bg-[#6d99ff]",
        success:
          "bg-[var(--color-accent-2)] text-[#04231b] font-semibold hover:brightness-110 shadow-[0_10px_30px_-14px_rgba(34,211,166,.9)]",
        secondary:
          "bg-[var(--color-panel-2)] text-[var(--color-ink)] border border-[var(--color-line)] hover:bg-[#182131]",
        ghost: "text-[var(--color-muted)] hover:text-[var(--color-ink)] hover:bg-white/5",
        outline:
          "border border-[var(--color-line)] text-[var(--color-ink)] hover:border-[#31405a] hover:bg-white/[0.03]",
        danger: "bg-[var(--color-danger)]/15 text-[var(--color-danger)] border border-[var(--color-danger)]/30 hover:bg-[var(--color-danger)]/25",
      },
      size: {
        default: "h-10 px-4",
        sm: "h-8 px-3 text-xs rounded-lg",
        lg: "h-12 px-6 text-[15px]",
        icon: "h-9 w-9",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return <Comp className={cn(buttonVariants({ variant, size, className }))} ref={ref} {...props} />;
  }
);
Button.displayName = "Button";
export { buttonVariants };
