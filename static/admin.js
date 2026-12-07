document.addEventListener('DOMContentLoaded', async () => {
    const userAvatarEl = document.getElementById('user-avatar');
    const userNameEl = document.getElementById('user-name');
    const userRoleEl = document.getElementById('user-role-badge');
    const logoutBtn = document.getElementById('logout-btn');


    const teachersTableBody = document.getElementById('teachers-table-body');
    const teachersEmptyState = document.getElementById('teachers-empty-state');
    const teacherSearchInput = document.getElementById('teacher-search-input');
    const teachersPagination = document.getElementById('teachers-pagination');

    const addTeacherModal = document.getElementById('add-teacher-modal');
    const openAddTeacherBtn = document.getElementById('open-add-teacher-btn');
    const emptyAddTeacherBtn = document.getElementById('empty-add-teacher-btn');
    const closeAddModalBtn = document.getElementById('close-add-modal-btn');
    const cancelAddBtn = document.getElementById('cancel-add-btn');
    const addTeacherForm = document.getElementById('add-teacher-form');
    const teacherEmailInput = document.getElementById('teacher-email');
    const saveTeacherBtn = document.getElementById('save-teacher-btn');

    const deleteTeacherModal = document.getElementById('delete-teacher-modal');
    const deleteTeacherDisplayName = document.getElementById('delete-teacher-display-name');
    const cancelDeleteBtn = document.getElementById('cancel-delete-teacher-btn');
    const confirmDeleteBtn = document.getElementById('confirm-delete-teacher-btn');

    let allTeachers = [];
    let teacherToDelete = null;
    let teachersPage = 1;
    const teachersPageSize = 10;

    async function initUser() {
        try {
            const res = await fetch('/api/me');
            if (!res.ok) {
                window.location.href = '/login';
                return;
            }
            const data = await res.json();
            const user = data.user;
            if (!user || user.role !== 'admin') {
                window.location.href = '/login';
                return;
            }

            if (userNameEl) userNameEl.textContent = user.name || user.email || 'Administrator';
            if (userRoleEl) userRoleEl.textContent = 'System administrator';
            window.renderUserAvatar(userAvatarEl, user);
        } catch (e) {
            console.error('Failed to load user info', e);
        }
    }

    async function loadTeachers() {
        try {
            const res = await fetch('/api/admin/teachers');
            if (!res.ok) {
                window.showToast?.('Unable to load teachers.', 'error');
                return;
            }
            const data = await res.json();
            allTeachers = data.teachers || [];
            renderTeachers();
        } catch (e) {
            console.error('Failed to load teachers', e);
            window.showToast?.('Unable to load the teacher list.', 'error');
        }
    }

    function renderTeachers() {
        const query = (teacherSearchInput ? teacherSearchInput.value : '').toLowerCase().trim();
        const filtered = allTeachers.filter(t => (t.email || '').toLowerCase().includes(query));

        if (!teachersTableBody) return;
        teachersTableBody.innerHTML = '';

        if (filtered.length === 0) {
            if (teachersEmptyState) teachersEmptyState.style.display = 'block';
            window.renderPagination(teachersPagination, 1, 0, () => {});
            return;
        }

        if (teachersEmptyState) teachersEmptyState.style.display = 'none';
        const totalPages = Math.ceil(filtered.length / teachersPageSize);
        teachersPage = Math.min(teachersPage, totalPages);
        const visibleTeachers = filtered.slice((teachersPage - 1) * teachersPageSize, teachersPage * teachersPageSize);

        visibleTeachers.forEach(teacher => {
            const tr = document.createElement('tr');
            const createdTestsCount = teacher.tests_count || 0;
            
            let dateStr = '-';
            if (teacher.created_at) {
                try {
                    const d = new Date(teacher.created_at);
                    dateStr = d.toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' });
                } catch (_) {
                    dateStr = String(teacher.created_at).substring(0, 10);
                }
            }

            tr.innerHTML = `
                <td>
                    <span style="font-weight: 500; color: #1e293b;">${escapeHtml(teacher.email)}</span>
                </td>
                <td>
                    <span style="font-weight: 700; color: #4f46e5;">${createdTestsCount} tests</span>
                </td>
                <td>
                    <span style="color: #64748b; font-size: 13px;">${dateStr}</span>
                </td>
                <td class="text-right">
                    <button type="button" class="btn-action-delete delete-teacher-action" data-id="${teacher.id}" data-email="${escapeHtml(teacher.email)}" title="Remove teacher access">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
                        <span>Remove</span>
                    </button>
                </td>
            `;

            teachersTableBody.appendChild(tr);
        });

        document.querySelectorAll('.delete-teacher-action').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const id = btn.getAttribute('data-id');
                const email = btn.getAttribute('data-email');
                openDeleteModal({ id, email });
            });
        });
        window.renderPagination(teachersPagination, teachersPage, totalPages, page => {
            teachersPage = page;
            renderTeachers();
        });
    }

    function escapeHtml(text) {
        if (!text) return '';
        return String(text)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    function openAddModal() {
        if (addTeacherModal) {
            addTeacherForm.reset();
            addTeacherModal.style.display = 'flex';
            setTimeout(() => teacherEmailInput?.focus(), 100);
        }
    }

    function closeAddModal() {
        if (addTeacherModal) addTeacherModal.style.display = 'none';
    }

    function openDeleteModal(teacher) {
        teacherToDelete = teacher;
        if (deleteTeacherDisplayName) {
            deleteTeacherDisplayName.textContent = teacher.email;
        }
        if (deleteTeacherModal) deleteTeacherModal.style.display = 'flex';
    }

    function closeDeleteModal() {
        teacherToDelete = null;
        if (deleteTeacherModal) deleteTeacherModal.style.display = 'none';
    }

    if (openAddTeacherBtn) openAddTeacherBtn.addEventListener('click', openAddModal);
    if (emptyAddTeacherBtn) emptyAddTeacherBtn.addEventListener('click', openAddModal);
    if (closeAddModalBtn) closeAddModalBtn.addEventListener('click', closeAddModal);
    if (cancelAddBtn) cancelAddBtn.addEventListener('click', closeAddModal);

    if (cancelDeleteBtn) cancelDeleteBtn.addEventListener('click', closeDeleteModal);

    if (teacherSearchInput) {
        teacherSearchInput.addEventListener('input', () => {
            teachersPage = 1;
            renderTeachers();
        });
    }

    if (addTeacherForm) {
        addTeacherForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            const email = teacherEmailInput.value.trim();

            if (!email) {
                window.showToast?.('Enter an email address.', 'error');
                return;
            }

            saveTeacherBtn.disabled = true;
            saveTeacherBtn.innerHTML = `
                <svg class="animate-spin" width="18" height="18" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="10" stroke="#cbd5e1" stroke-width="4"></circle><path d="M4 12a8 8 0 018-8v8H4z" fill="#ffffff"></path></svg>
                <span>Saving...</span>
            `;

            try {
                const res = await fetch('/api/admin/teachers', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ email })
                });
                const data = await res.json();
                if (!res.ok) {
                    window.showToast?.(data.error || 'Unable to add teacher.', 'error');
                } else {
                    window.showToast?.(data.message || 'Teacher added successfully.', 'success');
                    closeAddModal();
                    await loadTeachers();
                }
            } catch (err) {
                console.error(err);
                window.showToast?.('Unable to connect to the server.', 'error');
            } finally {
                saveTeacherBtn.disabled = false;
                saveTeacherBtn.innerHTML = `
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
                    <span>Add teacher</span>
                `;
            }
        });
    }

    if (confirmDeleteBtn) {
        confirmDeleteBtn.addEventListener('click', async () => {
            if (!teacherToDelete) return;
            confirmDeleteBtn.disabled = true;
            confirmDeleteBtn.textContent = 'Removing...';

            try {
                const res = await fetch(`/api/admin/teachers/${teacherToDelete.id}`, {
                    method: 'DELETE'
                });
                const data = await res.json();
                if (!res.ok) {
                    window.showToast?.(data.error || 'Unable to remove teacher access.', 'error');
                } else {
                    window.showToast?.(data.message || 'Teacher access removed.', 'success');
                    closeDeleteModal();
                    await loadTeachers();
                }
            } catch (err) {
                console.error(err);
                window.showToast?.('Unable to connect to the server.', 'error');
            } finally {
                confirmDeleteBtn.disabled = false;
                confirmDeleteBtn.textContent = 'Remove access';
            }
        });
    }

    if (logoutBtn) {
        logoutBtn.addEventListener('click', async () => {
            try {
                await fetch('/logout', { method: 'POST' });
            } catch (_) {}
            window.location.href = '/login';
        });
    }

    await initUser();
    await loadTeachers();
});
