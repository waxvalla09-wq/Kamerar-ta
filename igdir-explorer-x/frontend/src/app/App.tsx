import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { Component, type ComponentType, lazy, type LazyExoticComponent, type ReactNode, useEffect } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router";
import { ApiError } from "@/lib/api";
import { Login } from "@/pages/Login";
import { useSession } from "@/stores/session";
import { Button } from "@/ui/controls";
import { Loading, Note } from "@/ui/surface";
import { Shell } from "./Shell";

const client = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, refetchOnWindowFocus: false, retry: (n, e) => n < 2 && !(e instanceof ApiError && e.status < 500 && e.status !== 0) } },
});

const PAGES: Record<string, LazyExoticComponent<ComponentType>> = {
  "/": lazy(() => import("@/pages/Command")),
  "/laboratuvar": lazy(() => import("@/pages/lab/Lab")),
  "/kamera": lazy(() => import("@/pages/Cameras")),
  "/malzeme": lazy(() => import("@/pages/Materials")),
  "/merak5": lazy(() => import("@/pages/Merak5")),
  "/simulasyon": lazy(() => import("@/pages/Simulation")),
  "/uretim": lazy(() => import("@/pages/Guide")),
  "/uretim/parcalar": lazy(() => import("@/pages/Prints")),
  "/yazilim": lazy(() => import("@/pages/Software")),
  "/canli": lazy(() => import("@/pages/Live")),
  "/belgeler": lazy(() => import("@/pages/Documents")),
  "/sistem": lazy(() => import("@/pages/System")),
};

class Guard extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) {
    return { error };
  }
  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <div className="mx-auto max-w-[640px] p-8">
        <Note level="critical" title="Bu bölüm açılamadı" actions={<Button size="sm" onClick={() => location.reload()}>Sayfayı yenile</Button>}>
          {/webgl/i.test(error.message) ? "Tarayıcı WebGL bağlamı oluşturamadı. Donanım hızlandırmanın açık olduğunu denetleyin." : error.message}
        </Note>
      </div>
    );
  }
}

function Views() {
  const { pathname } = useLocation();
  return (
    <Guard key={pathname}>
      <Routes>
        {Object.entries(PAGES).map(([path, Page]) => (
          <Route key={path} path={path} element={<Page />} />
        ))}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Guard>
  );
}

function Gate() {
  const { status, check } = useSession();
  useEffect(() => void check(), [check]);
  useEffect(() => {
    if (status !== "active") client.clear();
  }, [status]);
  if (status === "loading") return <Loading className="h-dvh">Güvenli oturum denetleniyor</Loading>;
  return (
    <AnimatePresence mode="wait">
      {status === "active" ? (
        <motion.div key="app" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.45 }}>
          <Shell>
            <Views />
          </Shell>
        </motion.div>
      ) : (
        <motion.div key="login" exit={{ opacity: 0, scale: 1.04 }} transition={{ duration: 0.4 }}>
          <Login />
        </motion.div>
      )}
    </AnimatePresence>
  );
}

export function App() {
  return (
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <Gate />
      </BrowserRouter>
    </QueryClientProvider>
  );
}
