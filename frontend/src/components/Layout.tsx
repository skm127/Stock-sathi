import React from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  CalendarHeart,
  Clock3,
  Eye,
  FileCheck2,
  Globe,
  IndianRupee,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareShare,
  Package,
  PauseCircle,
  Scale,
  ShieldCheck,
  Smartphone,
  Table2,
  Upload,
  UserCheck,
  Wallet,
  X,
} from "lucide-react";
import { api } from "@/api/client";
import { useAutoSync } from "@/hooks/useAutoSync";
import { UI_LABELS, type AppLang } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { NotificationItem, ShopProfile, UserRole } from "@/types";

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  badge?: string;
  ownerOnly?: boolean;
  employeeVisible?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Today", icon: LayoutDashboard, ownerOnly: true },
  { to: "/upload", label: "Upload & Health", icon: Upload, ownerOnly: true },
  { to: "/planner", label: "Money Planner", icon: Wallet, ownerOnly: true },
  { to: "/whatsapp-bot", label: "WhatsApp Bot", icon: MessageSquareShare, ownerOnly: true },
  { to: "/festivals", label: "Festive Prep", icon: CalendarHeart, ownerOnly: true },
  { to: "/price-watch", label: "Price Watch", icon: Scale, ownerOnly: true },
  { to: "/time-machine", label: "Time Machine", icon: Clock3, ownerOnly: true },
  { to: "/test-report", label: "Test Report", icon: FileCheck2, ownerOnly: true },
  { to: "/sales", label: "My Sales", icon: BarChart3, ownerOnly: true },
  { to: "/slow-stock", label: "Slow & Expiry", icon: PauseCircle, ownerOnly: true },
  { to: "/dues", label: "Market Dues", icon: IndianRupee, ownerOnly: true },
  { to: "/employee-stock", label: "Floor Stock", icon: Smartphone, employeeVisible: true },
];

