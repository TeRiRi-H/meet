"use client";

import Link from "next/link";
import { MapPin, Sparkles, UserCheck } from "lucide-react";

export function TopNav() {
  return (
    <header className="sticky top-0 z-30 border-b border-line bg-canvas/90 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-2xl items-center justify-between px-4">
        <Link href="/" className="flex items-center gap-2 font-semibold text-ink">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-accent text-white">
            <MapPin className="h-4 w-4" />
          </span>
          <span className="text-base tracking-tight">碰个面</span>
        </Link>
        <nav className="flex items-center gap-2 text-sm">
          <Link
            href="/demo"
            className="inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-muted transition hover:bg-white hover:text-ink"
          >
            <Sparkles className="h-3.5 w-3.5" />
            体验局
          </Link>
          <Link
            href="/memory"
            className="inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-muted transition hover:bg-white hover:text-ink"
          >
            <UserCheck className="h-3.5 w-3.5" />
            记忆
          </Link>
        </nav>
      </div>
    </header>
  );
}
