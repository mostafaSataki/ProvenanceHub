import React, { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  Lock,
  User,
  Mail,
  Shield,
  Eye,
  EyeOff,
  ArrowRight,
  AlertTriangle,
  CheckCircle,
} from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';

export const RegisterPage: React.FC = () => {
  const navigate = useNavigate();
  const { refreshProfile } = useAuth();
  const [fullName, setFullName] = useState('');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState('ML_ENGINEER');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg('');
    setSuccessMsg('');

    if (!fullName.trim() || !username.trim() || !email.trim() || !password) {
      setErrorMsg('Please complete all required fields.');
      return;
    }

    if (password.length < 8) {
      setErrorMsg('Password must be at least 8 characters long.');
      return;
    }

    if (password !== confirmPassword) {
      setErrorMsg('Passwords do not match. Please verify.');
      return;
    }

    setLoading(true);

    try {
      await api.register({
        full_name: fullName.trim(),
        username: username.trim(),
        email: email.trim(),
        password,
        role,
      });

      await refreshProfile();
      setSuccessMsg('Account registered successfully! Redirecting to platform...');
      setTimeout(() => {
        navigate('/models');
      }, 1000);
    } catch (err: any) {
      console.error('Registration failed', err);
      const detail = err?.message || 'Registration failed. Username or email may already be registered.';
      setErrorMsg(detail);
      setLoading(false);
    }
  };

  return (
    <div className="auth-page-container">
      <div className="auth-card register-card">

        <div className="auth-title-section">
          <h2 className="auth-title" style={{ marginBottom: 0 }}>Create enterprise account</h2>
        </div>

        {errorMsg && (
          <div className="auth-error-alert" role="alert">
            <AlertTriangle size={18} className="auth-error-icon" />
            <span>{errorMsg}</span>
          </div>
        )}

        {successMsg && (
          <div className="auth-success-alert" role="status">
            <CheckCircle size={18} className="auth-success-icon" />
            <span>{successMsg}</span>
          </div>
        )}

        <form className="auth-form" onSubmit={handleSubmit}>
          <div className="auth-grid-2">
            <div className="auth-field-group">
              <label className="auth-label" htmlFor="fullName">
                Full Name <span className="required-star">*</span>
              </label>
              <div className="auth-input-wrapper">
                <User size={16} className="auth-input-icon" />
                <input
                  id="fullName"
                  type="text"
                  className="auth-input"
                  placeholder="e.g. Sara Rezai"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                  disabled={loading}
                />
              </div>
            </div>

            <div className="auth-field-group">
              <label className="auth-label" htmlFor="regUsername">
                Username <span className="required-star">*</span>
              </label>
              <div className="auth-input-wrapper">
                <User size={16} className="auth-input-icon" />
                <input
                  id="regUsername"
                  type="text"
                  className="auth-input"
                  placeholder="e.g. sara.rezai"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  autoComplete="username"
                  required
                  disabled={loading}
                />
              </div>
            </div>
          </div>

          <div className="auth-field-group">
            <label className="auth-label" htmlFor="regEmail">
              Corporate Email <span className="required-star">*</span>
            </label>
            <div className="auth-input-wrapper">
              <Mail size={16} className="auth-input-icon" />
              <input
                id="regEmail"
                type="email"
                className="auth-input"
                placeholder="sara@sovereign.ai"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
                required
                disabled={loading}
              />
            </div>
          </div>

          <div className="auth-field-group">
            <label className="auth-label" htmlFor="regRole">
              Platform Role <span className="required-star">*</span>
            </label>
            <div className="auth-input-wrapper">
              <Shield size={16} className="auth-input-icon" />
              <select
                id="regRole"
                className="auth-select"
                value={role}
                onChange={(e) => setRole(e.target.value)}
                disabled={loading}
              >
                <option value="ML_ENGINEER">ML Engineer — Model training, checkpoints &amp; fine-tuning</option>
                <option value="DATA_ENGINEER">Data Engineer — Dataset curation, tokenization &amp; governance</option>
                <option value="SECURITY_AUDITOR">Security Auditor — Compliance, access inspection &amp; audit trail</option>
                <option value="PLATFORM_ADMIN">Platform Admin — Infrastructure &amp; access policy management</option>
                <option value="VIEWER">Viewer — Read-only observation</option>
              </select>
            </div>
          </div>

          <div className="auth-grid-2">
            <div className="auth-field-group">
              <label className="auth-label" htmlFor="regPassword">
                Password <span className="required-star">*</span>
              </label>
              <div className="auth-input-wrapper">
                <Lock size={16} className="auth-input-icon" />
                <input
                  id="regPassword"
                  type={showPassword ? 'text' : 'password'}
                  className="auth-input"
                  placeholder="Min 8 characters"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="new-password"
                  required
                  disabled={loading}
                />
                <button
                  type="button"
                  className="auth-pwd-toggle"
                  onClick={() => setShowPassword(!showPassword)}
                  tabIndex={-1}
                >
                  {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
            </div>

            <div className="auth-field-group">
              <label className="auth-label" htmlFor="confirmPassword">
                Confirm Password <span className="required-star">*</span>
              </label>
              <div className="auth-input-wrapper">
                <Lock size={16} className="auth-input-icon" />
                <input
                  id="confirmPassword"
                  type={showPassword ? 'text' : 'password'}
                  className="auth-input"
                  placeholder="Re-enter password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  autoComplete="new-password"
                  required
                  disabled={loading}
                />
              </div>
            </div>
          </div>

          <button
            type="submit"
            className="auth-submit-btn"
            id="btn-register-submit"
            disabled={loading}
          >
            {loading ? (
              <span className="auth-loading-text">Registering Account...</span>
            ) : (
              <>
                <span>Complete Registration</span>
                <ArrowRight size={16} />
              </>
            )}
          </button>
        </form>

        <div className="auth-footer">
          <p className="auth-footer-text">
            Already have an enterprise account?{' '}
            <Link to="/login" className="auth-link" id="link-to-login">
              Sign in here
            </Link>
          </p>
        </div>
      </div>

      <style>{`
        .auth-page-container {
          min-height: calc(100vh - 120px);
          display: flex;
          align-items: center;
          justify-content: center;
          padding: 2.5rem 1.5rem;
          background: radial-gradient(circle at 50% 30%, rgba(6, 182, 212, 0.08), transparent 65%);
        }

        .auth-card {
          width: 100%;
          max-width: 440px;
          background: rgba(15, 23, 42, 0.78);
          backdrop-filter: blur(24px);
          -webkit-backdrop-filter: blur(24px);
          border: 1px solid var(--border-medium);
          border-radius: 16px;
          padding: 2.5rem 2.25rem;
          box-shadow: var(--shadow-lg), 0 0 35px rgba(6, 182, 212, 0.12);
        }

        .register-card {
          max-width: 540px;
        }

        .auth-brand-header {
          display: flex;
          flex-direction: column;
          align-items: center;
          gap: 0.5rem;
          margin-bottom: 1.5rem;
        }

        .auth-brand-icon {
          position: relative;
          width: 52px;
          height: 52px;
          border-radius: 14px;
          background: linear-gradient(135deg, rgba(6, 182, 212, 0.25), rgba(99, 102, 241, 0.25));
          border: 1px solid var(--border-cyan);
          display: flex;
          align-items: center;
          justify-content: center;
          color: var(--accent-cyan);
          box-shadow: 0 0 20px rgba(6, 182, 212, 0.2);
        }

        .auth-dot-pulse {
          position: absolute;
          top: -2px;
          right: -2px;
          width: 10px;
          height: 10px;
          border-radius: 50%;
          background: var(--accent-emerald);
          box-shadow: 0 0 8px var(--accent-emerald);
        }

        .auth-brand-title {
          font-family: var(--font-display);
          font-size: 1.35rem;
          font-weight: 700;
          letter-spacing: 0.08em;
          background: linear-gradient(90deg, #ffffff, #94a3b8);
          -webkit-background-clip: text;
          -webkit-text-fill-color: transparent;
        }

        .auth-brand-badge {
          font-size: 0.7rem;
          font-weight: 600;
          letter-spacing: 0.14em;
          color: var(--accent-cyan);
        }

        .auth-title-section {
          text-align: center;
          margin-bottom: 1.75rem;
        }

        .auth-title {
          font-size: 1.2rem;
          font-weight: 600;
          color: var(--text-primary);
          margin-bottom: 0.35rem;
        }

        .auth-subtitle {
          font-size: 0.835rem;
          color: var(--text-secondary);
          line-height: 1.45;
        }

        .auth-error-alert {
          display: flex;
          align-items: center;
          gap: 0.65rem;
          padding: 0.75rem 1rem;
          border-radius: 8px;
          background: rgba(244, 63, 94, 0.12);
          border: 1px solid rgba(244, 63, 94, 0.35);
          color: #fda4af;
          font-size: 0.825rem;
          margin-bottom: 1.25rem;
        }

        .auth-error-icon {
          color: var(--accent-rose);
          flex-shrink: 0;
        }

        .auth-success-alert {
          display: flex;
          align-items: center;
          gap: 0.65rem;
          padding: 0.75rem 1rem;
          border-radius: 8px;
          background: rgba(16, 185, 129, 0.15);
          border: 1px solid rgba(16, 185, 129, 0.35);
          color: #a7f3d0;
          font-size: 0.825rem;
          margin-bottom: 1.25rem;
        }

        .auth-success-icon {
          color: var(--accent-emerald);
          flex-shrink: 0;
        }

        .auth-form {
          display: flex;
          flex-direction: column;
          gap: 1.15rem;
        }

        .auth-grid-2 {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 1rem;
        }

        @media (max-width: 560px) {
          .auth-grid-2 {
            grid-template-columns: 1fr;
          }
        }

        .auth-field-group {
          display: flex;
          flex-direction: column;
          gap: 0.45rem;
        }

        .auth-label {
          font-size: 0.82rem;
          font-weight: 500;
          color: var(--text-secondary);
        }

        .auth-input-wrapper {
          position: relative;
          display: flex;
          align-items: center;
        }

        .auth-input-icon {
          position: absolute;
          left: 0.85rem;
          color: var(--text-muted);
          pointer-events: none;
        }

        .auth-input,
        .auth-select {
          width: 100%;
          padding: 0.65rem 0.85rem 0.65rem 2.45rem;
          background: rgba(10, 15, 28, 0.7);
          border: 1px solid var(--border-medium);
          border-radius: 8px;
          color: var(--text-primary);
          font-size: 0.875rem;
          outline: none;
          transition: all var(--transition-fast);
        }

        .auth-select {
          cursor: pointer;
        }

        .auth-input:focus,
        .auth-select:focus {
          border-color: var(--accent-cyan);
          background: rgba(10, 15, 28, 0.95);
          box-shadow: 0 0 0 3px rgba(6, 182, 212, 0.15);
        }

        .auth-pwd-toggle {
          position: absolute;
          right: 0.75rem;
          background: transparent;
          border: none;
          color: var(--text-muted);
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
          padding: 0.25rem;
        }

        .auth-pwd-toggle:hover {
          color: var(--text-primary);
        }

        .auth-submit-btn {
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 0.5rem;
          width: 100%;
          padding: 0.75rem;
          margin-top: 0.5rem;
          background: linear-gradient(135deg, #06b6d4, #3b82f6);
          border: none;
          border-radius: 8px;
          color: #ffffff;
          font-weight: 600;
          font-size: 0.9rem;
          cursor: pointer;
          transition: all var(--transition-fast);
          box-shadow: 0 4px 15px rgba(6, 182, 212, 0.25);
        }

        .auth-submit-btn:hover:not(:disabled) {
          transform: translateY(-1px);
          box-shadow: 0 6px 20px rgba(6, 182, 212, 0.35);
        }

        .auth-submit-btn:disabled {
          opacity: 0.7;
          cursor: not-allowed;
        }

        .auth-footer {
          margin-top: 1.75rem;
          display: flex;
          flex-direction: column;
          align-items: center;
          gap: 0.85rem;
          text-align: center;
        }

        .auth-footer-text {
          font-size: 0.825rem;
          color: var(--text-secondary);
        }

        .auth-link {
          color: var(--accent-cyan);
          text-decoration: none;
          font-weight: 600;
        }

        .auth-link:hover {
          text-decoration: underline;
        }
      `}</style>
    </div>
  );
};
