(function() {
    window.renderPagination = function(container, currentPage, totalPages, onPageChange) {
        if (!container) return;
        container.innerHTML = '';
        container.hidden = totalPages <= 1;
        if (container.hidden) return;

        const addButton = (label, page, disabled) => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'pagination-button';
            button.textContent = label;
            button.disabled = disabled;
            button.addEventListener('click', () => onPageChange(page));
            container.appendChild(button);
        };

        addButton('Previous', currentPage - 1, currentPage <= 1);
        const pageLabel = document.createElement('span');
        pageLabel.className = 'pagination-label';
        pageLabel.textContent = `Page ${currentPage} of ${totalPages}`;
        container.appendChild(pageLabel);
        addButton('Next', currentPage + 1, currentPage >= totalPages);
    };

    window.renderUserAvatar = function(element, user = {}) {
        if (!element) return;
        const label = user.name || user.email || 'User';
        element.textContent = label.split(/\s+/).slice(0, 2).map(part => part.charAt(0)).join('').toUpperCase();
        const palette = ['#4f46e5', '#0f766e', '#7c3aed', '#c2410c', '#0369a1', '#be185d'];
        const seed = user.email || label;
        const colorIndex = Array.from(seed).reduce((sum, character) => sum + character.charCodeAt(0), 0) % palette.length;
        element.style.backgroundColor = palette[colorIndex];
    };
    let toastContainer = null;

    function getToastContainer() {
        if (!toastContainer) {
            toastContainer = document.querySelector('.toast-container');
            if (!toastContainer) {
                toastContainer = document.createElement('div');
                toastContainer.className = 'toast-container';
                document.body.appendChild(toastContainer);
            }
        }
        return toastContainer;
    }

    window.showToast = function(message, type = 'info', duration = 3500) {
        const container = getToastContainer();
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;

        let iconSvg = '';
        if (type === 'success') {
            iconSvg = `<svg class="toast-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>`;
        } else if (type === 'error') {
            iconSvg = `<svg class="toast-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>`;
        } else if (type === 'warning') {
            iconSvg = `<svg class="toast-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>`;
        } else {
            iconSvg = `<svg class="toast-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>`;
        }

        toast.innerHTML = `
            ${iconSvg}
            <div class="toast-content">${message}</div>
            <button type="button" class="toast-close" aria-label="Close">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
            </button>
        `;

        const closeBtn = toast.querySelector('.toast-close');
        if (closeBtn) {
            closeBtn.addEventListener('click', () => {
                removeToast(toast);
            });
        }

        container.appendChild(toast);

        if (duration > 0) {
            setTimeout(() => {
                removeToast(toast);
            }, duration);
        }
    };

    function removeToast(toast) {
        if (!toast || toast.classList.contains('toast-hiding')) return;
        toast.classList.add('toast-hiding');
        setTimeout(() => {
            if (toast.parentNode) {
                toast.parentNode.removeChild(toast);
            }
        }, 300);
    }

    const isLoginPage = window.location.pathname === '/login' || window.location.pathname === '/';
    if (!isLoginPage) {
        let inactivityTimeoutSeconds = 900; // Default 15 minutes (900 seconds)
        let warningThresholdSeconds = 60;   // Show warning 60 seconds before logout
        let lastActivityTimestamp = Date.now();
        let checkIntervalId = null;
        let warningModalEl = null;
        let countdownNumberEl = null;
        let isWarningOpen = false;

        function resetActivity() {
            lastActivityTimestamp = Date.now();
            if (isWarningOpen) {
                closeWarningModal();
            }
        }

        function createWarningModal() {
            if (document.getElementById('inactivity-modal')) {
                return document.getElementById('inactivity-modal');
            }

            const modal = document.createElement('div');
            modal.id = 'inactivity-modal';
            modal.className = 'inactivity-modal-backdrop';
            modal.style.display = 'none';
            modal.innerHTML = `
                <div class="inactivity-dialog">
                    <div class="inactivity-icon-wrapper">
                        <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                            <circle cx="12" cy="12" r="10"/>
                            <polyline points="12 6 12 12 14 14"/>
                        </svg>
                    </div>
                    <h3 class="inactivity-title">Still there?</h3>
                    <p class="inactivity-desc">
                        You have been inactive. For your security, you will be signed out in:
                    </p>
                    <div class="inactivity-countdown" id="inactivity-countdown-sec">60s</div>
                    <div class="inactivity-actions">
                        <button type="button" class="btn btn-outline" id="inactivity-logout-now-btn">Sign out</button>
                        <button type="button" class="btn btn-primary" id="inactivity-stay-btn">Stay signed in</button>
                    </div>
                </div>
            `;

            document.body.appendChild(modal);

            const stayBtn = modal.querySelector('#inactivity-stay-btn');
            const logoutNowBtn = modal.querySelector('#inactivity-logout-now-btn');

            if (stayBtn) {
                stayBtn.addEventListener('click', () => {
                    resetActivity();
                });
            }

            if (logoutNowBtn) {
                logoutNowBtn.addEventListener('click', () => {
                    performAutoLogout();
                });
            }

            return modal;
        }

        function showWarningModal(secondsRemaining) {
            if (!warningModalEl) {
                warningModalEl = createWarningModal();
                countdownNumberEl = warningModalEl.querySelector('#inactivity-countdown-sec');
            }
            if (countdownNumberEl) {
                countdownNumberEl.textContent = `${Math.max(0, Math.floor(secondsRemaining))}s`;
            }
            warningModalEl.style.display = 'flex';
            isWarningOpen = true;
        }

        function closeWarningModal() {
            if (warningModalEl) {
                warningModalEl.style.display = 'none';
            }
            isWarningOpen = false;
        }

        async function performAutoLogout() {
            if (checkIntervalId) clearInterval(checkIntervalId);
            try {
                await fetch('/logout', { method: 'POST' });
            } catch (_) {}
            window.location.href = '/login';
        }

        function checkInactivity() {
            const elapsedSeconds = (Date.now() - lastActivityTimestamp) / 1000;
            const remainingSeconds = inactivityTimeoutSeconds - elapsedSeconds;

            if (remainingSeconds <= 0) {
                performAutoLogout();
            } else if (remainingSeconds <= warningThresholdSeconds) {
                showWarningModal(remainingSeconds);
            } else if (isWarningOpen) {
                closeWarningModal();
            }
        }

        let throttleTimer = null;
        function handleUserActivity() {
            if (isWarningOpen) {
                resetActivity();
                return;
            }
            if (!throttleTimer) {
                throttleTimer = setTimeout(() => {
                    lastActivityTimestamp = Date.now();
                    throttleTimer = null;
                }, 1000);
            }
        }

        ['mousemove', 'mousedown', 'keydown', 'scroll', 'touchstart', 'click'].forEach(evt => {
            window.addEventListener(evt, handleUserActivity, { passive: true });
        });

        fetch('/api/me').then(r => r.json()).then(data => {
            if (data && data.user) {
                if (data.inactivity_timeout) {
                    inactivityTimeoutSeconds = Math.max(10, Number(data.inactivity_timeout));
                    if (inactivityTimeoutSeconds <= 90) {
                        warningThresholdSeconds = Math.max(5, Math.floor(inactivityTimeoutSeconds / 3));
                    }
                }
                lastActivityTimestamp = Date.now();
                checkIntervalId = setInterval(checkInactivity, 1000);
            }
        }).catch(() => {});
    }
})();
