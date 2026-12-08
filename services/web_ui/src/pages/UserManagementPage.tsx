import React, { useState, useEffect, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Users,
  UserPlus,
  Shield,
  Search,
  RefreshCw,
  Edit2,
  Trash2,
  CheckCircle,
  AlertTriangle,
  X,
  Lock,
  Mail,
  User as UserIcon,
  ShieldAlert,
  Activity,
  Cpu,
  Plus,
  Sliders,
  LockKeyhole,
  Layers,
  Loader2,
  Building2,
  Tag,
  Flame,
} from 'lucide-react';
import { api } from '../services/api';
import { TaskTaxonomiesManager } from '../components/TaskTaxonomiesManager';
import { ArchitectureFamiliesManager } from '../components/ArchitectureFamiliesManager';
import { CategoriesManager } from '../components/CategoriesManager';
import { FrameworksManager } from '../components/FrameworksManager';
import { TeamsPage } from './TeamsPage';
import type {
  UserAdminItem,
  UserAdminCreatePayload,
  UserAdminUpdatePayload,
  RoleItem,
  PermissionDescriptorItem,
  RoleCreatePayload,
  RoleUpdatePayload,
} from '../types';

const TAB_HEADER_META: Record<
  'users' | 'teams' | 'roles' | 'taxonomies' | 'architectures' | 'categories' | 'frameworks',
  {
    badgeIcon: React.ElementType;
    badgeTag: string;
    versionBadge: string;
    title: string;
    description: string;
  }
> = {
  users: {
    badgeIcon: Users,
    badgeTag: 'ACCESS CONTROL',
    versionBadge: 'USER DIRECTORY',
    title: 'User & Account Management',
    description: 'Govern organizational users, provision platform accounts, and assign system access tiers.',
  },
  teams: {
    badgeIcon: Building2,
    badgeTag: 'TENANT ISOLATION',
    versionBadge: 'WORKSPACE BOUNDARIES',
    title: 'Teams & Workspace Boundaries',
    description: 'Organize collaborative teams, manage project scopes, and enforce multi-tenant isolation boundaries.',
  },
  roles: {
    badgeIcon: Shield,
    badgeTag: 'SECURITY GOVERNANCE',
    versionBadge: 'DYNAMIC RBAC MATRIX',
    title: 'Roles & Permissions Matrix',
    description: 'Configure dynamic RBAC permission matrices, inspect system privileges, and define custom role tiers.',
  },
  taxonomies: {
    badgeIcon: Layers,
    badgeTag: 'ML STANDARDIZATION',
    versionBadge: 'CAPABILITY TAXONOMY',
    title: 'Task Types & Taxonomies',
    description: 'Govern standardized ML tasks, capability alignments, and algorithm categories across the enterprise.',
  },
  architectures: {
    badgeIcon: Cpu,
    badgeTag: 'MODEL TAXONOMY',
    versionBadge: 'DEEP LEARNING BACKBONES',
    title: 'Architecture Families & Taxonomies',
    description: 'Manage deep learning backbone architectures, algorithmic families, and supported task alignments.',
  },
  categories: {
    badgeIcon: Tag,
    badgeTag: 'ENTERPRISE DOMAINS',
    versionBadge: 'CAPABILITY DOMAINS',
    title: 'Categories & Capability Domains',
    description: 'Standardize enterprise ML domains (OCR, Computer Vision, NLP, Audio, Tabular) grouping tasks and models.',
  },
  frameworks: {
    badgeIcon: Flame,
    badgeTag: 'ENGINE RUNTIMES',
    versionBadge: 'EXECUTION & TRAINING',
    title: 'ML Frameworks & Runtimes',
    description: 'Manage the catalog of approved deep learning libraries, training frameworks, and inference runtimes.',
  },
};

