import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import {
  Lock,
  User,
  Eye,
  EyeOff,
  ArrowRight,
  AlertTriangle,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { login, isAuthenticated } = useAuth();

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  // If already authenticated, redirect immediately
  useEffect(() => {
    if (isAuthenticated) {
      const from = (location.state as any)?.from?.pathname || '/models';
      navigate(from, { replace: true });
    }
  }, [isAuthenticated, navigate, location]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) {
      setErrorMsg('Please enter both username and password.');
      return;
    }

    setLoading(true);
    setErrorMsg('');

    try {
      await login(username.trim(), password);
      const from = (location.state as any)?.from?.pathname || '/models';
      navigate(from, { replace: true });
    } catch (err: any) {
      console.error('Login failed', err);
      const detail =
        err?.message ||
        'Invalid username or password. Please verify your credentials.';
      setErrorMsg(detail);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page-container">
      <div className="auth-card">
        {/* Brand Header */}
        <div className="auth-brand-header">
          <div className="auth-brand-icon">
            <img src="/logo.png" alt="ProvenanceHub" className="auth-brand-logo-img" />
          </div>
          <h1 className="auth-brand-title">SOVEREIGN AI</h1>
          <span className="auth-brand-badge">ENTERPRISE AI PLATFORM</span>
        </div>

        <div className="auth-title-section">
          <h2 className="auth-title">Sign In</h2>
          <p className="auth-subtitle">
            Enter your credentials to access the platform
          </p>
        </div>

        {errorMsg && (
          <div className="auth-error-alert" role="alert">
            <AlertTriangle size={18} className="auth-error-icon" />
            <span>{errorMsg}</span>
          </div>
        )}

        <form className="auth-form" onSubmit={handleSubmit}>
          <div className="auth-field-group">
            <label className="auth-label" htmlFor="username">
              Username or Email
            </label>
            <div className="auth-input-wrapper">
              <User size={17} className="auth-input-icon" />
              <input
                id="username"
                type="text"
                className="auth-input"
                placeholder="admin or admin@provenancehub.local"
                value={username}
                onChange={(e) => {
                  setUsername(e.target.value);
                  if (errorMsg) setErrorMsg('');
                }}
                autoComplete="username"
                required
                disabled={loading}
              />
            </div>
          </div>

          <div className="auth-field-group">
            <label className="auth-label" htmlFor="password">
              Password
            </label>
            <div className="auth-input-wrapper">
              <Lock size={17} className="auth-input-icon" />
              <input
                id="password"
                type={showPassword ? 'text' : 'password'}
                className="auth-input"
                placeholder="••••••••••••"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  if (errorMsg) setErrorMsg('');
                }}
                autoComplete="current-password"
                required
                disabled={loading}
              />
              <button
                type="button"
                className="auth-pwd-toggle"
                onClick={() => setShowPassword(!showPassword)}
                tabIndex={-1}
                aria-label={showPassword ? 'Hide password' : 'Show password'}
              >
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            className="auth-submit-btn"
            id="btn-login-submit"
            disabled={loading}
          >
            {loading ? (
              <span className="auth-loading-text">Signing in...</span>
            ) : (
              <>
                <span>Sign In</span>
                <ArrowRight size={16} />
              </>
            )}
          </button>
        </form>
      </div>

      <style>{`
        .auth-page-container {
          width: 100%;
          min-height: 100vh;
          display: flex;
          align-items: center;
          justify-content: center;
          padding: 2.5rem 1.5rem;
          background: radial-gradient(circle at 50% 25%, rgba(6, 182, 212, 0.12), transparent 70%), #090d16;
          direction: ltr;
          box-sizing: border-box;
          margin: 0 auto;
        }

        .auth-card {
          width: 100%;
          max-width: 440px;
          margin: 0 auto;
          background: rgba(15, 23, 42, 0.85);
          backdrop-filter: blur(28px);
          -webkit-backdrop-filter: blur(28px);
          border: 1px solid rgba(56, 189, 248, 0.2);
          border-radius: 18px;
          padding: 2.5rem 2.25rem;
          box-shadow: 0 20px 40px -15px rgba(0, 0, 0, 0.7), 0 0 35px rgba(6, 182, 212, 0.15);
          direction: ltr;
          text-align: left;
          box-sizing: border-box;
        }

        .auth-brand-header {
          display: flex;
          flex-direction: column;
          align-items: center;
          gap: 0.5rem;
          margin-bottom: 1.5rem;
          text-align: center;
        }

        .auth-brand-icon {
          position: relative;
          width: 58px;
          height: 58px;
          display: flex;
          align-items: center;
          justify-content: center;
          background: transparent;
          border: none;
        }

        .auth-brand-logo-img {
          width: 100%;
          height: 100%;
          object-fit: contain;
          filter: drop-shadow(0 4px 14px rgba(6, 182, 212, 0.35));
        }

        .auth-brand-title {
          font-family: var(--font-display, inherit);
          font-size: 1.4rem;
          font-weight: 700;
          letter-spacing: 0.08em;
          background: linear-gradient(90deg, #ffffff, #94a3b8);
          -webkit-background-clip: text;
          -webkit-text-fill-color: transparent;
        }

        .auth-brand-badge {
          font-size: 0.725rem;
          font-weight: 600;
          letter-spacing: 0.08em;
          color: #38bdf8;
          text-transform: uppercase;
        }

        .auth-title-section {
          text-align: center;
          margin-bottom: 1.75rem;
        }

        .auth-title {
          font-size: 1.35rem;
          font-weight: 600;
          color: #f8fafc;
          margin-bottom: 0.35rem;
        }

        .auth-subtitle {
          font-size: 0.85rem;
          color: #94a3b8;
          line-height: 1.5;
        }

        .auth-error-alert {
          display: flex;
          align-items: center;
          gap: 0.65rem;
          padding: 0.75rem 1rem;
          border-radius: 8px;
          background: rgba(244, 63, 94, 0.15);
          border: 1px solid rgba(244, 63, 94, 0.4);
          color: #fda4af;
          font-size: 0.825rem;
          margin-bottom: 1.25rem;
          direction: ltr;
        }

        .auth-error-icon {
          color: #fb7185;
          flex-shrink: 0;
        }

        .auth-form {
          display: flex;
          flex-direction: column;
          gap: 1.2rem;
        }

        .auth-field-group {
          display: flex;
          flex-direction: column;
          gap: 0.45rem;
          text-align: left;
        }

        .auth-label {
          font-size: 0.82rem;
          font-weight: 500;
          color: #cbd5e1;
          text-align: left;
        }

        .auth-input-wrapper {
          position: relative;
          display: flex;
          align-items: center;
        }

        .auth-input-icon {
          position: absolute;
          left: 0.85rem;
          color: #64748b;
          pointer-events: none;
        }

        .auth-input {
          width: 100%;
          padding: 0.68rem 0.85rem 0.68rem 2.5rem;
          background: rgba(10, 15, 28, 0.75);
          border: 1px solid rgba(71, 85, 105, 0.5);
          border-radius: 8px;
          color: #f8fafc;
          font-size: 0.875rem;
          outline: none;
          transition: all 0.2s ease;
          direction: ltr;
          text-align: left;
          box-sizing: border-box;
        }

        .auth-input:focus {
          border-color: #06b6d4;
          background: rgba(10, 15, 28, 0.95);
          box-shadow: 0 0 0 3px rgba(6, 182, 212, 0.2);
        }

        .auth-pwd-toggle {
          position: absolute;
          right: 0.75rem;
          background: transparent;
          border: none;
          color: #64748b;
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
          padding: 0.25rem;
        }

        .auth-pwd-toggle:hover {
          color: #f8fafc;
        }

        .auth-submit-btn {
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 0.5rem;
          width: 100%;
          padding: 0.78rem;
          margin-top: 0.5rem;
          background: linear-gradient(135deg, #06b6d4, #2563eb);
          border: none;
          border-radius: 8px;
          color: #ffffff;
          font-weight: 600;
          font-size: 0.92rem;
          cursor: pointer;
          transition: all 0.2s ease;
          box-shadow: 0 4px 15px rgba(6, 182, 212, 0.3);
        }

        .auth-submit-btn:hover:not(:disabled) {
          transform: translateY(-1px);
          box-shadow: 0 6px 20px rgba(6, 182, 212, 0.45);
        }

        .auth-submit-btn:disabled {
          opacity: 0.65;
          cursor: not-allowed;
        }
      `}</style>
    </div>
  );
};
