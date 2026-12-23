import type { Metadata, Viewport } from "next";
import { TopNav } from "@/components/TopNav";
import "./globals.css";

export const metadata: Metadata = {
  title: "碰个面｜多人聚餐决策助手",
  description: "你们负责见面，剩下的交给我。把出发时间、路程、预算和口味放在一起考虑。",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#FAF8F5",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body className="min-h-screen bg-canvas text-ink">
        <TopNav />
        <main className="mx-auto max-w-2xl px-4 pb-20 pt-6">{children}</main>
      </body>
    </html>
  );
}
