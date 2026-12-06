import React from "react";
import "./lib/toastDedupe";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { initTheme } from "./controllers/theme";
import { installPlanNotice } from "./controllers/planGate";
import { installApiSession } from "./controllers/apiSession";
import { APP_FAVICON } from "./config/appConfig";
import { schoolDisplayName } from "./lib/schoolProfile";

// Tailwind is now compiled at build time via @tailwindcss/vite (see
import "./css/theme.css";
import "./css/field-theme.css";
// Self-hosted from the bootstrap-icons npm package (already a dependency
import "bootstrap-icons/font/bootstrap-icons.css";

installApiSession();
initTheme();
installPlanNotice();

// TITLE
document.title = schoolDisplayName();

// FAVICON
const setFavicon = (iconUrl) => {
  let link = document.querySelector("link[rel~='icon']");

  if (!link) {
    link = document.createElement("link");
    link.rel = "icon";
    document.head.appendChild(link);
  }

  link.href = iconUrl;
};

setFavicon(APP_FAVICON);

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>
);