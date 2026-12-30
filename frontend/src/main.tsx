import React from "react";
import ReactDOM from "react-dom/client";
import { App } from "./App";
import { MatrixScrambleProvider } from "./theme/scramble";
import "./styles.css";

const isTauriDesktop =
  typeof window !== "undefined" &&
  Boolean((window as unknown as { __AIM_MD_DAEMON_URL__?: string }).__AIM_MD_DAEMON_URL__);

if ("serviceWorker" in navigator && import.meta.env.PROD && !isTauriDesktop) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <MatrixScrambleProvider>
      <App />
    </MatrixScrambleProvider>
  </React.StrictMode>
);
