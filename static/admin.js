document.addEventListener('DOMContentLoaded', async () => {
    // DOM Elements
    const userAvatarEl = document.getElementById('user-avatar');
    const userNameEl = document.getElementById('user-name');
    const userRoleEl = document.getElementById('user-role-badge');
    const logoutBtn = document.getElementById('logout-btn');

    const statTeachersEl = document.getElementById('stat-total-teachers');
    const statStudentsEl = document.getElementById('stat-total-students');
    const statTestsEl = document.getElementById('stat-total-tests');
    const statSubmissionsEl = document.getElementById('stat-total-submissions');

    const teachersTableBody = document.getElementById('teachers-table-body');
    const teachersEmptyState = document.getElementById('teachers-empty-state');
    const teacherSearchInput = document.getElementById('teacher-search-input');

    // Add Teacher Modal Elements
    const addTeacherModal = document.getElementById('add-teacher-modal');
    const openAddTeacherBtn = document.getElementById('open-add-teacher-btn');
    const emptyAddTeacherBtn = document.getElementById('empty-add-teacher-btn');
    const closeAddModalBtn = document.getElementById('close-add-modal-btn');
    const cancelAddBtn = document.getElementById('cancel-add-btn');
    const addTeacherForm = document.getElementById('add-teacher-form');
    const teacherEmailInput = document.getElementById('teacher-email');
    const teacherNameInput = document.getElementById('teacher-name');
    const saveTeacherBtn = document.getElementById('save-teacher-btn');

    // Delete Modal Elements
    const deleteTeacherModal = document.getElementById('delete-teacher-modal');
    const deleteTeacherDisplayName = document.getElementById('delete-teacher-display-name');
    const cancelDeleteBtn = document.getElementById('cancel-delete-teacher-btn');
    const confirmDeleteBtn = document.getElementById('confirm-delete-teacher-btn');

    let allTeachers = [];
    let teacherToDelete = null;

    // 1. Check Authentication & Load Profile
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
            if (userRoleEl) userRoleEl.textContent = 'Bosh Administrator';
            if (userAvatarEl && user.avatar_url) {
                userAvatarEl.src = user.avatar_url;
            }
        } catch (e) {
            console.error('Failed to load user info', e);
        }
    }

    // 2. Load Stats
    async function loadStats() {
        try {
            const res = await fetch('/api/admin/stats');
            if (!res.ok) return;
            const data = await res.json();
            const stats = data.stats || {};
            if (statTeachersEl) statTeachersEl.textContent = stats.total_teachers || 0;
            if (statStudentsEl) statStudentsEl.textContent = stats.total_students || 0;
            if (statTestsEl) statTestsEl.textContent = stats.total_tests || 0;
            if (statSubmissionsEl) statSubmissionsEl.textContent = stats.total_submissions || 0;
        } catch (e) {
            console.error('Failed to load stats', e);
        }
    }

    // 3. Load Teachers
    async function loadTeachers() {
        try {
            const res = await fetch('/api/admin/teachers');
            if (!res.ok) {
                window.showToast?.('O\'qituvchilarni yuklashda xatolik yuz berdi', 'error');
                return;
            }
            const data = await res.json();
            allTeachers = data.teachers || [];
            renderTeachers();
        } catch (e) {
            console.error('Failed to load teachers', e);
            window.showToast?.('O\'qituvchilar ro\'yxatini olib bo\'lmadi', 'error');
        }
    }

    function renderTeachers() {
        const query = (teacherSearchInput ? teacherSearchInput.value : '').toLowerCase().trim();
        const filtered = allTeachers.filter(t => {
            const name = (t.name || '').toLowerCase();
            const email = (t.email || '').toLowerCase();
            return name.includes(query) || email.includes(query);
        });

        if (!teachersTableBody) return;
        teachersTableBody.innerHTML = '';

        if (filtered.length === 0) {
            if (teachersEmptyState) teachersEmptyState.style.display = 'block';
            return;
        }

        if (teachersEmptyState) teachersEmptyState.style.display = 'none';

        filtered.forEach(teacher => {
            const tr = document.createElement('tr');
            
            const initial = (teacher.name ? teacher.name.charAt(0) : teacher.email.charAt(0)).toUpperCase();
            const displayName = teacher.name || 'Ism kiritilmagan';
            const createdTestsCount = teacher.created_tests_count || 0;
            
            let dateStr = '-';
            if (teacher.created_at) {
                try {
                    const d = new Date(teacher.created_at);
                    dateStr = d.toLocaleDateString('uz-UZ', { year: 'numeric', month: 'short', day: 'numeric' });
                } catch (_) {
                    dateStr = String(teacher.created_at).substring(0, 10);
                }
            }

            const avatarHtml = teacher.avatar_url
                ? `<img src="${teacher.avatar_url}" alt="${displayName}" class="avatar-img" style="width: 36px; height: 36px;">`
                : `<div class="teacher-avatar">${initial}</div>`;

            tr.innerHTML = `
                <td>
                    <div class="teacher-cell">
                        ${avatarHtml}
                        <div>
                            <div class="teacher-name-txt">${escapeHtml(displayName)}</div>
                        </div>
                    </div>
                </td>
                <td>
                    <span style="font-weight: 500; color: #1e293b;">${escapeHtml(teacher.email)}</span>
                </td>
                <td>
                    <span class="status-pill status-active">
                        <svg width="6" height="6" viewBox="0 0 6 6" fill="currentColor"><circle cx="3" cy="3" r="3"/></svg>
                        Faol O'qituvchi
                    </span>
                </td>
                <td>
                    <span style="font-weight: 700; color: #4f46e5;">${createdTestsCount} ta test</span>
                </td>
                <td>
                    <span style="color: #64748b; font-size: 13px;">${dateStr}</span>
                </td>
                <td class="text-right">
                    <button type="button" class="btn-action-delete delete-teacher-action" data-id="${teacher.id}" data-name="${escapeHtml(displayName)}" data-email="${escapeHtml(teacher.email)}" title="O'qituvchi huquqini bekor qilish">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
                        <span>O'chirish</span>
                    </button>
                </td>
            `;

            teachersTableBody.appendChild(tr);
        });

        // Attach delete events
        document.querySelectorAll('.delete-teacher-action').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const id = btn.getAttribute('data-id');
                const name = btn.getAttribute('data-name');
                const email = btn.getAttribute('data-email');
                openDeleteModal({ id, name, email });
            });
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

    // Modal Handlers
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
            deleteTeacherDisplayName.textContent = `${teacher.name || ''} (${teacher.email})`;
        }
        if (deleteTeacherModal) deleteTeacherModal.style.display = 'flex';
    }

    function closeDeleteModal() {
        teacherToDelete = null;
        if (deleteTeacherModal) deleteTeacherModal.style.display = 'none';
    }

    // Event Listeners
    if (openAddTeacherBtn) openAddTeacherBtn.addEventListener('click', openAddModal);
    if (emptyAddTeacherBtn) emptyAddTeacherBtn.addEventListener('click', openAddModal);
    if (closeAddModalBtn) closeAddModalBtn.addEventListener('click', closeAddModal);
    if (cancelAddBtn) cancelAddBtn.addEventListener('click', closeAddModal);

    if (cancelDeleteBtn) cancelDeleteBtn.addEventListener('click', closeDeleteModal);

    if (teacherSearchInput) {
        teacherSearchInput.addEventListener('input', () => {
            renderTeachers();
        });
    }

    // Add Teacher Form Submission
    if (addTeacherForm) {
        addTeacherForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            const email = teacherEmailInput.value.trim();
            const name = teacherNameInput.value.trim();

            if (!email) {
                window.showToast?.('Iltimos email manzilini kiriting', 'error');
                return;
            }

            saveTeacherBtn.disabled = true;
            saveTeacherBtn.innerHTML = `
                <svg class="animate-spin" width="18" height="18" viewBox="0 0 24 24" fill="none"><circle cx="12" cy="12" r="10" stroke="#cbd5e1" stroke-width="4"></circle><path d="M4 12a8 8 0 018-8v8H4z" fill="#ffffff"></path></svg>
                <span>Saqlanmoqda...</span>
            `;

            try {
                const res = await fetch('/api/admin/teachers', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ email, name })
                });
                const data = await res.json();
                if (!res.ok) {
                    window.showToast?.(data.error || 'O\'qituvchini qo\'shishda xatolik yuz berdi', 'error');
                } else {
                    window.showToast?.(data.message || 'O\'qituvchi muvaffaqiyatli qo\'shildi!', 'success');
                    closeAddModal();
                    await loadTeachers();
                    await loadStats();
                }
            } catch (err) {
                console.error(err);
                window.showToast?.('Serverga ulanishda xatolik yuz berdi', 'error');
            } finally {
                saveTeacherBtn.disabled = false;
                saveTeacherBtn.innerHTML = `
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
                    <span>O'qituvchini Qo'shish</span>
                `;
            }
        });
    }

    // Delete Teacher Confirmation
    if (confirmDeleteBtn) {
        confirmDeleteBtn.addEventListener('click', async () => {
            if (!teacherToDelete) return;
            confirmDeleteBtn.disabled = true;
            confirmDeleteBtn.textContent = 'O\'chirilmoqda...';

            try {
                const res = await fetch(`/api/admin/teachers/${teacherToDelete.id}`, {
                    method: 'DELETE'
                });
                const data = await res.json();
                if (!res.ok) {
                    window.showToast?.(data.error || 'O\'chirishda xatolik yuz berdi', 'error');
                } else {
                    window.showToast?.(data.message || 'O\'qituvchi muvaffaqiyatli olib tashlandi', 'success');
                    closeDeleteModal();
                    await loadTeachers();
                    await loadStats();
                }
            } catch (err) {
                console.error(err);
                window.showToast?.('Serverga ulanishda xatolik yuz berdi', 'error');
            } finally {
                confirmDeleteBtn.disabled = false;
                confirmDeleteBtn.textContent = 'O\'chirish';
            }
        });
    }

    // Logout
    if (logoutBtn) {
        logoutBtn.addEventListener('click', async () => {
            try {
                await fetch('/logout', { method: 'POST' });
            } catch (_) {}
            window.location.href = '/login';
        });
    }

    // Initialize
    await initUser();
    await loadStats();
    await loadTeachers();
});
