import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { api } from "@/api/client";
import { Layout } from "@/components/Layout";
import { useAutoSync } from "@/hooks/useAutoSync";
import type { AppLang } from "@/lib/i18n";
import {
  DuesPage,
  EmployeeStockPage,
  LoginPage,
  MySalesPage,
  SlowStockPage,
} from "@/pages/ExtraPages";
import { FestiveTimelinePage } from "@/pages/FestiveTimelinePage";
import { MoneyPlannerPage } from "@/pages/MoneyPlannerPage";
import { PriceWatchPage } from "@/pages/PriceWatchPage";
import { ProductDetailPage } from "@/pages/ProductDetailPage";
import { TestReportPage } from "@/pages/TestReportPage";
import { TimeMachinePage } from "@/pages/TimeMachinePage";
import { TodayPage } from "@/pages/TodayPage";
import { UploadPage } from "@/pages/UploadPage";
import { WhatsAppBotPage } from "@/pages/WhatsAppBotPage";
import type { QualityReport, ShopProfile, UserRole } from "@/types";

export default function App() {
  const [isSignedIn, setIsSignedIn] = React.useState<boolean>(() => {
    try {
      return sessionStorage.getItem("stocksaathi_signed_in") === "1";
    } catch {
      return true;
    }
  });
  const [role, setRole] = React.useState<UserRole>("owner");
  const [lang, setLang] = React.useState<AppLang>("en");
  const [simpleMode, setSimpleMode] = React.useState<boolean>(false);
  const [quality, setQuality] = React.useState<QualityReport | null>(null);
  const [profile, setProfile] = React.useState<ShopProfile | null>(null);

  const handleAuthenticated = () => {
    try {
      sessionStorage.setItem("stocksaathi_signed_in", "1");
    } catch {
      // Ignore restricted storage
    }
    setIsSignedIn(true);
  };

  const handleSignOut = () => {
    try {
      sessionStorage.removeItem("stocksaathi_signed_in");
    } catch {
      // Ignore
    }
    setIsSignedIn(false);
  };

  const refreshShell = React.useCallback(() => {
    api
      .getQuality()
      .then((q) => setQuality(q))
      .catch(() => setQuality(null));
    api
      .getProfile()
      .then((p) => {
        setProfile(p);
      })
      .catch(() => setProfile(null));
  }, []);

  React.useEffect(() => {
    refreshShell();
  }, [refreshShell]);

  useAutoSync(refreshShell);

  if (!isSignedIn) {
    return (
      <BrowserRouter basename={import.meta.env.BASE_URL}>
        <Routes>
          <Route
            path="*"
            element={
              <LoginPage
                standalone
                role={role}
                profile={profile}
                onRoleChange={setRole}
                onAuthenticated={handleAuthenticated}
                onProfileSaved={refreshShell}
              />
            }
          />
        </Routes>
      </BrowserRouter>
    );
  }

  return (
    <BrowserRouter basename={import.meta.env.BASE_URL}>
      <Layout
        role={role}
        onRoleChange={setRole}
        lang={lang}
        onLangChange={setLang}
        simpleMode={simpleMode}
        onSimpleModeChange={setSimpleMode}
        datasetName={quality?.dataset_name ?? null}
        profile={profile}
        onSignOut={handleSignOut}
      >
        <Routes>
          <Route
            path="/"
            element={
              role === "employee" ? (
                <Navigate to="/employee-stock" replace />
              ) : (
                <TodayPage
                  lang={lang}
                  simpleMode={simpleMode}
                  onDatasetReady={refreshShell}
                />
              )
            }
          />
          <Route
            path="/upload"
            element={
              <UploadPage
                quality={quality}
                onDatasetLoaded={(report) => setQuality(report)}
              />
            }
          />
          <Route path="/planner" element={<MoneyPlannerPage lang={lang} />} />
          <Route path="/whatsapp-bot" element={<WhatsAppBotPage />} />
          <Route path="/festivals" element={<FestiveTimelinePage lang={lang} />} />
          <Route path="/price-watch" element={<PriceWatchPage lang={lang} />} />
          <Route path="/time-machine" element={<TimeMachinePage lang={lang} />} />
          <Route path="/test-report" element={<TestReportPage />} />
          <Route path="/products/:id" element={<ProductDetailPage />} />
          <Route path="/sales" element={<MySalesPage lang={lang} />} />
          <Route path="/slow-stock" element={<SlowStockPage />} />
          <Route path="/dues" element={<DuesPage />} />
          <Route path="/employee-stock" element={<EmployeeStockPage lang={lang} />} />
          <Route
            path="/login"
            element={
              <LoginPage
                role={role}
                profile={profile}
                onRoleChange={setRole}
                onAuthenticated={handleAuthenticated}
                onProfileSaved={refreshShell}
              />
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
}
