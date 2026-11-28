import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError, UnauthorizedError } from "./api";
import { AuthProvider, useAuth } from "./auth";
import { AboutPage } from "./components/AboutPage";
import { AppShell } from "./components/AppShell";
import { BrandPage } from "./components/BrandPage";
import { BrandsPage } from "./components/BrandsPage";
import { ComparePage } from "./components/ComparePage";
import { CrosstabPage } from "./components/CrosstabPage";
import { DataPage } from "./components/DataPage";
import { DevelopersPage } from "./components/DevelopersPage";
import { InsightsPage } from "./components/InsightsPage";
import { MarketPage } from "./components/MarketPage";
import { VerbatimsPage } from "./components/VerbatimsPage";
import { VersusPage } from "./components/VersusPage";
import { Dashboard } from "./components/Dashboard";
import { Login } from "./components/Login";
import { SavedPage } from "./components/SavedPage";
import { SwitchingPage } from "./components/SwitchingPage";
import { SystemPage } from "./components/SystemPage";
import { useMeta } from "./hooks";
import { linkProps, useLocation } from "./router";

/** Which page to show for the current address. */
function Pages() {
  const { path } = useLocation();
  const meta = useMeta();
  if (meta.error) {
    return <p className="card text-sm text-red-600 dark:text-red-400">Couldn't reach the API. The free server may be waking up; reload in a minute.</p>;
  }
  if (!meta.data) return <p className="muted p-4 text-sm">Loading… (the free server can take a minute to wake up)</p>;

  const brand = path.match(/^\/brands\/([a-z0-9-]+)\/?$/);
  if (path === "/") return <Dashboard meta={meta.data} />;
  if (path === "/brands" || path === "/brands/") return <BrandsPage meta={meta.data} />;
  if (brand) return <BrandPage key={brand[1]} meta={meta.data} slug={brand[1]} />;
  if (path === "/compare") return <ComparePage meta={meta.data} />;
  if (path === "/crosstab") return <CrosstabPage meta={meta.data} />;
  if (path === "/comments") return <VerbatimsPage meta={meta.data} />;
  if (path === "/versus") return <VersusPage meta={meta.data} />;
  if (path === "/market") return <MarketPage meta={meta.data} />;
  if (path === "/insights") return <InsightsPage meta={meta.data} />;
  if (path === "/switching") return <SwitchingPage meta={meta.data} />;
  if (path === "/system") return <SystemPage />;
  if (path === "/developers") return <DevelopersPage />;
  if (path === "/data") return <DataPage meta={meta.data} />;
  if (path === "/saved") return <SavedPage />;
  return (
    <p className="card text-sm">
      Page not found. <a {...linkProps("/")} className="link">Back to the dashboard</a>
    </p>
  );
}

function Root() {
  const { token, logout } = useAuth();
  const { path } = useLocation();
  const [queryClient] = useState(
    () =>
      new QueryClient({
        // Any request rejected as unauthorised (expired or revoked token)
        // signs the user out, which shows the login form again.
        queryCache: new QueryCache({
          onError: (error) => {
            if (error instanceof UnauthorizedError) logout();
          },
        }),
        defaultOptions: {
          queries: {
            staleTime: 60_000,
            // Retrying a 400 or 401 can't succeed; only retry network hiccups.
            retry: (count, error) =>
              !(error instanceof UnauthorizedError || error instanceof ApiError) && count < 2,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      {path === "/about" ? (
        <AboutPage />
      ) : token ? (
        <AppShell>
          <Pages />
        </AppShell>
      ) : (
        <Login />
      )}
    </QueryClientProvider>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Root />
    </AuthProvider>
  );
}
