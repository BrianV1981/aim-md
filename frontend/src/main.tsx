import React from "react";
import ReactDOM from "react-dom/client";
import { App } from "./App";
import { MatrixScrambleProvider } from "./theme/scramble";
import "./styles.css";

if ("serviceWorker" in navigator && import.meta.env.PROD) {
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
