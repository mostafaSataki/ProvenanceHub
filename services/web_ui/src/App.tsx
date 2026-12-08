import { Routes, Route, Navigate, useNavigate, useLocation, useSearchParams } from 'react-router-dom';
import { Navbar } from './components/Navbar';
import { ModelCatalogPage } from './pages/ModelCatalogPage';
import { ModelDetailPage } from './pages/ModelDetailPage';
import { DatasetCatalogPage } from './pages/DatasetCatalogPage';
import { DatasetDetailPage } from './pages/DatasetDetailPage';
import { ProjectsPage } from './pages/ProjectsPage';
import { TrainingRunsPage } from './pages/TrainingRunsPage';
import { TrainingRunDetailPage } from './pages/TrainingRunDetailPage';
import { ApprovalGovernancePage } from './pages/ApprovalGovernancePage';
import { AuditTrailPage } from './pages/AuditTrailPage';
import { UserProfilePage } from './pages/UserProfilePage';
import { LoginPage } from './pages/LoginPage';
import { UserManagementPage } from './pages/UserManagementPage';
import { ProtectedRoute } from './components/ProtectedRoute';
import { useAuth } from './context/AuthContext';

export function App() {
  const navigate = useNavigate();
  const location = useLocation();
  const { isAuthenticated } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const searchTerm = searchParams.get('q') || '';

  const handleSearchChange = (term: string) => {
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (term.trim()) {
          next.set('q', term);
        } else {
          next.delete('q');
        }
        return next;
      },
      { replace: true }
    );
  };

  const isAuthPage = location.pathname === '/login' || location.pathname === '/register';

  if (isAuthPage) {
    return (
      <div className="app-container auth-mode">
        <main className="auth-main-content">
          <Routes>
            <Route
              path="/login"
              element={isAuthenticated ? <Navigate to="/models" replace /> : <LoginPage />}
            />
            <Route
              path="/register"
              element={<Navigate to="/login" replace />}
            />
            <Route path="*" element={<Navigate to="/login" replace />} />
          </Routes>
        </main>
      </div>
    );
  }

  return (
    <ProtectedRoute>
      <div className="app-container">
        <div className="main-content-wrapper">
          <Navbar searchTerm={searchTerm} onSearchChange={handleSearchChange} />
          <main className="page-content">
            <Routes>
              {/* Default Redirect to Models Catalog */}
              <Route path="/" element={<Navigate to="/models" replace />} />

              {/* Model Catalog & Detail (Hugging Face Style) */}
              <Route
                path="/models"
                element={
                  <ModelCatalogPage
                    onSelectModel={(model) =>
                      navigate(`/models/${model.id}`, { state: { model } })
                    }
                    externalSearch={searchTerm}
                  />
                }
              />
              <Route
                path="/models/:id"
                element={<ModelDetailPage onBack={() => navigate('/models')} />}
              />

              {/* Dataset Catalog & Detail */}
              <Route
                path="/datasets"
                element={
                  <DatasetCatalogPage
                    onSelectDataset={(ds) =>
                      navigate(`/datasets/${ds.id}`, { state: { dataset: ds } })
                    }
                    externalSearch={searchTerm}
                  />
                }
              />
              <Route
                path="/datasets/:id"
                element={<DatasetDetailPage onBack={() => navigate('/datasets')} />}
              />

              {/* Projects & Multi-Tenant Boundaries */}
              <Route
                path="/projects"
                element={<ProjectsPage externalSearch={searchTerm} />}
              />

              {/* Dedicated Organizational Teams & Workspaces */}
              <Route
                path="/teams"
                element={<Navigate to="/admin/users?tab=teams" replace />}
              />

              {/* Training Runs & Telemetry */}
              <Route
                path="/runs"
                element={
                  <TrainingRunsPage
                    onSelectRun={(run) =>
                      navigate(`/runs/${run.id}`, { state: { run } })
                    }
                    externalSearch={searchTerm}
                  />
                }
              />
              <Route
                path="/runs/:id"
                element={<TrainingRunDetailPage onBack={() => navigate('/runs')} />}
              />

              {/* Governance & Approvals */}
              <Route
                path="/approvals"
                element={
                  <ApprovalGovernancePage
                    externalSearch={searchTerm}
                    onSelectModel={(modelId) => navigate(`/models/${modelId}`)}
                  />
                }
              />

              {/* Audit Trail */}
              <Route
                path="/audit"
                element={<AuditTrailPage externalSearch={searchTerm} />}
              />

              {/* User Profile & Account Management */}
              <Route
                path="/profile"
                element={<UserProfilePage />}
              />

              {/* Administrative User Management */}
              <Route path="/admin/users" element={<UserManagementPage />} />
              <Route path="/users" element={<Navigate to="/admin/users" replace />} />

              {/* Fallback */}
              <Route path="*" element={<Navigate to="/models" replace />} />
            </Routes>
          </main>
        </div>
      </div>
    </ProtectedRoute>
  );
}

export default App;