export function Layout({
  role,
  onRoleChange,
  lang,
  onLangChange,
  simpleMode,
  onSimpleModeChange,
  datasetName,
  profile,
  onSignOut,
  children,
}: {
  role: UserRole;
  onRoleChange: (role: UserRole) => void;
  lang: AppLang;
  onLangChange: (lang: AppLang) => void;
  simpleMode: boolean;
  onSimpleModeChange: (simple: boolean) => void;
  datasetName: string | null;
  profile?: ShopProfile | null;
  onSignOut?: () => void;
  children: React.ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = React.useState(false);
  const [notifOpen, setNotifOpen] = React.useState(false);
  const [notifications, setNotifications] = React.useState<NotificationItem[]>([]);
  const [runningAgent, setRunningAgent] = React.useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  const loadNotifications = React.useCallback(() => {
    if (role === "owner" && datasetName) {
      api
        .getNotifications()
        .then(setNotifications)
        .catch(() => setNotifications([]));
    }
  }, [role, datasetName]);

  React.useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  useAutoSync(loadNotifications);

  const handleRunAgent = async () => {
    setRunningAgent(true);
    try {
      const res = await api.runAgentCheck();
      setNotifications(res.notifications);
      setNotifOpen(true);
    } catch {
      // Ignore if dataset not loaded yet
    } finally {
      setRunningAgent(false);
    }
  };

  const visibleNav = NAV_ITEMS.filter((item) =>
    role === "owner" ? true : Boolean(item.employeeVisible)
  );

  const handleRoleToggle = (nextRole: UserRole) => {
    onRoleChange(nextRole);
    if (nextRole === "employee" && location.pathname !== "/employee-stock") {
      navigate("/employee-stock");
    } else if (nextRole === "owner" && location.pathname === "/employee-stock") {
      navigate("/");
    }
  };

  return (
    <div className="relative min-h-screen bg-[#0B0D12] text-[#F4F5F7]">
      {/* Two soft blurred ambient background glows per UI spec */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed -top-40 -left-32 h-[30rem] w-[30rem] rounded-full bg-[#5EEAD4]/[0.08] blur-[130px]"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none fixed -bottom-44 -right-32 h-[32rem] w-[32rem] rounded-full bg-sky-400/[0.06] blur-[140px]"
      />

      <div className="relative z-10 flex min-h-screen">
        {/* Desktop Sidebar */}
        <aside className="hidden w-64 shrink-0 flex-col border-r border-white/10 bg-[#0B0D12]/80 p-4 backdrop-blur-xl lg:flex">
          <div className="mb-6 flex items-center justify-between px-2 pt-1">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#5EEAD4]/35 bg-[#5EEAD4]/15 text-[#5EEAD4]">
                <Package className="h-4 w-4" />
              </div>
              <div>
                <span className="block text-sm font-semibold tracking-tight text-[#F4F5F7]">
                  {profile?.is_configured ? profile.shop_name : "StockSaathi"}
                </span>
                <span className="block text-[11px] text-[#5EEAD4]">
                  {profile?.state ? `${profile.state} · Auto AI` : "MSME Decision AI"}
                </span>
              </div>
            </div>
          </div>

          <nav className="flex-1 space-y-1" aria-label="Primary navigation">
            {visibleNav.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === "/"}
                  className={({ isActive }) =>
                    cn(
                      "flex items-center justify-between rounded-xl px-3 py-2.5 text-sm font-medium transition-colors duration-150",
                      isActive
                        ? "border border-[#5EEAD4]/30 bg-[#5EEAD4]/12 text-[#5EEAD4]"
                        : "border border-transparent text-[#A0A6B4] hover:bg-white/[0.05] hover:text-[#F4F5F7]"
                    )
                  }
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </span>
                </NavLink>
              );
            })}
          </nav>

          {/* Role Switch & Dataset Pill */}
          <div className="mt-6 space-y-3 border-t border-white/10 pt-4">
            <div className="glass-subtle p-3">
              <div className="mb-2 flex items-center justify-between text-[11px] uppercase tracking-wider text-[#A0A6B4]">
                <span>Active Role</span>
                <ShieldCheck className="h-3.5 w-3.5 text-[#5EEAD4]" />
              </div>
              <div className="grid grid-cols-2 gap-1 rounded-lg bg-black/40 p-1">
                <button
                  type="button"
                  onClick={() => handleRoleToggle("owner")}
                  className={cn(
                    "rounded-md px-2 py-1.5 text-xs font-medium transition-colors duration-150",
                    role === "owner"
                      ? "bg-[#5EEAD4] text-[#0B0D12]"
                      : "text-[#A0A6B4] hover:text-[#F4F5F7]"
                  )}
                >
                  Owner
                </button>
                <button
                  type="button"
                  onClick={() => handleRoleToggle("employee")}
                  className={cn(
                    "rounded-md px-2 py-1.5 text-xs font-medium transition-colors duration-150",
                    role === "employee"
                      ? "bg-[#5EEAD4] text-[#0B0D12]"
                      : "text-[#A0A6B4] hover:text-[#F4F5F7]"
                  )}
                >
                  Employee
                </button>
              </div>
            </div>

            <div className="flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.04] px-3 py-2 text-xs">
              <Activity
                className={cn(
                  "h-3.5 w-3.5 shrink-0",
                  datasetName ? "text-[#34D399]" : "text-[#A0A6B4]"
                )}
              />
              <span className="truncate text-[#A0A6B4]">
                {datasetName ? datasetName : "No dataset loaded"}
              </span>
            </div>
          </div>
        </aside>

        {/* Main Content */}
        <div className="flex min-w-0 flex-1 flex-col">
          {/* Mobile & Top Bar */}
          <header className="sticky top-0 z-20 flex items-center justify-between border-b border-white/10 bg-[#0B0D12]/80 px-4 py-3 backdrop-blur-xl lg:px-8">
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileOpen((v) => !v)}
                className="rounded-lg border border-white/10 bg-white/[0.05] p-2 text-[#F4F5F7] lg:hidden"
                aria-label="Toggle menu"
              >
                {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
              </button>
              <div className="flex items-center gap-2 lg:hidden">
                <Package className="h-4 w-4 text-[#5EEAD4]" />
                <span className="text-sm font-semibold">StockSaathi</span>
              </div>
              <div className="hidden items-center gap-2 text-xs text-[#A0A6B4] lg:flex">
                <span className="inline-block h-1.5 w-1.5 rounded-full bg-[#34D399]" />
                <span>
                  {role === "owner"
                    ? `${profile?.shop_name ?? "Shop"} (${profile?.state ?? "Odisha"}) · Live Auto-Sync Active`
                    : "Employee Floor Mode · Costs, margins & dues hidden"}
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {role === "owner" ? (
                <>
                  <button
                    type="button"
                    onClick={handleRunAgent}
                    disabled={runningAgent || !datasetName}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[#5EEAD4]/35 bg-[#5EEAD4]/10 px-3 py-1.5 text-xs font-medium text-[#5EEAD4] transition-colors duration-150 hover:bg-[#5EEAD4]/20 disabled:opacity-45"
                  >
                    <Bot className="h-3.5 w-3.5" />
                    <span>{runningAgent ? "Checking..." : "Run check now"}</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setNotifOpen((v) => !v)}
                    aria-label="Toggle notifications"
                    className="relative inline-flex items-center justify-center rounded-xl border border-white/10 bg-white/[0.05] p-2 text-[#F4F5F7] transition-colors duration-150 hover:bg-white/[0.1]"
                  >
                    <Bell className="h-3.5 w-3.5" />
                    {notifications.length > 0 ? (
                      <span className="absolute -top-1 -right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#5EEAD4] px-1 text-[10px] font-bold text-[#0B0D12] tabular">
                        {notifications.length}
                      </span>
                    ) : null}
                  </button>

                  <button
                    type="button"
                    onClick={() => onSimpleModeChange(!simpleMode)}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-medium transition-colors duration-150",
                    simpleMode
                      ? "border-[#5EEAD4]/40 bg-[#5EEAD4]/15 text-[#5EEAD4]"
                      : "border-white/10 bg-white/[0.05] text-[#A0A6B4] hover:text-[#F4F5F7]"
                  )}
                >
                  {simpleMode ? (
                    <>
                      <Eye className="h-3.5 w-3.5" />
                      <span>{UI_LABELS[lang].simpleView}</span>
                    </>
                  ) : (
                    <>
                      <Table2 className="h-3.5 w-3.5" />
                      <span>{UI_LABELS[lang].detailedView}</span>
                    </>
                  )}
                </button>
                </>
              ) : null}

              <div className="inline-flex items-center gap-0.5 rounded-xl border border-white/10 bg-white/[0.04] p-0.5 text-[11px]">
                <Globe className="mx-1.5 h-3.5 w-3.5 text-[#A0A6B4]" />
                {(
                  [
                    { code: "en", label: "EN" },
                    { code: "hi", label: "हिन्दी" },
                    { code: "or", label: "ଓଡ଼ିଆ" },
                  ] as const
                ).map((l) => (
                  <button
                    key={l.code}
                    type="button"
                    onClick={() => onLangChange(l.code)}
                    className={cn(
                      "rounded-lg px-2 py-1 transition-colors duration-150",
                      lang === l.code
                        ? "bg-[#5EEAD4] font-semibold text-[#0B0D12]"
                        : "text-[#A0A6B4] hover:text-[#F4F5F7]"
                    )}
                  >
                    {l.label}
                  </button>
                ))}
              </div>

              <NavLink
                to="/login"
                className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.05] px-3 py-1.5 text-xs font-medium text-[#F4F5F7] transition-colors duration-150 hover:bg-white/[0.1]"
              >
                <UserCheck className="h-3.5 w-3.5 text-[#5EEAD4]" />
                <span>
                  {role === "owner"
                    ? profile?.is_configured
                      ? profile.owner_name
                      : "Owner Login"
                    : "Employee"}
                </span>
              </NavLink>
              {onSignOut ? (
                <button
                  type="button"
                  onClick={onSignOut}
                  aria-label="Sign out"
                  title="Sign out to Login screen"
                  className="inline-flex items-center gap-1 rounded-xl border border-white/10 bg-white/[0.04] px-2.5 py-1.5 text-xs text-[#A0A6B4] transition-colors duration-150 hover:border-[#F87171]/40 hover:text-[#F87171]"
                >
                  <LogOut className="h-3.5 w-3.5" />
                </button>
              ) : null}
            </div>
          </header>

          {/* Agent Notifications Drawer */}
          {notifOpen && role === "owner" ? (
            <div className="border-b border-white/10 bg-[#121621]/95 px-4 py-4 backdrop-blur-xl lg:px-8">
              <div className="mx-auto max-w-7xl space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-[#5EEAD4]">
                    Autonomous Stock &amp; Dues Alerts (Drafts Only — Never Auto-Ordered)
                  </span>
                  <button
                    type="button"
                    onClick={() => setNotifOpen(false)}
                    className="text-xs text-[#A0A6B4] hover:text-[#F4F5F7]"
                  >
                    Close
                  </button>
                </div>
                {notifications.length === 0 ? (
                  <p className="text-xs text-[#A0A6B4]">
                    No alerts yet. Click &ldquo;Run check now&rdquo; after loading shop data.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                    {notifications.slice(0, 6).map((n) => (
                      <div
                        key={n.id}
                        className="rounded-xl border border-white/10 bg-white/[0.04] p-3 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[#F4F5F7]">{n.title}</span>
                          <span className="rounded bg-[#5EEAD4]/15 px-1.5 py-0.5 text-[10px] text-[#5EEAD4]">
                            {n.severity}
                          </span>
                        </div>
                        <p className="mt-1 text-[#A0A6B4]">{n.body}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ) : null}

          {/* Mobile Drawer */}
          {mobileOpen ? (
            <div className="border-b border-white/10 bg-[#0B0D12]/95 px-4 py-3 backdrop-blur-xl lg:hidden">
              <nav className="grid grid-cols-2 gap-1.5">
                {visibleNav.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.to === "/"}
                      onClick={() => setMobileOpen(false)}
                      className={({ isActive }) =>
                        cn(
                          "flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium",
                          isActive
                            ? "border border-[#5EEAD4]/30 bg-[#5EEAD4]/12 text-[#5EEAD4]"
                            : "border border-white/10 bg-white/[0.03] text-[#A0A6B4]"
                        )
                      }
                    >
                      <Icon className="h-3.5 w-3.5" />
                      <span>{item.label}</span>
                    </NavLink>
                  );
                })}
              </nav>
            </div>
          ) : null}

          <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 lg:px-8 lg:py-8">
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}
