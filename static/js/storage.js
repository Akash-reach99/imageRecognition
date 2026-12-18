/**
 * Storage Manager - Interactive functionality
 * Handles filtering, selection, deletion, and live stats updates
 */

document.addEventListener('DOMContentLoaded', () => {
    // --- DOM References ---
    const grid = document.getElementById('storageGrid');
    const filterSelect = document.getElementById('storageFilter');
    const selectAllCheckbox = document.getElementById('selectAllCheckbox');
    const selectedCountEl = document.getElementById('selectedCount');
    const deleteSelectedBtn = document.getElementById('deleteSelectedBtn');
    const clearAllBtn = document.getElementById('clearAllBtn');
    const modal = document.getElementById('storageModal');
    const modalTitle = document.getElementById('modalTitle');
    const modalMessage = document.getElementById('modalMessage');
    const modalConfirm = document.getElementById('modalConfirm');
    const modalCancel = document.getElementById('modalCancel');
    const quickSelectGroup = document.getElementById('quickSelectGroup');

    let pendingAction = null; // Stores the callback for modal confirmation

    // --- Filtering ---
    if (filterSelect && grid) {
        filterSelect.addEventListener('change', () => {
            const value = filterSelect.value;
            const cards = grid.querySelectorAll('.storage-card');
            const now = new Date();

            cards.forEach(card => {
                const ts = card.dataset.timestamp;
                const type = card.dataset.type;
                let show = true;

                if (value === 'last30') {
                    // Show only first 30 visible cards (by DOM order = newest first)
                    // We'll handle this below
                    show = true;
                } else if (value === '7days' && ts) {
                    const d = new Date(ts);
                    show = (now - d) <= 7 * 24 * 60 * 60 * 1000;
                } else if (value === '30days' && ts) {
                    const d = new Date(ts);
                    show = (now - d) <= 30 * 24 * 60 * 60 * 1000;
                } else if (value === 'older' && ts) {
                    const d = new Date(ts);
                    show = (now - d) > 30 * 24 * 60 * 60 * 1000;
                } else if (value === 'analyzed') {
                    show = type === 'analyzed';
                } else if (value === 'generated') {
                    show = type === 'generated';
                }

                card.style.display = show ? '' : 'none';
            });

            // Special handling for "last30" — hide beyond 30
            if (value === 'last30') {
                let count = 0;
                cards.forEach(card => {
                    if (count < 30) {
                        card.style.display = '';
                    } else {
                        card.style.display = 'none';
                    }
                    count++;
                });
            }

            // Reset selections when filter changes
            selectAllCheckbox.checked = false;
            updateSelection();

            // Show quick-select buttons only when 'All Items' is active
            if (quickSelectGroup) {
                quickSelectGroup.classList.toggle('hidden', value !== 'all');
            }
        });

        // Trigger initial filter (last30 by default)
        filterSelect.dispatchEvent(new Event('change'));
    }

    // --- Quick Select Buttons (Last 30, Last 50) ---
    if (quickSelectGroup) {
        quickSelectGroup.querySelectorAll('.storage-quick-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const count = parseInt(btn.dataset.count);
                const visible = getVisibleCheckboxes();

                // Deselect all first
                visible.forEach(cb => cb.checked = false);

                // Select only the last N (oldest)
                visible.slice(-count).forEach(cb => cb.checked = true);

                selectAllCheckbox.checked = false;
                selectAllCheckbox.indeterminate = true;
                updateSelection();
            });
        });
    }

    // --- Selection Logic ---
    function getVisibleCheckboxes() {
        if (!grid) return [];
        return Array.from(grid.querySelectorAll('.storage-card:not([style*="display: none"]) .item-checkbox'));
    }

    function getCheckedIds() {
        if (!grid) return [];
        return Array.from(grid.querySelectorAll('.item-checkbox:checked')).map(cb => parseInt(cb.value));
    }

    function updateSelection() {
        const checked = getCheckedIds();
        const count = checked.length;

        // Update selected count display
        selectedCountEl.textContent = `${count} selected`;
        selectedCountEl.classList.toggle('hidden', count === 0);

        // Show/hide delete button
        deleteSelectedBtn.classList.toggle('hidden', count === 0);
        deleteSelectedBtn.disabled = count === 0;

        // Update select all state
        const visible = getVisibleCheckboxes();
        if (visible.length > 0) {
            const allChecked = visible.every(cb => cb.checked);
            selectAllCheckbox.checked = allChecked;
            selectAllCheckbox.indeterminate = !allChecked && count > 0;
        }
    }

    if (selectAllCheckbox) {
        selectAllCheckbox.addEventListener('change', () => {
            const visible = getVisibleCheckboxes();
            visible.forEach(cb => cb.checked = selectAllCheckbox.checked);
            updateSelection();
        });
    }

    // Delegate checkbox events
    if (grid) {
        grid.addEventListener('change', (e) => {
            if (e.target.classList.contains('item-checkbox')) {
                updateSelection();
            }
        });
    }

    // --- Modal Logic ---
    function showModal(title, message, confirmText, onConfirm) {
        modalTitle.innerHTML = `<i class="fa-solid fa-triangle-exclamation"></i> ${title}`;
        modalMessage.textContent = message;
        modalConfirm.textContent = confirmText;
        pendingAction = onConfirm;
        modal.showModal();
    }

    if (modalCancel) {
        modalCancel.addEventListener('click', () => {
            modal.close();
            pendingAction = null;
        });
    }

    if (modalConfirm) {
        modalConfirm.addEventListener('click', () => {
            modal.close();
            if (pendingAction) {
                pendingAction();
                pendingAction = null;
            }
        });
    }

    // Close modal on backdrop click
    if (modal) {
        modal.addEventListener('click', (e) => {
            if (e.target === modal) {
                modal.close();
                pendingAction = null;
            }
        });
    }

    // --- Toast Notification ---
    function showToast(message, isError = false) {
        const toast = document.getElementById('storageToast');
        const msgEl = document.getElementById('toastMessage');
        const icon = toast.querySelector('i');

        msgEl.textContent = message;
        icon.className = isError ? 'fa-solid fa-circle-xmark' : 'fa-solid fa-check-circle';
        toast.classList.toggle('toast-error', isError);
        toast.classList.remove('hidden');

        // Auto-hide after 4s
        clearTimeout(toast._timeout);
        toast._timeout = setTimeout(() => {
            toast.classList.add('hidden');
        }, 4000);
    }

    // --- Live Stats Refresh ---
    async function refreshStats() {
        try {
            const res = await fetch('/api/storage/stats');
            const data = await res.json();
            if (data.total_images !== undefined) {
                document.getElementById('statTotalImages').textContent = data.total_images;
                document.getElementById('statStorageSize').textContent = data.total_size_mb + ' MB';
                document.getElementById('statDbRecords').textContent = data.total_db_rows;
            }
        } catch (e) {
            console.error('Stats refresh failed:', e);
        }
    }

    // --- Delete Selected ---
    if (deleteSelectedBtn) {
        deleteSelectedBtn.addEventListener('click', () => {
            const ids = getCheckedIds();
            if (ids.length === 0) return;

            showModal(
                'Delete Selected Items',
                `Are you sure you want to delete ${ids.length} item(s)? This will permanently remove the images and all associated data.`,
                `Delete ${ids.length} Item(s)`,
                () => performDelete(ids)
            );
        });
    }

    async function performDelete(ids) {
        deleteSelectedBtn.disabled = true;
        deleteSelectedBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Deleting...';

        try {
            const res = await fetch('/api/storage/delete_selected', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ ids })
            });
            const data = await res.json();

            if (data.success) {
                // Animate removal
                ids.forEach(id => {
                    const card = grid.querySelector(`.storage-card[data-id="${id}"]`);
                    if (card) {
                        card.classList.add('storage-card-removing');
                        setTimeout(() => card.remove(), 400);
                    }
                });

                showToast(`Deleted ${data.deleted} item(s). Freed ${data.freed_mb} MB.`);

                // Refresh stats after animation
                setTimeout(() => {
                    refreshStats();
                    updateSelection();
                    checkEmptyState();
                }, 500);
            } else {
                showToast(data.error || 'Delete failed', true);
            }
        } catch (e) {
            showToast('Network error. Please try again.', true);
        } finally {
            deleteSelectedBtn.disabled = false;
            deleteSelectedBtn.innerHTML = '<i class="fa-solid fa-trash"></i> Delete Selected';
        }
    }

    // --- Clear All ---
    if (clearAllBtn) {
        clearAllBtn.addEventListener('click', () => {
            showModal(
                'Clear All Data',
                'This will permanently delete ALL your images, analysis data, and generated content. This action CANNOT be undone!',
                '🗑️ Yes, Clear Everything',
                () => performClearAll()
            );
        });
    }

    async function performClearAll() {
        clearAllBtn.disabled = true;
        clearAllBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Clearing...';

        try {
            const res = await fetch('/clear_all_history', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' }
            });
            const data = await res.json();

            if (data.status === 'success') {
                // Remove all cards with animation
                if (grid) {
                    const cards = grid.querySelectorAll('.storage-card');
                    cards.forEach((card, i) => {
                        setTimeout(() => card.classList.add('storage-card-removing'), i * 50);
                    });
                    setTimeout(() => {
                        grid.innerHTML = '';
                        checkEmptyState();
                    }, cards.length * 50 + 400);
                }

                showToast(data.message || 'All data cleared successfully!');
                setTimeout(refreshStats, 600);
            } else {
                showToast(data.error || 'Clear failed', true);
            }
        } catch (e) {
            showToast('Network error. Please try again.', true);
        } finally {
            clearAllBtn.disabled = false;
            clearAllBtn.innerHTML = '<i class="fa-solid fa-broom"></i> Clear All';
        }
    }

    // --- Empty State Check ---
    function checkEmptyState() {
        if (!grid) return;
        const remaining = grid.querySelectorAll('.storage-card').length;
        if (remaining === 0) {
            // Replace grid with empty state
            grid.outerHTML = `
                <section class="storage-empty-state">
                    <i class="fa-solid fa-box-open"></i>
                    <h3>All Clear!</h3>
                    <p>Your storage is empty. All images and data have been removed.</p>
                    <a href="/analyzer" role="button">Go to Analyzer</a>
                </section>
            `;
        }
    }
});
