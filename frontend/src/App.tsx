import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import AppShell from "./components/layout/AppShell";
import { redirectedAskLocation } from "./lib/askFace";
import AskPage from "./pages/AskPage";
import BusinessDetailsPage from "./pages/BusinessDetailsPage";
import SearchResultsPage from "./pages/SearchResultsPage";

function ChatRedirect() {
  const loc = useLocation();
  const next = redirectedAskLocation({
    pathname: loc.pathname,
    search: loc.search,
    hash: loc.hash,
    state: loc.state,
  });
  return (
    <Navigate
      to={{ pathname: next.pathname, search: next.search, hash: next.hash }}
      replace
      state={next.state}
    />
  );
}

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="/" element={<AskPage />} />
        <Route path="/search" element={<SearchResultsPage />} />
        <Route path="/chat" element={<ChatRedirect />} />
        <Route path="/business/:id" element={<BusinessDetailsPage />} />
      </Route>
    </Routes>
  );
}