export const UserManagementPage: React.FC = () => {
  // Navigation tab
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get('tab');
  const activeAdminTab: 'users' | 'teams' | 'roles' | 'taxonomies' | 'architectures' | 'categories' | 'frameworks' =
    tabParam === 'teams' ||
    tabParam === 'roles' ||
    tabParam === 'taxonomies' ||
    tabParam === 'architectures' ||
    tabParam === 'categories' ||
    tabParam === 'frameworks'
      ? tabParam
      : 'users';

  const setActiveAdminTab = (
    tab: 'users' | 'teams' | 'roles' | 'taxonomies' | 'architectures' | 'categories' | 'frameworks'
  ) => {
    setSearchParams(tab === 'users' ? {} : { tab });
  };

  // Users State
  const [users, setUsers] = useState<UserAdminItem[]>([]);
  const [usersLoading, setUsersLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  // Roles State
  const [roles, setRoles] = useState<RoleItem[]>([]);
  const [permissionsCatalog, setPermissionsCatalog] = useState<PermissionDescriptorItem[]>([]);
  const [rolesLoading, setRolesLoading] = useState(false);
  const [rolesSearchQuery, setRolesSearchQuery] = useState('');

  // External Create Modal Triggers for Embedded Views
  const [openCreateTeamExternal, setOpenCreateTeamExternal] = useState(false);
  const [openCreateTaxonomyExternal, setOpenCreateTaxonomyExternal] = useState(false);
  const [openCreateArchExternal, setOpenCreateArchExternal] = useState(false);
  const [openCreateCategoryExternal, setOpenCreateCategoryExternal] = useState(false);
  const [openCreateFrameworkExternal, setOpenCreateFrameworkExternal] = useState(false);


  // User Modals state
  const [showCreateUserModal, setShowCreateUserModal] = useState(false);
  const [showEditUserModal, setShowEditUserModal] = useState(false);
  const [showDeleteUserModal, setShowDeleteUserModal] = useState(false);
  const [selectedUser, setSelectedUser] = useState<UserAdminItem | null>(null);

  // Role Modals state
  const [showCreateRoleModal, setShowCreateRoleModal] = useState(false);
  const [showEditRoleModal, setShowEditRoleModal] = useState(false);
  const [showDeleteRoleModal, setShowDeleteRoleModal] = useState(false);
  const [selectedRole, setSelectedRole] = useState<RoleItem | null>(null);

  // Form states - Create User
  const [newUsername, setNewUsername] = useState('');
  const [newEmail, setNewEmail] = useState('');
  const [newFullName, setNewFullName] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [newUserRole, setNewUserRole] = useState('ML_ENGINEER');
  const [createUserLoading, setCreateUserLoading] = useState(false);

  // Form states - Edit User
  const [editUserFullName, setEditUserFullName] = useState('');
  const [editUserEmail, setEditUserEmail] = useState('');
  const [editUserRole, setEditUserRole] = useState('ML_ENGINEER');
  const [editUserStatus, setEditUserStatus] = useState('ACTIVE');
  const [editUserPassword, setEditUserPassword] = useState('');
  const [editUserLoading, setEditUserLoading] = useState(false);
  const [deleteUserLoading, setDeleteUserLoading] = useState(false);

  // Form states - Create Role
  const [newRoleName, setNewRoleName] = useState('');
  const [newRoleDisplayName, setNewRoleDisplayName] = useState('');
  const [newRoleDesc, setNewRoleDesc] = useState('');
  const [newRolePermissions, setNewRolePermissions] = useState<string[]>(['CREATE_MODEL', 'CREATE_RUN']);
  const [createRoleLoading, setCreateRoleLoading] = useState(false);

  // Form states - Edit Role
  const [editRoleDisplayName, setEditRoleDisplayName] = useState('');
  const [editRoleDesc, setEditRoleDesc] = useState('');
  const [editRolePermissions, setEditRolePermissions] = useState<string[]>([]);
  const [editRoleLoading, setEditRoleLoading] = useState(false);
  const [deleteRoleLoading, setDeleteRoleLoading] = useState(false);

  // Feedback alerts
  const [successMsg, setSuccessMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');
  const [modalError, setModalError] = useState('');

  const showSuccess = (msg: string) => {
    setSuccessMsg(msg);
    setTimeout(() => setSuccessMsg(''), 4000);
  };

  const fetchUsers = async () => {
    setUsersLoading(true);
    try {
      const res = await api.listUsers({
        search: searchTerm || undefined,
        role: roleFilter || undefined,
        status: statusFilter || undefined,
      });
      setUsers(res.items || []);
    } catch (err: any) {
      console.error('Failed to fetch users', err);
      setErrorMsg(err.message || 'Failed to load users list.');
    } finally {
      setUsersLoading(false);
    }
  };

  const fetchRolesAndPermissions = async () => {
    setRolesLoading(true);
    try {
      const [rolesData, permsData] = await Promise.all([
        api.listRoles(),
        api.listPermissions(),
      ]);
      setRoles(rolesData || []);
      setPermissionsCatalog(permsData || []);
    } catch (err: any) {
      console.error('Failed to fetch roles', err);
    } finally {
      setRolesLoading(false);
    }
  };

  useEffect(() => {
    fetchUsers();
  }, [searchTerm, roleFilter, statusFilter]);

  useEffect(() => {
    fetchRolesAndPermissions();
  }, []);

  // ---------------------------------------------------------------------------
  // User Actions
  // ---------------------------------------------------------------------------

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newUsername || !newEmail || !newFullName || !newPassword) {
      setModalError('Please complete all required fields.');
      return;
    }
    setCreateUserLoading(true);
    setModalError('');
    setErrorMsg('');
    try {
      const payload: UserAdminCreatePayload = {
        username: newUsername.trim(),
        email: newEmail.trim(),
        full_name: newFullName.trim(),
        password: newPassword,
        role: newUserRole,
        status: 'ACTIVE',
        is_active: true,
      };
      await api.createUser(payload);
      setShowCreateUserModal(false);
      setNewUsername('');
      setNewEmail('');
      setNewFullName('');
      setNewPassword('');
      setNewUserRole('ML_ENGINEER');
      showSuccess(`User '${payload.username}' successfully created with role ${payload.role}.`);
      await fetchUsers();
      await fetchRolesAndPermissions();
    } catch (err: any) {
      console.error('Create user failed', err);
      setModalError(err.message || 'Failed to create user account.');
    } finally {
      setCreateUserLoading(false);
    }
  };

  const handleOpenEditUser = (user: UserAdminItem) => {
    setSelectedUser(user);
    setEditUserFullName(user.full_name);
    setEditUserEmail(user.email);
    setEditUserRole(user.role);
    setEditUserStatus(user.status);
    setEditUserPassword('');
    setModalError('');
    setShowEditUserModal(true);
  };

  const handleUpdateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedUser) return;
    setEditUserLoading(true);
    setModalError('');
    setErrorMsg('');
    try {
      const payload: UserAdminUpdatePayload = {
        full_name: editUserFullName.trim(),
        email: editUserEmail.trim(),
        role: editUserRole,
        status: editUserStatus,
        is_active: editUserStatus === 'ACTIVE',
      };
      if (editUserPassword.trim()) {
        payload.password = editUserPassword.trim();
      }
      await api.updateUser(selectedUser.id, payload);
      setShowEditUserModal(false);
      showSuccess(`User '${selectedUser.username}' updated successfully.`);
      await fetchUsers();
      await fetchRolesAndPermissions();
    } catch (err: any) {
      console.error('Update user failed', err);
      setModalError(err.message || 'Failed to update user account.');
    } finally {
      setEditUserLoading(false);
    }
  };

  const handleOpenDeleteUser = (user: UserAdminItem) => {
    setSelectedUser(user);
    setModalError('');
    setShowDeleteUserModal(true);
  };

  const handleDeleteUser = async () => {
    if (!selectedUser) return;
    setDeleteUserLoading(true);
    setModalError('');
    setErrorMsg('');
    try {
      await api.deleteUser(selectedUser.id);
      setShowDeleteUserModal(false);
      showSuccess(`User '${selectedUser.username}' has been deactivated and sessions revoked.`);
      await fetchUsers();
      await fetchRolesAndPermissions();
    } catch (err: any) {
      console.error('Delete user failed', err);
      setModalError(err.message || 'Failed to deactivate user.');
    } finally {
      setDeleteUserLoading(false);
    }
  };

  // ---------------------------------------------------------------------------
  // Role Actions
  // ---------------------------------------------------------------------------

  const handleCreateRole = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newRoleName || !newRoleDisplayName) {
      setModalError('Please specify role identifier and display title.');
      return;
    }
    setCreateRoleLoading(true);
    setModalError('');
    setErrorMsg('');
    try {
      const payload: RoleCreatePayload = {
        name: newRoleName.trim().toUpperCase().replace(/\s+/g, '_'),
        display_name: newRoleDisplayName.trim(),
        description: newRoleDesc.trim(),
        permissions: newRolePermissions,
      };
      await api.createRole(payload);
      setShowCreateRoleModal(false);
      setNewRoleName('');
      setNewRoleDisplayName('');
      setNewRoleDesc('');
      setNewRolePermissions(['CREATE_MODEL', 'CREATE_RUN']);
      showSuccess(`Custom Role '${payload.name}' created with ${payload.permissions.length} active permissions.`);
      await fetchRolesAndPermissions();
    } catch (err: any) {
      console.error('Create role failed', err);
      setModalError(err.message || 'Failed to create role.');
    } finally {
      setCreateRoleLoading(false);
    }
  };

  const handleOpenEditRole = (roleItem: RoleItem) => {
    setSelectedRole(roleItem);
    setEditRoleDisplayName(roleItem.display_name);
    setEditRoleDesc(roleItem.description);
    setEditRolePermissions([...roleItem.permissions]);
    setModalError('');
    setShowEditRoleModal(true);
  };

  const toggleEditPermission = (action: string) => {
    if (selectedRole?.name === 'ADMIN') return; // Admin has all
    setEditRolePermissions((prev) =>
      prev.includes(action) ? prev.filter((a) => a !== action) : [...prev, action]
    );
  };

  const toggleNewRolePermission = (action: string) => {
    setNewRolePermissions((prev) =>
      prev.includes(action) ? prev.filter((a) => a !== action) : [...prev, action]
    );
  };

  const handleUpdateRole = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedRole) return;
    setEditRoleLoading(true);
    setModalError('');
    setErrorMsg('');
    try {
      const payload: RoleUpdatePayload = {
        display_name: editRoleDisplayName.trim(),
        description: editRoleDesc.trim(),
        permissions: editRolePermissions,
      };
      await api.updateRole(selectedRole.id, payload);
      setShowEditRoleModal(false);
      showSuccess(`Role '${selectedRole.name}' permissions updated successfully.`);
      await fetchRolesAndPermissions();
    } catch (err: any) {
      console.error('Update role failed', err);
      setModalError(err.message || 'Failed to update role permissions.');
    } finally {
      setEditRoleLoading(false);
    }
  };

  const handleOpenDeleteRole = (roleItem: RoleItem) => {
    setSelectedRole(roleItem);
    setModalError('');
    setShowDeleteRoleModal(true);
  };

  const handleDeleteRole = async () => {
    if (!selectedRole) return;
    setDeleteRoleLoading(true);
    setModalError('');
    setErrorMsg('');
    try {
      await api.deleteRole(selectedRole.id);
      setShowDeleteRoleModal(false);
      showSuccess(`Role '${selectedRole.name}' has been deleted.`);
      await fetchRolesAndPermissions();
    } catch (err: any) {
      console.error('Delete role failed', err);
      setModalError(err.message || 'Failed to delete role.');
    } finally {
      setDeleteRoleLoading(false);
    }
  };

  // Filtered Roles
  const filteredRoles = useMemo(() => {
    if (!rolesSearchQuery.trim()) return roles;
    const q = rolesSearchQuery.toLowerCase();
    return roles.filter(
      (r) =>
        r.name.toLowerCase().includes(q) ||
        r.display_name.toLowerCase().includes(q) ||
        (r.description && r.description.toLowerCase().includes(q))
    );
  }, [roles, rolesSearchQuery]);

  // Group permissions by category
  const permissionCategories = Array.from(
    new Set(permissionsCatalog.map((p) => p.category))
  );

  const currentHeaderMeta = TAB_HEADER_META[activeAdminTab] || TAB_HEADER_META.users;
  const HeaderBadgeIcon = currentHeaderMeta.badgeIcon;

  return (
    <div className="users-page-container">
      {/* Top Dynamic Header */}
      <div className="users-header-row">
        <div className="users-title-col">
          <div className="users-badge-row">
            <span className="badge-admin-tag">
              <HeaderBadgeIcon size={12} />
              {currentHeaderMeta.badgeTag}
            </span>
            <span className="badge-version">{currentHeaderMeta.versionBadge}</span>
          </div>
          <h1 className="users-page-title">{currentHeaderMeta.title}</h1>
          <p className="users-page-desc">
            {currentHeaderMeta.description}
          </p>
        </div>

        <div className="users-actions-col">
          {activeAdminTab === 'users' && (
            <button
              type="button"
              className="btn btn-primary hf-btn-add-project btn-primary-create"
              id="btn-open-create-user"
              onClick={() => setShowCreateUserModal(true)}
            >
              <Plus size={15} />
              <span>Create New User</span>
            </button>
          )}
          {activeAdminTab === 'teams' && (
            <button
              type="button"
              className="btn btn-primary hf-btn-add-project btn-primary-create"
              id="btn-open-create-team-header"
              onClick={() => setOpenCreateTeamExternal(true)}
            >
              <Plus size={15} />
              <span>Create New Team</span>
            </button>
          )}
          {activeAdminTab === 'roles' && (
            <button
              type="button"
              className="btn btn-primary hf-btn-add-project btn-primary-create"
              id="btn-open-create-role"
              onClick={() => setShowCreateRoleModal(true)}
            >
              <Plus size={15} />
              <span>Define Custom Role</span>
            </button>
          )}
          {activeAdminTab === 'taxonomies' && (
            <button
              type="button"
              className="btn btn-primary hf-btn-add-project btn-primary-create"
              id="btn-open-create-taxonomy-header"
              onClick={() => setOpenCreateTaxonomyExternal(true)}
            >
              <Plus size={15} />
              <span>New Task Type</span>
            </button>
          )}
          {activeAdminTab === 'architectures' && (
            <button
              type="button"
              className="btn btn-primary hf-btn-add-project btn-primary-create"
              id="btn-open-create-arch-header"
              onClick={() => setOpenCreateArchExternal(true)}
            >
              <Plus size={15} />
              <span>New Architecture</span>
            </button>
          )}
          {activeAdminTab === 'categories' && (
            <button
              type="button"
              className="btn btn-primary hf-btn-add-project btn-primary-create"
              id="btn-open-create-category-header"
              onClick={() => setOpenCreateCategoryExternal(true)}
            >
              <Plus size={15} />
              <span>New Category</span>
            </button>
          )}
          {activeAdminTab === 'frameworks' && (
            <button
              type="button"
              className="btn btn-primary hf-btn-add-project btn-primary-create"
              id="btn-open-create-framework-header"
              onClick={() => setOpenCreateFrameworkExternal(true)}
            >
              <Plus size={15} />
              <span>New Framework</span>
            </button>
          )}
        </div>
      </div>

      {/* Tabs Navigation */}
      <div className="admin-nav-tabs">
        <button
          type="button"
          className={`admin-tab-btn ${activeAdminTab === 'users' ? 'active' : ''}`}
          onClick={() => setActiveAdminTab('users')}
          id="tab-users-directory"
        >
          <Users size={16} />
          <span>Users ({users.length})</span>
        </button>

        <button
          type="button"
          className={`admin-tab-btn ${activeAdminTab === 'teams' ? 'active' : ''}`}
          onClick={() => setActiveAdminTab('teams')}
          id="tab-teams-manager"
        >
          <Building2 size={16} />
          <span>Teams</span>
        </button>

        <button
          type="button"
          className={`admin-tab-btn ${activeAdminTab === 'roles' ? 'active' : ''}`}
          onClick={() => setActiveAdminTab('roles')}
          id="tab-roles-matrix"
        >
          <Sliders size={16} />
          <span>Roles ({roles.length})</span>
        </button>

        <button
          type="button"
          className={`admin-tab-btn ${activeAdminTab === 'taxonomies' ? 'active' : ''}`}
          onClick={() => setActiveAdminTab('taxonomies')}
          id="tab-taxonomies-manager"
        >
          <Layers size={16} />
          <span>Task Types</span>
        </button>

        <button
          type="button"
          className={`admin-tab-btn ${activeAdminTab === 'architectures' ? 'active' : ''}`}
          onClick={() => setActiveAdminTab('architectures')}
          id="tab-architectures-manager"
        >
          <Cpu size={16} />
          <span>Architectures</span>
        </button>

        <button
          type="button"
          className={`admin-tab-btn ${activeAdminTab === 'categories' ? 'active' : ''}`}
          onClick={() => setActiveAdminTab('categories')}
          id="tab-categories-manager"
        >
          <Tag size={16} />
          <span>Categories</span>
        </button>

        <button
          type="button"
          className={`admin-tab-btn ${activeAdminTab === 'frameworks' ? 'active' : ''}`}
          onClick={() => setActiveAdminTab('frameworks')}
          id="tab-frameworks-manager"
        >
          <Flame size={16} />
          <span>Frameworks</span>
        </button>
      </div>

      {/* Alerts */}
      {successMsg && (
        <div className="alert-banner alert-success" role="status">
          <CheckCircle size={18} />
          <span>{successMsg}</span>
        </div>
      )}

      {errorMsg && (
        <div className="alert-banner alert-error" role="alert">
          <AlertTriangle size={18} />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* TAB 1: USERS DIRECTORY */}
      {activeAdminTab === 'users' && (
        <>
          {/* Stats Cards */}
          <div className="users-stats-grid">
            <div className="stat-card">
              <div className="stat-icon-wrapper cyan-bg">
                <Users size={20} className="text-cyan" />
              </div>
              <div className="stat-content">
                <span className="stat-label">Total Users</span>
                <span className="stat-val">{users.length}</span>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper purple-bg">
                <Shield size={20} className="text-purple" />
              </div>
              <div className="stat-content">
                <span className="stat-label">Administrators</span>
                <span className="stat-val">{users.filter((u) => u.role === 'ADMIN').length}</span>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper blue-bg">
                <Cpu size={20} className="text-blue" />
              </div>
              <div className="stat-content">
                <span className="stat-label">ML &amp; Data Engineers</span>
                <span className="stat-val">
                  {users.filter((u) => u.role === 'ML_ENGINEER' || u.role === 'DATA_ENGINEER').length}
                </span>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper emerald-bg">
                <CheckCircle size={20} className="text-emerald" />
              </div>
              <div className="stat-content">
                <span className="stat-label">Active Accounts</span>
                <span className="stat-val">{users.filter((u) => u.is_active && u.status === 'ACTIVE').length}</span>
              </div>
            </div>
          </div>

          {/* Filter Toolbar */}
          <div className="users-toolbar">
            <div className="search-box-wrapper">
              <Search size={16} className="search-box-icon" />
              <input
                type="text"
                className="search-box-input"
                placeholder="Search by username, full name, or corporate email..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>

            <div className="filters-row">
              <select
                className="filter-select"
                value={roleFilter}
                onChange={(e) => setRoleFilter(e.target.value)}
              >
                <option value="">All Platform Roles</option>
                {roles.map((r) => (
                  <option key={r.id} value={r.name}>
                    {r.display_name} ({r.name})
                  </option>
                ))}
              </select>

              <select
                className="filter-select"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="">All Statuses</option>
                <option value="ACTIVE">ACTIVE</option>
                <option value="SUSPENDED">SUSPENDED</option>
              </select>

              <button
                type="button"
                className="btn-refresh"
                title="Refresh list"
                onClick={fetchUsers}
                disabled={usersLoading}
              >
                <RefreshCw size={15} className={usersLoading ? 'spin-icon' : ''} />
              </button>
            </div>
          </div>

          {/* Users Table */}
          <div className="users-table-card">
            <table className="users-table">
              <thead>
                <tr>
                  <th>User / Display Name</th>
                  <th>Corporate Email</th>
                  <th>Role &amp; Privilege Level</th>
                  <th>Status</th>
                  <th>Auth Provider</th>
                  <th>Last Active</th>
                  <th className="text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {usersLoading ? (
                  <tr>
                    <td colSpan={7} className="table-empty-row">
                      <div className="table-empty-content">
                        <RefreshCw size={22} className="spin-icon text-cyan" style={{ margin: '0 auto 0.4rem auto' }} />
                        <span>Loading users from database...</span>
                      </div>
                    </td>
                  </tr>
                ) : users.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="table-empty-row">
                      <div className="table-empty-content">
                        <Users size={36} className="text-muted" style={{ margin: '0 auto 0.4rem auto' }} />
                        <p style={{ margin: 0, fontWeight: 600, color: 'var(--text-primary)' }}>No platform users found matching your filters.</p>
                        <span style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>Try adjusting your search query or role filter criteria.</span>
                      </div>
                    </td>
                  </tr>
                ) : (
                  users.map((u) => {
                    const initials = u.full_name
                      ? u.full_name
                          .split(' ')
                          .map((n) => n[0])
                          .join('')
                          .slice(0, 2)
                          .toUpperCase()
                      : u.username.slice(0, 2).toUpperCase();

                    return (
                      <tr key={u.id} className="user-row">
                        <td>
                          <div className="user-cell">
                            <div className="user-table-avatar">{initials}</div>
                            <div className="user-cell-meta">
                              <span className="user-cell-name">{u.full_name}</span>
                              <span className="user-cell-username">@{u.username}</span>
                            </div>
                          </div>
                        </td>
                        <td className="font-mono text-muted">{u.email}</td>
                        <td>
                          <span className="role-pill badge-generic">
                            {u.role}
                          </span>
                        </td>
                        <td>
                          <span
                            className={`status-pill ${
                              u.is_active && u.status === 'ACTIVE' ? 'status-active' : 'status-suspended'
                            }`}
                          >
                            <span className="status-dot" />
                            {u.status || (u.is_active ? 'ACTIVE' : 'SUSPENDED')}
                          </span>
                        </td>
                        <td>
                          <span className="provider-tag">{u.auth_provider || 'local'}</span>
                        </td>
                        <td className="text-muted font-mono">
                          {u.last_login_at
                            ? new Date(u.last_login_at).toLocaleString()
                            : 'Never logged in'}
                        </td>
                        <td className="text-right">
                          <div className="actions-cell">
                            <button
                              type="button"
                              className="btn-action-edit"
                              title="Edit user role &amp; credentials"
                              onClick={() => handleOpenEditUser(u)}
                            >
                              <Edit2 size={15} />
                            </button>
                            <button
                              type="button"
                              className="btn-action-delete"
                              title="Deactivate user account"
                              onClick={() => handleOpenDeleteUser(u)}
                              disabled={u.role === 'ADMIN' && users.filter((x) => x.role === 'ADMIN').length <= 1}
                            >
                              <Trash2 size={15} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </>
      )}

      {/* TAB 3: ROLES & PERMISSIONS MATRIX */}
      {activeAdminTab === 'roles' && (
        <div className="roles-matrix-section">
          {/* Stats Cards */}
          <div className="users-stats-grid" style={{ marginBottom: '1.25rem' }}>
            <div className="stat-card">
              <div className="stat-icon-wrapper cyan-bg">
                <Sliders size={20} className="text-cyan" />
              </div>
              <div className="stat-content">
                <span className="stat-label">Platform Roles</span>
                <span className="stat-val">{roles.length}</span>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper purple-bg">
                <LockKeyhole size={20} className="text-purple" />
              </div>
              <div className="stat-content">
                <span className="stat-label">System Built-in</span>
                <span className="stat-val">{roles.filter((r) => r.is_system).length}</span>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper blue-bg">
                <Shield size={20} className="text-blue" />
              </div>
              <div className="stat-content">
                <span className="stat-label">Custom Role Tiers</span>
                <span className="stat-val">{roles.filter((r) => !r.is_system).length}</span>
              </div>
            </div>

            <div className="stat-card">
              <div className="stat-icon-wrapper emerald-bg">
                <CheckCircle size={20} className="text-emerald" />
              </div>
              <div className="stat-content">
                <span className="stat-label">Active Permissions</span>
                <span className="stat-val">{permissionsCatalog.length || 11}</span>
              </div>
            </div>
          </div>

          {/* Filter Toolbar */}
          <div className="users-toolbar" style={{ marginBottom: '1.25rem' }}>
            <div className="search-box-wrapper">
              <Search size={16} className="search-box-icon" />
              <input
                type="text"
                className="search-box-input"
                placeholder="Search roles by name, identifier, or description..."
                value={rolesSearchQuery}
                onChange={(e) => setRolesSearchQuery(e.target.value)}
              />
              {rolesSearchQuery && (
                <button
                  type="button"
                  className="teams-search-clear"
                  onClick={() => setRolesSearchQuery('')}
                  style={{ right: '0.85rem' }}
                >
                  <X size={14} />
                </button>
              )}
            </div>

            <div className="filters-row">
              <button
                type="button"
                className="btn-refresh"
                onClick={fetchRolesAndPermissions}
                title="Refresh Roles"
                disabled={rolesLoading}
              >
                <RefreshCw size={15} className={rolesLoading ? 'spin-icon' : ''} />
              </button>
            </div>
          </div>

          {/* Role Cards Grid */}
          <div className="roles-cards-grid">
            {filteredRoles.length === 0 ? (
              <div className="empty-catalog-state glass-panel" style={{ gridColumn: '1 / -1', padding: '3rem 2rem', textAlign: 'center' }}>
                <Sliders size={40} className="empty-icon" style={{ color: 'var(--text-muted)', margin: '0 auto 1rem' }} />
                <h3 style={{ margin: '0 0 0.5rem', color: 'var(--text-primary)' }}>No roles match your search criteria</h3>
                <p style={{ margin: '0 0 1rem', color: 'var(--text-secondary)', fontSize: '0.88rem' }}>Try searching with a different role title or identifier.</p>
                <button type="button" className="btn btn-secondary" onClick={() => setRolesSearchQuery('')}>Clear Search</button>
              </div>
            ) : (
              filteredRoles.map((r) => {
                const isAdmin = r.name === 'ADMIN';

                return (
                  <div key={r.id} className="role-card">
                    <div className="role-card-header">
                      <div className="role-title-row">
                        <div className="role-name-block">
                          <span className="role-badge-title">{r.display_name}</span>
                          <span className="role-code-tag"><code>{r.name}</code></span>
                        </div>
                        <div className="role-badges-right">
                          {r.is_system ? (
                            <span className="tag-system" title="Built-in system role">
                              <LockKeyhole size={11} />
                              SYSTEM
                            </span>
                          ) : (
                            <span className="tag-custom" title="User-defined custom role">
                              CUSTOM
                            </span>
                          )}
                          <span className="tag-users-count" title="Users assigned this role">
                            <Users size={11} />
                            {r.users_count} users
                          </span>
                        </div>
                      </div>
                      <p className="role-desc">{r.description || 'No description provided.'}</p>
                    </div>

                    {/* Permissions count & summary */}
                    <div className="role-perms-summary">
                      <span className="perms-count-badge">
                        {isAdmin ? `ALL (${permissionsCatalog.length || 11}/${permissionsCatalog.length || 11})` : `${r.permissions.length}/${permissionsCatalog.length || 11}`} Permissions
                      </span>
                      <div className="role-perms-badges">
                        {r.permissions.length === 0 ? (
                          <span className="perm-chip perm-none">No active write permissions (Read-only)</span>
                        ) : (
                          r.permissions.map((p) => (
                            <span key={p} className="perm-chip">
                              {p.replace(/^CREATE_/, '').replace(/_/g, ' ')}
                            </span>
                          ))
                        )}
                      </div>
                    </div>

                    <div className="role-card-footer">
                      <button
                        type="button"
                        className="btn-role-edit"
                        onClick={() => handleOpenEditRole(r)}
                        title="Edit role permissions"
                      >
                        <Edit2 size={14} />
                        <span>Configure Permissions</span>
                      </button>

                      {!r.is_system && (
                        <button
                          type="button"
                          className="btn-role-delete"
                          onClick={() => handleOpenDeleteRole(r)}
                          title="Delete custom role"
                          disabled={r.users_count > 0}
                        >
                          <Trash2 size={14} />
                        </button>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* TAB 2: TEAMS & WORKSPACES */}
      {activeAdminTab === 'teams' && (
        <TeamsPage
          embedded={true}
          onOpenCreateExternal={openCreateTeamExternal}
          onResetOpenCreateExternal={() => setOpenCreateTeamExternal(false)}
        />
      )}

      {/* TAB 4: TASK TYPES & TAXONOMIES */}
      {activeAdminTab === 'taxonomies' && (
        <TaskTaxonomiesManager
          onOpenCreateExternal={openCreateTaxonomyExternal}
          onResetOpenCreateExternal={() => setOpenCreateTaxonomyExternal(false)}
        />
      )}

      {/* TAB 5: ARCHITECTURE FAMILIES */}
      {activeAdminTab === 'architectures' && (
        <ArchitectureFamiliesManager
          onOpenCreateExternal={openCreateArchExternal}
          onResetOpenCreateExternal={() => setOpenCreateArchExternal(false)}
        />
      )}

      {/* TAB 6: CATEGORIES & DOMAINS */}
      {activeAdminTab === 'categories' && (
        <CategoriesManager
          onOpenCreateExternal={openCreateCategoryExternal}
          onResetOpenCreateExternal={() => setOpenCreateCategoryExternal(false)}
        />
      )}

      {/* TAB 7: ML FRAMEWORKS */}
      {activeAdminTab === 'frameworks' && (
        <FrameworksManager
          onOpenCreateExternal={openCreateFrameworkExternal}
          onResetOpenCreateExternal={() => setOpenCreateFrameworkExternal(false)}
        />
      )}

      {/* MODAL: Create User */}
      {showCreateUserModal && (
        <div className="modal-backdrop" onClick={() => setShowCreateUserModal(false)}>
          <div className="modal-dialog" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title-row">
                <div className="modal-icon-badge">
                  <UserPlus size={18} />
                </div>
                <div>
                  <h2 className="modal-title">Create Platform User</h2>
                  <p className="modal-subtitle">Provision account with assigned platform role</p>
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowCreateUserModal(false)}
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleCreateUser} className="modal-form" autoComplete="off">
              {modalError && (
                <div className="alert-banner alert-error" style={{ marginBottom: '1.25rem' }} role="alert">
                  <AlertTriangle size={16} />
                  <span>{modalError}</span>
                </div>
              )}
              <div className="modal-field">
                <label className="modal-label">Full Name <span className="required-star">*</span></label>
                <div className="modal-input-wrap">
                  <UserIcon size={16} className="modal-field-icon" />
                  <input
                    type="text"
                    className="modal-input"
                    placeholder="e.g. Sara Rezai"
                    value={newFullName}
                    onChange={(e) => setNewFullName(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div className="modal-grid-2">
                <div className="modal-field">
                  <label className="modal-label">Username <span className="required-star">*</span></label>
                  <div className="modal-input-wrap">
                    <UserIcon size={16} className="modal-field-icon" />
                    <input
                      type="text"
                      className="modal-input"
                      placeholder="e.g. sara.rezai"
                      value={newUsername}
                      onChange={(e) => setNewUsername(e.target.value)}
                      required
                    />
                  </div>
                </div>

                <div className="modal-field">
                  <label className="modal-label">Corporate Email <span className="required-star">*</span></label>
                  <div className="modal-input-wrap">
                    <Mail size={16} className="modal-field-icon" />
                    <input
                      type="email"
                      className="modal-input"
                      placeholder="sara@sovereign.ai"
                      value={newEmail}
                      onChange={(e) => setNewEmail(e.target.value)}
                      required
                      autoComplete="off"
                    />
                  </div>
                </div>
              </div>

              <div className="modal-field">
                <label className="modal-label">Platform Role <span className="required-star">*</span></label>
                <div className="modal-input-wrap">
                  <Shield size={16} className="modal-field-icon" />
                  <select
                    className="modal-select"
                    value={newUserRole}
                    onChange={(e) => setNewUserRole(e.target.value)}
                  >
                    {roles.map((r) => (
                      <option key={r.id} value={r.name}>
                        {r.display_name} ({r.name})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="modal-field">
                <label className="modal-label">Password <span className="required-star">*</span></label>
                <div className="modal-input-wrap">
                  <Lock size={16} className="modal-field-icon" />
                  <input
                    type="password"
                    className="modal-input"
                    placeholder="Min 8 characters"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    required
                    autoComplete="new-password"
                  />
                </div>
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary btn-cancel"
                  onClick={() => setShowCreateUserModal(false)}
                  disabled={createUserLoading}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary btn-submit"
                  disabled={createUserLoading}
                >
                  {createUserLoading ? (
                    <>
                      <Loader2 size={14} className="spin-icon" />
                      <span>Creating User...</span>
                    </>
                  ) : (
                    <>
                      <UserPlus size={15} />
                      <span>Create User</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL: Edit User */}
      {showEditUserModal && selectedUser && (
        <div className="modal-backdrop" onClick={() => setShowEditUserModal(false)}>
          <div className="modal-dialog" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title-row">
                <div className="modal-icon-badge purple">
                  <Edit2 size={18} />
                </div>
                <div>
                  <h2 className="modal-title">Edit User Privileges</h2>
                  <p className="modal-subtitle">Modifying account for @{selectedUser.username}</p>
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowEditUserModal(false)}
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleUpdateUser} className="modal-form" autoComplete="off">
              {modalError && (
                <div className="alert-banner alert-error" style={{ marginBottom: '1.25rem' }} role="alert">
                  <AlertTriangle size={16} />
                  <span>{modalError}</span>
                </div>
              )}
              <div className="modal-field">
                <label className="modal-label">Full Name <span className="required-star">*</span></label>
                <div className="modal-input-wrap">
                  <UserIcon size={16} className="modal-field-icon" />
                  <input
                    type="text"
                    className="modal-input"
                    value={editUserFullName}
                    onChange={(e) => setEditUserFullName(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div className="modal-field">
                <label className="modal-label">Corporate Email <span className="required-star">*</span></label>
                <div className="modal-input-wrap">
                  <Mail size={16} className="modal-field-icon" />
                  <input
                    type="email"
                    className="modal-input"
                    value={editUserEmail}
                    onChange={(e) => setEditUserEmail(e.target.value)}
                    required
                    autoComplete="off"
                  />
                </div>
              </div>

              <div className="modal-grid-2">
                <div className="modal-field">
                  <label className="modal-label">Role Assignment <span className="required-star">*</span></label>
                  <div className="modal-input-wrap">
                    <Shield size={16} className="modal-field-icon" />
                    <select
                      className="modal-select"
                      value={editUserRole}
                      onChange={(e) => setEditUserRole(e.target.value)}
                    >
                      {roles.map((r) => (
                        <option key={r.id} value={r.name}>
                          {r.display_name} ({r.name})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="modal-field">
                  <label className="modal-label">Account Status <span className="required-star">*</span></label>
                  <div className="modal-input-wrap">
                    <Activity size={16} className="modal-field-icon" />
                    <select
                      className="modal-select"
                      value={editUserStatus}
                      onChange={(e) => setEditUserStatus(e.target.value)}
                    >
                      <option value="ACTIVE">ACTIVE</option>
                      <option value="SUSPENDED">SUSPENDED</option>
                    </select>
                  </div>
                </div>
              </div>

              <div className="modal-field">
                <label className="modal-label">Reset Password (leave blank to keep current)</label>
                <div className="modal-input-wrap">
                  <Lock size={16} className="modal-field-icon" />
                  <input
                    type="password"
                    className="modal-input"
                    placeholder="New password (min 8 chars)"
                    value={editUserPassword}
                    onChange={(e) => setEditUserPassword(e.target.value)}
                    autoComplete="new-password"
                  />
                </div>
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary btn-cancel"
                  onClick={() => setShowEditUserModal(false)}
                  disabled={editUserLoading}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary btn-submit"
                  disabled={editUserLoading}
                >
                  {editUserLoading ? (
                    <>
                      <Loader2 size={14} className="spin-icon" />
                      <span>Updating User...</span>
                    </>
                  ) : (
                    <>
                      <CheckCircle size={15} />
                      <span>Save Changes</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL: Deactivate User Confirmation */}
      {showDeleteUserModal && selectedUser && (
        <div className="modal-backdrop" onClick={() => setShowDeleteUserModal(false)}>
          <div className="modal-dialog modal-danger" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title-row">
                <div className="modal-icon-badge danger">
                  <ShieldAlert size={20} />
                </div>
                <div>
                  <h2 className="modal-title text-danger">Deactivate User Account</h2>
                  <p className="modal-subtitle">Security revocation &amp; session termination</p>
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowDeleteUserModal(false)}
              >
                <X size={18} />
              </button>
            </div>

            {modalError && (
              <div className="alert-banner alert-error" style={{ margin: '1rem 1.5rem 0' }} role="alert">
                <AlertTriangle size={16} />
                <span>{modalError}</span>
              </div>
            )}

            <div className="modal-body-content">
              <p>
                Are you sure you want to deactivate the user account for{' '}
                <strong>{selectedUser.full_name}</strong> (<code>@{selectedUser.username}</code>)?
              </p>
              <div className="danger-notice-box">
                <p>This administrative action will immediately:</p>
                <ul>
                  <li>Revoke all active browser sessions</li>
                  <li>Invalidate all personal API tokens</li>
                  <li>Set account status to <strong>SUSPENDED</strong></li>
                </ul>
              </div>
            </div>

            <div className="modal-footer">
              <button
                type="button"
                className="btn btn-secondary btn-cancel"
                onClick={() => setShowDeleteUserModal(false)}
                disabled={deleteUserLoading}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger btn-danger-confirm"
                onClick={handleDeleteUser}
                disabled={deleteUserLoading}
              >
                {deleteUserLoading ? (
                  <>
                    <Loader2 size={14} className="spin-icon" />
                    <span>Deactivating...</span>
                  </>
                ) : (
                  <>
                    <Trash2 size={15} />
                    <span>Confirm Deactivation</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL: Create Custom Role */}
      {showCreateRoleModal && (
        <div className="modal-backdrop" onClick={() => setShowCreateRoleModal(false)}>
          <div className="modal-dialog modal-wide" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title-row">
                <div className="modal-icon-badge">
                  <Sliders size={18} />
                </div>
                <div>
                  <h2 className="modal-title">Define Custom Role</h2>
                  <p className="modal-subtitle">Configure an organizational role and its exact permitted actions</p>
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowCreateRoleModal(false)}
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleCreateRole} className="modal-form">
              {modalError && (
                <div className="alert-banner alert-error" style={{ marginBottom: '1.25rem' }} role="alert">
                  <AlertTriangle size={16} />
                  <span>{modalError}</span>
                </div>
              )}
              <div className="modal-grid-2">
                <div className="modal-field">
                  <label className="modal-label">Role Identifier <span className="required-star">*</span></label>
                  <input
                    type="text"
                    className="modal-input font-mono"
                    placeholder="e.g. AI_RESEARCHER"
                    value={newRoleName}
                    onChange={(e) => setNewRoleName(e.target.value)}
                    required
                  />
                  <span className="field-hint">Uppercase letters and underscores only</span>
                </div>

                <div className="modal-field">
                  <label className="modal-label">Display Name <span className="required-star">*</span></label>
                  <input
                    type="text"
                    className="modal-input"
                    placeholder="e.g. AI Researcher"
                    value={newRoleDisplayName}
                    onChange={(e) => setNewRoleDisplayName(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div className="modal-field">
                <label className="modal-label">Description</label>
                <input
                  type="text"
                  className="modal-input"
                  placeholder="e.g. Conducts exploratory foundation model research and training"
                  value={newRoleDesc}
                  onChange={(e) => setNewRoleDesc(e.target.value)}
                />
              </div>

              <div className="modal-field">
                <label className="modal-label">Select Permissions ({newRolePermissions.length} selected)</label>
                <div className="perms-checklist-container">
                  {permissionCategories.map((cat) => (
                    <div key={cat} className="perms-cat-group">
                      <span className="perms-cat-header">{cat}</span>
                      <div className="perms-cat-items">
                        {permissionsCatalog
                          .filter((p) => p.category === cat)
                          .map((p) => {
                            const isChecked = newRolePermissions.includes(p.action);
                            return (
                              <label key={p.action} className={`perm-checkbox-item ${isChecked ? 'checked' : ''}`}>
                                <input
                                  type="checkbox"
                                  checked={isChecked}
                                  onChange={() => toggleNewRolePermission(p.action)}
                                />
                                <div className="perm-checkbox-info">
                                  <span className="perm-checkbox-title">{p.label}</span>
                                  <span className="perm-checkbox-desc">{p.description}</span>
                                </div>
                              </label>
                            );
                          })}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary btn-cancel"
                  onClick={() => setShowCreateRoleModal(false)}
                  disabled={createRoleLoading}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary btn-submit"
                  disabled={createRoleLoading || !newRoleName.trim()}
                >
                  {createRoleLoading ? (
                    <>
                      <Loader2 size={14} className="spin-icon" />
                      <span>Creating Role...</span>
                    </>
                  ) : (
                    <>
                      <Plus size={15} />
                      <span>Create Role</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL: Edit Role Permissions */}
      {showEditRoleModal && selectedRole && (
        <div className="modal-backdrop" onClick={() => setShowEditRoleModal(false)}>
          <div className="modal-dialog modal-wide" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title-row">
                <div className="modal-icon-badge purple">
                  <Sliders size={18} />
                </div>
                <div>
                  <h2 className="modal-title">Configure Permissions: {selectedRole.display_name}</h2>
                  <p className="modal-subtitle">
                    Identifier: <code>{selectedRole.name}</code> {selectedRole.is_system && '• Built-in System Role'}
                  </p>
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowEditRoleModal(false)}
              >
                <X size={18} />
              </button>
            </div>

            <form onSubmit={handleUpdateRole} className="modal-form">
              {modalError && (
                <div className="alert-banner alert-error" style={{ marginBottom: '1.25rem' }} role="alert">
                  <AlertTriangle size={16} />
                  <span>{modalError}</span>
                </div>
              )}
              <div className="modal-grid-2">
                <div className="modal-field">
                  <label className="modal-label">Display Name <span className="required-star">*</span></label>
                  <input
                    type="text"
                    className="modal-input"
                    value={editRoleDisplayName}
                    onChange={(e) => setEditRoleDisplayName(e.target.value)}
                    required
                  />
                </div>

                <div className="modal-field">
                  <label className="modal-label">Description</label>
                  <input
                    type="text"
                    className="modal-input"
                    value={editRoleDesc}
                    onChange={(e) => setEditRoleDesc(e.target.value)}
                  />
                </div>
              </div>

              {selectedRole.name === 'ADMIN' ? (
                <div className="admin-universal-notice">
                  <Shield size={16} />
                  <span>
                    The <strong>ADMIN</strong> role maintains universal execution rights across all {permissionsCatalog.length || 11} platform permissions to prevent system deadlock.
                  </span>
                </div>
              ) : (
                <div className="modal-field">
                  <label className="modal-label">
                    Granted Permissions ({editRolePermissions.length} active of {permissionsCatalog.length || 11})
                  </label>
                  <div className="perms-checklist-container">
                    {permissionCategories.map((cat) => (
                      <div key={cat} className="perms-cat-group">
                        <span className="perms-cat-header">{cat}</span>
                        <div className="perms-cat-items">
                          {permissionsCatalog
                            .filter((p) => p.category === cat)
                            .map((p) => {
                              const isChecked = editRolePermissions.includes(p.action);
                              return (
                                <label key={p.action} className={`perm-checkbox-item ${isChecked ? 'checked' : ''}`}>
                                  <input
                                    type="checkbox"
                                    checked={isChecked}
                                    onChange={() => toggleEditPermission(p.action)}
                                  />
                                  <div className="perm-checkbox-info">
                                    <span className="perm-checkbox-title">{p.label}</span>
                                    <span className="perm-checkbox-desc">{p.description}</span>
                                  </div>
                                </label>
                              );
                            })}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="modal-footer">
                <button
                  type="button"
                  className="btn btn-secondary btn-cancel"
                  onClick={() => setShowEditRoleModal(false)}
                  disabled={editRoleLoading}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary btn-submit"
                  disabled={editRoleLoading}
                >
                  {editRoleLoading ? (
                    <>
                      <Loader2 size={14} className="spin-icon" />
                      <span>Saving Permissions...</span>
                    </>
                  ) : (
                    <>
                      <CheckCircle size={15} />
                      <span>Save Permissions</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL: Delete Role Confirmation */}
      {showDeleteRoleModal && selectedRole && (
        <div className="modal-backdrop" onClick={() => setShowDeleteRoleModal(false)}>
          <div className="modal-dialog modal-danger" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title-row">
                <div className="modal-icon-badge danger">
                  <ShieldAlert size={20} />
                </div>
                <div>
                  <h2 className="modal-title text-danger">Delete Custom Role</h2>
                  <p className="modal-subtitle">Permanent removal of role definition</p>
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setShowDeleteRoleModal(false)}
              >
                <X size={18} />
              </button>
            </div>

            <div className="modal-body-content">
              <p>
                Are you sure you want to delete the custom role <strong>{selectedRole.display_name}</strong> (<code>{selectedRole.name}</code>)?
              </p>
            </div>

            <div className="modal-footer">
              <button
                type="button"
                className="btn btn-secondary btn-cancel"
                onClick={() => setShowDeleteRoleModal(false)}
                disabled={deleteRoleLoading}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger btn-danger-confirm"
                onClick={handleDeleteRole}
                disabled={deleteRoleLoading}
              >
                {deleteRoleLoading ? (
                  <>
                    <Loader2 size={14} className="spin-icon" />
                    <span>Deleting...</span>
                  </>
                ) : (
                  <>
                    <Trash2 size={15} />
                    <span>Confirm Deletion</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      <style>{`
        .users-page-container {
          padding: 2rem;
          max-width: 1440px;
          margin: 0 auto;
          display: flex;
          flex-direction: column;
          gap: 1.5rem;
        }

        .users-header-row {
          display: flex;
          align-items: flex-start;
          justify-content: space-between;
          gap: 1.5rem;
          flex-wrap: wrap;
        }

        .users-badge-row {
          display: flex;
          align-items: center;
          gap: 0.5rem;
          margin-bottom: 0.45rem;
        }

        .badge-admin-tag {
          display: inline-flex;
          align-items: center;
          gap: 0.35rem;
          font-size: 0.65rem;
          font-weight: 700;
          font-family: var(--font-mono);
          letter-spacing: 0.08em;
          color: var(--accent-cyan);
          background: rgba(6, 182, 212, 0.1);
          border: 1px solid var(--border-cyan);
          padding: 0.15rem 0.5rem;
          border-radius: 4px;
        }

        .badge-version {
          font-size: 0.65rem;
          font-weight: 600;
          font-family: var(--font-mono);
          color: var(--text-muted);
          background: rgba(255, 255, 255, 0.04);
          padding: 0.15rem 0.45rem;
          border-radius: 4px;
        }

        .users-page-title {
          font-size: 1.75rem;
          font-weight: 700;
          font-family: var(--font-display);
          color: var(--text-primary);
          letter-spacing: -0.02em;
        }

        .users-page-desc {
          font-size: 0.875rem;
          color: var(--text-secondary);
          max-width: 750px;
          line-height: 1.5;
          margin-top: 0.25rem;
        }

        /* Add Project / Create User Button (Unified Pill Shape & Royal Blue Theme) */
        .hf-btn-add-project,
        .btn-primary-create {
          height: 36px;
          padding: 0 1rem;
          border-radius: 9999px;
          background: #2563eb !important;
          color: #ffffff !important;
          font-size: 0.82rem;
          font-weight: 600;
          display: inline-flex;
          align-items: center;
          gap: 0.4rem;
          border: none;
          cursor: pointer;
          transition: all 0.15s ease;
          white-space: nowrap;
          box-shadow: 0 2px 8px rgba(37, 99, 235, 0.35);
        }

        .hf-btn-add-project:hover,
        .btn-primary-create:hover {
          background: #1d4ed8 !important;
          transform: translateY(-1px);
          box-shadow: 0 4px 12px rgba(37, 99, 235, 0.45);
        }

        /* Admin Nav Tabs */
        .admin-nav-tabs {
          display: flex;
          align-items: center;
          gap: 0.5rem;
          border-bottom: 1px solid var(--border-medium);
          padding-bottom: 0.6rem;
          margin-bottom: 0.35rem;
          overflow-x: auto;
        }

        .admin-tab-btn {
          display: inline-flex;
          align-items: center;
          gap: 0.55rem;
          padding: 0.55rem 1rem;
          background: transparent;
          border: 1px solid transparent;
          border-radius: 8px;
          color: var(--text-secondary);
          font-size: 0.85rem;
          font-weight: 600;
          cursor: pointer;
          transition: all var(--transition-fast);
          white-space: nowrap;
          user-select: none;
        }

        .admin-tab-btn:hover {
          background: rgba(255, 255, 255, 0.05);
          color: var(--text-primary);
          border-color: rgba(255, 255, 255, 0.08);
        }

        .admin-tab-btn.active {
          background: rgba(6, 182, 212, 0.12);
          border-color: rgba(6, 182, 212, 0.35);
          color: #ffffff;
          box-shadow: 0 0 12px rgba(6, 182, 212, 0.12);
        }

        .admin-tab-btn.active svg {
          color: var(--accent-cyan);
        }

        .admin-tab-count {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          min-width: 22px;
          height: 20px;
          padding: 0 6px;
          border-radius: 9999px;
          background: rgba(255, 255, 255, 0.07);
          border: 1px solid rgba(255, 255, 255, 0.1);
          color: var(--text-muted);
          font-size: 0.72rem;
          font-weight: 700;
          line-height: 1;
          transition: all var(--transition-fast);
        }

        .admin-tab-btn:hover .admin-tab-count {
          background: rgba(255, 255, 255, 0.12);
          color: var(--text-primary);
        }

        .admin-tab-btn.active .admin-tab-count {
          background: rgba(6, 182, 212, 0.2);
          border-color: rgba(6, 182, 212, 0.4);
          color: var(--accent-cyan);
        }

        /* Stats Grid */
        .users-stats-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
          gap: 1rem;
        }

        .stat-card {
          background: rgba(15, 23, 42, 0.6);
          backdrop-filter: blur(16px);
          border: 1px solid var(--border-subtle);
          border-radius: 12px;
          padding: 1.15rem 1.25rem;
          display: flex;
          align-items: center;
          gap: 1rem;
          min-height: 86px;
          box-sizing: border-box;
          transition: border-color var(--transition-fast);
        }

        .stat-icon-wrapper {
          width: 44px;
          height: 44px;
          border-radius: 10px;
          display: flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
        }

        .cyan-bg { background: rgba(6, 182, 212, 0.12); border: 1px solid rgba(6, 182, 212, 0.25); }
        .purple-bg { background: rgba(168, 85, 247, 0.12); border: 1px solid rgba(168, 85, 247, 0.25); }
        .blue-bg { background: rgba(59, 130, 246, 0.12); border: 1px solid rgba(59, 130, 246, 0.25); }
        .emerald-bg { background: rgba(16, 185, 129, 0.12); border: 1px solid rgba(16, 185, 129, 0.25); }
        .amber-bg { background: rgba(245, 158, 11, 0.12); border: 1px solid rgba(245, 158, 11, 0.25); }

        .text-cyan { color: var(--accent-cyan); }
        .text-purple { color: var(--accent-purple); }
        .text-blue { color: var(--accent-blue); }
        .text-emerald { color: var(--accent-emerald); }
        .text-amber { color: #f59e0b; }

        .stat-content {
          display: flex;
          flex-direction: column;
        }

        .stat-label {
          font-size: 0.75rem;
          color: var(--text-muted);
          font-weight: 500;
          text-transform: uppercase;
          letter-spacing: 0.04em;
        }

        .stat-val {
          font-size: 1.45rem;
          font-weight: 700;
          color: var(--text-primary);
          font-family: var(--font-display);
          line-height: 1.2;
        }

        /* Alerts */
        .alert-banner {
          display: flex;
          align-items: center;
          gap: 0.75rem;
          padding: 0.85rem 1.15rem;
          border-radius: 8px;
          font-size: 0.85rem;
        }

        .alert-success {
          background: rgba(16, 185, 129, 0.15);
          border: 1px solid rgba(16, 185, 129, 0.35);
          color: #a7f3d0;
        }

        .alert-error {
          background: rgba(244, 63, 94, 0.15);
          border: 1px solid rgba(244, 63, 94, 0.35);
          color: #fecdd3;
        }

        /* Toolbar */
        .users-toolbar {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 1rem;
          flex-wrap: wrap;
        }

        .search-box-wrapper {
          position: relative;
          display: flex;
          align-items: center;
          flex: 1;
          min-width: 280px;
        }

        .search-box-icon {
          position: absolute;
          left: 0.85rem;
          color: var(--text-muted);
          pointer-events: none;
        }

        .search-box-input {
          width: 100%;
          padding: 0.55rem 0.85rem 0.55rem 2.45rem;
          background: rgba(15, 23, 42, 0.7);
          border: 1px solid var(--border-medium);
          border-radius: 8px;
          color: var(--text-primary);
          font-size: 0.85rem;
          outline: none;
          transition: all var(--transition-fast);
        }

        .search-box-input:focus {
          border-color: var(--accent-cyan);
          background: rgba(15, 23, 42, 0.95);
          box-shadow: 0 0 0 3px rgba(6, 182, 212, 0.15);
        }

        .filters-row {
          display: flex;
          align-items: center;
          gap: 0.5rem;
        }

        .filter-select {
          padding: 0.55rem 0.85rem;
          background: rgba(15, 23, 42, 0.7);
          border: 1px solid var(--border-medium);
          border-radius: 8px;
          color: var(--text-primary);
          font-size: 0.825rem;
          outline: none;
          cursor: pointer;
        }

        .btn-refresh {
          padding: 0.55rem 0.75rem;
          background: rgba(255, 255, 255, 0.05);
          border: 1px solid var(--border-subtle);
          border-radius: 8px;
          color: var(--text-secondary);
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
          transition: all var(--transition-fast);
        }

        .btn-refresh:hover {
          background: rgba(255, 255, 255, 0.1);
          color: var(--text-primary);
        }

        .spin-icon {
          animation: spin 1s linear infinite;
        }

        @keyframes spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }

        /* Table Card */
        .users-table-card {
          background: rgba(15, 23, 42, 0.65);
          backdrop-filter: blur(20px);
          border: 1px solid var(--border-subtle);
          border-radius: 12px;
          overflow-x: auto;
          box-shadow: var(--shadow-md);
        }

        .users-table {
          width: 100%;
          border-collapse: collapse;
          text-align: left;
          font-size: 0.85rem;
        }

        .users-table th {
          padding: 0.85rem 1.15rem;
          background: rgba(255, 255, 255, 0.02);
          border-bottom: 1px solid var(--border-medium);
          color: var(--text-muted);
          font-size: 0.75rem;
          font-weight: 600;
          letter-spacing: 0.04em;
          text-transform: uppercase;
        }

        .users-table td {
          padding: 0.9rem 1.15rem;
          border-bottom: 1px solid var(--border-subtle);
          color: var(--text-secondary);
        }

        .user-row:hover {
          background: rgba(255, 255, 255, 0.025);
        }

        .user-cell {
          display: flex;
          align-items: center;
          gap: 0.75rem;
        }

        .user-table-avatar {
          width: 34px;
          height: 34px;
          border-radius: 8px;
          background: linear-gradient(135deg, #06b6d4, #6366f1);
          color: #ffffff;
          font-size: 0.8rem;
          font-weight: 700;
          display: flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
        }

        .user-cell-meta {
          display: flex;
          flex-direction: column;
        }

        .user-cell-name {
          font-weight: 600;
          color: var(--text-primary);
        }

        .user-cell-username {
          font-size: 0.75rem;
          color: var(--text-muted);
          font-family: var(--font-mono);
        }

        .role-pill {
          display: inline-block;
          padding: 0.15rem 0.5rem;
          border-radius: 4px;
          font-size: 0.7rem;
          font-weight: 700;
          font-family: var(--font-mono);
          letter-spacing: 0.03em;
        }

        .badge-generic {
          color: var(--accent-cyan);
          background: rgba(6, 182, 212, 0.12);
          border: 1px solid rgba(6, 182, 212, 0.3);
        }

        .status-pill {
          display: inline-flex;
          align-items: center;
          gap: 0.4rem;
          padding: 0.15rem 0.5rem;
          border-radius: 9999px;
          font-size: 0.72rem;
          font-weight: 600;
          font-family: var(--font-mono);
        }

        .status-dot {
          width: 6px;
          height: 6px;
          border-radius: 50%;
        }

        .status-active {
          color: #34d399;
          background: rgba(52, 211, 153, 0.12);
          border: 1px solid rgba(52, 211, 153, 0.3);
        }
        .status-active .status-dot {
          background: #34d399;
          box-shadow: 0 0 6px #34d399;
        }

        .status-suspended {
          color: #f87171;
          background: rgba(248, 113, 113, 0.12);
          border: 1px solid rgba(248, 113, 113, 0.3);
        }
        .status-suspended .status-dot {
          background: #f87171;
        }

        .provider-tag {
          font-size: 0.72rem;
          font-family: var(--font-mono);
          color: var(--text-muted);
          background: rgba(255, 255, 255, 0.05);
          padding: 0.15rem 0.4rem;
          border-radius: 4px;
        }

        .actions-cell {
          display: inline-flex;
          align-items: center;
          gap: 0.45rem;
        }

        .btn-action-edit,
        .btn-action-delete {
          padding: 0.4rem;
          background: rgba(255, 255, 255, 0.05);
          border: 1px solid var(--border-subtle);
          border-radius: 6px;
          color: var(--text-secondary);
          cursor: pointer;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          transition: all var(--transition-fast);
        }

        .btn-action-edit:hover {
          background: rgba(6, 182, 212, 0.15);
          border-color: rgba(6, 182, 212, 0.4);
          color: var(--accent-cyan);
        }

        .btn-action-delete:hover:not(:disabled) {
          background: rgba(244, 63, 94, 0.15);
          border-color: rgba(244, 63, 94, 0.4);
          color: var(--accent-rose);
        }

        .btn-action-delete:disabled {
          opacity: 0.3;
          cursor: not-allowed;
        }

        /* -------------------------------------------------------------------------
           Roles & Permissions Matrix Tab Styles
           ------------------------------------------------------------------------- */
        .roles-matrix-section {
          display: flex;
          flex-direction: column;
          gap: 1.5rem;
        }

        .roles-cards-grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
          gap: 1.25rem;
        }

        .role-card {
          background: rgba(15, 23, 42, 0.7);
          backdrop-filter: blur(16px);
          border: 1px solid var(--border-medium);
          border-radius: 12px;
          padding: 1.25rem;
          display: flex;
          flex-direction: column;
          justify-content: space-between;
          gap: 1rem;
          transition: all var(--transition-fast);
        }

        .role-card:hover {
          border-color: rgba(6, 182, 212, 0.4);
          box-shadow: 0 4px 20px rgba(0, 0, 0, 0.4);
        }

        .role-title-row {
          display: flex;
          align-items: flex-start;
          justify-content: space-between;
          gap: 0.5rem;
          margin-bottom: 0.4rem;
        }

        .role-name-block {
          display: flex;
          flex-direction: column;
        }

        .role-badge-title {
          font-size: 1.05rem;
          font-weight: 700;
          color: var(--text-primary);
        }

        .role-code-tag {
          font-size: 0.72rem;
          color: var(--accent-cyan);
          font-family: var(--font-mono);
        }

        .role-badges-right {
          display: flex;
          align-items: center;
          gap: 0.35rem;
        }

        .tag-system {
          display: inline-flex;
          align-items: center;
          gap: 0.25rem;
          font-size: 0.6rem;
          font-weight: 700;
          font-family: var(--font-mono);
          background: rgba(168, 85, 247, 0.15);
          color: var(--accent-purple);
          border: 1px solid rgba(168, 85, 247, 0.35);
          padding: 0.1rem 0.4rem;
          border-radius: 4px;
        }

        .tag-custom {
          font-size: 0.6rem;
          font-weight: 700;
          font-family: var(--font-mono);
          background: rgba(6, 182, 212, 0.15);
          color: var(--accent-cyan);
          border: 1px solid rgba(6, 182, 212, 0.35);
          padding: 0.1rem 0.4rem;
          border-radius: 4px;
        }

        .tag-users-count {
          display: inline-flex;
          align-items: center;
          gap: 0.25rem;
          font-size: 0.65rem;
          color: var(--text-muted);
          background: rgba(255, 255, 255, 0.05);
          padding: 0.1rem 0.45rem;
          border-radius: 4px;
          font-family: var(--font-mono);
        }

        .role-desc {
          font-size: 0.8rem;
          color: var(--text-secondary);
          line-height: 1.45;
        }

        .role-perms-summary {
          display: flex;
          flex-direction: column;
          gap: 0.5rem;
          background: rgba(10, 14, 24, 0.6);
          padding: 0.75rem;
          border-radius: 8px;
          border: 1px solid var(--border-subtle);
        }

        .perms-count-badge {
          font-size: 0.72rem;
          font-weight: 600;
          font-family: var(--font-mono);
          color: var(--accent-cyan);
        }

        .role-perms-badges {
          display: flex;
          flex-wrap: wrap;
          gap: 0.35rem;
        }

        .perm-chip {
          font-size: 0.65rem;
          font-weight: 500;
          padding: 0.15rem 0.4rem;
          border-radius: 4px;
          background: rgba(255, 255, 255, 0.06);
          border: 1px solid var(--border-subtle);
          color: var(--text-secondary);
          text-transform: capitalize;
        }

        .perm-none {
          color: var(--text-muted);
          font-style: italic;
        }

        .role-card-footer {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 0.5rem;
          padding-top: 0.5rem;
          border-top: 1px solid var(--border-subtle);
        }

        .btn-role-edit {
          display: inline-flex;
          align-items: center;
          gap: 0.4rem;
          padding: 0.45rem 0.85rem;
          background: rgba(255, 255, 255, 0.06);
          border: 1px solid var(--border-medium);
          border-radius: 6px;
          color: var(--text-primary);
          font-size: 0.8rem;
          font-weight: 500;
          cursor: pointer;
          transition: all var(--transition-fast);
        }

        .btn-role-edit:hover {
          background: rgba(6, 182, 212, 0.15);
          border-color: var(--accent-cyan);
          color: var(--accent-cyan);
        }

        .btn-role-delete {
          padding: 0.45rem;
          background: rgba(244, 63, 94, 0.08);
          border: 1px solid rgba(244, 63, 94, 0.2);
          border-radius: 6px;
          color: var(--accent-rose);
          cursor: pointer;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          transition: all var(--transition-fast);
        }

        .btn-role-delete:hover:not(:disabled) {
          background: rgba(244, 63, 94, 0.2);
          border-color: var(--accent-rose);
        }

        .btn-role-delete:disabled {
          opacity: 0.3;
          cursor: not-allowed;
        }

        /* -------------------------------------------------------------------------
           Perms Checklist in Modals
           ------------------------------------------------------------------------- */
        .modal-wide {
          max-width: 740px !important;
        }

        .perms-checklist-container {
          display: flex;
          flex-direction: column;
          gap: 0.75rem;
          max-height: 240px;
          overflow-y: auto;
          padding: 0.75rem;
          background: rgba(10, 15, 28, 0.55);
          border: 1px solid var(--border-subtle);
          border-radius: 10px;
        }

        .perms-cat-group {
          display: flex;
          flex-direction: column;
          gap: 0.4rem;
        }

        .perms-cat-header {
          font-size: 0.72rem;
          font-weight: 700;
          text-transform: uppercase;
          letter-spacing: 0.05em;
          color: var(--accent-cyan);
          padding-bottom: 0.2rem;
          border-bottom: 1px solid var(--border-subtle);
        }

        .perms-cat-items {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 0.5rem;
        }

        @media (max-width: 640px) {
          .perms-cat-items {
            grid-template-columns: 1fr;
          }
        }

        .perm-checkbox-item {
          display: flex;
          align-items: flex-start;
          gap: 0.65rem;
          padding: 0.55rem 0.75rem;
          background: rgba(15, 23, 42, 0.6);
          border: 1px solid var(--border-subtle);
          border-radius: 8px;
          cursor: pointer;
          transition: all var(--transition-fast);
        }

        .perm-checkbox-item:hover {
          background: rgba(255, 255, 255, 0.04);
          border-color: var(--border-medium);
        }

        .perm-checkbox-item.checked {
          background: rgba(6, 182, 212, 0.12);
          border-color: rgba(6, 182, 212, 0.45);
        }

        .perm-checkbox-item input[type="checkbox"] {
          margin-top: 0.2rem;
          accent-color: var(--accent-cyan);
          cursor: pointer;
        }

        .perm-checkbox-info {
          display: flex;
          flex-direction: column;
          gap: 0.1rem;
        }

        .perm-checkbox-title {
          font-size: 0.8rem;
          font-weight: 600;
          color: var(--text-primary);
        }

        .perm-checkbox-desc {
          font-size: 0.7rem;
          color: var(--text-muted);
          line-height: 1.35;
        }

        .field-hint {
          font-size: 0.68rem;
          color: var(--text-muted);
        }

        .admin-universal-notice {
          display: flex;
          align-items: center;
          gap: 0.75rem;
          padding: 0.85rem 1rem;
          border-radius: 8px;
          background: rgba(6, 182, 212, 0.1);
          border: 1px solid rgba(6, 182, 212, 0.3);
          color: var(--text-primary);
          font-size: 0.825rem;
        }

        /* -------------------------------------------------------------------------
           Generic Modal Styles (Fixed Height & Dedicated Scrolling)
           ------------------------------------------------------------------------- */
        .modal-backdrop {
          position: fixed;
          top: 0;
          left: 0;
          right: 0;
          bottom: 0;
          background: rgba(0, 0, 0, 0.75);
          backdrop-filter: blur(8px);
          -webkit-backdrop-filter: blur(8px);
          z-index: 10000;
          display: flex;
          align-items: center;
          justify-content: center;
          padding: 1.25rem;
          overflow-y: auto;
          box-sizing: border-box;
        }

        .modal-dialog {
          width: 100%;
          max-width: 520px;
          max-height: min(90vh, 760px);
          display: flex;
          flex-direction: column;
          background: var(--bg-surface-elevated, rgba(15, 23, 42, 0.96));
          border: 1px solid var(--border-medium);
          border-radius: 14px;
          padding: 1.4rem 1.6rem;
          box-shadow: var(--shadow-lg), 0 0 35px rgba(6, 182, 212, 0.15);
          animation: modalFade 150ms ease-out;
          overflow: hidden;
          box-sizing: border-box;
          margin: auto;
          position: relative;
        }

        .modal-dialog.modal-wide {
          max-width: 740px;
          max-height: min(92vh, 800px);
        }

        .modal-danger {
          border-color: rgba(244, 63, 94, 0.4);
          box-shadow: var(--shadow-lg), 0 0 35px rgba(244, 63, 94, 0.15);
        }

        @keyframes modalFade {
          from { opacity: 0; transform: scale(0.97); }
          to { opacity: 1; transform: scale(1); }
        }

        .modal-header {
          display: flex;
          align-items: flex-start;
          justify-content: space-between;
          margin-bottom: 0.85rem;
          padding-bottom: 0.75rem;
          border-bottom: 1px solid var(--border-subtle);
          flex-shrink: 0;
        }

        .modal-title-row {
          display: flex;
          align-items: center;
          gap: 0.75rem;
        }

        .modal-icon-badge {
          width: 38px;
          height: 38px;
          border-radius: 8px;
          background: rgba(6, 182, 212, 0.15);
          border: 1px solid rgba(6, 182, 212, 0.3);
          color: var(--accent-cyan);
          display: flex;
          align-items: center;
          justify-content: center;
        }

        .modal-icon-badge.purple {
          background: rgba(168, 85, 247, 0.15);
          border-color: rgba(168, 85, 247, 0.3);
          color: var(--accent-purple);
        }

        .modal-icon-badge.danger {
          background: rgba(244, 63, 94, 0.15);
          border-color: rgba(244, 63, 94, 0.3);
          color: var(--accent-rose);
        }

        .modal-title {
          font-size: 1.15rem;
          font-weight: 700;
          color: var(--text-primary);
        }

        .modal-subtitle {
          font-size: 0.75rem;
          color: var(--text-muted);
        }

        .modal-close-btn {
          background: transparent;
          border: 1px solid transparent;
          border-radius: 8px;
          color: var(--text-muted);
          cursor: pointer;
          width: 32px;
          height: 32px;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          padding: 0;
          transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1);
        }

        .modal-close-btn:hover {
          background: rgba(14, 165, 233, 0.16) !important;
          border: 1px solid rgba(56, 189, 248, 0.5) !important;
          color: #38bdf8 !important;
          box-shadow: 0 0 10px rgba(14, 165, 233, 0.28) !important;
        }

        [data-theme="light"] .modal-close-btn:hover {
          background: #dff2fe !important;
          border: 1px solid #7cd2fc !important;
          color: #0284c7 !important;
          box-shadow: 0 2px 8px rgba(14, 165, 233, 0.22) !important;
        }

        .modal-form {
          display: flex;
          flex-direction: column;
          gap: 0.9rem;
          flex: 1;
          min-height: 0;
          overflow-y: auto;
          padding-right: 0.4rem;
        }

        .modal-form::-webkit-scrollbar,
        .perms-checklist-container::-webkit-scrollbar {
          width: 5px;
        }

        .modal-form::-webkit-scrollbar-track,
        .perms-checklist-container::-webkit-scrollbar-track {
          background: transparent;
        }

        .modal-form::-webkit-scrollbar-thumb,
        .perms-checklist-container::-webkit-scrollbar-thumb {
          background: rgba(255, 255, 255, 0.15);
          border-radius: 9999px;
        }

        [data-theme="light"] .modal-form::-webkit-scrollbar-thumb,
        [data-theme="light"] .perms-checklist-container::-webkit-scrollbar-thumb {
          background: #cbd5e1 !important;
        }

        .modal-grid-2 {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 0.75rem;
        }

        .modal-field {
          display: flex;
          flex-direction: column;
          gap: 0.35rem;
        }

        .modal-label {
          font-size: 0.75rem;
          font-weight: 600;
          color: var(--text-secondary);
        }

        .modal-input-wrap {
          position: relative;
          display: flex;
          align-items: center;
        }

        .modal-field-icon {
          position: absolute;
          left: 0.75rem;
          color: var(--text-muted);
          pointer-events: none;
        }

        .modal-input,
        .modal-select {
          width: 100%;
          padding: 0.55rem 0.75rem;
          background: var(--bg-surface, rgba(10, 15, 28, 0.8));
          border: 1px solid var(--border-medium);
          border-radius: 8px;
          color: var(--text-primary);
          font-size: 0.85rem;
          outline: none;
          transition: all var(--transition-fast);
        }

        .modal-input-wrap .modal-input,
        .modal-input-wrap .modal-select {
          padding-left: 2.25rem;
        }

        .modal-input:focus,
        .modal-select:focus {
          border-color: var(--accent-cyan);
          box-shadow: 0 0 0 2px rgba(6, 182, 212, 0.15);
        }

        .modal-input:-webkit-autofill,
        .modal-input:-webkit-autofill:hover,
        .modal-input:-webkit-autofill:focus {
          -webkit-box-shadow: 0 0 0 1000px var(--bg-surface, #0a0f1c) inset !important;
          box-shadow: 0 0 0 1000px var(--bg-surface, #0a0f1c) inset !important;
          -webkit-text-fill-color: var(--text-primary, #f8fafc) !important;
          color: var(--text-primary, #f8fafc) !important;
          caret-color: var(--text-primary, #f8fafc) !important;
        }

        .modal-footer {
          display: flex;
          align-items: center;
          justify-content: flex-end;
          gap: 0.75rem;
          margin-top: auto;
          padding-top: 0.85rem;
          flex-shrink: 0;
          border-top: 1px solid var(--border-subtle);
        }

        .btn-cancel {
          height: 36px;
          padding: 0 1.15rem;
          border-radius: 9999px;
          background: #0d1322;
          border: 1px solid rgba(255, 255, 255, 0.14);
          color: #cbd5e1;
          font-size: 0.82rem;
          font-weight: 600;
          cursor: pointer;
          transition: all 0.15s cubic-bezier(0.4, 0, 0.2, 1);
          display: inline-flex;
          align-items: center;
          justify-content: center;
          gap: 0.45rem;
          box-sizing: border-box;
        }

        .btn-cancel:hover:not(:disabled) {
          background: #141c2e;
          border-color: rgba(255, 255, 255, 0.28);
          color: #ffffff;
          transform: translateY(-1px);
          box-shadow: 0 2px 8px rgba(0, 0, 0, 0.3);
        }

        .btn-submit {
          height: 36px;
          padding: 0 1.15rem;
          border-radius: 9999px;
          background: #2563eb !important;
          border: 1px solid rgba(59, 130, 246, 0.45);
          color: #ffffff !important;
          font-size: 0.82rem;
          font-weight: 600;
          cursor: pointer;
          transition: all 0.15s cubic-bezier(0.4, 0, 0.2, 1);
          box-shadow: 0 2px 8px rgba(37, 99, 235, 0.35);
          display: inline-flex;
          align-items: center;
          justify-content: center;
          gap: 0.45rem;
          box-sizing: border-box;
        }

        .btn-submit:hover:not(:disabled) {
          background: #1d4ed8 !important;
          transform: translateY(-1px);
          box-shadow: 0 4px 14px rgba(37, 99, 235, 0.45);
        }

        .btn-submit:disabled,
        .btn-cancel:disabled {
          opacity: 0.5;
          cursor: not-allowed;
          transform: none !important;
          box-shadow: none !important;
        }

        .modal-body-content {
          font-size: 0.85rem;
          color: var(--text-secondary);
          line-height: 1.5;
        }

        .danger-notice-box {
          margin-top: 0.85rem;
          padding: 0.85rem 1rem;
          border-radius: 8px;
          background: rgba(244, 63, 94, 0.1);
          border: 1px solid rgba(244, 63, 94, 0.25);
          color: #fecdd3;
          font-size: 0.8rem;
        }

        .danger-notice-box ul {
          margin-left: 1.2rem;
          margin-top: 0.35rem;
        }

        .btn-danger-confirm {
          height: 36px;
          padding: 0 1.15rem;
          border-radius: 9999px;
          background: #ef4444 !important;
          border: none;
          color: #ffffff !important;
          font-size: 0.82rem;
          font-weight: 600;
          cursor: pointer;
          transition: all 0.15s cubic-bezier(0.4, 0, 0.2, 1);
          display: inline-flex;
          align-items: center;
          justify-content: center;
          gap: 0.45rem;
          box-shadow: 0 2px 8px rgba(239, 68, 68, 0.35);
          box-sizing: border-box;
        }

        .btn-danger-confirm:hover:not(:disabled) {
          background: #dc2626 !important;
          transform: translateY(-1px);
          box-shadow: 0 4px 14px rgba(239, 68, 68, 0.45);
        }

        .btn-danger-confirm:disabled {
          opacity: 0.5;
          cursor: not-allowed;
          transform: none !important;
          box-shadow: none !important;
        }

        /* -------------------------------------------------------------------------
           LIGHT MODE STYLES & CONTRAST FIXES
           ------------------------------------------------------------------------- */
        [data-theme="light"] .badge-admin-tag {
          background: #e0f2fe !important;
          border-color: #7dd3fc !important;
          color: #0284c7 !important;
        }

        [data-theme="light"] .badge-version {
          background: #f1f5f9 !important;
          border: 1px solid #e2e8f0 !important;
          color: #64748b !important;
        }

        [data-theme="light"] .admin-nav-tabs {
          border-bottom: 1px solid #e2e8f0 !important;
        }

        [data-theme="light"] .admin-tab-btn {
          color: #475569 !important;
        }

        [data-theme="light"] .admin-tab-btn:hover {
          background: rgba(0, 0, 0, 0.04) !important;
          border-color: rgba(0, 0, 0, 0.08) !important;
          color: #0f172a !important;
        }

        [data-theme="light"] .admin-tab-btn.active {
          background: rgba(2, 132, 199, 0.08) !important;
          border-color: rgba(2, 132, 199, 0.3) !important;
          color: #0284c7 !important;
          box-shadow: 0 0 12px rgba(2, 132, 199, 0.1) !important;
        }

        [data-theme="light"] .admin-tab-btn.active svg {
          color: #0284c7 !important;
        }

        [data-theme="light"] .admin-tab-count {
          background: #f1f5f9 !important;
          border: 1px solid #cbd5e1 !important;
          color: #64748b !important;
        }

        [data-theme="light"] .admin-tab-btn:hover .admin-tab-count {
          background: #e2e8f0 !important;
          color: #1e293b !important;
        }

        [data-theme="light"] .admin-tab-btn.active .admin-tab-count {
          background: rgba(2, 132, 199, 0.15) !important;
          border-color: rgba(2, 132, 199, 0.35) !important;
          color: #0284c7 !important;
        }

        /* Stat Tiles in Light Mode */
        [data-theme="light"] .users-stats-grid .stat-card {
          background: #ffffff !important;
          border: 1px solid #e2e8f0 !important;
          box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04) !important;
        }

        /* Search & Filter Toolbar in Light Mode */
        [data-theme="light"] .search-box-input {
          background: #ffffff !important;
          border: 1px solid #cbd5e1 !important;
          color: #0f172a !important;
        }

        [data-theme="light"] .search-box-input:focus {
          background: #ffffff !important;
          border-color: #0284c7 !important;
          box-shadow: 0 0 0 3px rgba(2, 132, 199, 0.15) !important;
        }

        [data-theme="light"] .filter-select {
          background: #ffffff !important;
          border: 1px solid #cbd5e1 !important;
          color: #0f172a !important;
        }

        [data-theme="light"] .btn-refresh {
          background: #ffffff !important;
          border: 1px solid #cbd5e1 !important;
          color: #475569 !important;
        }

        [data-theme="light"] .btn-refresh:hover {
          background: #f1f5f9 !important;
          color: #0f172a !important;
        }

        /* Users Table in Light Mode */
        [data-theme="light"] .users-table-card {
          background: #ffffff !important;
          border: 1px solid #e2e8f0 !important;
          box-shadow: 0 2px 10px rgba(0, 0, 0, 0.04) !important;
        }

        [data-theme="light"] .users-table th {
          background: #f8fafc !important;
          border-bottom: 1px solid #e2e8f0 !important;
          color: #475569 !important;
        }

        [data-theme="light"] .users-table td {
          border-bottom: 1px solid #f1f5f9 !important;
          color: #334155 !important;
        }

        [data-theme="light"] .user-row:hover {
          background: #f8fafc !important;
        }

        [data-theme="light"] .badge-generic {
          background: #e0f2fe !important;
          border-color: #bae6fd !important;
          color: #0284c7 !important;
        }

        [data-theme="light"] .provider-tag {
          background: #f1f5f9 !important;
          border: 1px solid #e2e8f0 !important;
          color: #475569 !important;
        }

        [data-theme="light"] .btn-action-edit {
          background: #f1f5f9 !important;
          border: 1px solid #cbd5e1 !important;
          color: #475569 !important;
        }

        [data-theme="light"] .btn-action-edit:hover {
          background: #e0f2fe !important;
          border-color: #7dd3fc !important;
          color: #0284c7 !important;
        }

        [data-theme="light"] .btn-action-delete {
          background: #fff1f2 !important;
          border: 1px solid #fecdd3 !important;
          color: #e11d48 !important;
        }

        [data-theme="light"] .btn-action-delete:hover:not(:disabled) {
          background: #ffe4e6 !important;
          border-color: #fda4af !important;
          color: #be123c !important;
        }

        /* -------------------------------------------------------------------------
           Role Cards in Light Mode (Crystal Clear Enterprise Typography)
           ------------------------------------------------------------------------- */
        [data-theme="light"] .role-card {
          background: #ffffff !important;
          border: 1px solid #e2e8f0 !important;
          box-shadow: 0 4px 14px rgba(0, 0, 0, 0.04), 0 1px 3px rgba(0, 0, 0, 0.02) !important;
        }

        [data-theme="light"] .role-card:hover {
          border-color: #38bdf8 !important;
          box-shadow: 0 10px 25px rgba(2, 132, 199, 0.12), 0 2px 6px rgba(0, 0, 0, 0.04) !important;
          transform: translateY(-2px);
        }

        [data-theme="light"] .role-badge-title {
          color: #0f172a !important;
          font-weight: 700 !important;
        }

        [data-theme="light"] .role-code-tag code {
          background: #f1f5f9 !important;
          border: 1px solid #e2e8f0 !important;
          color: #0284c7 !important;
          font-weight: 600 !important;
          padding: 0.15rem 0.45rem !important;
          border-radius: 4px !important;
          display: inline-block;
        }

        [data-theme="light"] .tag-system {
          background: #faf5ff !important;
          border: 1px solid #e9d5ff !important;
          color: #7e22ce !important;
        }

        [data-theme="light"] .tag-custom {
          background: #f0f9ff !important;
          border: 1px solid #bae6fd !important;
          color: #0284c7 !important;
        }

        [data-theme="light"] .tag-users-count {
          background: #f8fafc !important;
          border: 1px solid #e2e8f0 !important;
          color: #475569 !important;
        }

        [data-theme="light"] .role-desc {
          color: #475569 !important;
        }

        [data-theme="light"] .role-perms-summary {
          background: #f8fafc !important;
          border: 1px solid #e2e8f0 !important;
          border-radius: 10px !important;
        }

        [data-theme="light"] .perms-count-badge {
          color: #0284c7 !important;
          font-weight: 700 !important;
        }

        [data-theme="light"] .perm-chip {
          background: #ffffff !important;
          border: 1px solid #e2e8f0 !important;
          color: #334155 !important;
          box-shadow: 0 1px 2px rgba(0, 0, 0, 0.03) !important;
        }

        [data-theme="light"] .perm-chip:hover {
          border-color: #cbd5e1 !important;
          color: #0f172a !important;
        }

        [data-theme="light"] .perm-none {
          color: #94a3b8 !important;
        }

        [data-theme="light"] .role-card-footer {
          border-top: 1px solid #f1f5f9 !important;
        }

        [data-theme="light"] .btn-role-edit {
          background: #f8fafc !important;
          border: 1px solid #cbd5e1 !important;
          color: #1e293b !important;
          font-weight: 600 !important;
        }

        [data-theme="light"] .btn-role-edit:hover {
          background: #e0f2fe !important;
          border-color: #7dd3fc !important;
          color: #0284c7 !important;
          box-shadow: 0 2px 8px rgba(2, 132, 199, 0.15) !important;
        }

        [data-theme="light"] .btn-role-edit svg {
          color: #64748b !important;
        }

        [data-theme="light"] .btn-role-edit:hover svg {
          color: #0284c7 !important;
        }

        [data-theme="light"] .btn-role-delete {
          background: #fff1f2 !important;
          border: 1px solid #fecdd3 !important;
          color: #e11d48 !important;
        }

        [data-theme="light"] .btn-role-delete:hover:not(:disabled) {
          background: #ffe4e6 !important;
          border-color: #fda4af !important;
          color: #be123c !important;
        }

        /* -------------------------------------------------------------------------
           Modals & Permissions Checklist in Light Mode
           ------------------------------------------------------------------------- */
        [data-theme="light"] .modal-dialog {
          background: #ffffff !important;
          border: 1px solid #cbd5e1 !important;
          box-shadow: 0 20px 50px rgba(0, 0, 0, 0.15) !important;
        }

        [data-theme="light"] .modal-dialog .modal-title {
          color: #0f172a !important;
        }

        [data-theme="light"] .modal-dialog .modal-subtitle {
          color: #64748b !important;
        }

        [data-theme="light"] .modal-dialog .modal-label {
          color: #334155 !important;
        }

        [data-theme="light"] .modal-header {
          border-bottom-color: #e2e8f0 !important;
        }

        [data-theme="light"] .modal-footer {
          border-top-color: #e2e8f0 !important;
        }

        [data-theme="light"] .modal-input,
        [data-theme="light"] .modal-select {
          background: #ffffff !important;
          border: 1px solid #cbd5e1 !important;
          color: #0f172a !important;
        }

        [data-theme="light"] .modal-input::placeholder,
        [data-theme="light"] .modal-select::placeholder {
          color: #94a3b8 !important;
        }

        [data-theme="light"] .modal-input:focus,
        [data-theme="light"] .modal-select:focus {
          border-color: #0284c7 !important;
          box-shadow: 0 0 0 3px rgba(2, 132, 199, 0.15) !important;
        }

        [data-theme="light"] .perms-checklist-container {
          background: #f8fafc !important;
          border: 1px solid #e2e8f0 !important;
          scrollbar-color: #cbd5e1 transparent !important;
        }

        [data-theme="light"] .perms-checklist-container::-webkit-scrollbar-track {
          background: transparent !important;
        }

        [data-theme="light"] .perms-checklist-container::-webkit-scrollbar-thumb {
          background: #cbd5e1 !important;
        }

        [data-theme="light"] .perms-cat-header {
          color: #0284c7 !important;
          border-bottom: 1px solid #e2e8f0 !important;
        }

        [data-theme="light"] .perm-checkbox-item {
          background: #ffffff !important;
          border: 1px solid #e2e8f0 !important;
          box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04) !important;
        }

        [data-theme="light"] .perm-checkbox-item:hover {
          background: #f1f5f9 !important;
          border-color: #cbd5e1 !important;
        }

        [data-theme="light"] .perm-checkbox-item.checked {
          background: #f0f9ff !important;
          border: 1px solid #38bdf8 !important;
          box-shadow: 0 0 0 1px #38bdf8, 0 2px 6px rgba(2, 132, 199, 0.12) !important;
        }

        [data-theme="light"] .perm-checkbox-title {
          color: #0f172a !important;
        }

        [data-theme="light"] .perm-checkbox-item.checked .perm-checkbox-title {
          color: #0284c7 !important;
        }

        [data-theme="light"] .perm-checkbox-desc {
          color: #64748b !important;
        }

        [data-theme="light"] .perm-checkbox-item.checked .perm-checkbox-desc {
          color: #0369a1 !important;
        }

        [data-theme="light"] .perm-checkbox-item input[type="checkbox"] {
          accent-color: #0284c7 !important;
        }

        [data-theme="light"] .field-hint {
          color: #64748b !important;
        }

        [data-theme="light"] .admin-universal-notice {
          background: #f0fdf4 !important;
          border: 1px solid #bbf7d0 !important;
          color: #166534 !important;
        }

        [data-theme="light"] .btn-cancel {
          background: #f1f5f9 !important;
          border: 1px solid #cbd5e1 !important;
          color: #334155 !important;
        }

        [data-theme="light"] .btn-cancel:hover {
          background: #e2e8f0 !important;
          color: #0f172a !important;
        }

        [data-theme="light"] .modal-body-content {
          color: #475569 !important;
        }

        [data-theme="light"] .danger-notice-box {
          background: #fff1f2 !important;
          border: 1px solid #fecdd3 !important;
          color: #be123c !important;
        }

        [data-theme="light"] .modal-icon-badge {
          background: #e0f2fe !important;
          border: 1px solid #bae6fd !important;
          color: #0284c7 !important;
        }

        [data-theme="light"] .modal-icon-badge.purple {
          background: #faf5ff !important;
          border: 1px solid #e9d5ff !important;
          color: #7e22ce !important;
        }

        [data-theme="light"] .modal-icon-badge.danger {
          background: #fff1f2 !important;
          border: 1px solid #fecdd3 !important;
          color: #e11d48 !important;
        }
      `}</style>
    </div>
  );
};
