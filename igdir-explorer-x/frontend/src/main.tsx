import { createRoot } from "react-dom/client";
import { App } from "@/app/App";
import "./index.css";

if (__WEB__) (await import("@/web/start")).start();
createRoot(document.getElementById("root")!).render(<App />);
