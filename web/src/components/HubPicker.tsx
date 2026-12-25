"use client";

import { useEffect, useRef, useState } from "react";
import { MapPin, Search } from "lucide-react";
import { api } from "@/lib/api";
import type { CityHub } from "@/lib/types";

interface HubPickerProps {
  city: string;
  cityName?: string;
  hasLocalHubs?: boolean;
  valueLabel: string;
  placeholder?: string;
  onSelect: (hub: {
    label: string;
    lng: number;
    lat: number;
    hub_id?: string;
    city_code?: string;
    adcode?: string;
  }) => void;
  onClear?: () => void;
}

export function HubPicker({
  city,
  cityName,
  hasLocalHubs = true,
  valueLabel,
  placeholder = "搜地铁站或商圈（无需填住址）",
  onSelect,
  onClear,
}: HubPickerProps) {
  const [query, setQuery] = useState(valueLabel);
  const [open, setOpen] = useState(false);
  const [results, setResults] = useState<CityHub[]>([]);
  const [source, setSource] = useState(hasLocalHubs ? "static_local" : "amap");
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setQuery(valueLabel);
  }, [valueLabel]);

  useEffect(() => {
    if (!open) return;
    if (!hasLocalHubs && query.trim().length < 2) {
      setResults([]);
      setSource("amap");
      return;
    }
    const timer = setTimeout(async () => {
      try {
        const res = await api.searchHubs(city, query);
        setResults(res.hubs);
        setSource(res.source);
      } catch {
        setResults([]);
      }
    }, 150);
    return () => clearTimeout(timer);
  }, [city, query, open, hasLocalHubs]);

  useEffect(() => {
    const onDocClick = (ev: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(ev.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const displayCity = cityName || city;

  return (
    <div ref={wrapRef} className="relative">
      <div className="flex items-center gap-2 rounded-xl border border-line bg-white px-3 py-2.5 focus-within:border-accent">
        <Search className="h-4 w-4 shrink-0 text-muted" />
        <input
          value={query}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            const nextVal = e.target.value;
            setQuery(nextVal);
            setOpen(true);
            if (nextVal !== valueLabel) onClear?.();
          }}
          placeholder={placeholder}
          className="w-full bg-transparent text-sm text-ink outline-none placeholder:text-muted/70"
        />
      </div>
      {open && (
        <div className="absolute left-0 right-0 z-20 mt-1 max-h-60 overflow-y-auto rounded-xl border border-line bg-white p-1.5 shadow-lg">
          {!hasLocalHubs && query.trim().length < 2 ? (
            <p className="px-3 py-2 text-xs text-muted">
              请输入 {displayCity} 的地铁站、商圈或地标（至少 2 个字，实时检索高德）
            </p>
          ) : results.length === 0 ? (
            <p className="px-3 py-2 text-xs text-muted">未找到匹配站点，请换个简称试试</p>
          ) : (
            results.map((hub) => (
              <button
                key={hub.id}
                type="button"
                onClick={() => {
                  setQuery(hub.name);
                  setOpen(false);
                  onSelect({
                    label: hub.name,
                    lng: hub.lng,
                    lat: hub.lat,
                    hub_id: hub.id,
                    city_code: hub.city_code || undefined,
                    adcode: hub.adcode || undefined,
                  });
                }}
                className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm hover:bg-accent-soft"
              >
                <span className="flex items-center gap-2 font-medium text-ink">
                  <MapPin className="h-3.5 w-3.5 text-accent" />
                  {hub.name}
                </span>
                <span className="text-xs text-muted">
                  {hub.lines.slice(0, 2).join("/") || hub.business_area}
                </span>
              </button>
            ))
          )}
          <div className="border-t border-line px-3 pt-1.5 pb-0.5 text-[11px] text-muted">
            {source === "static_local" ? "本地地铁商圈库 · 零配额消耗" : `实时检索来源：${source === "amap" ? "高德地图" : source}`}
          </div>
        </div>
      )}
    </div>
  );
}
