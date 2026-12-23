import type { Metadata } from "next";
import CollabRoomClient from "./CollabRoomClient";

interface PageProps {
  params: Promise<{ code: string }>;
  searchParams: Promise<{ t?: string }>;
}

export async function generateMetadata({ params, searchParams }: PageProps): Promise<Metadata> {
  const { code } = await params;
  const { t } = await searchParams;
  const apiBase = process.env.INTERNAL_API_URL || "http://127.0.0.1:8000";

  try {
    const query = t ? `?t=${encodeURIComponent(t)}` : "";
    const resp = await fetch(`${apiBase}/api/v1/g/${encodeURIComponent(code)}/public${query}`, {
      cache: "no-store",
    });
    if (resp.ok) {
      const pub = (await resp.json()) as {
        title: string;
        participants_count: number;
        cuisine_keywords: string[];
      };
      const kw = pub.cuisine_keywords.length ? ` · ${pub.cuisine_keywords.join("/")}` : "";
      const title = `邀请你加入「${pub.title}」｜碰个面`;
      const description = `当前已有 ${pub.participants_count} 人加入${kw}。免注册私下填写出发站与预算，不向他人公开。`;
      return {
        title,
        description,
        openGraph: { title, description, type: "website" },
      };
    }
  } catch {
    // Safe fallback when backend is unreachable during build/preview.
  }

  return {
    title: "加入这次聚餐｜碰个面",
    description: "免注册填写附近地铁站与偏好，不向他人公开地址和预算。",
    openGraph: {
      title: "加入这次聚餐｜碰个面",
      description: "免注册填写附近地铁站与偏好，不向他人公开地址和预算。",
      type: "website",
    },
  };
}

export default async function CollabRoomPage({ params, searchParams }: PageProps) {
  const { code } = await params;
  const { t } = await searchParams;
  return <CollabRoomClient shareCode={code} inviteToken={t || ""} />;
}
