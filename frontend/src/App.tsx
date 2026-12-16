import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import AppShell from "./components/layout/AppShell";
import AskPage from "./pages/AskPage";
import BusinessDetailsPage from "./pages/BusinessDetailsPage";
import SearchResultsPage from "./pages/SearchResultsPage";

function ChatRedirect() {
  const loc = useLocation();
  return (
    <Navigate
      to={{ pathname: "/", search: loc.search, hash: loc.hash }}
      replace
      state={loc.state}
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
