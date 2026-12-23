import Link from "next/link";
import { ArrowRight, Clock, ShieldCheck, Sparkles, Users } from "lucide-react";

export default function HomePage() {
  return (
    <div className="space-y-8 pt-6 sm:pt-12">
      <section className="space-y-4 text-center">
        <div className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-3 py-1 text-xs font-medium text-accent">
          你们负责见面，剩下的交给我
        </div>
        <h1 className="text-3xl font-bold tracking-tight text-ink sm:text-4xl">
          大家从哪儿出发，想几点见？
        </h1>
        <p className="mx-auto max-w-md text-sm leading-relaxed text-muted">
          把出发时间、实际路程、预算和忌口放在一起算清楚。临时有人加班或压低预算，只更新受影响的条件，给群里一个具体可表态的选择。
        </p>

        <div className="flex flex-col justify-center gap-3 pt-4 sm:flex-row">
          <Link
            href="/new"
            className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-2xl bg-accent px-7 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-accent-hover"
          >
            发起约饭
            <ArrowRight className="h-4 w-4" />
          </Link>
          <Link
            href="/demo"
            className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-2xl border border-line bg-white px-7 py-3 text-sm font-semibold text-ink shadow-card transition hover:border-accent hover:text-accent"
          >
            <Sparkles className="h-4 w-4 text-accent" />
            试试三人晚餐
          </Link>
        </div>
      </section>

      <section className="rounded-2xl border border-line bg-white p-5 text-center shadow-card">
        <p className="text-xs text-muted">不再在群里反复追问“去哪儿都行”</p>
        <p className="mt-1.5 text-base font-bold text-ink">
          “晚 5 分钟开饭，还是把人均预算提高 16 元？”
        </p>
      </section>

      <section className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-2xl border border-line bg-white p-4 shadow-card">
          <Users className="h-5 w-5 text-accent" />
          <h2 className="mt-2.5 text-sm font-bold text-ink">别让一个人横穿城市</h2>
          <p className="mt-1 text-xs leading-relaxed text-muted">
            默认优先缩短最远那位朋友的路程，也可随时切换为合计最短或照顾特定成员。
          </p>
        </div>
        <div className="rounded-2xl border border-line bg-white p-4 shadow-card">
          <ShieldCheck className="h-5 w-5 text-emerald-600" />
          <h2 className="mt-2.5 text-sm font-bold text-ink">隐私与透明两全</h2>
          <p className="mt-1 text-xs leading-relaxed text-muted">
            不用填家庭住址，也不公开个人预算和备注；团内只展示预计耗时与到达时间。
          </p>
        </div>
        <div className="rounded-2xl border border-line bg-white p-4 shadow-card">
          <Clock className="h-5 w-5 text-amber-600" />
          <h2 className="mt-2.5 text-sm font-bold text-ink">临时变化马上重算</h2>
          <p className="mt-1 text-xs leading-relaxed text-muted">
            谁晚出发、改预算、天气变差，程序即时复算冲突与最小改动方案，由大家拍板。
          </p>
        </div>
      </section>
    </div>
  );
}
