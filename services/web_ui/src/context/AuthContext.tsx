import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { api } from '../services/api';
import type { UserProfile } from '../types';

interface AuthContextType {
  user: UserProfile | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(() => api.getAuthToken());
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const refreshProfile = useCallback(async () => {
    const curToken = api.getAuthToken();
    if (!curToken) {
      setUser(null);
      setToken(null);
      setIsLoading(false);
      return;
    }

    try {
      const profile = await api.getProfile();
      if (profile && profile.id) {
        setUser(profile);
        setToken(curToken);
      } else {
        api.clearAuthToken();
        setUser(null);
        setToken(null);
      }
    } catch {
      api.clearAuthToken();
      setUser(null);
      setToken(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshProfile();

    const handleUnauthorized = () => {
      api.clearAuthToken();
      setToken(null);
      setUser(null);
      setIsLoading(false);
    };

    window.addEventListener('sovereign:unauthorized', handleUnauthorized);
    return () => {
      window.removeEventListener('sovereign:unauthorized', handleUnauthorized);
    };
  }, [refreshProfile]);

  const login = async (username: string, password: string) => {
    setIsLoading(true);
    try {
      const res = await api.login(username, password);
      setToken(res.access_token);
      // Immediately load the user profile
      const profile = await api.getProfile();
      if (profile) {
        setUser(profile);
      } else if (res.user) {
        // Fallback to returned user from login payload if available
        setUser({
          id: res.user.id || 'usr-default',
          username: res.user.username || username,
          email: res.user.email || `${username}@provenancehub.local`,
          full_name: res.user.full_name || username,
          team: res.user.team || 'Platform Engineering',
          role: res.user.role || 'ADMIN',
          status: 'ACTIVE',
          created_at: res.user.created_at || new Date().toISOString(),
          auth_provider: 'LOCAL',
          is_idp_managed: false,
        });
      }
    } finally {
      setIsLoading(false);
    }
  };

  const logout = async () => {
    try {
      await api.logout();
    } catch {
      // Ignore network errors during logout
    } finally {
      api.clearAuthToken();
      setToken(null);
      setUser(null);
      setIsLoading(false);
    }
  };

  const isAuthenticated = Boolean(token && user);

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated,
        isLoading,
        login,
        logout,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextType => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
