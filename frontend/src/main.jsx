import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, useLocation, useNavigate } from "react-router-dom";
import DrugDesignApp from "./DrugDesignApp.jsx";
import "./index.css";

const PAGE_BY_PATH = {
  "/": "overview",
  "/predict": "screening",
  "/proteins": "targets",
  "/compounds": "compounds",
  "/activities": "bioactivity",
  "/admet": "admet",
  "/evaluation": "evaluation",
  "/api-reference": "api",
};

const PATH_BY_PAGE = {
  overview: "/",
  screening: "/predict",
  targets: "/proteins",
  compounds: "/compounds",
  bioactivity: "/activities",
  admet: "/admet",
  evaluation: "/evaluation",
  api: "/api-reference",
};

function RoutedDrugDesignApp() {
  const location = useLocation();
  const navigate = useNavigate();
  const path = location.pathname;
  const page = PAGE_BY_PATH[path]
    || (path.startsWith("/proteins/") ? "targets" : null)
    || (path.startsWith("/compounds/") ? "compounds" : null)
    || "overview";

  return (
    <DrugDesignApp
      page={page}
      onNavigate={(nextPage) => navigate(PATH_BY_PAGE[nextPage] || "/")}
    />
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <RoutedDrugDesignApp />
    </BrowserRouter>
  </React.StrictMode>
);
