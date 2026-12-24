import { Suspense, lazy } from "react";
import { Link, Route, Routes } from "react-router-dom";
import { Spinner } from "./components/common/ui";
import SignInGate from "./components/layout/SignInGate";
import ProjectLayout from "./components/layout/ProjectLayout";
import Architecture from "./pages/Architecture";
import Findings from "./pages/Findings";
import Home from "./pages/Home";
import Overview from "./pages/Overview";
import Progress from "./pages/Progress";
import Recommendations from "./pages/Recommendations";
import Report from "./pages/Report";
import Stack from "./pages/Stack";
import Structure from "./pages/Structure";
import Suggestions from "./pages/Suggestions";

const Chat = lazy(() => import("./pages/Chat"));      // brings the Markdown and highlighting libraries

export default function App() {
  return (
    <SignInGate><Routes>
      <Route index element={<Home />} />
      <Route path="projects/:id/progress" element={<Progress />} />
      <Route path="projects/:id" element={<ProjectLayout />}>
        <Route index element={<Overview />} />
        <Route path="chat" element={<Suspense fallback={<Spinner />}><Chat /></Suspense>} />
        <Route path="architecture" element={<Architecture />} />
        <Route path="stack" element={<Stack />} />
        <Route path="structure" element={<Structure />} />
        <Route path="findings" element={<Findings />} />
        <Route path="recommendations" element={<Recommendations />} />
        <Route path="suggestions" element={<Suggestions />} />
        <Route path="report" element={<Report />} />
      </Route>
      <Route path="*" element={
        <div className="grid min-h-screen place-items-center text-center">
          <div><h1 className="text-lg font-semibold">Page not found</h1><Link to="/" className="mt-2 inline-block text-sm text-accent hover:underline">Back to RepoMind</Link></div>
        </div>
      } />
    </Routes></SignInGate>
  );
}
