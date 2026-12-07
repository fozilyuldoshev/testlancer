document.addEventListener('DOMContentLoaded', () => {
    const testsContainer = document.getElementById('tests-list-container');
    const emptyState = document.getElementById('empty-state');
    const searchInput = document.getElementById('search-input');
    const subjectFilter = document.getElementById('subject-filter');
    const resultsContainer = document.getElementById('results-list-container');
    const emptyResults = document.getElementById('empty-results');
    const testsPagination = document.getElementById('tests-pagination');
    const resultsPagination = document.getElementById('results-pagination');
    const logoutBtn = document.getElementById('logout-btn');
    const userAvatar = document.getElementById('user-avatar');
    const userName = document.getElementById('user-name');

    const tabTests = document.getElementById('tab-tests');
    const tabResults = document.getElementById('tab-results');
    const testsView = document.getElementById('tests-view-container');
    const resultsView = document.getElementById('results-view-container');

    let testsData = [];
    let resultsData = [];
    let testsPage = 1;
    let resultsPage = 1;
    const pageSize = 9;

    async function loadUser() {
        try {
            const resp = await fetch('/api/me');
            if (resp.ok) {
                const data = await resp.json();
                if (data.user) {
                    if (userName) userName.textContent = data.user.name || 'Student';
                    window.renderUserAvatar(userAvatar, data.user);
                }
            }
        } catch (e) {
            console.error('Error fetching user:', e);
        }
    }


    async function loadTests() {
        try {
            const resp = await fetch('/api/student/tests');
            if (resp.ok) {
                const data = await resp.json();
                testsData = data.tests || [];
                populateSubjectFilter();
                renderTests();
            }
        } catch (e) {
            console.error('Error loading tests:', e);
        }
    }

    async function loadResults() {
        try {
            const response = await fetch('/api/student/my-submissions');
            if (!response.ok) throw new Error('Unable to load your results.');
            const data = await response.json();
            resultsData = data.submissions || [];
            renderResults();
        } catch (error) {
            console.error('Error loading results:', error);
            if (resultsContainer) resultsContainer.innerHTML = '<p class="inline-error">Your results could not be loaded. Please try again.</p>';
        }
    }

    function populateSubjectFilter() {
        if (!subjectFilter) return;
        const currentVal = subjectFilter.value;
        const subjects = Array.from(new Set(testsData.map(t => t.subject).filter(Boolean)));
        
        subjectFilter.innerHTML = '<option value="all">All Subjects</option>' + 
            subjects.map(s => `<option value="${escapeAttr(s)}" ${s === currentVal ? 'selected' : ''}>${escapeHtml(s)}</option>`).join('');
    }

    function renderTests() {
        const query = searchInput ? searchInput.value.toLowerCase().trim() : '';
        const selectedSubject = subjectFilter ? subjectFilter.value : 'all';

        const filtered = testsData.filter(test => {
            const matchesQuery = 
                (test.title && test.title.toLowerCase().includes(query)) ||
                (test.subject && test.subject.toLowerCase().includes(query)) ||
                (test.description && test.description.toLowerCase().includes(query));
            
            const matchesSubject = (selectedSubject === 'all') || (test.subject === selectedSubject);
            return matchesQuery && matchesSubject;
        });

        if (filtered.length === 0) {
            if (testsContainer) testsContainer.innerHTML = '';
            if (emptyState) emptyState.style.display = 'block';
            window.renderPagination(testsPagination, 1, 0, () => {});
            return;
        }

        if (emptyState) emptyState.style.display = 'none';
        const totalPages = Math.ceil(filtered.length / pageSize);
        testsPage = Math.min(testsPage, totalPages);
        const visibleTests = filtered.slice((testsPage - 1) * pageSize, testsPage * pageSize);
        if (testsContainer) {
            testsContainer.innerHTML = visibleTests.map(test => createTestCardHTML(test)).join('');
        }
        window.renderPagination(testsPagination, testsPage, totalPages, page => {
            testsPage = page;
            renderTests();
        });
    }

    function createTestCardHTML(test) {
        const hasTaken = Boolean(test.has_taken);
        const attemptCount = Number(test.attempt_count || 0);

        return `
            <div class="test-card" data-id="${test.id}">
                <div class="test-card-header">
                    <span class="test-subject">${escapeHtml(test.subject || 'General')}</span>
                    ${test.is_in_progress ? `
                        <span class="badge badge-indigo">In progress</span>
                    ` : hasTaken ? `
                        <span class="badge badge-neutral">Previously taken</span>
                    ` : `
                        <span class="badge badge-indigo">New</span>
                    `}
                </div>
                
                <h3 class="test-title">${escapeHtml(test.title || 'Untitled Test')}</h3>
                <p class="test-desc">${escapeHtml(test.description || 'No instructions provided for this test.')}</p>

                <div class="test-meta">
                    <div class="meta-item">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 14 14"/></svg>
                        <span>${test.duration || 30} mins</span>
                    </div>
                    <div class="meta-item">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
                        <span>${test.questions_count || 0} Questions</span>
                    </div>
                    <div class="meta-item">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/></svg>
                        <span>${attemptCount} ${attemptCount === 1 ? 'attempt' : 'attempts'}</span>
                    </div>
                </div>

                <div class="test-card-footer">
                    <span class="teacher-info">By ${escapeHtml(test.teacher_name || 'Teacher')}</span>
                    <div class="test-card-actions">
                        <a href="/take-test?id=${test.id}" class="btn ${test.is_in_progress ? 'btn-primary' : hasTaken ? 'btn-outline' : 'btn-primary'} btn-sm">
                            <span>${test.is_in_progress ? 'Resume test' : hasTaken ? 'Retake test' : 'Take test'}</span>
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M5 12h14M12 5l7 7-7 7"/></svg>
                        </a>
                        ${test.is_in_progress ? `<button type="button" class="btn btn-outline btn-sm finish-attempt-btn" data-test-id="${test.id}" data-session-uuid="${escapeAttr(test.active_session_uuid || '')}" data-title="${escapeAttr(test.title || 'this test')}">Finish now</button>` : ''}
                    </div>
                </div>
            </div>
        `;
    }

    function renderResults() {
        if (!resultsContainer) return;
        if (resultsData.length === 0) {
            resultsContainer.innerHTML = '';
            if (emptyResults) emptyResults.style.display = 'block';
            window.renderPagination(resultsPagination, 1, 0, () => {});
            return;
        }

        if (emptyResults) emptyResults.style.display = 'none';
        const totalPages = Math.ceil(resultsData.length / pageSize);
        resultsPage = Math.min(resultsPage, totalPages);
        const visibleResults = resultsData.slice((resultsPage - 1) * pageSize, resultsPage * pageSize);
        resultsContainer.innerHTML = visibleResults.map(result => `
            <article class="result-card">
                <div class="result-card-heading">
                    <div>
                        <span class="result-subject">${escapeHtml(result.test_subject || 'General')}</span>
                        <h3>${escapeHtml(result.test_title || 'Test')}</h3>
                    </div>
                </div>
                <div class="result-card-details">
                    <span><strong>${result.correct_count || 0} / ${result.total_questions || 0}</strong> correct</span>
                    <span><strong>${Number(result.percentage || 0)}%</strong> score</span>
                    <span>${result.score || 0} / ${result.total_points || 0} points</span>
                    <span>${escapeHtml(result.time_spent_str || '0m 0s')}</span>
                </div>
                <div class="result-card-footer">
                    <span>By ${escapeHtml(result.teacher_name || 'Teacher')}</span>
                    <time>${escapeHtml(result.created_at_str || '')}</time>
                </div>
            </article>
        `).join('');
        window.renderPagination(resultsPagination, resultsPage, totalPages, page => {
            resultsPage = page;
            renderResults();
        });
    }

    if (tabTests && tabResults) {
        tabTests.addEventListener('click', () => {
            tabTests.classList.add('active');
            tabResults.classList.remove('active');
            if (testsView) testsView.style.display = 'block';
            if (resultsView) resultsView.style.display = 'none';
        });

        tabResults.addEventListener('click', () => {
            tabResults.classList.add('active');
            tabTests.classList.remove('active');
            if (testsView) testsView.style.display = 'none';
            if (resultsView) resultsView.style.display = 'block';
            loadResults();
        });
    }

    if (testsContainer) {
        testsContainer.addEventListener('click', async event => {
            const button = event.target.closest('.finish-attempt-btn');
            if (!button) return;
            const testId = button.dataset.testId;
            if (!confirm(`Finish "${button.dataset.title}" now? Unanswered questions will be marked incorrect.`)) return;

            button.disabled = true;
            try {
                const response = await fetch(`/api/student/tests/${testId}/submit`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
                    body: JSON.stringify({ answers: {}, time_spent: 0, session_uuid: button.dataset.sessionUuid }),
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.error || 'Unable to finish this test.');
                testsPage = 1;
                resultsPage = 1;
                await Promise.all([loadTests(), loadResults()]);
                if (window.showToast) window.showToast('Test submitted. Your result has been saved.', 'success');
            } catch (error) {
                button.disabled = false;
                if (window.showToast) window.showToast(error.message, 'error');
                else alert(error.message);
            }
        });
    }

    if (searchInput) searchInput.addEventListener('input', () => { testsPage = 1; renderTests(); });
    if (subjectFilter) subjectFilter.addEventListener('change', () => { testsPage = 1; renderTests(); });

    if (logoutBtn) {
        logoutBtn.addEventListener('click', () => {
            window.location.href = '/logout';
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

    function escapeAttr(text) {
        if (!text) return '';
        return String(text)
            .replace(/&/g, '&amp;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;');
    }


    loadUser();
    loadTests();
    loadResults();
});
