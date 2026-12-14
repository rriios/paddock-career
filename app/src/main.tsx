import React from "react";
import ReactDOM from "react-dom/client";
import "@fontsource/inter/400.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/barlow-condensed/700-italic.css";
import "@fontsource/barlow-condensed/800.css";
import "@fontsource/barlow-condensed/800-italic.css";
import "@fontsource/barlow-condensed/900-italic.css";
import "./styles.css";
import App from "./App";
import Overlay from "./pages/Overlay";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { isTauri } from "./lib/native";

// a janela do overlay carrega o mesmo bundle; no navegador (dev) use #/overlay
const isOverlay = isTauri()
  ? getCurrentWindow().label === "overlay"
  : window.location.hash.startsWith("#/overlay");
if (isOverlay) document.body.classList.add("overlay-mode");

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>{isOverlay ? <Overlay /> : <App />}</React.StrictMode>,
);
