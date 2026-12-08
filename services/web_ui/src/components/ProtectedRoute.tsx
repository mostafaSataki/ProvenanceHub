import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Loader2, ShieldCheck } from 'lucide-react';

interface ProtectedRouteProps {
  children: React.ReactNode;
}

export const ProtectedRoute: React.FC<ProtectedRouteProps> = ({ children }) => {
  const { isAuthenticated, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div
        style={{
          minHeight: '100vh',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          background: 'radial-gradient(ellipse at top, #0f172a 0%, #030712 100%)',
          color: '#e2e8f0',
          gap: '1.25rem',
          fontFamily: 'var(--font-sans, system-ui, -apple-system, sans-serif)',
          padding: '2rem',
          textAlign: 'center',
        }}
      >
        <div
          style={{
            position: 'relative',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <Loader2
            size={42}
            color="#06b6d4"
            style={{
              animation: 'spin 1.2s linear infinite',
            }}
          />
          <ShieldCheck
            size={20}
            color="#38bdf8"
            style={{
              position: 'absolute',
            }}
          />
        </div>
        <div>
          <div
            style={{
              fontSize: '1rem',
              fontWeight: 600,
              color: '#f8fafc',
              letterSpacing: '0.03em',
              marginBottom: '0.35rem',
            }}
          >
            Verifying security session
          </div>
          <div
            style={{
              fontSize: '0.8rem',
              color: '#94a3b8',
              letterSpacing: '0.05em',
            }}
          >
            Verifying sovereign security credentials &bull; RBAC Protected
          </div>
        </div>
        <style>{`
          @keyframes spin {
            from { transform: rotate(0deg); }
            to { transform: rotate(360deg); }
          }
        `}</style>
      </div>
    );
  }

  if (!isAuthenticated) {
    // Preserve requested location for redirect after successful login
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <>{children}</>;
};
